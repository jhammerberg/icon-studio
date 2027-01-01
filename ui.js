"use strict";
const $ = (id) => document.getElementById(id),
  dialog = document.querySelector("dialog"),
  nav = document.querySelector("nav");
let catalog,
  session,
  draft,
  key,
  past = [],
  future = [],
  timer,
  queue = Promise.resolve(),
  version = 0;
const clone = (x) => structuredClone(x);
function tag(type, message, className) {
  const el = document.createElement(type);
  if (message) el.textContent = message;
  if (className) el.className = className;
  return el;
}
function button(title, handler, className) {
  let control = tag("button", "", className);
  control.title = title;
  control.setAttribute("aria-label", title);
  control.onclick = handler;
  return control;
}
const hex = /#[a-f0-9]{6}/gi;
const original = (iconKey, theme) =>
  catalog.assets[catalog.icons[iconKey].choices[theme]];
function tones(iconKey, theme) {
  return [...new Set(original(iconKey, theme).match(hex) || [])];
}
// Automatic palettes stay tied to COSMIC. Only edited roles are saved.
let desktop;
function currentPalette() {
  const spec = draft.globalPalette;
  if (!spec || spec.mode === "Original") return null;
  return { ...desktop.choices[spec.mode], ...spec.overrides };
}
function selectScheme(mode) {
  change(() => {
    draft.globalPalette = { mode };
  });
}
function previewSwatches(colors) {
  const strip = tag("span", "", "strip");
  for (const color of Object.values(colors)) {
    const chip = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    chip.setAttribute("width", 14);
    chip.setAttribute("height", 16);
    const rect = document.createElementNS(chip.namespaceURI, "rect");
    rect.setAttribute("width", "100%");
    rect.setAttribute("height", "100%");
    rect.setAttribute("fill", color);
    chip.append(rect);
    strip.append(chip);
  }
  return strip;
}
function globalPanel() {
  const mode = draft.globalPalette?.mode || "Original",
    colors = currentPalette();
  const fine = $("fine");
  fine.hidden = mode !== "Arc";
  const matches = Object.keys(catalog.icons).filter(
    (k) => "Fine line" in catalog.icons[k].choices,
  );
  fine.disabled = matches.every((k) => draft.picks[k] === "Fine line");
  fine.textContent = fine.disabled
    ? "Fine lines applied"
    : "Apply fine lines (" + matches.length + ")";
  fine.onclick = () =>
    change(() => {
      for (const k of matches) draft.picks[k] = "Fine line";
    });
  $("source").textContent =
    mode === "GitHub Dark"
      ? "Zed · fixed colors"
      : mode === "Arc"
        ? "Arc · sampled colors"
        : desktop.detected
          ? "From COSMIC · " + desktop.mode
          : "Built-in fallback · " + desktop.mode;
  $("schemes").replaceChildren();
  const descriptions = {
    "GitHub Dark": "Eleven colors from Zed’s GitHub Dark theme",
    Arc: "Fixed colors sampled from the Arc icon sheet",
    COSMIC: "Desktop accent and system colors",
    Vivid: "Bright hues from your accent",
    Tonal: "Cool variations of your accent",
    Classic: "Blue or accent folders, charcoal and orange",
  };
  for (const [name, scheme] of Object.entries(desktop.choices)) {
    const b = button(
      descriptions[name],
      () => selectScheme(name),
      mode === name ? "scheme active" : "scheme",
    );
    b.setAttribute("aria-label", name + " palette");
    b.setAttribute("aria-pressed", mode === name);
    b.append(
      tag("span", name),
      previewSwatches(mode === name ? colors : scheme),
    );
    $("schemes").append(b);
  }
  $("native").classList.toggle("active", !colors);
  $("native").onclick = () => selectScheme("Original");
  $("roles").replaceChildren();
  $("roles").hidden = !colors;
  for (const [role, value] of Object.entries(colors || {})) {
    const edited = draft.globalPalette.overrides?.[role];
    const label = tag("label", "", edited ? "edited" : "");
    const input = tag("input");
    input.type = "color";
    input.value = value;
    input.title = role + " · " + value;
    input.setAttribute("aria-label", "Global " + role);
    input.onchange = () =>
      change(() => {
        const overrides = (draft.globalPalette.overrides ??= {});
        if (input.value === desktop.choices[mode][role]) delete overrides[role];
        else overrides[role] = input.value;
      });
    label.append(input, tag("span", role));
    $("roles").append(label);
  }
  $("restore").disabled = !Object.keys(draft.globalPalette?.overrides || {})
    .length;
  $("restore").onclick = () => selectScheme(mode);
  const count = Object.keys(draft.colors || {}).length;
  $("exceptions").textContent =
    (count ? count + " icon override" + (count === 1 ? "" : "s") + " · " : "") +
    (colors
      ? "Select a swatch to customize. Reinstall to update installed icons."
      : "Each design uses its own colors.");
}
async function refreshPalette() {
  if (document.hidden || dialog.open) return;
  try {
    const result = await fetch("/palettes");
    if (!result.ok) return;
    const next = await result.json();
    if (JSON.stringify(next) !== JSON.stringify(desktop)) {
      if (next.mode !== desktop.mode) {
        $("dock").classList.toggle("light", next.mode === "Light");
        $("light").textContent =
          next.mode === "Light" ? "Dark dock" : "Light dock";
      }
      desktop = next;
      draw();
    }
  } catch {
    status("Reopen Icon Studio to reconnect", true);
  }
}

