"""Read the bundled icon catalog, render user palettes and install themes on Linux."""

import fcntl
import hashlib
import json
import os
import re
import tempfile
import tomllib
from pathlib import Path

import palettes

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "icon-studio"
ICONS = DATA / "icons"
SVG_HEADER = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 32 32">'
)
HEX_COLOR = re.compile(rb"#[a-fA-F0-9]{6}")


# Native colors for stand-alone drawings when global recoloring is off.
BASE_INKS = dict(
    zip(
        palettes.ROLES,
        (
            "#3982dc",
            "#65cdfa",
            "#31cf97",
            "#ffac35",
            "#9aa8bd",
            "#151f2d",
            "#f4f8ff",
            "#e0ecff",
        ),
        strict=True,
    )
)


def fine_lines():
    """Share the folder cover and page border across the matching badges."""
    parts = tomllib.loads((ASSETS / "fineline.toml").read_text())
    for group, detail in parts["icons"].items():
        for key in group.split():
            yield (
                key,
                detail.replace("@folder", parts["folder"]).replace("@page", parts["page"]),
            )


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
        sources = read_asset("palettes.json")
        inks = BASE_INKS | {k: palettes.ARC[k] for k in palettes.DETAILS}
        self.families = {name: spec["family"] for name, spec in sources.items()}
        self.art = render_catalog(sources)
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

        self.extras = {}
        self.extra_roles = {}
        alternates = tomllib.loads((ASSETS / "alternates.toml").read_text())
        for group, drawing in fine_lines():
            alternates.setdefault(group, {})["Fine line"] = drawing
        for group, designs in alternates.items():
            self.extras[group] = {}
            for name, template in designs.items():
                body = template.format(**inks).strip()
                self.extras[group][name] = (SVG_HEADER + body + "</svg>").encode()
                self.extra_roles[group, name] = list(
                    dict.fromkeys(re.findall(r"\{(\w+)\}", template))
                )

        # Compare the representative drawings across every base theme. A single
        # coincidentally matching design does not make two icons interchangeable.
        signatures = {}
        for key in self.groups:
            signature = tuple(art[key] for art in self.art.values())
            signatures.setdefault(signature, []).append(key)
        self.matches = {}
        for peers in signatures.values():
            if len(peers) < 2:
                continue
            peers.sort()
            for key in peers:
                self.matches[key] = peers
            # Share standalone shapes in both directions, keeping distinct
            # same-name variants (e.g. empty/full trash) specific to each icon.
            for source in peers:
                for name, svg in self.extras.get(source, {}).items():
                    for key in peers:
                        if name not in self.extras.setdefault(key, {}):
                            self.extras[key][name] = svg
                            self.extra_roles[key, name] = self.extra_roles[source, name]

    def artwork(self, group, design, alias=None):
        """Individual designs replace all aliases of a static icon."""
        if design in self.art:
            return self.art[design][alias or group]
        return self.extras[group][design]

    def silhouette(self, group, design):
        """Collapse color-only and small decorative changes at dock size."""
        drawing = self.artwork(group, design)
        geometry = HEX_COLOR.sub(b"#", drawing)
        if design not in self.art:
            return geometry
        if group in ("com.system76.CosmicFiles", "folder", "folder-open", "folder-remote"):
            # The sloping front of an open folder reaches the right edge.
            opened = b"H32L" in geometry
            stripe = geometry.count(b"<path") > 2
            return ("folder", opened, stripe, b"M1 11H16" in geometry)
        if self.sections[group] == "Folders" and group not in (
            "folder-search",
            "user-trash",
            "user-trash-full",
        ):
            cover = geometry.split(b"<g ")[0]
            return ("place", b"<rect" in cover, b"M1 11H16" in cover)
        if group in ("com.system76.CosmicSettings", "com.system76.CosmicInitialSetup"):
            return ("settings", b"<circle" in geometry)
        if group == "com.system76.CosmicTerm":
            return (
                "terminal",
                b'height="0"' in geometry,
                b'height="5"' in geometry,
                geometry.count(b"<rect") > 3,
            )
        if group in (
            "folder-search",
            "system-search",
            "edit-find",
            "com.system76.CosmicLauncher",
        ):
            return ("search", self.families[design] == "Classic")
        if group == "org.gnome.SystemMonitor":
            return (
                "monitor",
                geometry.count(b"<path"),
                b"<g " in geometry,
                geometry.count(b"<rect") > 1,
            )
        if group == "com.system76.CosmicStore":
            return ("bag", self.families[design] == "Classic")
        # Grid variants with subpixel differences share the same silhouette.
        return re.sub(rb' rx="[^"]+"', b"", geometry)

    def shapes(self, group):
        """Group identical vector geometry independently of palette and layer colors."""
        shapes = {}
        for design in [*self.art, *self.extras.get(group, {})]:
            identity = self.silhouette(group, design)
            shapes.setdefault(identity, []).append(design)
        return list(shapes.values())

    def default(self, base="Paper", name="My Desktop"):
        return {
            "name": name,
            "picks": dict.fromkeys(self.groups, base),
            "globalPalette": {"mode": "COSMIC"},
        }

    def validate(self, draft):
        if (
            not isinstance(draft, dict)
            or not isinstance(draft.get("name"), str)
            or not isinstance(draft.get("picks"), dict)
            or draft["picks"].keys() != self.groups.keys()
            or not all(
                isinstance(v, str) and (v in self.art or v in self.extras.get(k, {}))
                for k, v in draft["picks"].items()
            )
        ):
            raise ValueError("Invalid theme selection.")
        separate = draft.get("separate", [])
        if not isinstance(separate, list) or any(
            not isinstance(k, str) or k not in self.matches for k in separate
        ):
            raise ValueError("Invalid matching icon group.")
        if "globalPalette" in draft:
            palettes.validate(draft["globalPalette"])
        colors = draft.get("colors", {})
        if not isinstance(colors, dict) or not colors.keys() <= self.groups.keys():
            raise ValueError("Invalid icon palette.")
        for item in colors.values():
            if not isinstance(item, dict) or (
                item.get("theme") is not None
                and (
                    not isinstance(item["theme"], str)
                    or item["theme"] not in self.art
                    and item["theme"] != "Original"
                )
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

    def roles(self, group, theme):
        if theme not in self.art:
            return self.extra_roles[group, theme]
        svg = self.art[theme][group]
        colors = list(dict.fromkeys(HEX_COLOR.findall(svg)))
        return palettes.roles(group, self.sections[group], self.families[theme], colors, svg)

    def color_map(self, draft, group, global_colors=None):
        spec = draft.get("colors", {}).get(group, {})
        if global_colors is None:
            global_colors = palettes.resolve(draft.get("globalPalette"))
        if not spec and not global_colors:
            return {}

        # Match the browser: swatches follow the first appearance of each color.
        def tones(theme):
            return list(dict.fromkeys(HEX_COLOR.findall(self.artwork(group, theme))))

        original = tones(draft["picks"][group])
        if spec.get("theme"):
            palette = original if spec["theme"] == "Original" else tones(spec["theme"])
        elif global_colors:
            palette = [
                global_colors[
                    role if role in global_colors else palettes.DETAILS[role]
                ].encode()
                for role in self.roles(group, draft["picks"][group])
            ]
        else:
            palette = original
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
        global_colors = palettes.resolve(draft.get("globalPalette"))
        for group, keys in self.groups.items():
            colors = self.color_map(draft, group, global_colors)
            for k in keys:
                svg = self.artwork(group, draft["picks"][group], k)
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
