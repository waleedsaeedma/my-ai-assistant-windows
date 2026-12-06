// My AI Assistant: pop-up bar behaviour.
// Python calls the functions on `window.ui`; this file calls Python via `pywebview.api`.
"use strict";

const $ = (id) => document.getElementById(id);
const input = $("input");
const panel = $("panel");
const conversation = $("conversation");
const statusEl = $("status");
const micBtn = $("mic");

let busy = false;
let pending = false;        // waiting for the user to answer approval cards
let currentTurn = null;     // the .turn element of the message being answered
let currentAnswer = null;   // the .answer element being filled right now
let api = null;             // pywebview.api, once ready

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;   // textContent: never run as HTML
  return e;
};

// ---------- size: the window grows/shrinks to fit the content ----------
let fitQueued = false;
function fit() {
  if (fitQueued || !api) return;
  fitQueued = true;
  requestAnimationFrame(() => {
    fitQueued = false;
    const h = Math.ceil(document.body.getBoundingClientRect().height) + 2; // + body border
    api.resize(h);
  });
}

function autoGrowInput() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 120) + "px";
  fit();
}

function scrollToBottom() {
  conversation.scrollTop = conversation.scrollHeight;
}

// ---------- attachment: selected text or a screenshot for the next question ----------
const attachBox = $("attach");
let attachKind = null;

function hideAttachment() {
  attachKind = null;
  attachBox.hidden = true;
  attachBox.replaceChildren();
  fit();
}

function showAttachment(a) {
  attachKind = a.kind;
  attachBox.replaceChildren();
  const head = el("div", "att-head");
  if (a.thumb) {
    const img = el("img", "att-thumb");
    img.src = a.thumb;              // data: PNG made by the app
    img.alt = "";
    head.append(img);
  }
  const info = el("div", "att-info");
  info.append(el("div", "att-label", a.label));
  if (a.preview) info.append(el("div", "att-preview", a.preview));
  if (a.warning) info.append(el("div", "att-warn", a.warning));
  const x = el("button", "icon-btn att-x", "✕");
  x.title = "Remove";
  x.addEventListener("click", () => { hideAttachment(); api && api.clear_attachment(); input.focus(); });
  head.append(info, x);
  const actions = el("div", "att-actions");
  for (const [label, prompt] of a.actions || []) {
    const b = el("button", "btn", label);
    b.addEventListener("click", () => { input.value = prompt; send(); });
    actions.append(b);
  }
  attachBox.append(head, actions, el("div", "att-hint", "…or type your own question in the bar above and press Enter."));
  attachBox.hidden = false;
  fit();
  input.focus();
}

// ---------- sending ----------
function send(spoken = false) {
  const text = input.value.trim();
  if (!text || busy || pending || !api) return;
  busy = true;
  input.value = "";
  autoGrowInput();

  const turn = el("div", "turn");
  const answer = el("div", "answer thinking", "Thinking");
  const you = el("div", spoken ? "you spoken" : "you", text);
  if (attachKind) you.append(el("span", "you-att", attachKind === "screen" ? " 📷" : " 📋"));
  turn.append(you, el("div", "activity"), el("div", "approvals"), answer);
  hideAttachment();
  conversation.append(turn);
  currentTurn = turn;
  currentAnswer = answer;

  panel.hidden = false;
  statusEl.textContent = "";
  scrollToBottom();
  fit();
  api.send(text, !!spoken);
}

