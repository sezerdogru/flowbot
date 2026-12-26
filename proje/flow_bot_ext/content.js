// SON HALİ. Tüm mantık sunucudaki bot/*.js dosyalarında.
const h = location.hostname;
const p = location.pathname;
const pageUrl = new URL(location.href);
const account = pageUrl.searchParams.get("flowbot_account");
const runId = pageUrl.searchParams.get("flowbot_run_id");
const context = account && runId ? { account, run_id: runId } : null;

if (context) {
  pageUrl.searchParams.delete("flowbot_account");
  pageUrl.searchParams.delete("flowbot_run_id");
  history.replaceState(history.state, "", pageUrl.href);
}

if (h === "flow.google.com" || (h === "labs.google" && p.startsWith("/fx/tools/flow"))) {
  chrome.runtime.sendMessage({ action: "RUN_BOT", context });
}

// Sayfa (MAIN world) <-> background köprüsü
window.addEventListener("message", (e) => {
  if (e.source !== window || e.data?.source !== "flowbot-page") return;
  const d = e.data;

  if (d.type === "SEQ") {
    chrome.runtime.sendMessage({ action: "SEQ", ops: d.ops }, (res) => {
      window.postMessage(
        { source: "flowbot-ext", type: "SEQ_DONE", id: d.id, ok: !!res?.ok, err: res?.err },
        "*"
      );
    });
  } else if (d.type === "POST") {
    chrome.runtime.sendMessage({ action: "POST", path: d.path, data: d.data, context });
  } else if (d.type === "RESULT") {
    chrome.runtime.sendMessage({ action: "RESULT", data: d.data, context });
  } else if (d.type === "DONE") {
    chrome.runtime.sendMessage({ action: "DONE", context });
  }
});
