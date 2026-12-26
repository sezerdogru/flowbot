// ORTAK: prompt kutusu + ayar paneli yardımcıları. video.js ve image.js'ten ÖNCE eklenir (common.js, projectlib.js'ten sonra).
// Sıra her iki aşamada da aynı:
//   1) ensureAgentOff()        = Flow ajanı modunu KAPAT (normal prompt kutusu)
//   2) applyImagePanel(ui)     = GÖRSEL: paneli aç, "Resim" modunu seç, paneli KAPAT
//      applyVideoPanel(ui)     = VİDEO : paneli aç, video ayarlarını yap, paneli KAPAT
// Not: image.js'te deneysel applySettings() (ajan ayarları) var; çakışmasın diye buradakiler applyVideoPanel/applyImagePanel.
const VBOX = "flow-prompt-box";
const V_EDITOR_SEL = `${VBOX} flow-rich-text-editor div.prosemirror-editor > div, ${VBOX} flow-rich-text-editor [contenteditable="true"]`;
const V_OVERLAY = "div.cdk-overlay-container";
const vEditor = () => document.querySelector(V_EDITOR_SEL);
const visibleBox = (el) => {
  if (!el?.isConnected || !el.getClientRects().length) return false;
  const r = el.getBoundingClientRect();
  const style = getComputedStyle(el);
  return r.width > 0 && r.height > 0 && style.visibility !== "hidden" && style.display !== "none";
};
const AGENT_BOX_SEL = "flow-creative-agent-prompt-box";
// Ajan kutusu AÇIK mı? Ajan modunda dış flow-prompt-box yerinde kalır, içinde flow-creative-agent-prompt-box görünür.
const agentBoxOpen = () => Array.from(document.querySelectorAll(AGENT_BOX_SEL)).some(visibleBox);
// Normal (ajan olmayan) kutu: ajan kutusunun İÇİNDEKİ flow-base-prompt-box sayılmaz.
const vBase = () =>
  Array.from(document.querySelectorAll(`${VBOX} flow-base-prompt-box`)).find((el) => visibleBox(el) && !el.closest(AGENT_BOX_SEL)) ||
  (agentBoxOpen() ? null : Array.from(document.querySelectorAll(VBOX)).find(visibleBox)) ||
  null;
const vOverlayAll = (sel) => Array.from(document.querySelectorAll(`${V_OVERLAY} ${sel}`));
const vLog = (msg) => { LOG(msg); post("/log", { msg }); };

// --- 1. ADIM: Ajan modunu KAPAT (normal prompt kutusunda olduğumuzdan emin ol) -------------
// Kayıt: ajan açıkken `flow-agent-mode-switch > button` (aria "Flow ajanı") tıklanınca normal kutuya dönülür.
// Ajan modunda da flow-prompt-box ve içinde bir editör bulunur; bu yüzden "kutu var" kontrolü YETMEZ: ajan KUTUSUNUN kapandığı doğrulanır.
async function ensureAgentOff() {
  if (!(await waitForSelector(`${VBOX}, ${AGENT_BOX_SEL}`, 30000))) return false;
  await sleep(800);   // sayfa otursun (anahtar ve kutu yerini bulsun)
  for (let attempt = 1; attempt <= 3 && agentBoxOpen(); attempt++) {
    const sw = document.querySelector("flow-agent-mode-switch > button") || document.querySelector("flow-agent-mode-switch button");
    if (!sw) { WARN("Flow ajanı anahtarı bulunamadı"); return false; }
    vLog(`ajan modu açık, kapatılıyor (deneme ${attempt}/3)`);
    await trustedClick(sw);
    await waitFor(() => !agentBoxOpen(), 5000);
    await sleep(800);
  }
  if (agentBoxOpen()) { vLog("UYARI: ajan modu kapanmadı"); return false; }
  const ready = !!(await waitFor(() => vBase() && vEditor(), 15000));
  vLog(ready ? "ajan modu kapalı, normal prompt kutusu hazır" : "UYARI: ajan kapandı ama normal prompt kutusu bulunamadı");
  return ready;
}