// ---------- functions Python calls ----------
window.ui = {
  // ----- voice: idle | listening | thinking | speaking -----
  setVoice(state) {
    document.body.dataset.voice = state;
    input.placeholder = { listening: "Listening… (click the mic to stop)", thinking: "Understanding what you said…",
                          speaking: "Speaking… (Esc or the mic stops it)" }[state] || "Ask anything…";
    if (state !== "listening") micBtn.style.setProperty("--level", 0);
  },
  setLevel(level) { micBtn.style.setProperty("--level", Math.max(0, Math.min(1, level)).toFixed(2)); },
  sendSpoken(text) {
    input.value = text;
    autoGrowInput();
    send(true);
  },

  setTheme(mode, accent) {
    document.documentElement.dataset.theme = mode;
    document.documentElement.style.setProperty("--accent", accent);
  },

  // html is already safe: made by Python's Markdown renderer with raw HTML disabled
  updateAnswer(html) {
    if (!currentAnswer) return;
    currentAnswer.classList.remove("thinking");
    currentAnswer.innerHTML = html;
    scrollToBottom();
    fit();
  },

  // ----- activity list: "📄 Read notes.txt ✓" -----
  addActivity(id, text, state, path) {
    if (!currentTurn) return;
    const row = el("div", `act ${state}`, text);
    row.dataset.id = id;
    if (path) {                       // click = show this file/folder in File Explorer
      row.dataset.path = path;
      row.title = path;
      row.classList.add("has-path");
    }
    currentTurn.querySelector(".activity").append(row);
    fit();
  },

  updateActivity(id, state) {
    if (!currentTurn) return;
    const row = currentTurn.querySelector(`.act[data-id="${CSS.escape(id)}"]`);
    if (row) row.className = `act ${state}` + (row.dataset.path ? " has-path" : "");
    fit();
  },

  setStatus(text) { statusEl.textContent = text || ""; fit(); },

  setPending(on) { pending = !!on; },

  // ----- approval cards -----
  showApproval(actions) {
    if (!currentTurn) return;
    pending = true;
    busy = false;
    if (currentAnswer && currentAnswer.classList.contains("thinking")) currentAnswer.textContent = "";
    currentAnswer && currentAnswer.classList.remove("thinking");
    const box = currentTurn.querySelector(".approvals");
    box.replaceChildren();
    const decisions = new Array(actions.length).fill(null);
    const submitIfDone = () => {
      if (decisions.every((d) => d !== null)) {
        pending = false;
        if (currentAnswer) { currentAnswer.classList.add("thinking"); currentAnswer.textContent = "Working"; }
        api.decide(JSON.stringify(decisions));
      }
    };
    actions.forEach((a, i) => box.append(renderCard(a, (d, label) => {
      decisions[i] = d;
      submitIfDone();
      return label;
    })));
    panel.hidden = false;
    statusEl.textContent = "Waiting for your decision";
    scrollToBottom();
    fit();
  },

  finishAnswer(info) {
    busy = false;
    pending = false;
    if (currentAnswer && currentAnswer.classList.contains("thinking")) {
      currentAnswer.classList.remove("thinking");
      currentAnswer.textContent = "(no answer)";
    }
    currentAnswer = null;
    statusEl.textContent = info || "";
    fit();
    input.focus();
  },

  showError(message) {
    if (currentAnswer) {
      currentAnswer.classList.remove("thinking");
      currentAnswer.classList.add("error");
      currentAnswer.textContent = message;
    }
    ui.finishAnswer("");
  },

  clearChat() {
    conversation.replaceChildren();
    panel.hidden = true;
    statusEl.textContent = "";
    currentAnswer = null;
    currentTurn = null;
    busy = false;
    pending = false;
    fit();
    input.focus();
  },

  focusInput() {
    input.focus();
    input.select();
  },

  showAttachment(a) { showAttachment(a); },
  clearAttachment() { hideAttachment(); },

  // Folder right-click menu "Ask about this folder": start the question, you finish it.
  prefill(text) {
    input.value = text;
    autoGrowInput();
    input.focus();
    input.setSelectionRange(text.length, text.length);
  },

  // A saved chat: [{you, spoken, html}]. html is safe (Python's Markdown renderer, raw HTML off).
  loadChat(turns) {
    ui.clearChat();
    for (const t of turns) {
      const turn = el("div", "turn");
      const answer = el("div", "answer");
      answer.innerHTML = t.html || "";
      turn.append(el("div", t.spoken ? "you spoken" : "you", t.you), el("div", "activity"),
                  el("div", "approvals"), answer);
      conversation.append(turn);
      currentTurn = turn;
    }
    panel.hidden = turns.length === 0;
    statusEl.textContent = "Saved chat: type to continue it (Ctrl+N = new chat)";
    scrollToBottom();
    fit();
    input.focus();
  },
};

// ---------- one approval card ----------
const LEVEL_ICON = { yellow: "⚠️", red: "🛑", private: "🔒", green: "✓" };
const BUTTON_TEXT = {
  approve: (a) => (a.level === "private" ? "Allow" : "Approve"),
  redact: () => "Allow with numbers hidden",
  edit: () => "Edit",
  reject: (a) => (a.level === "private" ? "Deny" : "Reject"),
};

