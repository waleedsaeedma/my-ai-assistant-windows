// My AI Assistant: a visible pointer, so you can SEE what the assistant does in the browser.
// Runs in every page of the assistant's own browser only. It just draws (it can't click,
// read or send anything) and is ignored by the mouse and by screen readers.
(() => {
  if (window.top !== window || window.__assistantPointer) return;
  window.__assistantPointer = true;

  const ACCENT = "#0078d7";
  let host, root, pointer, label, x, y;

  function load() {
    try {
      const p = JSON.parse(sessionStorage.getItem("__assistantPointerPos") || "null");
      if (p) return p;
    } catch (e) {}
    return { x: innerWidth / 2, y: innerHeight / 3 };
  }
  function save() {
    try { sessionStorage.setItem("__assistantPointerPos", JSON.stringify({ x, y })); } catch (e) {}
  }
  function css(el, styles) { for (const k in styles) el.style.setProperty(k, styles[k]); return el; }

  function build() {
    if (host || !document.documentElement) return;
    host = css(document.createElement("div"), {
      position: "fixed", inset: "0", "pointer-events": "none", "z-index": "2147483647",
    });
    host.setAttribute("aria-hidden", "true");
    root = host.attachShadow({ mode: "closed" });

    // the arrow
    pointer = css(document.createElement("div"), {
      position: "fixed", left: "0", top: "0", width: "26px", height: "26px",
      transition: "transform 420ms cubic-bezier(.3,.7,.2,1)", "will-change": "transform",
      filter: "drop-shadow(0 2px 3px rgba(0,0,0,.45))",
    });
    // built with createElementNS (not innerHTML), which works even on strict sites
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    const path = document.createElementNS(NS, "path");
    const attrs = { width: "26", height: "26", viewBox: "0 0 26 26" };
    for (const k in attrs) svg.setAttribute(k, attrs[k]);
    const pAttrs = { d: "M3 2 L3 21 L8.2 16.3 L11.6 24 L15 22.5 L11.7 14.9 L19 14.9 Z", fill: ACCENT,
                     stroke: "white", "stroke-width": "1.6", "stroke-linejoin": "round" };
    for (const k in pAttrs) path.setAttribute(k, pAttrs[k]);
    svg.append(path);
    pointer.append(svg);
    // small "AI" tag next to it, so it's clear this is the assistant and not you
    label = css(document.createElement("div"), {
      position: "absolute", left: "20px", top: "20px", padding: "1px 5px", "border-radius": "6px",
      background: ACCENT, color: "white", font: "600 10px/14px Segoe UI, sans-serif",
    });
    label.textContent = "AI";
    pointer.append(label);
    root.append(pointer);
    document.documentElement.append(host);

    const p = load();
    x = p.x; y = p.y;
    move(x, y, true);
  }

  function move(nx, ny, instant) {
    if (!pointer) build();
    if (!pointer) return;
    x = nx; y = ny;
    if (instant) pointer.style.transition = "none";
    pointer.style.transform = `translate(${x - 3}px, ${y - 2}px)`;
    if (instant) { pointer.offsetWidth; pointer.style.transition = "transform 420ms cubic-bezier(.3,.7,.2,1)"; }
    save();
  }

  function ripple(cx, cy) {
    const r = css(document.createElement("div"), {
      position: "fixed", left: cx - 18 + "px", top: cy - 18 + "px", width: "36px", height: "36px",
      "border-radius": "50%", border: "3px solid " + ACCENT, "box-sizing": "border-box",
    });
    root.append(r);
    r.animate([{ transform: "scale(.3)", opacity: 1 }, { transform: "scale(1.6)", opacity: 0 }],
              { duration: 650, easing: "ease-out" }).onfinish = () => r.remove();
  }

  function outline(el, color) {
    if (!el || !el.getBoundingClientRect || el === document.documentElement || el === document.body) return;
    const b = el.getBoundingClientRect();
    if (b.width < 2 || b.height < 2) return;
    const o = css(document.createElement("div"), {
      position: "fixed", left: b.left - 3 + "px", top: b.top - 3 + "px",
      width: b.width + 6 + "px", height: b.height + 6 + "px", "box-sizing": "border-box",
      border: "2px solid " + color, "border-radius": "6px", background: color + "1f",
    });
    root.append(o);
    o.animate([{ opacity: 1 }, { opacity: 1, offset: 0.6 }, { opacity: 0 }], { duration: 1400 }).onfinish = () => o.remove();
  }

  // Playwright moves a real (virtual) mouse, so the page gets normal mouse events.
  addEventListener("mousemove", (e) => move(e.clientX, e.clientY), { capture: true, passive: true });
  addEventListener("mousedown", (e) => {
    move(e.clientX, e.clientY);
    ripple(e.clientX, e.clientY);
    outline(e.target, ACCENT);
  }, { capture: true, passive: true });
  // Typing: frame the field that receives the text.
  let lastTyped = null;
  addEventListener("keydown", (e) => {
    const el = e.target;
    if (el !== lastTyped) {
      lastTyped = el;
      outline(el, "#e3a21a");
      if (el && el.getBoundingClientRect) {
        const b = el.getBoundingClientRect();
        if (b.width) move(b.left + Math.min(24, b.width / 2), b.top + b.height / 2);
      }
      setTimeout(() => { lastTyped = null; }, 1500);
    }
  }, { capture: true, passive: true });

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", build, { once: true });
  else build();
})();
