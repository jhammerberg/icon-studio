"""Register the current checkout in the user's application menu."""

import shutil

from themes import DATA, ROOT


def main():
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("Install uv before adding the launcher.")
    destination = DATA / "applications" / "local.cosmic.IconStudio.desktop"
    destination.parent.mkdir(exist_ok=True, parents=True)
    if destination.is_symlink() or (
        destination.exists() and "X-IconStudio=true" not in destination.read_text().splitlines()
    ):
        raise SystemExit("Launcher name already taken")
    if any(char in str(ROOT) + uv for char in '"$%\\`\n\r'):
        raise SystemExit("Move the project and uv to paths without shell metacharacters.")
    destination.write_text(f"""[Desktop Entry]
Name=Icon Studio
Comment=Build and install a COSMIC icon theme in your browser
Exec="{uv}" run --locked --project "{ROOT}" "{ROOT}/studio.py"
Icon={ROOT}/studio.svg
Terminal=false
Type=Application
X-IconStudio=true
Categories=Graphics;
Keywords=Icon;Theme;COSMIC;
""")
    print(destination)


if __name__ == "__main__":
    main()