function swatchFor(role, colors) {
  return (
    desktop.roleMaps?.[draft.globalPalette.mode]?.[role] ??
    (role in colors ? role : desktop.details[role])
  );
}
function painted(iconKey, theme) {
  const spec = draft.colors?.[iconKey] || {},
    source = tones(iconKey, theme);
  const global = currentPalette();
  const palette = spec.theme
    ? spec.theme === "Original"
      ? source
      : tones(iconKey, spec.theme)
    : global
      ? catalog.icons[iconKey].roles[theme].map(
          (role) => global[swatchFor(role, global)],
        )
      : source;
  return source.map((c, i) => spec.slots?.[i] || palette[i] || c);
}
function paintXml(iconKey, theme) {
  const from = tones(iconKey, theme),
    to = painted(iconKey, theme);
  return original(iconKey, theme).replace(hex, (c) => to[from.indexOf(c)]);
}
// One stable group preference per draft. Toggling never overwrites prior edits.
function editTargets() {
  const peers = catalog.icons[key].matches;
  return peers.length && !draft.separate?.includes(peers[0]) ? peers : [key];
}
function matchingPanel() {
  const peers = catalog.icons[key].matches;
  $("matches").hidden = !peers.length;
  if (!peers.length) return;
  const together = $("together");
  together.checked = editTargets().length > 1;
  together.onchange = () =>
    change(() => {
      const separate = new Set(draft.separate);
      if (together.checked) separate.delete(peers[0]);
      else separate.add(peers[0]);
      draft.separate = [...separate];
    });
  const names = peers.map((k) => {
    const { label, category } = catalog.icons[k];
    return peers.some(
      (other) => other !== k && catalog.icons[other].label === label,
    )
      ? label + " (" + category + ")"
      : label;
  });
  $("peers").textContent = together.checked
    ? names.join(" · ")
    : "Editing this icon only";
  const sync = $("syncMatch");
  sync.hidden =
    !together.checked ||
    peers.every(
      (k) =>
        draft.picks[k] === draft.picks[key] &&
        JSON.stringify(draft.colors?.[k]) ===
          JSON.stringify(draft.colors?.[key]),
    );
  sync.onclick = () =>
    change(() => {
      for (const k of peers) {
        draft.picks[k] = draft.picks[key];
        if (draft.colors?.[key]) draft.colors[k] = clone(draft.colors[key]);
        else if (draft.colors) delete draft.colors[k];
      }
    });
}
function setPalette(name) {
  change(() => {
    draft.colors ??= {};
    for (const k of editTargets()) {
      if (name) draft.colors[k] = { theme: name };
      else delete draft.colors[k];
    }
  });
}
// Keep the native color picker open during live preview. Commit one undo step on change.
function paintPanel() {
  const theme = draft.picks[key],
    spec = draft.colors?.[key] || {};
  const menu = $("palette");
  menu.replaceChildren(
    new Option("Follow global", ""),
    new Option("Original colors", "Original"),
  );
  for (const family of ["Classic", "Vivid", "Tonal"]) {
    const g = tag("optgroup");
    g.label = family;
    for (const [name, collection] of Object.entries(catalog.themes))
      if (collection === family) g.append(new Option(name, name));
    menu.append(g);
  }
  menu.value = spec.theme || "";
  menu.onchange = () => setPalette(menu.value);
  $("reset").disabled = !editTargets().some((k) => draft.colors?.[k]);
  $("reset").onclick = () => setPalette("");
  $("large").replaceChildren(icon(key));
  $("colors").replaceChildren();
  painted(key, theme).forEach((c, i) => {
    const pair = tag("div", "", "swatch"),
      field = tag("input"),
      picker = tag("input");
    picker.type = "color";
    field.type = "text";
    field.maxLength = 7;
    field.pattern = "#?[a-fA-F0-9]{6}";
    picker.value = field.value = c;
    picker.setAttribute("aria-label", "Color " + (i + 1));
    field.setAttribute("aria-label", "Hex " + (i + 1));
    let before = null;
    function preview(val) {
      before ??= clone(draft);
      draft.colors ??= {};
      const targets = editTargets();
      for (const k of targets) {
        const spec = (draft.colors[k] ??= {});
        spec.slots ??= {};
        spec.slots[i] = val;
      }
      $("large").replaceChildren(icon(key));
      for (const node of document.querySelectorAll(".art[data-current]")) {
        if (targets.includes(node.dataset.current))
          node.replaceWith(icon(node.dataset.current, node.dataset.source));
      }
    }
    function commit() {
      if (!before) return;
      if (JSON.stringify(before) !== JSON.stringify(draft)) {
        past.push(before);
        if (past.length > 100) past.shift();
        future = [];
        autosave();
      }
      before = null;
      draw();
    }
    picker.oninput = () => {
      field.value = picker.value;
      preview(picker.value);
    };
    picker.onchange = () => {
      field.value = picker.value;
      preview(picker.value);
      commit();
    };
    field.onchange = () => {
      if (!field.value || !field.validity.valid) {
        field.value = c;
        return;
      }
      preview("#" + field.value.replace("#", "").toLowerCase());
      commit();
    };
    field.onkeydown = (e) => {
      if (e.key === "Enter") field.blur();
    };
    if (!spec.theme && currentPalette()) {
      const detail = catalog.icons[key].roles[theme][i];
      const role = swatchFor(detail, currentPalette());
      pair.title = spec.slots?.[i] ? "Custom " + role : role + " · inherited";
      if (spec.slots?.[i]) pair.classList.add("manual");
    }
    pair.append(picker, field);
    $("colors").append(pair);
  });
}

