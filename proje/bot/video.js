// AŞAMA: video — kayıtlardaki (en.json / tr.json) normal prompt kutusu akışı:
//   projeyi bul/oluştur -> ayarlar (Video, Kareler/Frames, Omni 1.1 Flash, ekstra) ->
//   resmi chatbox'a SÜRÜKLE-BIRAK -> yüklenince prompt yaz -> Oluştur -> üretimin BAŞLADIĞINI gör -> sıradaki iş.
// Aynı Flow oturumundaki işler sırayla yürür; run.py hesapları seri veya paralel açabilir.
// Prompt kutusu / ajan kapatma / ayar paneli yardımcıları bot/panellib.js içindedir (ensureAgentOff, applyVideoPanel ...).
// --- Resim: chatbox'a sürükle-bırak ------------------------------------------
const filledSlots = () =>
  Array.from(document.querySelectorAll("flow-ingredient-bar .frame-trigger")).filter((t) => !t.querySelector(".empty-chip")).length;
const attachCount = () =>
  document.querySelectorAll(`${VBOX} img:not(.prompt-warning-sphere-image), ${VBOX} video, ${VBOX} canvas`).length + filledSlots();

async function dropImage(job) {
  if (!job.image_path) {
    WARN("resim dosya yolu görevde yok; chatbox sürüklemesi yapılamıyor");
    return false;
  }
  let target = vBase();
  if (!target) {
    WARN("Flow chatbox sürükleme hedefi bulunamadı");
    return false;
  }
  const n0 = attachCount();
  let c = center(target);
  const data = { items: [], files: [job.image_path], dragOperationsMask: 1 };
  vLog(`dosya chatbox'a sürükleniyor: ${job.image_name} (${c.x}, ${c.y})`);
  const moved = await seq([
    { t: "cdp", method: "Input.dispatchDragEvent", params: { type: "dragEnter", x: c.x, y: c.y, data } },
    { t: "cdp", method: "Input.dispatchDragEvent", params: { type: "dragOver", x: c.x, y: c.y, data } },
    { t: "cdp", method: "Input.dispatchDragEvent", params: { type: "drop", x: c.x, y: c.y, data } },
  ], 35000);
  if (!moved) WARN("CDP sürükleme komutu başarısız oldu (yedek yönteme geçilecek):", job.image_name);
  let attached = moved ? await waitFor(() => attachCount() > n0, 8000) : null;
  if (!attached) {
    // Yedek: dosyayı yerel sunucudan alıp sayfada gerçek File ile drop olayı üret
    vLog("CDP sürüklemesi görseli eklemedi; yedek yöntem (File + drop olayı) deneniyor");
    target = await waitFor(vBase, 5000);
    if (!target) {
      WARN("yedek drop için görünür chatbox bulunamadı");
      dumpDropDebug(c, document.querySelector(VBOX) || target);
      return false;
    }
    c = center(target);
    vLog(`yedek drop hedefi güncellendi: (${c.x}, ${c.y})`);
    if (await dropImageSynthetic(job, c)) attached = await waitFor(() => attachCount() > n0, 20000);
  }
  if (!attached) {
    WARN("chatbox'a bırakıldı ancak görsel eklenmesi doğrulanamadı");
    dumpDropDebug(c, target);
  }
  return !!attached;
}

