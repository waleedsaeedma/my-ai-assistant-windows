// My AI Assistant: "Chats, tasks and settings" window.
// Python calls window.ui.*; this file calls Python via pywebview.api (HomeApi in app.py).
// All text is put in with textContent (never as HTML).
"use strict";

const $ = (id) => document.getElementById(id);
const main = $("main");
let api = null;
let state = null;
let view = "chats";
let chatFilter = "";

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const button = (text, cls, onClick) => {
  const b = el("button", cls || "btn", text);
  b.addEventListener("click", (e) => { e.stopPropagation(); onClick(e); });
  return b;
};

let toastTimer = null;
function toast(text) {
  const t = $("toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 5000);
}

// Every change returns the new state (+ maybe a message).
function apply(result) {
  if (!result) return;
  if (result.message) toast(result.message);
  state = result;
  render();
}

window.ui = {
  setTheme(mode, accent) {
    document.documentElement.dataset.theme = mode;
    document.documentElement.style.setProperty("--accent", accent);
  },
  async refresh() { activityCache = null; if (api) apply(await api.state()); },
};

// ---------------------------------------------------------------- views
function header(title, lead) {
  main.replaceChildren(el("h1", "", title));
  if (lead) main.append(el("p", "lead", lead));
}

function renderChats() {
  header("Chats", "Your earlier chats. Click one to continue it in the bar.");
  const bar = el("div", "toolbar");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Search chats";
  search.value = chatFilter;
  search.addEventListener("input", () => { chatFilter = search.value; drawList(); search.focus(); });
  bar.append(search);
  if (state.chats.length) {
    bar.append(button("Delete all chats", "btn danger", async () => {
      if (confirm("Delete ALL saved chats from this laptop? This can't be undone.")) apply(await api.delete_all_chats());
    }));
  }
  const list = el("div", "list");
  main.append(bar, list);

  function drawList() {
    const q = chatFilter.trim().toLowerCase();
    const chats = state.chats.filter((c) => !q || c.title.toLowerCase().includes(q));
    list.replaceChildren();
    if (!chats.length) {
      list.append(el("div", "empty", state.chats.length ? "No chats match." : "No saved chats yet."));
    }
    for (const c of chats) {
      const row = el("div", "row clickable");
      const m = el("div", "main");
      m.append(el("div", "title", c.title), el("div", "sub", c.when));
      row.append(m);
      if (c.id === state.current_chat) row.append(el("span", "badge accent", "open in the bar"));
      row.append(button("🗑", "icon", async () => {
        if (confirm(`Delete this chat?\n\n${c.title}`)) apply(await api.delete_chat(c.id));
      }));
      row.title = "Continue this chat in the bar";
      row.addEventListener("click", () => api.open_chat(c.id));
      list.append(row);
    }
  }
  drawList();

  const s = state.settings, info = state.info;
  const keep = s.keep_chats_days > 0 ? `deleted after ${s.keep_chats_days} days` : "kept until you delete them";
  main.append(el("p", "note", info.saving
    ? `Saved only on this laptop (${info.chats_file}); ${keep}. Change this in Settings.`
    : "Saving chats is off (Settings), so chats are forgotten when the assistant closes."));
}

function renderTasks() {
  header("Tasks", "Open tasks and reminders. Add new ones by asking the assistant, e.g. “remind me tomorrow at 9 to call the bank”.");
  const list = el("div", "list");
  if (!state.tasks.length) list.append(el("div", "empty", "No open tasks."));
  for (const t of state.tasks) {
    const row = el("div", "row");
    const m = el("div", "main");
    m.append(el("div", "title", t.title), el("div", t.late ? "sub late" : "sub", (t.late ? "Missed: " : "") + t.when));
    row.append(m,
      button("✓ Done", "btn", async () => apply(await api.task_done(t.id))),
      button("🗑", "icon", async () => { if (confirm(`Delete this task?\n\n${t.title}`)) apply(await api.task_delete(t.id)); }));
    list.append(row);
  }
  main.append(list);
}

// ---------------------------------------------------------------- activity
const KIND = { done: ["✓ done", ""], failed: ["✗ failed", "warn"], blocked: ["⛔ blocked", "warn"], rejected: ["❌ you said no", ""] };
const APPROVED = { approve: "you approved", redact: "you approved (numbers hidden)", edited_and_approved: "you edited + approved" };
let activityCache = null;

async function renderActivity() {
  header("Activity", "Everything the assistant did in the last 14 days, newest first. Click a file to see it in File Explorer.");
  const list = el("div", "list");
  main.append(list);
  if (!activityCache) {
    list.append(el("div", "empty", "Loading…"));
    activityCache = await api.activity();
  }
  drawActivity(list, activityCache);
}

function drawActivity(list, items) {
  list.replaceChildren();
  if (!items.length) list.append(el("div", "empty", "Nothing yet."));
  for (const a of items.slice(0, 300)) {
    const row = el("div", "row act-row");
    const m = el("div", "main");
    const title = el("div", "title", a.label);
    if (a.path) {
      title.classList.add("link");
      title.title = a.path;
      title.addEventListener("click", () => api.open_path(a.path));
    }
    const subText = [a.when, APPROVED[a.approved] || "", a.why].filter(Boolean).join(" · ");
    m.append(title, el("div", "sub", subText));
    for (const b of a.backups) {
      if (!b.available) continue;
      m.append(button("↩ Restore the version from before", "btn small", async () => {
        if (!confirm(`Put this file back to how it was before this change?\n\n${b.target}\n\n` +
                     "The version you have now is saved first, so you can undo this.")) return;
        const r = await api.restore(b.backup, b.target);
        toast(r.message);
        activityCache = r.activity;
        drawActivity(list, activityCache);
      }));
    }
    const [label, cls] = KIND[a.kind] || [a.kind, ""];
    row.append(m, el("span", `badge ${cls}`, label));
    list.append(row);
  }
}

function folderSection(kind, title, lead) {
  main.append(el("h2", "", title), el("p", "lead", lead));
  const list = el("div", "list");
  const items = state.folders[kind];
  if (!items.length) list.append(el("div", "empty", "No folders yet."));
  for (const f of items) {
    const row = el("div", "row");
    const m = el("div", "main");
    m.append(el("div", "path", f.path));
    row.append(m);
    if (f.locked) {
      row.append(el("span", "badge", "🔒 built in"));
    } else {
      row.append(button("Remove", "btn danger", async () => {
        const what = kind === "private"
          ? "The assistant will then read files in this folder WITHOUT asking you first."
          : "The assistant will then be able to use this folder again (with the normal approvals).";
        if (confirm(`Remove this folder from the list?\n\n${f.path}\n\n${what}`)) apply(await api.remove_folder(kind, f.path));
      }));
    }
    list.append(row);
  }
  const add = button("Add folder…", "btn primary", async () => {
    const path = await api.pick_folder();
    if (path) apply(await api.add_folder(kind, path));
  });
  const bar = el("div", "toolbar");
  bar.append(add);
  main.append(list, bar);
}

function renderFolders() {
  header("Folders", "Which folders the assistant must be careful with. Only you can change these lists; the assistant can't.");
  folderSection("private", "🔒 Private: ask me first",
    "Before reading a file in these folders, the assistant asks you (the file's text would go to Gemini). File names stay visible.");
  folderSection("never", "⛔ Never touch",
    "The assistant can't read, change or run anything here, not even with your OK.");
  main.append(el("p", "note", "Tip: you can also right-click any folder in File Explorer → My AI Assistant. " +
    "Files with personal-sounding names (passport, bank, contract…) and personal numbers (IBAN, BSN) are always asked about, in any folder."));
}

function toggleSetting(key, title, sub) {
  const row = el("div", "setting");
  const m = el("div", "main");
  m.append(el("div", "", title));
  if (sub) m.append(el("div", "sub", sub));
  const sw = el("label", "switch");
  const box = el("input");
  box.type = "checkbox";
  box.checked = !!state.settings[key];
  box.setAttribute("aria-label", title);
  box.addEventListener("change", async () => apply(await api.set_setting(key, box.checked)));
  sw.append(box, el("span"));
  row.append(m, sw);
  return row;
}

function hotkeySetting(key, title, sub) {
  const row = el("div", "setting");
  const m = el("div", "main");
  m.append(el("div", "", title), el("div", "sub", sub));
  const input = el("input");
  input.type = "text";
  input.value = state.settings[key] || "";
  input.style.width = "160px";
  row.append(m, input, button("Save", "btn", async () => apply(await api.set_setting(key, input.value))));
  return row;
}

function selectSetting(key, title, sub, options) {
  const row = el("div", "setting");
  const m = el("div", "main");
  m.append(el("div", "", title));
  if (sub) m.append(el("div", "sub", sub));
  const sel = el("select");
  for (const [value, label] of options) {
    const o = el("option", "", label);
    o.value = String(value);
    sel.append(o);
  }
  sel.value = String(state.settings[key]);
  const asText = typeof options[0][0] === "string";
  sel.addEventListener("change", async () => apply(await api.set_setting(key, asText ? sel.value : Number(sel.value))));
  row.append(m, sel);
  return row;
}

function renderSettings() {
  header("Settings");
  const s = state.settings;

  main.append(el("h2", "", "Shortcut keys"),
    hotkeySetting("hotkey", "Open the bar", "From any app. Examples: alt+a, ctrl+shift+space"),
    hotkeySetting("selection_hotkey", "Ask about selected text",
                  "Select text in any app, press this: the bar opens with Summarise / Translate / Explain / Reply. Empty = off."));

  main.append(el("h2", "", "Voice"),
    toggleSetting("voice.talk_back", "Read answers aloud", "Uses the Windows voices (English, Arabic; add Dutch in Windows Settings > Speech)."),
    toggleSetting("voice.talk_back_only_when_spoken", "Only when I asked by voice", "Off = every answer is read aloud."));

  main.append(el("h2", "", "Watching the assistant work"),
    toggleSetting("show_my_work", "Show my work", "Shows the files it uses in File Explorer, and the browser while it works."));

  main.append(el("h2", "", "Keeping personal folders safe"),
    toggleSetting("watch_new_folders", "Ask about new personal folders",
                  "When a folder like “Passport” or “Bank” appears on your Desktop, Documents or Downloads, a notification asks if it should be private."));

  main.append(el("h2", "", "Reminders"),
    selectSetting("morning_summary", "Morning summary", "A notification with today's tasks.",
      [["", "Off"], ["07:00", "07:00"], ["07:30", "07:30"], ["08:00", "08:00"], ["08:30", "08:30"], ["09:00", "09:00"], ["10:00", "10:00"]]),
    selectSetting("reminder_snooze_minutes", "Snooze time", "The Snooze button on a reminder moves it this much later.",
      [[5, "5 minutes"], [10, "10 minutes"], [15, "15 minutes"], [30, "30 minutes"], [60, "1 hour"]]));

  main.append(el("h2", "", "Chats"),
    toggleSetting("save_chats", "Save chats on this laptop", "So you can continue them later. Used from the next start."),
    selectSetting("keep_chats_days", "Keep chats for", "Older chats are deleted automatically.",
      [[7, "1 week"], [30, "30 days"], [90, "3 months"], [365, "1 year"], [0, "Until I delete them"]]));

  main.append(el("h2", "", "Windows"),
    toggleSetting("start_with_windows", "Start with Windows", "Starts quietly in the tray when you log in."),
    toggleSetting("folder_right_click_menu", "Folder right-click menu", "Right-click a folder → My AI Assistant → Ask about it / Make private / Never touch."));
  const win = el("div", "toolbar");
  win.append(
    button("Make desktop shortcut", "btn", async () => apply(await api.desktop_shortcut())),
    button("Remove from Windows…", "btn danger", async () => {
      if (confirm("Remove start-with-Windows, the shortcuts and the right-click menu?\n\nYour chats, tasks and settings stay. " +
                  "You can put it back by starting main.py again.")) apply(await api.remove_from_windows());
    }));
  main.append(win);

  const info = state.info;
  main.append(el("h2", "", "About"),
    el("p", "lead", `AI model: ${info.model} (backup: ${info.backup}). (free Gemini tier).`));
}

const VIEWS = { chats: renderChats, tasks: renderTasks, activity: renderActivity, folders: renderFolders,
                settings: renderSettings };

function render() {
  if (!state) return;
  const y = main.scrollTop;
  VIEWS[view]();
  main.scrollTop = y;
}

for (const b of document.querySelectorAll("#nav button[data-view]")) {
  b.addEventListener("click", () => {
    document.querySelectorAll("#nav button[data-view]").forEach((x) => x.classList.toggle("active", x === b));
    view = b.dataset.view;
    main.scrollTop = 0;
    render();
  });
}
$("open-bar").addEventListener("click", () => api && api.open_bar());

window.addEventListener("pywebviewready", async () => {
  api = window.pywebview.api;
  api.ready();
  apply(await api.state());
});
