// Saf hesap (DOM, localStorage, ağ yok): gerçek dağıtım, sahte test ve unit testler kullanır.
// hesaplar: [{ ad, adet, secili }] -> { satirlar, siradaki }; başlangıç geçersizse null.
function paylastir(baslangic, hesaplar) {
  let no = Number(baslangic);
  if (!Number.isInteger(no) || no < 1) return null;
  const satirlar = [];
  for (const { ad, adet, secili = true } of hesaplar) {
    const n = Math.floor(Number(adet));
    if (!secili || !(n >= 1)) continue;
    satirlar.push(`${ad}: ${n === 1 ? no : no + "–" + (no + n - 1)}`);
    no += n;
  }
  return { satirlar, siradaki: no };
}

if (typeof module !== "undefined") module.exports = { paylastir };
