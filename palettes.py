"""Read COSMIC colors without modifying desktop settings or running a daemon."""

import colorsys
import os
import re
from pathlib import Path

ROLES = ("Accent", "Sky", "Success", "Warm", "Steel", "Ink", "Paper", "Panel")
MODES = ("COSMIC", "Vivid", "Tonal", "Classic", "Arc", "GitHub Dark", "Original")
# Solid fills sampled from the Arc reference sheet. Extra detail roles
# inherit ordinary palette colors when using the fine-line set elsewhere.
ARC = {
    "Accent": "#6ba4e7",
    "Sky": "#55c1ec",
    "Success": "#c1f472",
    "Warm": "#ff991c",
    "Steel": "#636a78",
    "Ink": "#4c5263",
    "Paper": "#fafafa",
    "Panel": "#ffffff",
    "Badge": "#5b8cc5",
    "Edge": "#4b73a2",
    "Rule": "#d0d6e3",
    "Screen": "#5294e2",
    "Code": "#2095f2",
    "Silver": "#eff0f1",
    "Graphite": "#444953",
    "Lemon": "#fff669",
}
# Keep the Zed swatches independent of the active COSMIC accent.
GITHUB_DARK = {
    "Black": "#010409",
    "Background": "#0d1117",
    "Elevated": "#151b23",
    "Slate": "#212830",
    "Border": "#3d444d",
    "Muted": "#656c76",
    "Light gray": "#9198a1",
    "Off-white": "#f0f6fc",
    "White": "#ffffff",
    "Accent": "#4493f8",
    "Focus": "#1f6feb",
}
# The editor and installer share these assignments, including fine-line details.
ROLE_MAPS = {
    "GitHub Dark": {
        "Accent": "Accent",
        "Sky": "Light gray",
        "Success": "White",
        "Warm": "Focus",
        "Steel": "Muted",
        "Ink": "Black",
        "Paper": "Off-white",
        "Panel": "Off-white",
        "Badge": "Slate",
        "Edge": "Elevated",
        "Rule": "Border",
        "Screen": "Background",
        "Code": "Focus",
        "Silver": "Light gray",
        "Graphite": "Background",
        "Lemon": "Accent",
    }
}
DETAILS = {
    "Badge": "Ink",
    "Edge": "Ink",
    "Rule": "Steel",
    "Screen": "Accent",
    "Code": "Accent",
    "Silver": "Paper",
    "Graphite": "Ink",
    "Lemon": "Warm",
}
COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def read(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def fields(path):
    # Only top-level RON fields. Nested component colors can have the same names.
    return {
        k: v.lower()
        for k, v in re.findall(
            r'^ {4}(\w+):\s*"(#[a-fA-F0-9]{6})(?:[a-fA-F0-9]{2})?"', read(path), re.MULTILINE
        )
    }


def suggestions(root=None):
    if root is None:
        root = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "cosmic"
    dark = read(root / "com.system76.CosmicTheme.Mode/v1/is_dark") != "false"
    mode = "Dark" if dark else "Light"
    folder = root / f"com.system76.CosmicTheme.{mode}" / "v2"
    if not folder.is_dir() and (folder.parent / "v1").is_dir():
        folder = folder.parent / "v1"
    palette = fields(folder / "palette")
    bg = fields(folder / "background")
    accent = fields(folder / "accent").get("base")
    primary = accent or palette.get("accent_blue", "#2877df")
    sky = palette.get("accent_blue", "#50bed8")
    green = fields(folder / "success").get("base", palette.get("bright_green", "#37bd82"))
    warm = fields(folder / "warning").get("base", palette.get("bright_orange", "#ff9c35"))
    panel = bg.get("on", "#f3f6fa" if dark else "#19202b")
    paper = panel if dark else bg.get("base", "#ffffff")
    ink = bg.get("base", "#101720") if dark else panel
    steel = palette.get("neutral_7" if dark else "neutral_4", "#929ba8")
    rgb = [int(primary[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    hue, _, sat = colorsys.rgb_to_hls(*rgb)
    if sat < 0.05:
        hue = 0.58

    def tint(lightness, saturation, shift=0):
        channels = colorsys.hls_to_rgb((hue + shift / 360) % 1, lightness, saturation)
        return "#" + "".join(f"{round(c * 255):02x}" for c in channels)

    def scheme(*colors):
        return dict(zip(ROLES, colors, strict=True))

    choices = {
        "COSMIC": scheme(primary, sky, green, warm, steel, ink, paper, panel),
        "Vivid": scheme(
            tint(0.54, 0.98),
            tint(0.55, 0.95, -29),
            tint(0.51, 0.92, -65),
            palette.get("ext_orange", "#ffab00"),
            tint(0.64, 0.25),
            tint(0.10, 0.5),
            "#ffffff",
            panel,
        ),
        "Tonal": scheme(
            tint(0.52, 0.47),
            tint(0.69, 0.4),
            tint(0.61, 0.38, -9),
            tint(0.72, 0.33, 6),
            tint(0.55, 0.12),
            tint(0.12, 0.22),
            tint(0.93, 0.14),
            tint(0.83 if dark else 0.25, 0.19),
        ),
        "Classic": scheme(
            tint(0.55, 0.65),
            tint(0.73, 0.55),
            tint(0.48, 0.55, -51),
            "#ff991c",
            "#929ca8",
            "#14181f",
            "#f6f8fa",
            panel,
        ),
    }
    choices["Arc"] = ARC.copy()
    choices["GitHub Dark"] = GITHUB_DARK.copy()
    return {
        "mode": mode,
        "detected": bool(accent),
        "choices": choices,
        "details": DETAILS,
        "roleMaps": ROLE_MAPS,
    }


def validate(spec):
    if not isinstance(spec, dict) or spec.get("mode") not in MODES:
        raise ValueError("Unknown global palette.")
    allowed = {"Arc": ARC, "GitHub Dark": GITHUB_DARK}.get(spec["mode"], ROLES)
    edits = spec.get("overrides", {})
    if not isinstance(edits, dict) or any(
        role not in allowed or not isinstance(color, str) or not COLOR.fullmatch(color)
        for role, color in edits.items()
    ):
        raise ValueError("Invalid global color.")


def resolve(spec):
    if not spec or spec["mode"] == "Original":
        return {}
    mode = spec["mode"]
    colors = suggestions()["choices"][mode] | spec.get("overrides", {})
    if mode in ROLE_MAPS:
        return {role: colors[name] for role, name in ROLE_MAPS[mode].items()}
    return colors


def roles(key, section, family, colors, svg):
    """Assign roles in first-use SVG order, once for both preview and installation."""
    classic = family == "Classic"
    vivid = family == "Vivid"
    count = len(colors)
    if section == "Panel":
        order = "Panel Ink Sky"
    elif key.endswith("CosmicAppLibrary"):
        order = "Accent Sky Success Warm"
    elif key.endswith("CosmicTerm"):
        if vivid:
            order = "Ink Accent Sky Success"
        elif classic:
            order = "Steel Ink Paper" if count > 2 else "Paper Ink"
        else:
            order = "Ink Steel Paper"
    elif key.endswith("CosmicSettings"):
        order = "Steel Ink Accent Warm"
        if count == 2:
            order = "Steel Ink"
    elif key.endswith("CosmicLauncher") or key in (
        "folder-search",
        "system-search",
        "edit-find",
    ):
        order = "Paper Warm Ink" if classic else "Warm Ink"
    elif key.endswith("SystemMonitor"):
        if count == 1:
            order = "Success"
        elif count == 2:
            order = "Ink Success"
        elif classic:
            order = "Steel Ink Success"
        elif count == 4 and svg.count(b"<rect") == 4:
            order = "Accent Sky Warm Success"
        else:
            order = "Accent Ink Success Sky Warm Paper"
    elif key.endswith("CosmicFiles") or (section == "Folders" and "trash" not in key):
        if classic:
            order = "Paper Accent Ink Steel"
        # Some folders reuse their first layer for the front cover.
        elif re.findall(rb'<path fill="(#[0-9a-fA-F]{6})"', svg)[:2] == [colors[0], colors[0]]:
            order = (
                "Accent Paper Sky Ink"
                if vivid
                and key
                in ("com.system76.CosmicFiles", "folder", "folder-open", "folder-remote")
                else "Accent Paper Ink Steel"
            )
        else:
            order = "Ink Paper Accent Sky Steel"
    elif section == "File types" or key.endswith("CosmicEdit"):
        order = "Paper Steel Ink Accent"
    elif key.endswith("CosmicStore"):
        order = "Steel Accent Paper Ink"
    elif key.endswith("CosmicPlayer"):
        order = "Steel Accent Paper"
    else:
        order = "Accent Ink Paper Sky"
    used = order.split()
    used.extend(role for role in ROLES if role not in used)
    return used[:count]
