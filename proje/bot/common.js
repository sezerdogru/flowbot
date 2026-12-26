// Ortak yardımcılar. Her aşama dosyasından önce eklenir.
const LOG = (...a) => console.log("[FlowBot]", ...a);
const WARN = (...a) => console.warn("[FlowBot]", ...a);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitFor(fn, timeout = 20000, step = 300) {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    const v = fn();
    if (v) return v;
    await sleep(step);
  }
  return null;
}
const waitForSelector = (sel, t) => waitFor(() => document.querySelector(sel), t);
const textOf = (el) => (el?.innerText || "").trim();
const findByText = (selector, re, root = document) =>
  Array.from(root.querySelectorAll(selector)).find((e) => re.test(textOf(e)));

function forceClick(el) {
  if (!el) return;
  ["pointerdown", "mousedown", "mouseup"].forEach((t) =>
    el.dispatchEvent(new MouseEvent(t, { bubbles: true }))
  );
  el.click();
}

function center(el) {
  el.scrollIntoView({ block: "center", inline: "center" });
  const r = el.getBoundingClientRect();
  return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
}

// Gerçek fare/klavye dizisi (content.js -> background -> chrome.debugger)
function seq(ops, timeout = 20000) {
  return new Promise((resolve) => {
    const id = Math.random().toString(36).slice(2);
    const onMsg = (e) => {
      if (e.source === window && e.data?.source === "flowbot-ext" && e.data.type === "SEQ_DONE" && e.data.id === id) {
        window.removeEventListener("message", onMsg);
        if (!e.data.ok) WARN("seq hatası:", e.data.err);
        resolve(!!e.data.ok);
      }
    };
    window.addEventListener("message", onMsg);
    window.postMessage({ source: "flowbot-page", type: "SEQ", id, ops }, "*");
    setTimeout(() => { window.removeEventListener("message", onMsg); resolve(false); }, timeout);
  });
}

async function trustedClick(el) {
  const ok = await seq([{ t: "click", ...center(el) }]);
  if (!ok) forceClick(el);
  return ok;
}

// Sunucuya bilgi gönder (ör. /report)
function post(path, data) {
  window.postMessage({
    source: "flowbot-page",
    type: "POST",
    path,
    data,
    context: window.__FLOWBOT_CONTEXT__,
  }, "*");
}