// --- Ayarlar paneli ---------------------------------------------------------
const toggleText = (t) => textOf(t).replace(/\s+/g, " ").trim();
const toggleChecked = (t) =>
  t.classList.contains("mat-button-toggle-checked") ||
  t.querySelector("button")?.getAttribute("aria-pressed") === "true";

function settingsButton() {
  // Kayıttaki buton: "Video · 360p"  (içinde " · " geçen, prompt kutusundaki ayar butonu)
  // Flow etiketi değişmiş olabilir: ayraç (· • |), boşluksuz yazım ve kutu dışına taşınma durumlarını da dene.
  const SEP = /[·•|]/;
  const MODE = /(video|görsel|resim|image)/i;
  const VALS = /(\d{3,4}\s*p\b|\d+\s*(?:sn|s|sec)\b|\bx\d\b|\d+\s*:\s*\d+)/i;
  // Kayıt (video.json / image iken.json): ayar butonu = div.bottom-controls > div > button (etiketi model adı: "🍌 Nano Banana", "Omni 1.2 Flash" ...)
  const main = Array.from(document.querySelectorAll(`${VBOX} div.bottom-controls > div > button`)).find(visibleBox);
  if (main) return main;
  for (const scope of [`${VBOX} button`, "button"]) {
    const btns = Array.from(document.querySelectorAll(scope)).filter(visibleBox);
    const hit =
      btns.find((b) => SEP.test(textOf(b)) && MODE.test(textOf(b))) ||
      btns.find((b) => MODE.test(textOf(b)) && VALS.test(textOf(b))) ||
      btns.find((b) => /\s·\s/.test(textOf(b)));
    if (hit) return hit;
  }
  return undefined;
}

function dumpButtonsForSettings() {
  const row = (b) => `  ${visibleBox(b) ? "görünür" : "gizli"} ${b.closest(VBOX) ? "[kutu içi]" : "[kutu dışı]"} ${JSON.stringify(textOf(b).replace(/\s+/g, " ").trim().slice(0, 60))} aria=${JSON.stringify(b.getAttribute("aria-label") || "")}`;
  const inBox = Array.from(document.querySelectorAll(`${VBOX} button`)).map(row);
  const dotted = Array.from(document.querySelectorAll("button")).filter((b) => /[·•]/.test(textOf(b)) && !b.closest(VBOX)).map(row);
  vLog("AYAR BUTONU DEBUG\n kutu içindeki butonlar:\n" + (inBox.join("\n") || "  (yok)") + "\n kutu dışında ' · ' içeren butonlar:\n" + (dotted.join("\n") || "  (yok)"));
}

function dumpSettings() {
  const lines = vOverlayAll("mat-button-toggle").map((t, i) => `  toggle[${i}] ${JSON.stringify(toggleText(t))}${toggleChecked(t) ? " [seçili]" : ""}`);
  vLog("Ayar panelindeki düğmeler:\n" + lines.join("\n"));
}

async function clickToggle(re, label) {
  const t = vOverlayAll("mat-button-toggle").find((x) => re.test(toggleText(x)));
  if (!t) { WARN(`ayar bulunamadı: ${label} (${re})`); return false; }
  if (toggleChecked(t)) { LOG(`ayar zaten seçili: ${toggleText(t)}`); return true; }
  await trustedClick(t.querySelector("button") || t);
  await sleep(500);
  if (!toggleChecked(t)) {
    WARN(`ayar seçimi doğrulanamadı: ${toggleText(t)}`);
    return false;
  }
  LOG(`ayar seçildi: ${toggleText(t)}`);
  return true;
}

async function pickModel(re, ddRe = /omni|veo|flash|model/i) {
  // Model açılır menüsü: overlay içindeki flow-prompt-box-settings > div > button
  const dd = vOverlayAll("flow-prompt-box-settings button").find((b) => !b.closest("mat-button-toggle") && ddRe.test(textOf(b)));
  if (!dd) { WARN("model menüsü butonu bulunamadı"); return false; }
  if (re.test(textOf(dd))) { LOG("model zaten seçili:", textOf(dd)); return true; }
  await trustedClick(dd);
  await sleep(700);
  const item = await waitFor(() => Array.from(document.querySelectorAll("flow-menu-item")).find((m) => re.test(textOf(m))), 5000);
  if (!item) { WARN("model menü öğesi yok:", re); await seq([{ t: "key", key: "Escape" }]); return false; }
  await trustedClick(item.querySelector("button") || item);
  await sleep(700);
  const selected = await waitFor(() => {
    const current = vOverlayAll("flow-prompt-box-settings button").find(
      (b) => !b.closest("mat-button-toggle") && ddRe.test(textOf(b)),
    );
    return current && re.test(textOf(current)) ? current : null;
  }, 5000);
  if (!selected) {
    WARN("model seçimi doğrulanamadı:", re);
    return false;
  }
  LOG("model seçildi:", textOf(item).replace(/\s+/g, " ").slice(0, 40));
  return true;
}

