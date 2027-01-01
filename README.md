# Icon Studio

Build a custom icon theme for the COSMIC desktop. Pick shapes and colors independently from 30 built-in themes, preview the dock, and install the result for your Linux user account.

The editor runs locally in your browser. The icon library is included in the repository. There are no third-party Python packages, Node.js build steps, or external icon downloads.

## Quick start

Use Linux with [uv](https://docs.astral.sh/uv/getting-started/installation/) and a modern browser. From the cloned repository, run

```sh
uv run --locked studio.py
```

uv sets up Python 3.11 or newer if needed. The editor opens at [127.0.0.1:8765](http://127.0.0.1:8765). Keep the terminal open while you work. Press Ctrl+C to stop the server. It also exits after 30 minutes without activity from the browser.

To add **Icon Studio** to your application menu, run this once. Run it again if you move the project.

```sh
uv run --locked install.py
```

To use another port or skip opening a browser automatically, run

```sh
ICON_STUDIO_PORT=8877 uv run --locked studio.py --no-browser
```

## Make your first theme

1. Select a dock icon or search the sidebar. Choose a shape, then use **Apply to all** if you want that theme as your starting point.
2. Choose a different **Color palette** or edit the swatches. For example, try the Paper folder shape with Graphite colors. **Reset colors** restores the shape’s original colors.
3. Name the mix and click **Install theme**. Select it in **COSMIC Settings → Desktop → Appearance**. Installing a theme leaves your active selection alone.

The editor saves your draft automatically. Open **My themes** to revisit a mix. Change its name before installing to make a separate copy. The installer refuses to overwrite unrelated themes or files you edited outside the app.

Each mix includes 179 SVGs. Related states such as battery levels share one picker. Third-party app icons use system fallbacks. COSMIC may recolor panel symbols or cache icons until your next sign-in.

## Local files

| Item | Default location |
| --- | --- |
| Installed theme | `~/.local/share/icons/IconStudio-<name>/` |
| Draft and installation records | `~/.local/state/icon-studio/` |
| Optional launcher | `~/.local/share/applications/local.cosmic.IconStudio.desktop` |

The app respects `XDG_DATA_HOME` and `XDG_STATE_HOME`. Installed themes work independently of the editor. To uninstall a theme, select another one first, then remove its folder. Removing the launcher or project leaves your themes intact.

## Development

Run the tests in isolated temporary directories with

```sh
uv run --locked python -m unittest -v
```

- `studio.py` serves the browser UI on the loopback interface. `themes.py` renders the catalog, validates drafts, and installs themes.
- `index.html`, `style.css`, and `ui.js` are the browser interface. Edit and reload directly.
- `assets/shapes.toml` contains reusable SVG fragments. Each numbered placeholder references a zero-based color slot in `assets/palettes.json`. A dash marks an unused slot.
- `assets/variants.json` assigns shapes to themes and aliases. `assets/groups.json` controls picker labels, linked files, and dock order. Keep the group IDs stable for saved drafts.
- `assets/index.theme` is the freedesktop theme manifest template.

Restart the server after editing the Python code or catalog.
