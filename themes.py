"""Read the bundled icon catalog, render user palettes and install themes on Linux."""

import fcntl
import hashlib
import json
import os
import re
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "icon-studio"
ICONS = DATA / "icons"
SVG_HEADER = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 32 32">'
)
HEX_COLOR = re.compile(rb"#[a-fA-F0-9]{6}")


def read_asset(name):
    return json.loads((ASSETS / name).read_text())


def render_catalog(palettes):
    """Render each shape once per palette and share its bytes across aliases."""
    shapes = tomllib.loads((ASSETS / "shapes.toml").read_text())
    artwork = {theme: {} for theme in palettes}
    for aliases, variants in read_asset("variants.json").items():
        for shape, selection in variants.items():
            themes = palettes if selection == "all" else selection.split()
            template = shapes[shape].replace("\n", "")
            for theme in themes:
                colors = palettes[theme]["colors"].split()
                svg = (SVG_HEADER + template.format(*colors) + "</svg>").encode()
                for key in aliases.split():
                    artwork[theme][key] = svg
    return artwork


class Library:
    """One picker controls each group of aliases and related status icons."""

    def __init__(self):
        palettes = read_asset("palettes.json")
        self.families = {name: spec["family"] for name, spec in palettes.items()}
        self.art = render_catalog(palettes)
        self.meta = (ASSETS / "index.theme").read_text()
        self.paths = {}
        self.groups = {}
        self.sections = {}
        self.labels = {}
        self.dock = []
        for key, info in read_asset("groups.json").items():
            if info.get("dock"):
                self.dock.append(key)
            self.labels[key] = info["label"]
            self.sections[key] = info["category"]
            self.groups[key] = [Path(path).stem for path in info["files"]]
            for path in info["files"]:
                self.paths[Path(path).stem] = path

    def default(self, base="Paper", name="My Desktop"):
        return {"name": name, "picks": dict.fromkeys(self.groups, base)}

    def validate(self, draft):
        if (
            not isinstance(draft, dict)
            or not isinstance(draft.get("name"), str)
            or not isinstance(draft.get("picks"), dict)
            or draft["picks"].keys() != self.groups.keys()
            or not all(isinstance(v, str) and v in self.art for v in draft["picks"].values())
        ):
            raise ValueError("Invalid theme selection.")
        colors = draft.get("colors", {})
        if not isinstance(colors, dict) or not colors.keys() <= self.groups.keys():
            raise ValueError("Invalid icon palette.")
        for item in colors.values():
            if not isinstance(item, dict) or (
                item.get("theme") is not None
                and (not isinstance(item["theme"], str) or item["theme"] not in self.art)
            ):
                raise ValueError("Invalid palette source.")
            swatches = item.get("slots", {})
            if not isinstance(swatches, dict) or any(
                not re.fullmatch(r"[0-9]|1[0-5]", i)
                or not isinstance(v, str)
                or not re.fullmatch("#[a-fA-F0-9]{6}", v)
                for i, v in swatches.items()
            ):
                raise ValueError("Invalid swatch.")
        return draft

    def color_map(self, draft, group):
        spec = draft.get("colors", {}).get(group, {})
        if not spec:
            return {}

        # Match the browser: swatches follow the first appearance of each color.
        def tones(theme):
            return list(dict.fromkeys(HEX_COLOR.findall(self.art[theme][group])))

        original = tones(draft["picks"][group])
        palette = tones(spec["theme"]) if spec.get("theme") else original
        result = dict(zip(original, palette))
        for i, color in spec.get("slots", {}).items():
            if int(i) < len(original):
                result[original[int(i)]] = color.encode()
        return result

    def draft(self):
        try:
            return self.validate(json.loads((STATE / "draft.json").read_text()))
        except (OSError, ValueError):
            return self.default()

    def files(self, draft):
        self.validate(draft)
        name = draft["name"].strip()
        if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9 _-]{0,39}", name):
            raise ValueError(
                "Start with a letter or digit. Use up to 40 letters, digits, spaces, underscores or hyphens."
            )
        meta = self.meta.format(name=name)
        files = {"index.theme": meta.encode()}
        for group, keys in self.groups.items():
            colors = self.color_map(draft, group)
            for k in keys:
                svg = self.art[draft["picks"][group]][k]
                files[self.paths[k]] = HEX_COLOR.sub(
                    lambda match, mapping=colors: mapping.get(match[0], match[0]), svg
                )
        return "IconStudio-" + name.replace(" ", "-"), files

    def install(self, draft):
        folder, files = self.files(draft)
        dest = ICONS / folder
        STATE.mkdir(parents=True, exist_ok=True)
        ICONS.mkdir(parents=True, exist_ok=True)
        with (STATE / "install.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            record = STATE / (folder + ".json")
            if dest.is_symlink():
                raise ValueError("This name is already taken. Choose another.")
            if dest.exists():
                if not record.is_file():
                    raise ValueError("An unrelated theme uses this path. Choose a new name.")
                old = json.loads(record.read_text())
                if old["draft"]["name"].strip() != draft["name"].strip() or old[
                    "hashes"
                ] != hashes(dest):
                    raise ValueError(
                        "Theme changed outside Icon Studio. Choose a new name to preserve it."
                    )
            # Stage on the same filesystem so a failed receipt write can be rolled back.
            with tempfile.TemporaryDirectory(dir=ICONS, prefix=".studio-") as tmp:
                new = Path(tmp) / "theme"
                for path, data in files.items():
                    f = new / path
                    f.parent.mkdir(exist_ok=True, parents=True)
                    f.write_bytes(data)
                manifest = {"draft": draft, "hashes": hashes(new)}
                backup = Path(tmp) / "old"
                if dest.exists():
                    dest.rename(backup)
                try:
                    new.rename(dest)
                    save(record, manifest)
                except BaseException:
                    if dest.exists():
                        dest.rename(new)
                    if backup.exists():
                        backup.rename(dest)
                    raise
            return dest


def hashes(path):
    result = {}
    for f in path.rglob("*"):
        if f.is_symlink() or not (f.is_dir() or f.is_file()):
            raise ValueError("Unexpected theme contents. Choose a different name.")
        if f.is_file():
            result[str(f.relative_to(path))] = hashlib.sha256(f.read_bytes()).hexdigest()
    return result


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(data, f)
    os.replace(f.name, path)