let serial = 0;
function icon(iconKey, theme = draft.picks[iconKey]) {
  // Inline SVG masks need document-wide unique IDs.
  const id = "mask" + ++serial;
  const xml = paintXml(iconKey, theme)
    .replaceAll('id="gap"', 'id="' + id + '"')
    .replaceAll("url(#gap)", "url(#" + id + ")");
  const svg = new DOMParser().parseFromString(
    xml,
    "image/svg+xml",
  ).documentElement;
  svg.removeAttribute("width");
  svg.removeAttribute("height");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "art");
  svg.setAttribute("data-current", iconKey);
  svg.setAttribute("data-source", theme);
  return document.importNode(svg, true);
}
function status(s, fail = false) {
  $("status").textContent = s;
  $("status").className = fail ? "error" : "";
}
function modal(title, message) {
  $("heading").textContent = title;
  $("content").replaceChildren(tag("p", message));
  if (!dialog.open) dialog.showModal();
}
$("close").onclick = () => dialog.close();
// Serialize saves and installs so older drafts cannot overwrite newer edits.
function send(endpoint, data) {
  const req = queue.then(async () => {
    const res = await fetch("/" + endpoint, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Studio": session.token,
      },
      body: JSON.stringify(data),
    });
    if (res.status === 403)
      throw Error(
        "The local session changed. Reopen Icon Studio from your app library.",
      );
    const body = await res.json();
    if (!res.ok) throw Error(body.error || "Request failed.");
    return body;
  });
  queue = req.catch(() => {});
  return req;
}
function autosave() {
  clearTimeout(timer);
  const revision = ++version;
  status("Saving…");
  timer = setTimeout(
    () =>
      send("draft", clone(draft))
        .then(() => {
          if (revision === version) status("Draft saved");
        })
        .catch(() => status("Save failed. Reopen Icon Studio.", true)),
    180,
  );
}
function pick(iconKey) {
  key = iconKey;

  draw();
}
function change(action) {
  past.push(clone(draft));
  if (past.length > 100) past.shift();
  future = [];
  action();
  draw();
  autosave();
}
function apply(scope, theme = draft.picks[key]) {
  if (scope === "single") {
    const peers = editTargets();
    if (peers.some((k) => draft.picks[k] !== theme))
      change(() => {
        for (const k of peers) draft.picks[k] = theme;
      });
    return;
  }
  const targets = Object.keys(catalog.icons).filter(
    (k) =>
      scope === "all" ||
      catalog.icons[k].category === catalog.icons[key].category,
  );
  const spec = clone(draft.colors?.[key]);
  change(() => {
    draft.colors ??= {};
    for (const iconKey of targets) {
      draft.picks[iconKey] = theme;
      if (spec && !draft.colors[iconKey]) draft.colors[iconKey] = clone(spec);
    }
  });
}
function historyMove(from, to) {
  if (!from.length) return;
  to.push(clone(draft));
  draft = from.pop();
  draw();
  autosave();
}
function sidebar() {
  const q = $("search").value.trim().toLowerCase();
  nav.replaceChildren();
  for (const category of [
    "Applications",
    "Panel",
    "Folders",
    "File types",
    "Preferences",
  ]) {
    let added = false;
    for (const [iconKey, item] of Object.entries(catalog.icons)) {
      if (
        item.category !== category ||
        ![item.label, category, ...item.keys]
          .join(" ")
          .toLowerCase()
          .includes(q)
      )
        continue;
      if (!added) nav.append(tag("h3", category));
      added = true;
      const control = button(
        item.label + " · " + draft.picks[iconKey],
        () => pick(iconKey),
        key === iconKey ? "active" : "",
      );
      control.append(icon(iconKey), tag("span", item.label));
      if (draft.colors?.[iconKey])
        control.append(tag("span", "•", "override-dot"));
      nav.append(control);
    }
  }
  if (!nav.children.length) nav.append(tag("p", "No icons found"));
}
function draw() {
  $("name").value = draft.name;
  $("undo").disabled = !past.length;
  $("redo").disabled = !future.length;
  const item = catalog.icons[key],
    chosen = draft.picks[key];
  $("target").textContent = item.label;
  $("category").textContent = item.category + "  /  " + chosen;
  $("group").disabled = $("all").disabled = !(chosen in catalog.themes);
  $("group").title = "Use " + chosen + " for " + item.category.toLowerCase();
  $("all").title = "Use " + chosen + " as the base for every icon";
  if (!(chosen in catalog.themes)) {
    $("group").title = $("all").title =
      "Choose a full theme from the source menu to apply it across icons.";
  }
  $("dock").replaceChildren();
  for (const iconKey of catalog.dock) {
    let control = button(
      catalog.icons[iconKey].label + " · " + draft.picks[iconKey],
      () => {
        $("search").value = "";
        pick(iconKey);
        nav.querySelector(".active")?.scrollIntoView({ block: "nearest" });
      },
      iconKey === key ? "active" : "",
    );
    control.append(icon(iconKey));
    $("dock").append(control);
  }
  globalPanel();
  matchingPanel();
  paintPanel();
  sidebar();
  drawChoices(item, chosen);
}
function drawChoices(item, chosen) {
  // A saved draft may use any member of the shape group. Keep that exact
  // source selected so opening the editor never changes the installed colors.
  const source = $("sourceDesign");
  source.replaceChildren();
  for (const family of ["Individual designs", "Classic", "Vivid", "Tonal"]) {
    const options = tag("optgroup");
    options.label = family;
    for (const design of Object.keys(item.choices)) {
      if ((catalog.themes[design] || "Individual designs") === family)
        options.append(new Option(design, design));
    }
    if (options.childElementCount) source.append(options);
  }
  source.value = chosen;
  source.onchange = () => apply("single", source.value);
  $("shapeTotal").textContent =
    item.shapes.length === 1 ? "1 shape" : item.shapes.length + " shapes";
  $("choices").replaceChildren();
  for (const designs of item.shapes) {
    const selected = designs.includes(chosen);
    const design = selected ? chosen : designs[0];
    const control = button(
      design,
      () => apply("single", design),
      "card" + (selected ? " active" : ""),
    );
    control.setAttribute("aria-pressed", selected);
    control.title = designs.join(", ");
    const caption =
      designs.length > 1
        ? designs.length + " themes"
        : catalog.themes[design] || "Individual";
    control.append(
      icon(key, design),
      tag("span", design),
      tag("small", caption),
    );
    $("choices").append(control);
  }
  $("count").textContent =
    item.keys.length === 1
      ? "Icon filename"
      : item.keys.length + " filenames · always updated together";
  $("linked").textContent = item.keys.join("  ·  ");
}
async function start() {
  catalog = window.catalog;
  session = window.initial;
  desktop = session.palettes;
  draft = session.draft;
  draft.globalPalette ??= { mode: "COSMIC" };
  setInterval(refreshPalette, 10000);
  window.addEventListener("focus", refreshPalette);
  $("dock").classList.toggle("light", desktop.mode === "Light");
  $("light").textContent =
    desktop.mode === "Light" ? "Dark dock" : "Light dock";
  key = catalog.dock[2];
  draw();
  status("Draft saved");
  $("install").disabled = false;
  $("search").oninput = sidebar;
  $("name").oninput = (e) => {
    draft.name = e.target.value;
    autosave();
  };
  $("undo").onclick = () => historyMove(past, future);
  $("redo").onclick = () => historyMove(future, past);
  $("group").onclick = () => apply("group");
  $("all").onclick = () => apply("all");
  $("light").onclick = () => {
    $("light").textContent = $("dock").classList.toggle("light")
      ? "Dark dock"
      : "Light dock";
  };
  $("open").onclick = openThemes;
  $("install").onclick = installTheme;
  maintainSession();
}
function openThemes() {
  modal(
    "My themes",
    "Open an installed theme or start fresh. Your current mix stays available through Undo.",
  );
  function load(mix) {
    change(() => {
      draft = clone(mix);
    });
    dialog.close();
  }
  for (const mix of session.mixes) {
    const control = button(mix.name, () => load(mix));
    control.textContent = mix.name;
    $("content").append(control);
  }
  const control = button("New theme", () =>
    load({
      name: "",
      globalPalette: { mode: "COSMIC" },
      picks: Object.fromEntries(
        Object.keys(catalog.icons).map((iconKey) => [iconKey, "Paper"]),
      ),
    }),
  );
  control.textContent = "+ New theme";
  $("content").append(control);
}
async function installTheme() {
  const copy = clone(draft);
  copy.name = copy.name.trim();
  if (!/^[a-zA-Z0-9][a-zA-Z0-9 _-]{0,39}$/.test(copy.name)) {
    modal(
      "Name your theme",
      "Use 1–40 letters, numbers, spaces, underscores or hyphens. Start with a letter or number.",
    );
    return;
  }
  if (
    session.mixes.some((mix) => mix.name.trim() === copy.name) &&
    !confirm(
      "Update the installed theme “" +
        copy.name +
        "”? Change the name to make a separate copy.",
    )
  )
    return;
  clearTimeout(timer);
  ++version;
  $("install").disabled = true;
  status("Installing…");
  try {
    const data = await send("install", copy);
    session.mixes = data.mixes;
    status("Installed");
    modal(
      copy.name + " installed",
      "Select your theme in COSMIC Settings → Desktop → Appearance. If it’s missing, reopen Settings. COSMIC may recolor panel symbols.",
    );
    $("content").append(tag("small", data.path));
  } catch (e) {
    status("Install failed", true);
    modal("Could not install", e.message);
  } finally {
    $("install").disabled = false;
  }
}
function maintainSession() {
  setInterval(
    () =>
      fetch("/health").catch(() =>
        status("Reopen Icon Studio to reconnect", true),
      ),
    60000,
  );
  window.addEventListener("pagehide", () => {
    if ($("status").textContent === "Saving…")
      fetch("/draft", {
        keepalive: true,
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Studio": session.token,
        },
        body: JSON.stringify(draft),
      }).catch(() => {});
  });
}
start().catch((e) =>
  modal(
    "Open Icon Studio from your app library",
    "The local server must be running. " + e.message,
  ),
);
