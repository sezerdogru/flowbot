// Saf hesap (DOM, localStorage, ağ yok): gerçek dağıtım, sahte test ve unit testler kullanır.
// hesaplar: [{ ad, adet, secili }] -> { satirlar, siradaki, dagitim }; başlangıç geçersizse null.
function paylastir(baslangic, hesaplar) {
  let no = Number(baslangic);
  if (!Number.isInteger(no) || no < 1) return null;
  const satirlar = [];
  const dagitim = {};
  for (const { ad, adet, secili = true } of hesaplar) {
    const n = Math.floor(Number(adet));
    if (!secili || !(n >= 1)) continue;
    satirlar.push(`${ad}: ${n === 1 ? no : no + "–" + (no + n - 1)}`);
    dagitim[ad] = Array.from({ length: n }, (_, i) => no + i);
    no += n;
  }
  return { satirlar, siradaki: no, dagitim };
}

if (typeof module !== "undefined") module.exports = { paylastir };
