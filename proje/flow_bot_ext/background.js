// SON HALİ. Genel amaçlı: sunucudan bot kodunu çeker, gerçek fare/klavye/CDP komutlarını yürütür.
const SERVER = "http://localhost:8765";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const endpoint = (path, context) => {
  const url = new URL(path, SERVER);
  url.searchParams.set("account", context.account);
  url.searchParams.set("run_id", context.run_id);
  return url.toString();
};
const resolveContext = async (hint) => {
  let context = hint;
  if (!context?.account || !context?.run_id) {
    const stored = await chrome.storage.local.get("flowBotContext");
    context = stored.flowBotContext;
  }
  if (!context?.account || !context?.run_id) {
    throw new Error("FlowBot hesap/çalıştırma kimliği bulunamadı.");
  }
  context = { account: context.account, run_id: context.run_id };
  await chrome.storage.local.set({ flowBotContext: context });
  return context;
};
const clearContext = async (context) => {
  const stored = await chrome.storage.local.get("flowBotContext");
  if (stored.flowBotContext?.account === context.account &&
      stored.flowBotContext?.run_id === context.run_id) {
    await chrome.storage.local.remove("flowBotContext");
  }
};
const notifyDone = async (context) => {
  const response = await fetch(endpoint("/done", context));
  if (!response.ok) throw new Error(`done HTTP ${response.status}`);
  await clearContext(context);
};
const reportResult = async (result, context) => {
  const response = await fetch(endpoint("/result", context), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(result),
  });
  if (!response.ok) throw new Error(`result HTTP ${response.status}`);
  await clearContext(context);
};

async function runBot(tabId, hint) {
  const target = { tabId };
  let context;
  let task;
  try {
    context = await resolveContext(hint);
    const taskResponse = await fetch(endpoint("/task", context));
    if (!taskResponse.ok) throw new Error(`task HTTP ${taskResponse.status}`);
    task = await taskResponse.json();
    const codeResponse = await fetch(`${endpoint("/bot.js", context)}&t=${Date.now()}`);
    if (!codeResponse.ok) throw new Error(`bot.js HTTP ${codeResponse.status}`);
    const code = await codeResponse.text();

    await chrome.scripting.executeScript({
      target, world: "MAIN",
      func: (t, c) => { window.__FLOW_TASK__ = t; window.__FLOWBOT_CONTEXT__ = c; },
      args: [task, context],
    });

    const [inj] = await chrome.scripting.executeScript({
      target, world: "MAIN",
      func: (src) => {
        try {
          const s = document.createElement("script");
          const n = document.querySelector("script[nonce]");
          const nonce = n && (n.nonce || n.getAttribute("nonce"));
          if (nonce) s.nonce = nonce;
          let payload = src;
          if (window.trustedTypes && trustedTypes.createPolicy) {
            try {
              payload = trustedTypes
                .createPolicy("flowbot" + Date.now(), { createScript: (x) => x })
                .createScript(src);
            } catch (_) {}
          }
          s.textContent = payload;
          document.documentElement.appendChild(s);
          s.remove();
          return { ok: true, nonce: !!nonce };
        } catch (e) { return { ok: false, err: String(e) }; }
      },
      args: [code],
    });
    console.log("[FlowBot] enjeksiyon:", inj?.result);

    await sleep(700);
    const [chk] = await chrome.scripting.executeScript({
      target, world: "MAIN", func: () => !!window.__FLOW_BOT_RAN__,
    });
    if (!chk?.result) {
      console.error("[FlowBot] bot.js ÇALIŞMADI (CSP engeli olabilir)");
      const failure = {
        ok: false,
        error: `bot.js çalışmadı; enjeksiyon sonucu: ${JSON.stringify(inj?.result)}`,
      };
      if (task.type === "video") await reportResult(failure, context);
      else await notifyDone(context);
    }
  } catch (e) {
    console.error("[FlowBot] bot çalıştırma hatası:", e);
    if (context) {
      try {
        if (task?.type === "video") {
          await reportResult({ ok: false, error: String(e) }, context);
        } else {
          await notifyDone(context);
        }
      } catch (reportError) {
        console.error("[FlowBot] hata sonucu sunucuya gönderilemedi:", reportError);
      }
    }
  }
}