// Yedek yöntem: resim baytlarını sunucudan (/file) çek, DataTransfer içine File koy, drop olaylarını gönder.
async function dropImageSynthetic(job, c) {
  let file;
  try {
    const context = window.__FLOWBOT_CONTEXT__;
    if (!context?.account || !context?.run_id) {
      WARN("yedek drop için hesap/çalıştırma kimliği yok");
      return false;
    }
    const params = new URLSearchParams({
      p: job.image_path,
      account: context.account,
      run_id: context.run_id,
    });
    const resp = await fetch(`http://localhost:8765/file?${params}`, { cache: "no-store" });
    if (!resp.ok) { WARN("sunucudan resim alınamadı, HTTP", resp.status); return false; }
    const blob = await resp.blob();
    file = new File([blob], job.image_name, { type: blob.type || "image/jpeg", lastModified: Date.now() });
    vLog(`resim sunucudan alındı: ${file.name} (${Math.round(file.size / 1024)} KB, ${file.type})`);
  } catch (e) {
    WARN("sunucudan resim çekilemedi:", e);
    return false;
  }
  const dt = new DataTransfer();
  dt.items.add(file);
  const fireOn = (el, type) =>
    el.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, composed: true, dataTransfer: dt, clientX: c.x, clientY: c.y }));
  const hit = () => document.elementFromPoint(c.x, c.y) || vBase() || document.querySelector(VBOX);
  // 1) dragenter: Flow chatbox'ın üstüne bir drop-zone bindirir
  fireOn(hit(), "dragenter"); await sleep(400);
  // 2) hedef artık drop-zone: noktadaki elemanı yeniden bul, dragover + drop ona gönder
  const zone = hit();
  vLog("drop hedefi: " + zone.tagName.toLowerCase());
  fireOn(zone, "dragenter"); await sleep(150);
  fireOn(zone, "dragover"); await sleep(250);
  fireOn(zone, "drop"); await sleep(300);
  // 3) sürükleme modundan çık: drop-zone'un kapanması için dragleave/dragend
  const after = hit();
  fireOn(after, "dragleave");
  document.dispatchEvent(new DragEvent("dragend", { bubbles: true, cancelable: true, dataTransfer: dt }));
  return true;
}

// Sürükleme doğrulanamayınca durumu terminale yaz (dil/arayüz farklarını görmek için)
function dumpDropDebug(c, target) {
  try {
    const short = (el) => el ? `<${el.tagName.toLowerCase()} class="${String(el.className || "").slice(0, 80)}">` : "yok";
    const top = document.elementFromPoint(c.x, c.y);
    const chain = [];
    for (let e = top, i = 0; e && i < 6; e = e.parentElement, i++) chain.push(short(e));
    const box = document.querySelector(VBOX);
    const r = target.getBoundingClientRect();
    const kids = box ? Array.from(box.querySelectorAll("*")).slice(0, 60).map((e) => short(e) + (e.children.length ? "" : " " + textOf(e).replace(/\s+/g, " ").slice(0, 30))) : [];
    const overlayText = (document.querySelector(V_OVERLAY)?.innerText || "").replace(/\s+/g, " ").slice(0, 300);
    vLog(
      "DROP DEBUG\n" +
      `  lang=${document.documentElement.lang} pencere=${innerWidth}x${innerHeight} dpr=${devicePixelRatio}\n` +
      `  hedef rect=${Math.round(r.x)},${Math.round(r.y)} ${Math.round(r.width)}x${Math.round(r.height)} merkez=${c.x},${c.y}\n` +
      `  merkezdeki eleman zinciri: ${chain.join(" < ")}\n` +
      `  file input sayısı: ${document.querySelectorAll('input[type=file]').length}\n` +
      `  overlay metni: ${overlayText || "(boş)"}\n` +
      `  chatbox içeriği (ilk 60 öğe):\n    ` + kids.join("\n    "),
    );
  } catch (e) { WARN("dumpDropDebug hata:", e); }
}

// Yükleme bitti mi: küçük resim göründü + ilerleme göstergesi yok + oluştur butonu aktif
const genButton = () => {
  const b = document.querySelector(`${VBOX} flow-generate-icon-button button`);
  if (b) return b;
  return Array.from(document.querySelectorAll(`${VBOX} button`)).find((x) => /olu[sş]tur|create|generate/i.test((x.getAttribute("aria-label") || "") + " " + textOf(x)));
};
const uploadBusy = () =>
  Array.from(document.querySelectorAll(
    `${VBOX} mat-progress-spinner, ${VBOX} mat-spinner, ${VBOX} mat-progress-bar, ${VBOX} [role="progressbar"]`,
  )).some((el) => {
    const style = getComputedStyle(el);
    return el.getClientRects().length > 0 && style.visibility !== "hidden" && style.display !== "none";
  });

// --- Prompt ---------------------------------------------------------------
// Resim yüklendi mi: chatbox'ta en az 1 resim tam yüklenmiş (complete + naturalWidth) ve
// ilerleme/yükleniyor göstergesi yok; bu durum 2.5 sn kesintisiz sürmeli. Durum 3 sn'de bir terminale yazılır.
const ingredientText = () => textOf(document.querySelector(`${VBOX} flow-ingredient-bar`)).replace(/\s+/g, " ").trim();
const ingredientBusy = () => /%|upload|y[üu]kle|loading|processing/i.test(ingredientText());

