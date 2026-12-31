// Dağıtım ekranı: Hesaplar menüsünde kullanılır.
// Hesap adları motordan (config.py ACCOUNTS) gelir.

// kap: bileşenin çizileceği eleman. sonuclandir(sonuc, hata): Dağıt'a basınca çağrılır.
function dagitimBileseni(kap, sonuclandir) {
  kap.innerHTML = `
    <div class="neon mb-6 p-5 [--n:#a78bfa]">
      <div class="flex flex-wrap items-end gap-3">
        <label class="flex flex-col gap-1 text-sm">Başlangıç videosu<input type="number" min="1" class="baslangic alan w-40 text-base" /></label>
        <label class="flex flex-col gap-1 text-sm">Kişi başı adet<input type="number" min="1" value="2" class="genel-adet alan w-32 text-base" /></label>
        <button class="dagit-btn btn mt-4 border-fuchsia-400 bg-fuchsia-500 shadow-[0_0_20px_#d946ef]">Dağıt</button>
      </div>
      <p role="status" class="durum mt-3 font-mono text-sm text-lime-200 empty:hidden"></p>
    </div>
    <ul class="liste grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(240px,1fr))] sm:gap-5"></ul>`;

  const bul = (s) => kap.querySelector(s);
  const liste = bul(".liste");

  const ciz = (adlar) =>
    liste.replaceChildren(
      ...adlar.map((ad) => {
        const li = document.createElement("li");
        li.className = "hesap";
        li.innerHTML = `
      <label class="flex cursor-pointer items-center gap-3 font-semibold">
        <input type="checkbox" checked value="${ad}" class="h-5 w-5 flex-none accent-fuchsia-500" />
        <span class="min-w-0 truncate" title="${ad}">${ad}</span>
      </label>
      <input type="number" min="1" value="2" aria-label="${ad} video adedi" class="alan w-full min-w-0 disabled:opacity-40" />`;
        const [secim, adet] = li.querySelectorAll("input");
        secim.onchange = () => (adet.disabled = !secim.checked);
        return li;
      }),
    );

  bul(".genel-adet").oninput = (e) => {
    if (!e.target.value) return;
    liste
      .querySelectorAll("input[type=number]")
      .forEach((x) => (x.value = e.target.value));
  };

  bul(".dagit-btn").onclick = () => {
    const hesaplar = [...liste.children].map((li) => {
      const [secim, adet] = li.querySelectorAll("input");
      return { ad: secim.value, adet: adet.value, secili: secim.checked };
    });
    const sonuc = paylastir(bul(".baslangic").value, hesaplar);
    const hata = !sonuc
      ? "Başlangıç videosunu gir."
      : !sonuc.satirlar.length
        ? "En az bir hesap seç."
        : "";
    bul(".durum").textContent = "";
    sonuclandir(sonuc, hata);
  };

  // Hesaplar ve sıradaki numara motordan okunur; okunamazsa mesaj gösterilir.
  const yenile = async () => {
    try {
      const durum = await motor("durum");
      const adlar = durum.hesaplar.filter((h) => h.aktif).map((h) => h.ad);
      const eski = [...liste.querySelectorAll("input[type=checkbox]")].map(
        (x) => x.value,
      );
      if (adlar.join() !== eski.join()) ciz(adlar); // aynıysa seçimler korunur
      const d = durum.dagitim;
      if (d.hata) throw new Error(d.hata);
      bul(".baslangic").value = d.siradaki || "";
    } catch (e) {
      bul(".durum").textContent = e.message;
    }
  };
  yenile();

  return {
    yenile,
    kaydet: (veri) => motor("dagitim-kaydet", veri),
    durum: (metin) => (bul(".durum").textContent = metin),
  };
}

const dagitimMetni = (sonuc) =>
  [...sonuc.satirlar, "Sıradaki video: " + sonuc.siradaki].join("\n");