const KEYS = {
  Enter: { code: "Enter", vk: 13, text: "\r" },
  Escape: { code: "Escape", vk: 27 },
  Backspace: { code: "Backspace", vk: 8 },
  Tab: { code: "Tab", vk: 9 },
  ArrowDown: { code: "ArrowDown", vk: 40 },
  ArrowUp: { code: "ArrowUp", vk: 38 },
};

async function runSeq(tabId, ops) {
  const target = { tabId };
  await chrome.debugger.attach(target, "1.3");
  const send = (m, p) => {
    let timer;
    return Promise.race([
      chrome.debugger.sendCommand(target, m, p),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(new Error(`CDP zaman aşımı: ${m}`)), 10000);
      }),
    ]).finally(() => clearTimeout(timer));
  };
  const press = (x, y, n) => send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: n });
  const release = (x, y, n) => send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: n });
  // mods: shift=8, ctrl=2, alt=1
  const pressKey = async (name, mods = 0) => {
    const k = KEYS[name];
    if (!k) throw new Error("bilinmeyen tuş: " + name);
    const base = { key: name, code: k.code, windowsVirtualKeyCode: k.vk, modifiers: mods };
    await send("Input.dispatchKeyEvent", { type: "keyDown", ...base, ...(k.text ? { text: k.text } : {}) });
    await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
  };
  try {
    await send("Emulation.setFocusEmulationEnabled", { enabled: true });
    for (const op of ops) {
      switch (op.t) {
        case "click":
          await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: op.x, y: op.y });
          await press(op.x, op.y, 1); await release(op.x, op.y, 1);
          break;
        case "dbl":
          await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: op.x, y: op.y });
          await press(op.x, op.y, 1); await release(op.x, op.y, 1);
          await press(op.x, op.y, 2); await release(op.x, op.y, 2);
          break;
        case "selectAll":
          await send("Input.dispatchKeyEvent", {
            type: "keyDown", modifiers: 2, key: "a", code: "KeyA",
            windowsVirtualKeyCode: 65, commands: ["selectAll"],
          });
          await send("Input.dispatchKeyEvent", {
            type: "keyUp", modifiers: 2, key: "a", code: "KeyA", windowsVirtualKeyCode: 65,
          });
          break;
        case "text":
          await send("Input.insertText", { text: op.v });
          break;
        case "typeLines": { // satır sonlarında Shift+Enter
          const lines = String(op.v).split("\n");
          for (let i = 0; i < lines.length; i++) {
            const l = lines[i].replace(/\r$/, "");
            if (l) await send("Input.insertText", { text: l });
            if (i < lines.length - 1) await pressKey("Enter", 8);
          }
          break;
        }
        case "key":
          await pressKey(op.key, op.mods || 0);
          break;
        case "cdp": // ham CDP komutu (ör. Runtime.evaluate)
          await send(op.method, op.params || {});
          break;
        case "wait":
          await sleep(op.ms || 300);
          break;
        case "enter": // eski uyumluluk
          await pressKey("Enter");
          break;
      }
      await sleep(60);
    }
  } finally {
    try { await chrome.debugger.detach(target); } catch (_) {}
  }
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  const tabId = sender.tab?.id;
  if (!tabId) return;

  if (msg.action === "RUN_BOT") {
    runBot(tabId, msg.context);
    return;
  }
  if (msg.action === "DONE") {
    resolveContext(msg.context)
      .then(notifyDone)
      .catch((e) => console.error("[FlowBot] tamamlanma bildirilemedi:", e));
    return;
  }
  if (msg.action === "RESULT") {
    resolveContext(msg.context).then((context) => reportResult(msg.data, context)).catch((e) => {
      console.error("[FlowBot] sonuç raporu gönderilemedi:", e);
    });
    return;
  }
  if (msg.action === "POST") {
    resolveContext(msg.context).then((context) => fetch(endpoint(msg.path, context), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(msg.data ?? {}),
      }).then((response) => {
        if (!response.ok) throw new Error(`POST ${msg.path} HTTP ${response.status}`);
      })).catch((e) => console.error("[FlowBot] POST hata:", e));
    return;
  }
  if (msg.action === "SEQ") {
    runSeq(tabId, msg.ops)
      .then(() => sendResponse({ ok: true }))
      .catch((e) => { console.error("[FlowBot] seq hata:", e); sendResponse({ ok: false, err: String(e) }); });
    return true;
  }
});
