// ORTAK: projeyi bul/oluştur, URL'sini sunucuya bildir. Tüm aşamalara eklenir (video aşaması da kullanır).
// Adımlar DevTools Recorder kaydıyla aynı: Yeni proje -> başlığa tıkla/çift tıkla/tıkla -> yaz -> Enter
const TITLE_SEL = "div.header-left-container input";
const currentTitle = () => {
  const i = document.querySelector(TITLE_SEL);
  return i ? i.value : textOf(document.querySelector("div.header-left-container"));
};

async function reportProject(name) {
  const ok = await waitFor(() => /\/project\//.test(location.pathname), 15000);
  if (!ok) { WARN("proje URL'si alınamadı"); return; }
  post("/report", { name, url: location.href });
  LOG("proje URL'si bildirildi:", location.href);
  await sleep(500);
  return true;
}

// --- Mevcut projeyi bulma (liste tembel yüklenebilir: kaydırarak tüm kartları yükle) ---
const normName = (s) => (s || "").replace(/\s+/g, " ").trim().toLowerCase();
// Yeni arayüz (DevTools kaydı): flow.google.com ana sayfası -> "Projeler" sekmesi (#flow-home-page-N-tab-projects)
// -> panel (#flow-home-page-N-panel-projects > flow-projects-grid) -> ilk hücre "Yeni proje" butonu.
// N değişebilir, o yüzden id önek/sonek ile aranır. Eski arayüz (flow-projects-page) yedek olarak desteklenir.
const TAB_SEL = '[id^="flow-home-page-"][id$="-tab-projects"]';
const PANEL_SEL = '[id^="flow-home-page-"][id$="-panel-projects"]';
const projectsRoot = () =>
  document.querySelector(PANEL_SEL) || document.querySelector("flow-projects-grid") || document.querySelector("flow-projects-page");
const projectCards = () => {
  const root = projectsRoot() || document;
  const cards = Array.from(root.querySelectorAll("flow-project-card"));
  if (cards.length) return cards;
  // Kart etiketi değiştiyse: /project/ bağlantılarını kart say
  return Array.from(root.querySelectorAll('a[href*="/project/"]'));
};
const cardLines = (c) => c.innerText.split("\n").map(normName).filter(Boolean);
const findExistingCard = (targetName) => {
  const want = normName(targetName);
  return projectCards().find((c) => cardLines(c).some((l) => l === want)) || null;
};

function scrollableEls() {
  const root = projectsRoot();
  const els = [document.scrollingElement || document.documentElement, document.body];
  for (let el = root; el; el = el.parentElement) els.push(el);
  if (root) root.querySelectorAll("*").forEach((e) => els.push(e));
  return els.filter((e) => e && e.scrollHeight > e.clientHeight + 20);
}

async function loadUntilFound(targetName) {
  // Kart sayısı oturana kadar bekle (ilk yükleme yavaş olabilir)
  let last = -1, stable = 0;
  for (let i = 0; i < 40 && stable < 3; i++) {
    if (findExistingCard(targetName)) return;
    const n = projectCards().length;
    stable = n === last ? stable + 1 : 0;
    last = n;
    scrollableEls().forEach((e) => { e.scrollTop = e.scrollHeight; });
    window.scrollTo(0, document.body.scrollHeight);
    const more = findByText(`${PANEL_SEL} button, flow-projects-page button`, /daha fazla|load more|show more|tümünü göster|view all/i);
    if (more) forceClick(more);
    await sleep(i < 8 && n === 0 ? 1000 : 700);
  }
}

async function ensureProject(targetName) {
  targetName = (targetName || "").trim();
  if (!targetName) { WARN("proje adı yok"); return false; }
  LOG("hedef proje:", targetName);

  // 0) Yeni arayüz: ana sayfada "Projeler" sekmesine geç (kayıt: #flow-home-page-0-tab-projects)
  if (!/\/project\//.test(location.pathname)) {
    const tab = (await waitForSelector(TAB_SEL, 20000)) || findByText("button, [role=tab]", /^\s*(projeler|projects)\s*$/i);
    if (tab) {
      LOG("Projeler sekmesine tıklanıyor");
      await seq([{ t: "click", ...center(tab) }]);
      if (!(await waitFor(() => { const p = document.querySelector(PANEL_SEL); return !!p && p.getBoundingClientRect().height > 20; }, 8000))) {
        WARN("gerçek tıklama paneli açmadı, sentetik tıklama deneniyor");
        forceClick(tab);
      }
    } else {
      WARN("Projeler sekmesi bulunamadı (eski arayüz olabilir)");
    }
  }

  const projectsPage = await waitForSelector(`${PANEL_SEL}, flow-projects-grid, flow-projects-page`, 30000);
  if (!projectsPage) { WARN("proje listesi bulunamadı (panel/flow-projects-grid/flow-projects-page yok)"); return false; }
  await sleep(1200);

  // 1) Proje zaten var mı? (ad eşleşmesi: boşluk/büyük-küçük harf duyarsız; liste kaydırılarak tamamen yüklenir)
  await loadUntilFound(targetName);
  const cards = projectCards();
  const found = findExistingCard(targetName);
  LOG(`kart sayısı: ${cards.length}, eşleşen: ${found ? 1 : 0}`);
  if (!found) {
    LOG("kart başlıkları:", cards.slice(0, 40).map((c) => cardLines(c)[0] || "?").join(" | "));
  }
  if (found) {
    LOG("proje bulundu, açılıyor");
    const inProject = () =>
      !!document.querySelector("flow-project-page") || /\/project\//.test(location.pathname);
    found.scrollIntoView({ block: "center" });
    await sleep(400);
    const candidates = [found.querySelector("a"), found].filter(Boolean);
    for (const el of candidates) {
      const r = el.getBoundingClientRect();
      if (r.width < 5 || r.height < 5) continue;
      await seq([{ t: "click", ...center(el) }]);
      if (await waitFor(inProject, 6000)) { LOG("proje açıldı"); return await reportProject(targetName); }
    }
    WARN("gerçek tıklama projeyi açmadı, sentetik tıklama deneniyor");
    forceClick(found.querySelector("a") || found);
    if (await waitFor(inProject, 6000)) { LOG("proje açıldı (sentetik)"); return await reportProject(targetName); }
    WARN("proje AÇILAMADI. URL:", location.href);
    return false;  // var olan projeyi açamadıysak yenisini OLUŞTURMA
  }

  // 2) Yeni proje butonu (kayıt: aria "Yeni proje", #...-panel-projects > flow-projects-grid > div > div[1] > button)
  const newBtn =
    document.querySelector(`${PANEL_SEL} flow-projects-grid > div > div:nth-of-type(1) > button`) ||
    document.querySelector('button[aria-label="Yeni proje"], button[aria-label="New project"]') ||
    findByText(`${PANEL_SEL} button, flow-projects-grid button`, /yeni proje|new project/i) ||
    document.querySelector("flow-projects-page > button") ||
    findByText("flow-projects-page button", /yeni proje|new project/i);
  if (!newBtn) { WARN("Yeni proje butonu bulunamadı"); return false; }

  LOG("proje yok, oluşturuluyor");
  await seq([{ t: "click", ...center(newBtn) }]);
  let titleInput = await waitForSelector(TITLE_SEL, 12000);
  if (!titleInput) {
    WARN("gerçek tıklama sonuç vermedi, sentetik tıklama deneniyor");
    forceClick(newBtn);
    titleInput = await waitForSelector(TITLE_SEL, 15000);
  }
  if (!titleInput) { WARN("başlık input'u çıkmadı"); return false; }
  await sleep(1000);

  // 3) Kayıttaki sıra: tıkla, çift tıkla, tıkla, yaz, Enter
  const c = center(titleInput);
  await seq([
    { t: "click", ...c },
    { t: "dbl", ...c },
    { t: "click", ...c },
    { t: "selectAll" },
    { t: "text", v: targetName },
    { t: "wait", ms: 300 },
    { t: "key", key: "Enter" },
  ]);
  await sleep(1500);

  const now = currentTitle();
  if (now.includes(targetName)) LOG("isim değişti:", now);
  else WARN("isim DEĞİŞMEDİ. Şu anki başlık:", now);
  return await reportProject(targetName);
}
