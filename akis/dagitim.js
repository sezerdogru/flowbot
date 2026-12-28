// Gercek dagitim: secim + onizleme. Bot tarafi henuz bagli degil.
// Hesap adlari ve varsayilan adet config.py'den (ACCOUNTS, VIDEO_JOBS_PER_ACCOUNT).
const HESAPLAR = ["Sezer", "kaplan", "kvedit", "harfrakamnoktalama1", "hun91",
  "hun16", "slifegif", "hun9136", "harf2"];

$("hesap-listesi").append(...HESAPLAR.map((ad) => {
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
}));

$("genel-adet").oninput = (e) => {
  if (!e.target.value) return;
  $("hesap-listesi").querySelectorAll("input[type=number]")
    .forEach((x) => (x.value = e.target.value));
};

$("dagit-hesap").onclick = () => {
  const hesaplar = [...$("hesap-listesi").children].map((li) => {
    const [secim, adet] = li.querySelectorAll("input");
    return { ad: secim.value, adet: adet.value, secili: secim.checked };
  });
  const sonuc = paylastir($("baslangic").value, hesaplar);
  if (!sonuc) {
    $("dagitim-sonuc").textContent = "Başlangıç videosunu gir.";
    return;
  }
  if (!sonuc.satirlar.length) {
    $("dagitim-sonuc").textContent = "En az bir hesap seç.";
    return;
  }
  // Sıradaki video yalnızca Dağıt'a basınca ilerler ve bu tarayıcıda saklanır.
  localStorage.setItem("siradakiVideo", sonuc.siradaki);
  $("baslangic").value = sonuc.siradaki;
  $("dagitim-sonuc").textContent =
    `Önizleme (bota henüz gönderilmiyor)\n${sonuc.satirlar.join("\n")}\nSıradaki video: ${sonuc.siradaki}`;
};

$("baslangic").value = localStorage.getItem("siradakiVideo") || "";

$("dagit").onclick = () => (location.hash = "#hesaplar");
