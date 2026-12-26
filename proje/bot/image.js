// AŞAMA: image — Flow ajanıyla sahne görsellerini üret (x4). Kayıt: görsel_üretme.json
// Akış: ajan modunu KAPAT (panellib.ensureAgentOff) -> panelden Resim modunu seç + paneli kapat (panellib.applyImagePanel)
//       -> ajan moduna geç -> (ops. ayarlar) -> talimat + sahneleri yaz (her "Karakter/Character" yerine @etiket) -> Oluşturmaya başla
//       -> "İlk 6 sahneyi" seç -> üretim bitince "kalanı üret" -> tekrar.
const AGENT_BOX = "flow-creative-agent-prompt-box";
const EDITOR_SEL = `${AGENT_BOX} div.prosemirror-editor > div, ${AGENT_BOX} [contenteditable="true"]`;
const GEN_BTN_SEL = `${AGENT_BOX} flow-generate-icon-button button`;
const getEditor = () => document.querySelector(EDITOR_SEL);

async function ensureAgentMode() {
  if (document.querySelector(AGENT_BOX)) { LOG("ajan modu zaten açık"); return true; }
  const sw = await waitForSelector("flow-agent-mode-switch > button", 20000);
  if (!sw) { WARN("Flow ajanı anahtarı bulunamadı"); return false; }
  await trustedClick(sw);
  if (!(await waitForSelector(AGENT_BOX, 10000))) { WARN("ajan moduna geçilemedi"); return false; }
  await sleep(800);
  LOG("ajan moduna geçildi");
  return true;
}

// DENEYSEL: kayıttaki ayar adımları (Her zaman / Nano Banana / Hikayeler). Varsayılan kapalı.
async function applySettings() {
  LOG("ajan ayarları uygulanıyor");
  const step = async (name, getter, ms = 6000) => {
    const el = await waitFor(getter, ms);
    if (!el) { WARN("ayar adımı bulunamadı:", name); return false; }
    await trustedClick(el); await sleep(600); return true;
  };
  await step("Ajan ayarları", () =>
    Array.from(document.querySelectorAll(`${AGENT_BOX} button`)).find(
      (b) => (b.getAttribute("aria-label") || "").includes("Ajan ayarları")
    ));
  await step("Her zaman", () => findByText("span", /^Her zaman$/));
  await step("görsel varsayılanları", () => document.querySelector("button.image-defaults-row"));
  await step("en-boy oranı menüsü", () => document.querySelector("flow-aspect-ratio-menu button"));
  await step("Hikayeler", () => findByText("flow-menu-item", /Hikayeler/));
  await step("Geri", () => document.querySelector("div.agent-panel-header button"));
}

async function submit() {
  const btn = await waitFor(() => {
    const b = document.querySelector(GEN_BTN_SEL);
    return b && !b.disabled ? b : null;
  }, 15000);
  if (!btn) { WARN("'Oluşturmaya başla' butonu aktif değil"); return false; }
  await trustedClick(btn);
  return true;
}

// Ajan hâlâ üretiyor mu? (TAHMİN: buton ikonu veya progress göstergesi)
function agentBusy() {
  const btn = document.querySelector(GEN_BTN_SEL);
  const icon = textOf(btn?.querySelector("mat-icon"));
  if (icon && icon !== "arrow_forward") return `buton ikonu: ${icon}`;
  if (document.querySelector("flow-project-page mat-progress-spinner, flow-project-page mat-spinner, flow-project-page [role='progressbar']"))
    return "progress göstergesi";
  return "";
}

