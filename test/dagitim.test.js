// Çalıştır (flowbot klasöründe): node --test test/dagitim.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const { paylastir } = require("../akis/dagitim-hesap.js");

const h = (ad, adet, secili) => ({ ad, adet, secili });

test("videoları sırayla paylaştırır", () => {
  assert.deepEqual(paylastir(1, [h("a", 2), h("b", 2)]), {
    satirlar: ["a: 1–2", "b: 3–4"],
    siradaki: 5,
    dagitim: { a: [1, 2], b: [3, 4] },
  });
});

test("tek video aralık olarak yazılmaz; metin girdiler çalışır", () => {
  assert.deepEqual(paylastir("19", [h("a", "1")]), { satirlar: ["a: 19"], siradaki: 20, dagitim: { a: [19] } });
});

test("seçili olmayan ve geçersiz adetli hesaplar numara harcamaz", () => {
  const liste = [h("a", 2, false), h("b", 0), h("c", ""), h("d", -3), h("e", "x"), h("f", 1)];
  assert.deepEqual(paylastir(5, liste), { satirlar: ["f: 5"], siradaki: 6, dagitim: { f: [5] } });
});

test("ondalık adet aşağı yuvarlanır", () => {
  assert.equal(paylastir(1, [h("a", 2.9)]).siradaki, 3);
});

test("hesap yoksa numara ilerlemez", () => {
  assert.deepEqual(paylastir(7, []), { satirlar: [], siradaki: 7, dagitim: {} });
});

test("geçersiz başlangıç null döner", () => {
  for (const b of ["", 0, -1, 1.5, "abc"]) assert.equal(paylastir(b, [h("a", 1)]), null);
});