async function waitImageUploaded(timeout = 90000) {
  const start = Date.now();
  let stableSince = 0;
  let lastLog = 0;
  while (Date.now() - start < timeout) {
    const imgs = Array.from(document.querySelectorAll(`${VBOX} img`));
    const loaded = imgs.length > 0 && imgs.every((i) => i.complete && i.naturalWidth > 0);
    const busy = uploadBusy() || ingredientBusy();
    if (Date.now() - lastLog > 3000) {
      vLog(`yükleme bekleniyor: resim=${imgs.length} yüklendi=${loaded} meşgul=${busy} slot="${ingredientText().slice(0, 40)}"`);
      lastLog = Date.now();
    }
    if (loaded && !busy) {
      if (!stableSince) stableSince = Date.now();
      if (Date.now() - stableSince >= 2500) return true;
    } else {
      stableSince = 0;
    }
    await sleep(500);
  }
  return false;
}
let vCharacters = [];
async function typePrompt(text) {
  const e = await waitFor(vEditor, 10000);
  if (!e) { WARN("prompt kutusu yok"); return false; }
  if (vCharacters.length && new RegExp(mentionPattern(vCharacters), "i").test(text)) {
    if ((await typeWithMentions(V_EDITOR_SEL, text, vCharacters)) < 0) return false;
    return textOf(vEditor()).replace(/\s+/g, "").length >= text.replace(/[\s@]+/g, "").length * 0.9;
  }
  await seq([{ t: "click", ...center(e) }, { t: "selectAll" }, { t: "key", key: "Backspace" }]);
  const dt = new DataTransfer();
  dt.setData("text/plain", text);
  e.focus();
  e.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
  await sleep(800);
  const need = text.replace(/\s+/g, "").length * 0.9;
  if (textOf(vEditor()).replace(/\s+/g, "").length >= need) return true;
  await seq([{ t: "click", ...center(vEditor()) }, { t: "selectAll" }, { t: "typeLines", v: text }], 120000);
  return textOf(vEditor()).replace(/\s+/g, "").length >= need;
}

// --- Üretim başladı mı ------------------------------------------------------
// Galerideki video/üretim kartları (yüklenen resim ve karakter kartları hariç)
const outputTiles = () =>
  Array.from(document.querySelectorAll("flow-tile-container")).filter(
    (t) => !t.querySelector("flow-image-tile, flow-character-tile"),
  );

async function clearPromptBox() {
  const isClean = () => (!vEditor() || !textOf(vEditor())) && attachCount() === 0;
  // Flow üretimden sonra kutuyu hemen değil, biraz gecikmeyle temizleyebilir: birkaç tur bekle/yeniden dene.
  for (let round = 0; round < 3; round++) {
    const e = vEditor();
    if (e && textOf(e)) await seq([{ t: "click", ...center(e) }, { t: "selectAll" }, { t: "key", key: "Backspace" }]);
    // kalan resim kartı varsa kaldır (Kaldır/Remove/Sil/Temizle/Clear düğmesi)
    for (let i = 0; i < 3 && attachCount() > 0; i++) {
      const rm = Array.from(document.querySelectorAll(`${VBOX} button`)).find((b) => /kald[ıi]r|remove|sil\b|delete|temizle|clear|close|kapat/i.test(b.getAttribute("aria-label") || ""));
      if (!rm) break;
      await trustedClick(rm);
      await sleep(600);
    }
    if (await waitFor(() => (isClean() ? true : null), 4000)) return true;
    vLog(`chatbox henüz temiz değil (tur ${round + 1}/3), yeniden denenecek`);
  }
  // Hâlâ temiz değil: neyin kaldığını terminale yaz
  try {
    const short = (el) => `<${el.tagName.toLowerCase()} class="${String(el.className || "").slice(0, 60)}" görünür=${visibleBox(el)}>`;
    const media = Array.from(document.querySelectorAll(`${VBOX} img, ${VBOX} video, ${VBOX} canvas`)).map(short);
    const slots = Array.from(document.querySelectorAll("flow-ingredient-bar .frame-trigger")).map((t) => short(t) + (t.querySelector(".empty-chip") ? " boş" : " DOLU"));
    vLog(
      "TEMİZLEME DEBUG\n" +
      `  editör metni: ${JSON.stringify(textOf(vEditor()).slice(0, 60))}\n` +
      `  attachCount=${attachCount()} filledSlots=${filledSlots()}\n` +
      `  medya öğeleri: ${media.join(" | ") || "yok"}\n` +
      `  slotlar: ${slots.join(" | ") || "yok"}`,
    );
  } catch (err) { WARN("temizleme debug hata:", err); }
  return false;
}