// Ayar paneli (cdk-overlay) gerçekten kapandı mı? Açık kalırsa chatbox'ın üstünü kaplar, sürükleme boşa gider.
const vSettingsOpen = () =>
  vOverlayAll("mat-button-toggle").length > 0 || vOverlayAll("flow-prompt-box-settings").length > 0;

async function vCloseSettings() {
  for (let i = 0; i < 4 && vSettingsOpen(); i++) {
    if (i === 0) {
      await seq([{ t: "key", key: "Escape" }]);
    } else if (i === 1) {
      const b = settingsButton();
      if (b) await trustedClick(b);              // aynı butona tekrar bas: paneli kapatır
    } else {
      await seq([{ t: "click", x: 8, y: 8 }]);   // boş bir yere tıkla (overlay dışı)
    }
    await sleep(900);
  }
  const closed = !vSettingsOpen();
  vLog(closed ? "ayar paneli kapandı" : "UYARI: ayar paneli kapanmadı");
  return closed;
}

// Ayar butonundaki etiketten saniyeyi oku ("Video · 360p · 7s crop_9_16 x1" -> 7). Okunamazsa null.
function shownSeconds() {
  const t = textOf(settingsButton() || document.body).replace(/\s+/g, " ");
  const m = t.match(/(?:^|[\s·•|])(\d+)\s*(?:sn\.?|s|sec)(?=$|[\s·•|])/i);
  return m ? Number(m[1]) : null;
}

// Süre: panelde düğme değil kaydırma çubuğu (flow-duration-slider > mat-slider > input, aria "Süre")
async function setDuration(sec) {
  sec = Number(sec);
  if (!sec) { WARN("süre ayarı (duration_seconds) görevde yok"); return false; }
  const inp = await waitFor(() => vOverlayAll("flow-duration-slider input, mat-slider input")[0], 5000);
  if (!inp) { WARN("süre kaydırıcısı bulunamadı"); return false; }
  await sleep(600);   // model değişince etiket/kaydırıcı otursun
  const min = inp.min === "" ? 0 : Number(inp.min);
  const max = inp.max === "" ? Infinity : Number(inp.max);
  const step = Number(inp.step) || 1;
  // Kaydırıcı değeri saniye DEĞİL (kayıt: değer 1 <-> "4s", değer 4 <-> "7s", max=7 <-> 10s). Ofseti ayar butonundaki etiketten ölç.
  const shown0 = shownSeconds();
  const offset = shown0 !== null ? shown0 - Number(inp.value) : 0;
  vLog(`süre kaydırıcısı: min=${inp.min} max=${inp.max} adım=${inp.step} şimdiki=${inp.value} etiket=${shown0 === null ? "okunamadı" : shown0 + "s"} ofset=${offset} (aralık ${min + offset}-${max + offset} sn)`);
  if (shown0 === null) WARN("etiketten süre okunamadı; kaydırıcı değeri = saniye varsayılıyor");
  let target = sec - offset;
  if (target > max) { WARN(`istenen süre ${sec} sn, en fazla ${max + offset} sn`); target = max; }
  if (target < min) { WARN(`istenen süre ${sec} sn, en az ${min + offset} sn`); target = min; }
  const setNative = (v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(inp, String(v));
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.dispatchEvent(new Event("change", { bubbles: true }));
  };
  setNative(target);
  await sleep(500);
  if (Number(inp.value) !== target) {
    // Yedek: klavye ile (Home, sonra ok tuşları)
    vLog("süre olayla ayarlanamadı, klavye yedeği deneniyor");
    await seq([{ t: "click", ...center(inp) }, { t: "key", key: "Home" }]);
    for (let i = 0; i < Math.round((target - min) / step); i++) await seq([{ t: "key", key: "ArrowRight" }]);
    await sleep(400);
  }
  const ok = Number(inp.value) === target;
  vLog(ok ? `süre kaydırıcısı ayarlandı: değer ${target} (= ${target + offset} sn)` : `UYARI: süre ayarlanamadı (şimdiki=${inp.value}, hedef değer=${target})`);
  return ok;
}

