// Çalıştır (flowbot klasöründe): node --test test/ortak.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const KOD = fs.readFileSync(path.join(__dirname, "..", "ortak.js"), "utf8");
const RESIM = { ad: "kaplan", src: "data:image/png;base64,AAAA" };

// ortak.js'i sahte DOM ve sahte sunucuyla yükler.
function yukle(testYaniti, durum = { hesaplar: [] }) {
  const els = {};
  const el = () => ({
    value: "",
    textContent: "",
    innerHTML: "",
    dataset: {},
    classList: { toggle() {} },
  });
  const ctx = vm.createContext({
    document: {
      getElementById: (id) => (els[id] ||= el()),
      querySelectorAll: () => [],
      body: { dataset: {} },
    },
    location: { hostname: "localhost", hash: "" },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener() {},
    setTimeout: (f) => queueMicrotask(f), // beklemeler anında geçer
    fetch: async (url) => ({
      ok: true,
      status: 200,
      json: async () => (url.endsWith("/api/test") ? testYaniti : durum),
    }),
  });
  vm.runInContext(KOD, ctx);
  return { ctx, els };
}

for (const [ok, beklenen] of [[true, "PASS"], [false, "FAIL"]]) {
  test(`${beklenen} yanıtında log ve resimler gösterilir`, async () => {
    const { ctx, els } = yukle({ ok, log: "gmail log", resimler: [RESIM] });
    await ctx.testCalistir({ tur: "gmail" }, "Gmail");
    assert.match(els.sonuc.textContent, new RegExp(beklenen));
    assert.equal(els.log.textContent, "gmail log");
    assert.ok(els.resimler.innerHTML.includes(`<img src="${RESIM.src}"`));
  });
}

test("hesap adı HTML olarak çalışmaz", () => {
  const { ctx, els } = yukle({});
  ctx.resimleriCiz([{ ad: "<b>x</b>", src: RESIM.src }]);
  assert.ok(!els.resimler.innerHTML.includes("<b>"));
});

const isDurumu = (durum, ok) => ({
  hesaplar: [],
  genel: { calisan_islem: { durum, ok, log: "is logu" } },
});

for (const [ok, beklenen] of [[true, "PASS"], [false, "FAIL"]]) {
  test(`biten proje işi ${beklenen} gösterir`, async () => {
    const { ctx, els } = yukle({ ok: true, arka_plan: true }, isDurumu("bitti", ok));
    await ctx.testCalistir({ tur: "proje" }, "Proje");
    assert.match(els.sonuc.textContent, new RegExp(beklenen));
    assert.equal(els.log.textContent, "is logu");
  });
}

test("bitmeyen proje işi PASS sayılmaz", async () => {
  const { ctx, els } = yukle({ ok: true, arka_plan: true }, isDurumu("calisiyor", true));
  await ctx.testCalistir({ tur: "proje" }, "Proje");
  assert.match(els.sonuc.textContent, /FAIL/);
  assert.match(els.log.textContent, /bitmedi/);
});