async function runVideoJob(job, idx, total, noGenerate = false) {
  vLog(`[${idx}/${total}] ${job.image_name} — prompt ${job.prompt.length} karakter`);
  if (!(await clearPromptBox())) {
    return { ok: false, error: "Önceki prompt veya görsel chatbox'tan temizlenemedi." };
  }

  const before = attachCount();
  if (!(await dropImage(job))) return { ok: false, error: "Görsel chatbox'a yüklenemedi." };
  // Resim gerçekten yüklenene (küçük resim görünür + yükleme göstergesi yok + birkaç sn sabit) kadar bekle; prompt ancak ondan sonra yazılır.
  const uploaded = await waitImageUploaded(90000);
  if (!uploaded) return { ok: false, error: "Görsel yüklemesi tamamlanmadı." };
  vLog("resim yüklendi, prompt yazılacak");
  await sleep(800);

  if (!(await typePrompt(job.prompt))) {
    return { ok: false, error: "Prompt chatbox'a yazılamadı veya doğrulanamadı." };
  }
  vLog("prompt yazıldı: " + textOf(vEditor()).length + " karakter");

  const btn = await waitFor(() => { const b = genButton(); return b && !b.disabled ? b : null; }, 30000);
  if (!btn) return { ok: false, error: "Oluştur butonu aktif olmadı." };

  if (noGenerate) {
    // Test modu: resim yüklendi, prompt yazıldı, Oluştur butonu aktif — ama BASILMAZ.
    vLog(`[${idx}/${total}] NO-GENERATE: prompt hazir, Oluştur butonu aktif (${textOf(btn).replace(/\s+/g, " ").slice(0, 30)}), basilmadi; video üretilmedi`);
    return { ok: true, generated: false };
  }

  const oldTiles = new Set(outputTiles());
  await trustedClick(btn);
  vLog("oluştur'a basıldı");

  // Üretim yalnızca arayüzde gözlenebilir bir başlangıç işareti varsa başarılı sayılır.
  // Buton/editör durumu yeterli değil (boş kutuda buton zaten pasif): galeride YENİ kart görülmeli.
  const tile = await waitFor(() => outputTiles().find((t) => !oldTiles.has(t)), 60000);
  if (!tile) {
    return { ok: false, error: "Oluştur'a basıldı ancak galeride yeni video kartı görülmedi." };
  }
  await sleep(5000); // hemen hata veren üretimi yakalamak için
  const tileText = textOf(tile).replace(/\s+/g, " ").slice(0, 150);
  vLog(`[${idx}/${total}] yeni kart metni: "${tileText}"`);
  if (/başarısız|oluşturulamadı|failed|couldn.t|error|hata/i.test(tileText)) {
    return { ok: false, error: `Flow üretim hatası: ${tileText}` };
  }
  vLog(`[${idx}/${total}] üretim başladı (galeride yeni kart)`);
  return { ok: true };
}