async function waitIdle(minSec, maxSec) {
  const t0 = Date.now();
  LOG(`üretim bekleniyor (en az ${minSec} sn)`);
  await sleep(minSec * 1000);
  let idle = 0, lastLog = 0;
  while (Date.now() - t0 < maxSec * 1000) {
    const why = agentBusy();
    if (why) {
      idle = 0;
      if (Date.now() - lastLog > 15000) { LOG("üretim sürüyor:", why); lastLog = Date.now(); }
    } else if (++idle >= 3) { LOG("üretim bitti (boşta)"); return true; }
    await sleep(5000);
  }
  WARN("bekleme süresi doldu, devam ediliyor");
  return false;
}

async function clearAndType(text) {
  const ed = await waitFor(getEditor, 10000);
  if (!ed) { WARN("prompt kutusu bulunamadı"); return false; }
  return seq([
    { t: "click", ...center(ed) },
    { t: "selectAll" },
    { t: "key", key: "Backspace" },
    { t: "typeLines", v: text },
  ], 60000);
}

// Görsel aşaması başarısız: terminale yaz + sunucuya sonuç bildir (run.py "GÖRSEL BAŞARISIZ" yazsın, "tamamlandı" demesin).
function failImage(msg) {
  vLog("GÖRSEL BAŞARISIZ: " + msg);
  post("/result", { ok: false, error: msg });
}

async function stageMain(task) {
  LOG(`görsel aşaması: ${task.scene_count} sahne, karakter: ${task.character}`);

  if (!(await waitForSelector("flow-prompt-box", 30000))) {
    WARN("prompt kutusu yok (proje sayfasında değil?). URL:", location.href);
    return;
  }
  // 1) ÖNCE ajan modu kapanır (panel sadece normal prompt kutusunda açılır)
  // 2) Resim modu panelden seçilir ve panel kapanır (task.panel=false ise bu iki adım atlanır)
  if (task.panel !== false) {
    if (!(await ensureAgentOff())) return failImage("Ajan modu kapatılamadı veya normal prompt kutusu bulunamadı.");
    if (!(await applyImagePanel(task.ui))) return failImage("Görsel paneli ayarlanamadı (Resim modu seçilemedi veya panel kapanmadı).");
    if (task.panel_only) {
      vLog("görsel paneli ayarlandı ve kapatıldı; görsel üretilmedi (panel_only). Kontrol sende.");
      return;
    }
  }
  // 3) Görsel üretimi ajanla yapılır: ajan modunu aç
  if (!(await ensureAgentMode())) return failImage("Ajan moduna geçilemedi.");
  if (task.apply_settings) await applySettings();

  // 1) Talimat + sahneler; her "Karakter/Character" yerine @etiket
  const full = task.pre + task.post + task.scenes_text;
  const n = await typeWithMentions(EDITOR_SEL, full, task.characters, task.character, task.character_regex);
  if (n < 0) return;
  const typed = textOf(getEditor());
  LOG(`prompt yazıldı: ${typed.length} karakter, ${n} yerde karakter etiketi`);

  // 2) Gönder
  if (!(await submit())) return;
  LOG("gönderildi");

  // 3) Ajan "İlk 6 sahneyi" gibi öneri sunarsa seç
  const first = await waitFor(() => document.querySelector("flow-choice-options button"), 45000);
  if (first) {
    const pick = findByText("flow-choice-options button", /ilk\s*\d+|first\s*\d+/i) || first;
    LOG("öneri seçiliyor:", textOf(pick));
    await trustedClick(pick);
  } else {
    LOG("öneri çıkmadı, devam ediliyor");
  }

  // 4) Turlar: her tur per_batch sahne (x4 = 24 görsel)
  const rounds = Math.ceil(task.scene_count / task.per_batch);
  LOG(`toplam tur: ${rounds}`);
  await waitIdle(task.min_wait, task.max_wait);
  for (let r = 2; r <= rounds; r++) {
    LOG(`tur ${r}/${rounds}: "${task.continue_text}"`);
    if (!(await clearAndType(task.continue_text))) return;
    if (!(await submit())) return;
    await waitIdle(task.min_wait, task.max_wait);
  }
  LOG("görsel aşaması bitti");
}