function renderCard(a, onDecide) {
  const card = el("div", `card level-${a.level}`);
  card.append(el("div", "card-title", `${LEVEL_ICON[a.level] || "⚠️"}  ${a.title}`));

  for (const f of a.fields || []) {
    const row = el("div", "card-field");
    row.append(el("span", "label", f.label), el("code", "value", String(f.value)));
    card.append(row);
  }
  for (const w of a.warnings || []) card.append(el("div", "card-warn", w));

  if (a.preview) {
    card.append(el("div", "label", a.preview.label));
    if (a.preview.old !== undefined) {
      card.append(el("pre", "diff-old", a.preview.old), el("pre", "diff-new", a.preview.new));
    } else {
      card.append(el("pre", "preview", a.preview.text));
    }
  }

  let editor = null;
  if (a.editable) {
    editor = el("textarea", "card-edit");
    editor.value = a.editable.value;
    editor.hidden = true;
    card.append(editor);
  }

  const buttons = el("div", "card-buttons");
  const decide = (decision, label) => {
    buttons.replaceChildren(el("span", `card-done ${decision.type}`, onDecide(decision, label)));
    if (editor) editor.readOnly = true;
    fit();
  };
  const normalButtons = () => {
    buttons.replaceChildren();
    for (const opt of a.options) {
      if (opt === "edit" && !editor) continue;
      const b = el("button", `btn btn-${opt}`, BUTTON_TEXT[opt](a));
      b.addEventListener("click", () => {
        if (opt === "edit") return editButtons();
        if (opt === "approve") decide({ type: "approve" }, "✅ Approved");
        if (opt === "redact") decide({ type: "redact" }, "🙈 Allowed with numbers hidden");
        if (opt === "reject") decide({ type: "reject" }, a.level === "private" ? "❌ Denied" : "❌ Rejected");
      });
      buttons.append(b);
    }
  };
  const editButtons = () => {
    editor.hidden = false;
    editor.focus();
    buttons.replaceChildren();
    const save = el("button", "btn btn-approve", "Save & approve");
    save.addEventListener("click", () =>
      decide({ type: "edit", args: { [a.editable.arg]: editor.value } }, "✏️ Edited & approved"));
    const cancel = el("button", "btn", "Cancel");
    cancel.addEventListener("click", () => { editor.hidden = true; editor.value = a.editable.value; normalButtons(); fit(); });
    buttons.append(save, cancel);
    fit();
  };
  normalButtons();
  card.append(buttons);
  return card;
}

// ---------- keys and clicks ----------
input.addEventListener("input", autoGrowInput);

input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {   // Enter sends, Shift+Enter = new line
    e.preventDefault();
    send();                                   // (Enter never approves anything)
  }
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); api && api.hide("esc"); }
  else if (e.ctrlKey && e.code === "Space") { e.preventDefault(); api && api.voice(); }
  else if (e.ctrlKey && (e.key === "n" || e.key === "N")) { e.preventDefault(); api && api.new_chat(); }
  else if (e.ctrlKey && (e.key === "q" || e.key === "Q")) { e.preventDefault(); api && api.quit(); }
});

$("new-chat").addEventListener("click", () => api && api.new_chat());
$("home").addEventListener("click", () => api && api.open_home());
$("shot").addEventListener("click", () => api && !busy && !pending && api.screenshot());
micBtn.addEventListener("click", () => api && api.voice());

// File paths (in answers and activity rows) show the item in File Explorer.
// Web links open in your normal browser, never inside the bar.
conversation.addEventListener("click", (e) => {
  const p = e.target.closest("[data-path]");
  if (p) { e.preventDefault(); api && api.open_path(p.dataset.path); return; }
  const a = e.target.closest("a");
  if (!a) return;
  e.preventDefault();
  api && api.open_link(a.href);
});

// Click outside the bar (another window gets focus) -> hide, like a launcher.
// Not while an approval is waiting: you might be checking a file in another window.
window.addEventListener("blur", () => {
  setTimeout(() => { if (!document.hasFocus() && api && !pending) api.hide(); }, 150);
});

// No browser right-click menu (keeps it feeling like an app).
document.addEventListener("contextmenu", (e) => {
  if (!e.target.closest("#input, #conversation")) e.preventDefault();
});

window.addEventListener("pywebviewready", () => {
  api = window.pywebview.api;
  api.ready();
  fit();
});