async function stageMain(task) {
  vCharacters = task?.characters || [];
  if (!task || !Array.isArray(task.jobs) || (task.jobs.length === 0 && !task.panel_only)) {
    return { ok: false, error: "Video görevi boş veya geçersiz." };
  }
  vLog(task.panel_only ? "video aşaması: SADECE PANEL AYARI (video üretilmeyecek)"
    : task.upload_only ? `video aşaması: SADECE PANEL + RESİM YÜKLEME (${task.jobs.length} resim; prompt yazılmayacak, video üretilmeyecek)`
    : `video aşaması: ${task.jobs.length} iş`);

  // Projeyi bul/oluştur; açılan sayfanın hedef proje olduğunu da doğrula.
  if (!/\/project\//.test(location.pathname)) {
    if (!(await ensureProject(task.project_name))) {
      return { ok: false, error: "Hedef proje bulunamadı veya oluşturulamadı." };
    }
    await sleep(2500);
  }
  const projectReady = await waitFor(
    () =>
      /\/project\//.test(location.pathname) &&
      currentTitle().includes(task.project_name),
    15000,
  );
  // Kayıtlı URL eskimişse (proje silinmiş vb.) bir kez ana sayfaya dönüp projeyi bul/oluştur.
  if (!projectReady && !sessionStorage.getItem("flowbotRetry")) {
    sessionStorage.setItem("flowbotRetry", "1");
    vLog("kayıtlı proje açılamadı, ana sayfadan aranacak");
    await sleep(500);
    location.assign("/");
    await new Promise(() => {}); // sayfa yenilenince bot baştan çalışır
  }
  if (!projectReady) {
    return { ok: false, error: `Açık proje ${task.project_name} olarak doğrulanamadı.` };
  }
  // 1) ÖNCE ajan modu kapanır (panel ve resim/prompt sadece normal kutuda çalışır)
  if (!(await ensureAgentOff())) {
    return { ok: false, error: `Ajan modu kapatılamadı veya normal prompt kutusu bulunamadı: ${location.href}` };
  }
  await sleep(1000);

  if (!(await applyVideoPanel({ ...task.ui, duration_seconds: task.duration_seconds, resolution: task.resolution, aspect: task.aspect }))) {
    return { ok: false, error: "Config'deki video ayarları uygulanamadı (panel)." };
  }

  if (task.panel_only) {
    vLog("panel ayarlandı ve kapatıldı; video üretilmedi (panel_only). Kontrol sende.");
    return { ok: true, started_jobs: 0, total_jobs: 0, panel_only: true };
  }

  if (task.upload_only) {
    // Panel ayarlandı; her işin resmini sırayla chatbox'a yükle. Prompt yok, Oluştur yok, kutu temizlenmez.
    if (!(await clearPromptBox())) vLog("UYARI: chatbox başlangıçta temiz değil, yine de yüklenecek");
    let uploaded = 0;
    const failed = [];
    for (let i = 0; i < task.jobs.length; i++) {
      const job = task.jobs[i];
      vLog(`[yükleme ${i + 1}/${task.jobs.length}] ${job.image_name}`);
      const attached = await dropImage(job);
      const done = attached && (await waitImageUploaded(90000));
      if (done) {
        uploaded++;
        vLog(`[yükleme ${i + 1}/${task.jobs.length}] ${job.image_name} yüklendi (chatbox öğe sayısı=${attachCount()})`);
      } else {
        failed.push(job.image_name);
        WARN(`[yükleme ${i + 1}/${task.jobs.length}] ${job.image_name} yüklenemedi`);
      }
      await sleep(800);
    }
    vLog(`RESİM YÜKLEME BİTTİ: ${uploaded}/${task.jobs.length} yüklendi, chatbox öğe sayısı=${attachCount()}, dolu slot=${filledSlots()}` + (failed.length ? ` | yüklenemeyen: ${failed.join(", ")}` : "") + " | video üretilmedi.");
    return {
      ok: failed.length === 0,
      upload_only: true,
      started_jobs: uploaded,
      total_jobs: task.jobs.length,
      error: failed.length ? `Yüklenemeyen resimler: ${failed.join(", ")}` : undefined,
    };
  }

  let ok = 0;
  for (let i = 0; i < task.jobs.length; i++) {
    const result = await runVideoJob(task.jobs[i], i + 1, task.jobs.length, !!task.no_generate);
    if (!result.ok) {
      WARN(`iş ${i + 1} başarısız: ${result.error}`);
      return {
        ok: false,
        started_jobs: ok,
        total_jobs: task.jobs.length,
        error: `İş ${i + 1}: ${result.error}`,
      };
    }
    ok++;
  }
  vLog(task.no_generate ? `BİTTİ (NO-GENERATE): ${ok}/${task.jobs.length} işte resim yüklendi + prompt yazıldı; Oluştur'a BASILMADI, video üretilmedi` : `bitti: ${ok}/${task.jobs.length} video başlatıldı -> sıradaki hesaba geçiliyor`);
  return { ok: true, started_jobs: ok, total_jobs: task.jobs.length, no_generate: !!task.no_generate };
}