// Bu ekstra regex süre ayarı mı? (eski sabit "(?:sn" kontrolü "(?:s|sn" biçimini kaçırıyordu; artık regex'i "8 sn" / "8s" metnine uygulayarak anlıyoruz)
function isDurationRx(rx, ui) {
  if (/\(\?:sn/.test(rx)) return true;
  const sec = Number(ui && ui.duration_seconds);
  if (!sec) return false;
  try {
    const re = new RegExp(rx, "i");
    return re.test(`${sec} sn`) || re.test(`${sec}s`) || re.test(`${sec} sn.`);
  } catch (e) { return false; }
}

// Ayar butonuna basıp paneli aç (3 deneme); panel açıldı mı doğrula.
async function openSettingsPanel() {
  const btn = await waitFor(settingsButton, 15000);
  if (!btn) { vLog("UYARI: ayar butonu (Video · 360p / Nano Banana ...) bulunamadı"); dumpButtonsForSettings(); return false; }
  vLog("ayar butonu: " + textOf(btn).replace(/\s+/g, " "));
  // Panel açılmazsa (ör. sayfa henüz oturmadı, paralel pencere) 3 kez yeniden dene; sebebi terminale yaz.
  let opened = false;
  for (let attempt = 1; attempt <= 3 && !opened; attempt++) {
    const b = settingsButton() || btn;
    const clicked = await trustedClick(b);
    opened = !!(await waitFor(() => vOverlayAll("mat-button-toggle").length, 6000));
    if (!opened) {
      vLog(`UYARI: ayar paneli açılmadı (deneme ${attempt}/3, CDP tık=${clicked}, buton görünür=${visibleBox(b)}, sayfa görünürlük=${document.visibilityState})`);
      await sleep(1500);
    }
  }
  if (!opened) return false;
  vLog("ayar paneli açıldı");
  await sleep(600);
  return true;
}

// --- 3. ADIM (VİDEO): paneli aç -> Video modu, Kareler, model, ekstra düğmeler, süre -> paneli KAPAT -> etiketten doğrula
async function applyVideoPanel(ui) {
  if (!(await openSettingsPanel())) return false;
  if (ui.dump) dumpSettings();

  let valid = await clickToggle(new RegExp(ui.mode_regex, "i"), "mod");
  valid = (await clickToggle(new RegExp(ui.frames_regex, "i"), "kareler")) && valid;
  valid = (await pickModel(new RegExp(ui.model_regex, "i"))) && valid;
  for (const rx of ui.extra_regex || []) {
    if (isDurationRx(rx, ui)) {   // süre regex'i: önce kaydırıcı, yoksa düğme ile ayarlanır
      { let okDur = await setDuration(ui.duration_seconds); if (!okDur) okDur = await clickToggle(new RegExp(rx, "i"), "süre"); valid = okDur && valid; }
      continue;
    }
    let okExtra = await clickToggle(new RegExp(rx, "i"), "ekstra");
    if (!okExtra) {
      // Süre gibi bazı ayarlar panelde düğme olarak yok (model sabit süre veriyor); ayar butonunda zaten görünüyorsa geçerli say.
      const loose = new RegExp(String(rx).replace(/\$$/, "(?:\\s|$)"), "i");
      const shown = textOf(settingsButton() || document.body).replace(/\s+/g, " ");
      okExtra = loose.test(shown);
      if (okExtra) vLog(`ayar düğmesi yok ama ayar butonunda zaten görünüyor: ${rx}`);
    }
    valid = okExtra && valid;
  }

  await sleep(400);
  if (ui.dump) dumpSettings();
  valid = (await vCloseSettings()) && valid;        // paneli kapat ve doğrula
  await sleep(600);
  const label = textOf(settingsButton() || document.body).replace(/\s+/g, " ");
  vLog("ayar butonu şimdi: " + label.slice(0, 80));
  // Son doğrulama: gerçek kanıt panel kapanınca ayar butonundaki etiket
  const bad = [];
  if (ui.resolution && !label.toLowerCase().includes(String(ui.resolution).toLowerCase())) bad.push(`çözünürlük ${ui.resolution}`);
  if (ui.duration_seconds) {
    const s = shownSeconds();
    if (s !== Number(ui.duration_seconds)) bad.push(`süre ${ui.duration_seconds}s (etikette: ${s === null ? "yok" : s + "s"})`);
  }
  if (ui.aspect) {
    const a = String(ui.aspect).toLowerCase();
    const l = label.toLowerCase();
    if (!l.includes(a) && !l.includes("crop_" + a.replace(":", "_"))) bad.push(`en-boy ${ui.aspect}`);
  }
  if (bad.length) { vLog("AYAR DOĞRULAMA HATA: tutmayanlar -> " + bad.join(", ")); valid = false; }
  else vLog("AYAR DOĞRULAMA TAMAM: etiket istenenle aynı");
  return valid;
}

// --- 2. ADIM (GÖRSEL): en-boy menüsü (flow-aspect-ratio-menu) — kayıt: düğmeye bas, menüden öğeyi seç
async function pickAspect(re) {
  const dd = vOverlayAll("flow-aspect-ratio-menu button")[0];
  if (!dd) { WARN("en-boy menüsü butonu bulunamadı"); return false; }
  if (re.test(textOf(dd))) { LOG("en-boy zaten seçili:", textOf(dd)); return true; }
  await trustedClick(dd);
  await sleep(700);
  const item = await waitFor(() => Array.from(document.querySelectorAll("flow-menu-item")).find((m) => re.test(textOf(m))), 5000);
  if (!item) { WARN("en-boy menü öğesi yok:", re); await seq([{ t: "key", key: "Escape" }]); return false; }
  await trustedClick(item.querySelector("button") || item);
  await sleep(700);
  const now = vOverlayAll("flow-aspect-ratio-menu button")[0];
  const ok = !!now && re.test(textOf(now));
  if (!ok) WARN("en-boy seçimi doğrulanamadı:", re);
  else LOG("en-boy seçildi:", textOf(now).replace(/\s+/g, " "));
  return ok;
}

// GÖRSEL paneli: paneli aç -> "Resim" modunu seç -> (config'te varsa) model / en-boy / adet -> paneli KAPAT -> etiketten doğrula.
// ui = { mode_regex, model_regex?, aspect_regex?, extra_regex?, dump? } (config.IMAGE_UI). Boş bırakılan ayara dokunulmaz.
async function applyImagePanel(ui) {
  ui = ui || {};
  if (!(await openSettingsPanel())) return false;
  if (ui.dump) dumpSettings();
  let valid = await clickToggle(new RegExp(ui.mode_regex || "(?:^|\\s)(?:resim|görsel|image)$", "i"), "mod (resim)");
  if (ui.model_regex) valid = (await pickModel(new RegExp(ui.model_regex, "i"), /nano|banana|imagen|model/i)) && valid;
  if (ui.aspect_regex) valid = (await pickAspect(new RegExp(ui.aspect_regex, "i"))) && valid;
  for (const rx of ui.extra_regex || []) {
    const okExtra = await clickToggle(new RegExp(rx, "i"), "ekstra");
    vLog(`adet/ek ayar ${rx}: ${okExtra ? "seçili" : "SEÇİLEMEDİ"}`);
    valid = okExtra && valid;
  }
  await sleep(400);
  if (ui.dump) dumpSettings();
  valid = (await vCloseSettings()) && valid;        // paneli kapat ve doğrula
  await sleep(600);
  const label = textOf(settingsButton() || document.body).replace(/\s+/g, " ");
  vLog("ayar butonu şimdi: " + label.slice(0, 80));
  // Son doğrulama: Resim modundayken etiket "Video · 720p ..." DEĞİL, model adı ("🍌 Nano Banana 3 crop_landscape") olur.
  if (/^\s*video\b/i.test(label)) { vLog("AYAR DOĞRULAMA HATA: panel kapandı ama etiket hâlâ Video modunu gösteriyor"); valid = false; }
  else if (valid) vLog("AYAR DOĞRULAMA TAMAM: Resim modu seçili, panel kapalı");
  return valid;
}

// --- Karakter etiketleri (@mandy, @mandy2 ...) : düz metin yerine gerçek Flow etiketi ---
const mentionPattern = (names) =>
  "@(" + [...names].sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")(?![\\wçğıöşüÇĞİÖŞÜ])";

const focusEndOp = (sel) => ({
  t: "cdp", method: "Runtime.evaluate",
  params: {
    expression:
      `(()=>{const e=document.querySelector(${JSON.stringify(sel)});` +
      `if(!e)return;e.focus();const s=getSelection();s.selectAllChildren(e);s.collapseToEnd();})()`,
  },
});

async function clearEditor(sel) {
  const ed = await waitForSelector(sel, 10000);
  if (!ed) { WARN("prompt kutusu bulunamadı"); return false; }
  return seq([{ t: "click", ...center(ed) }, { t: "selectAll" }, { t: "key", key: "Backspace" }]);
}

async function insertMention(sel, textBefore, name) {
  const ops = [focusEndOp(sel)];
  if (textBefore) ops.push({ t: "typeLines", v: textBefore });
  ops.push({ t: "text", v: "@" });
  if (!(await seq(ops, 90000))) return false;
  if (!(await waitForSelector("div.cdk-overlay-container input", 6000))) {
    WARN("@ arama kutusu açılmadı, adı düz metin yazıyorum");
    await seq([{ t: "text", v: name }]);
    return true;
  }
  await seq([{ t: "text", v: name }, { t: "wait", ms: 900 }]);
  // "mandy" araması "mandy2"yi de getirir: adı birebir aynı olan öğeye tıkla, yoksa Enter
  const exact = Array.from(document.querySelectorAll("div.cdk-overlay-container *")).find(
    // "mandy2" içindeki vurgulanmış "mandy" parçası (hemen ardından rakam gelir) eşleşme sayılmaz
    (el) => !el.children.length && (el.textContent || "").trim().toLowerCase() === name.toLowerCase() &&
      !(el.nextSibling && /^\d/.test(el.nextSibling.textContent || "")),
  );
  // teşhis: aramada ne göründü, neye tıklanacak
  vLog(`@${name} arama sonucu: ${JSON.stringify(Array.from(document.querySelectorAll("div.cdk-overlay-container"), textOf).join(" ").replace(/\s+/g, " ").slice(0, 200))} | seçim: ${exact ? exact.outerHTML.slice(0, 150) : "Enter"}`);
  if (exact) await trustedClick(exact);
  else await seq([{ t: "key", key: "Enter" }]);
  await seq([{ t: "wait", ms: 350 }, { t: "key", key: "Escape" }, { t: "wait", ms: 250 }]);
  await waitFor(() => !document.querySelector("div.cdk-overlay-container input"), 4000);
  return true;
}

// Metni yazar: names içindeki her @ad kendi etiketiyle; regexSrc (Karakter/Character) eşleşmeleri fallback etiketiyle
async function typeWithMentions(sel, full, names, fallback, regexSrc) {
  const re = new RegExp(mentionPattern(names) + (regexSrc ? `|(?:${regexSrc})` : ""), "gi");
  if (!(await clearEditor(sel))) return -1;
  let last = 0, carry = "", count = 0, m;
  while ((m = re.exec(full)) !== null) {
    const before = carry + full.slice(last, m.index);
    const name = m[1] ? names.find((n) => n.toLowerCase() === m[1].toLowerCase()) : fallback;
    carry = m[2] && m[2].startsWith("'") ? m[2] : ""; // "character's" -> etiket + 's
    last = m.index + m[0].length;
    count++;
    if (!(await insertMention(sel, before, name))) return -1;
  }
  const tail = carry + full.slice(last);
  if (tail) await seq([focusEndOp(sel), { t: "typeLines", v: tail }], 120000);
  return count;
}
