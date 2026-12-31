// Çalıştır (flowbot klasöründe): node --test test/ortak.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const HTML = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const KOD = fs.readFileSync(path.join(__dirname, "..", "ortak.js"), "utf8");
const RESIM = { ad: "kaplan", src: "data:image/png;base64,AAAA" };

// ortak.js'i sahte DOM ve sahte sunucuyla yükler.
function yukle({
  testYaniti = { ok: true, log: "ok" },
  durum = { hesaplar: [] },
  projeYaniti = { ok: true, not: "Kaydedildi" },
  baglanYaniti = { state: "Available" },
  hostname = "localhost",
} = {}) {
  const els = {};
  const istekler = [];
  const el = () => ({
    value: "",
    textContent: "",
    innerHTML: "",
    disabled: false,
    hidden: false,
    onclick: null,
    dataset: {},
    classList: { toggle() {} },
  });
  const dom = (id) => (els[id] ||= el());

  const ctx = vm.createContext({
    document: {
      getElementById: dom,
      querySelectorAll: () => [],
      body: { dataset: {} },
    },
    location: { hostname, hash: "" },
    localStorage: {
      _d: {},
      getItem(k) { return this._d[k] ?? null; },
      setItem(k, v) { this._d[k] = String(v); },
    },
    addEventListener() {},
    setTimeout: (f) => queueMicrotask(f), // beklemeler anında geçer
    fetch: async (url, opts = {}) => {
      istekler.push({ url, opts });
      let data = durum;
      if (url.endsWith("/api/test")) data = testYaniti;
      else if (url.endsWith("/api/proje")) data = projeYaniti;
      else if (url.endsWith("/api/baglan")) data = baglanYaniti;
      return {
        ok: true,
        status: 200,
        json: async () => data,
      };
    },
  });
  vm.runInContext(KOD, ctx);
  return { ctx, els, dom, istekler };
}

test("index.html zorunlu ID'leri barındırır ve eski gh alanını içermez", () => {
  const zorunluIdler = [
    "url", "key", "apiurl", "proje-adi", "proje-kaydet",
    "baglan", "baglanti", "test-gmail", "test-proje-ilk",
    "test-proje-tumu", "sonuc", "log", "resimler",
  ];
  for (const id of zorunluIdler) {
    assert.ok(HTML.includes(`id="${id}"`), `index.html içinde id="${id}" eksik`);
  }
  assert.ok(!HTML.includes('id="gh"'), 'index.html içinde kaldırılmış id="gh" bulunmamalı');
});

test("#proje-kaydet boş ismi reddeder ve dolu ismi /api/proje ucuna gönderir", async () => {
  const { dom, istekler } = yukle();

  dom("proje-adi").value = "   ";
  await dom("proje-kaydet").onclick();
  assert.match(dom("sonuc").textContent, /HATA/);
  assert.equal(istekler.filter((x) => x.url.endsWith("/api/proje")).length, 0);

  dom("proje-adi").value = "antik mısır";
  await dom("proje-kaydet").onclick();
  const post = istekler.find((x) => x.url.endsWith("/api/proje"));
  assert.ok(post, "/api/proje isteği atılmalı");
  assert.equal(JSON.parse(post.opts.body).ad, "antik mısır");
  assert.match(dom("sonuc").textContent, /Kaydedildi \(antik mısır\)/);
});

test("#baglan Worker üzerinden uyandırır ve durumu günceller", async () => {
  const { dom, istekler } = yukle({
    hostname: "sezerdogru.github.io",
    baglanYaniti: { state: "Available" },
    durum: { proje_adi: "antik mısır", hesaplar: [{ ad: "Sezer", aktif: true }] },
  });
  dom("url").value = "https://worker.test";
  dom("apiurl").value = "https://api.test";

  await dom("baglan").onclick();
  for (let i = 0; i < 5; i++) await new Promise((r) => queueMicrotask(r));
  assert.ok(istekler.some((x) => x.url === "https://worker.test/api/baglan"));
  assert.equal(dom("baglanti").textContent, "Makine açık.");
  assert.equal(dom("proje-adi").value, "antik mısır");
  assert.equal(dom("test-proje-ilk").textContent, "İlk Hesap (Sezer)");
});

test("#test-gmail, #test-proje-ilk ve #test-proje-tumu butonları doğru gövdeyle çalışır", async () => {
  const { dom, istekler } = yukle({
    testYaniti: { ok: true, log: "tamam" },
    durum: { hesaplar: [{ ad: "kaplan", aktif: true }] },
  });
  await Promise.resolve(); // ilkHesabiGuncelle tamamlansın

  await dom("test-gmail").onclick();
  const gmailIstek = istekler.find((x) => x.url.endsWith("/api/test"));
  assert.deepEqual(JSON.parse(gmailIstek.opts.body), { tur: "gmail" });

  istekler.length = 0;
  await dom("test-proje-ilk").onclick();
  const ilkIstek = istekler.find((x) => x.url.endsWith("/api/test"));
  assert.deepEqual(JSON.parse(ilkIstek.opts.body), { tur: "proje", hesap: "kaplan" });

  istekler.length = 0;
  await dom("test-proje-tumu").onclick();
  const tumuIstek = istekler.find((x) => x.url.endsWith("/api/test"));
  assert.deepEqual(JSON.parse(tumuIstek.opts.body), { tur: "proje" });
});

for (const [ok, beklenen] of [[true, "PASS"], [false, "FAIL"]]) {
  test(`${beklenen} yanıtında log ve resimler gösterilir`, async () => {
    const { ctx, els } = yukle({ testYaniti: { ok, log: "gmail log", resimler: [RESIM] } });
    await ctx.testCalistir({ tur: "gmail" }, "Gmail");
    assert.match(els.sonuc.textContent, new RegExp(beklenen));
    assert.equal(els.log.textContent, "gmail log");
    assert.ok(els.resimler.innerHTML.includes(`<img src="${RESIM.src}"`));
  });
}

test("hesap adı HTML olarak çalışmaz", () => {
  const { ctx, els } = yukle();
  ctx.resimleriCiz([{ ad: "<b>x</b>", src: RESIM.src }]);
  assert.ok(!els.resimler.innerHTML.includes("<b>"));
});

const isDurumu = (durum, ok) => ({
  hesaplar: [],
  genel: { calisan_islem: { durum, ok, log: "is logu" } },
});

for (const [ok, beklenen] of [[true, "PASS"], [false, "FAIL"]]) {
  test(`biten proje işi ${beklenen} gösterir`, async () => {
    const { ctx, els } = yukle({
      testYaniti: { ok: true, arka_plan: true },
      durum: isDurumu("bitti", ok),
    });
    await ctx.testCalistir({ tur: "proje" }, "Proje");
    assert.match(els.sonuc.textContent, new RegExp(beklenen));
    assert.equal(els.log.textContent, "is logu");
  });
}

test("bitmeyen proje işi PASS sayılmaz", async () => {
  const { ctx, els } = yukle({
    testYaniti: { ok: true, arka_plan: true },
    durum: isDurumu("calisiyor", true),
  });
  await ctx.testCalistir({ tur: "proje" }, "Proje");
  assert.match(els.sonuc.textContent, /FAIL/);
  assert.match(els.log.textContent, /bitmedi/);
});
