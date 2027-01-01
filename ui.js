"use strict";
const $ = (id) => document.getElementById(id),
  dialog = document.querySelector("dialog"),
  nav = document.querySelector("nav");
let catalog,
  session,
  draft,
  key,
  filter = "All",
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
function painted(iconKey, theme) {
  const spec = draft.colors?.[iconKey] || {},
    source = tones(iconKey, theme);
  const palette = spec.theme ? tones(iconKey, spec.theme) : source;
  return source.map((c, i) => spec.slots?.[i] || palette[i] || c);
}
function paintXml(iconKey, theme) {
  const from = tones(iconKey, theme),
    to = painted(iconKey, theme);
  return original(iconKey, theme).replace(hex, (c) => to[from.indexOf(c)]);
}
function setPalette(name) {
  change(() => {
    draft.colors ??= {};
    if (name) draft.colors[key] = { theme: name };
    else delete draft.colors[key];
  });
}
// Keep the native color picker open during live preview. Commit one undo step on change.
function paintPanel() {
  const theme = draft.picks[key],
    spec = draft.colors?.[key] || {};
  const menu = $("palette");
  menu.replaceChildren(new Option("Original colors", ""));
  for (const family of ["Classic", "Vivid", "Tonal"]) {
    const g = tag("optgroup");
    g.label = family;
    for (const [name, collection] of Object.entries(catalog.themes))
      if (collection === family) g.append(new Option(name, name));
    menu.append(g);
  }
  menu.value = spec.theme || "";
  menu.onchange = () => setPalette(menu.value);
  $("reset").disabled = !draft.colors?.[key];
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
      const spec = (draft.colors[key] ??= {});
      spec.slots ??= {};
      spec.slots[i] = val;
      $("large").replaceChildren(icon(key));
      for (const node of document.querySelectorAll(".art[data-current]")) {
        if (node.dataset.current === key)
          node.replaceWith(icon(key, node.dataset.source));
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
  filter = "All";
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
  const targets = Object.keys(catalog.icons).filter(
    (iconKey) =>
      scope === "all" ||
      (scope === "group"
        ? catalog.icons[iconKey].category === catalog.icons[key].category
        : iconKey === key),
  );
  if (scope === "single") {
    if (draft.picks[key] !== theme)
      change(() => {
        draft.picks[key] = theme;
      });
    return;
  }
  const spec = clone(draft.colors?.[key]);
  change(() => {
    draft.colors ??= {};
    for (const iconKey of targets) {
      draft.picks[iconKey] = theme;
      if (spec) draft.colors[iconKey] = clone(spec);
      else delete draft.colors[iconKey];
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
  $("group").title = "Use " + chosen + " for " + item.category.toLowerCase();
  $("all").title = "Use " + chosen + " as the base for every icon";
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
  paintPanel();
  sidebar();
  drawChoices(item, chosen);
}
function drawChoices(item, chosen) {
  $("filters").replaceChildren();
  for (const family of ["All", "Classic", "Vivid", "Tonal"]) {
    const control = button(
      family,
      () => {
        filter = family;
        draw();
      },
      family === filter ? "active" : "",
    );
    control.textContent = family;
    $("filters").append(control);
  }
  $("choices").replaceChildren();
  for (const [theme, family] of Object.entries(catalog.themes)) {
    if (filter !== "All" && filter !== family) continue;
    const control = button(
      theme,
      () => apply("single", theme),
      "card" + (theme === chosen ? " active" : ""),
    );
    control.setAttribute("aria-pressed", theme === chosen);
    control.append(icon(key, theme), tag("span", theme), tag("small", family));
    $("choices").append(control);
  }
  $("count").textContent =
    item.keys.length === 1
      ? "Icon filename"
      : item.keys.length + " linked icons · updated together";
  $("linked").textContent = item.keys.join("  ·  ");
}
async function start() {
  catalog = window.catalog;
  session = window.initial;
  draft = session.draft;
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
      filter = "All";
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
