const $ = (id) => document.getElementById(id);
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
// Flow motoru: localhost'ta aynı sunucu, GitHub Pages'te Codespace API'si.
const YEREL = ["localhost", "127.0.0.1"].includes(location.hostname);
$("url").value = localStorage.getItem("workerUrl") || "";
$("key").value = localStorage.getItem("panelKey") || "";

function sekme() {
  const h = location.hash.slice(1);
  // Test sekmesi Codespace bağlantısını sınar; yerelde yoktur.
  const s = ["akis", "test", "hesaplar"].includes(h) ? h : "test";
  document.body.dataset.mod = s;
  $("rozet").classList.toggle("hidden", s !== "test");
  document
    .querySelectorAll("main > section")
    .forEach((x) => x.classList.toggle("hidden", x.id !== s));
  document
    .querySelectorAll(".tab")
    .forEach((x) => x.classList.toggle("on", x.hash === "#" + s));
}
addEventListener("hashchange", sekme);
sekme();

const api = (yol, method = "GET") => {
  localStorage.setItem("panelKey", $("key").value.trim());
  return fetch($("url").value.trim().replace(/\/+$/, "") + yol, {
    method,
    cache: "no-store",
    headers: { "X-Panel-Key": $("key").value.trim() },
  });
};

$("apiurl").value = localStorage.getItem("apiUrl") || "";
// Yerelde hiçbir yere bağlanılmaz: uzak bağlantı alanları gizlenir.
if (YEREL) {
  ["url", "key", "apiurl", "kapat", "baglan", "baglanti"].forEach(
    (id) => ($(id).hidden = true),
  );
}

async function motor(yol, govde) {
  let kok = "";
  const headers = { "X-Panel": "1", "Content-Type": "application/json" };
  if (!YEREL) {
    kok = $("apiurl").value.trim().replace(/\/+$/, "");
    if (!kok) throw new Error("Codespace API adresini gir.");
    localStorage.setItem("apiUrl", kok);
    localStorage.setItem("panelKey", $("key").value.trim());
    headers["X-Panel-Key"] = $("key").value.trim();
  }
  const res = await fetch(kok + "/api/" + yol, {
    method: govde ? "POST" : "GET",
    cache: "no-store",
    headers,
    body: govde && JSON.stringify(govde),
  });
  const r = await res.json().catch(() => ({}));
  if (!res.ok || r.ok === false) {
    const hata = new Error(
      []
        .concat(r.hata || r.hatalar || "Sunucu hatası (" + res.status + ")")
        .join(" | "),
    );
    hata.yanit = r; // FAIL olsa da log ve resimler gösterilsin
    throw hata;
  }
  return r;
}

$("baglan").onclick = async () => {
  localStorage.setItem("workerUrl", $("url").value.trim());
  $("baglan").disabled = true;
  try {
    for (let i = 0; i < 30; i++) {
      const res = await api("/api/baglan", "POST");
      if (!res.ok) throw new Error("Bağlanılamadı (" + res.status + ")");
      const { state } = await res.json();
      if (state === "Available") {
        $("baglanti").textContent = "Makine açık.";
        ilkHesabiGuncelle();
        return;
      }
      $("baglanti").textContent = "Makine uyandırılıyor: " + state;
      await bekle(5000);
    }
    throw new Error("Makine zamanında açılmadı, tekrar dene.");
  } catch (e) {
    $("baglanti").textContent = e.message;
  } finally {
    $("baglan").disabled = false;
  }
};

if ($("kapat")) {
  $("kapat").onclick = async () => {
    if (!confirm("Codespace makinesi kapatılsın mı?")) return;
    $("kapat").disabled = true;
    $("baglanti").textContent = "Makine kapatılıyor...";
    try {
      const r = await motor("kapat", {});
      $("baglanti").textContent = r.not || "Makine kapatıldı.";
    } catch (e) {
      $("baglanti").textContent = "Kapatma hatası: " + e.message;
    } finally {
      $("kapat").disabled = false;
    }
  };
}

let ilkAktifHesap = "";

async function ilkHesabiGuncelle() {
  try {
    const d = await motor("durum");
    if ($("baglanti")) {
      const siradaki = d.dagitim?.siradaki
        ? ` · Sıradaki video: ${d.dagitim.siradaki}`
        : "";
      $("baglanti").textContent = `${d.makine || "Makine açık."}${siradaki}`;
    }
    if (d.proje_adi && $("proje-adi") && !$("proje-adi").value)
      $("proje-adi").value = d.proje_adi;
    const ilk = (d.hesaplar || []).find((h) => h.aktif);
    if (ilk) {
      ilkAktifHesap = ilk.ad;
      if ($("test-proje-ilk"))
        $("test-proje-ilk").textContent = `İlk Hesap (${ilk.ad})`;
    }
  } catch (e) {
    if ($("baglanti") && $("apiurl").value.trim()) {
      $("baglanti").textContent =
        "Makine kapalı veya erişilemiyor (" + e.message + ")";
    }
  }
}
if (YEREL || $("apiurl").value.trim()) ilkHesabiGuncelle();

const TEST_BUTONLARI = ["test-gmail", "test-proje-ilk", "test-proje-tumu"];

function resimleriCiz(resimler) {
  const kap = $("resimler");
  if (!kap || !resimler?.length) return;
  const kacis = (s) =>
    String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  kap.innerHTML = resimler
    .map(
      ({
        ad,
        src,
      }) => `<figure class="rounded-2xl border border-lime-300/40 p-2">
        <img src="${kacis(src)}" alt="${kacis(ad)} ekran görüntüsü" class="w-full rounded-xl" />
        <figcaption class="mt-2 text-center text-sm">${kacis(ad)}</figcaption>
      </figure>`,
    )
    .join("");
}

async function testCalistir(govde, baslik, projeKaydet = false) {
  TEST_BUTONLARI.forEach((id) => {
    if ($(id)) $(id).disabled = true;
  });
  $("sonuc").textContent = `${baslik} çalışıyor...`;
  $("log").textContent = "İşlem başlatıldı, lütfen bekleyin...";
  if ($("resimler")) $("resimler").innerHTML = "";
  try {
    if (projeKaydet) {
      const ad = $("proje-adi").value.trim();
      if (ad) await motor("proje", { ad });
    }
    const r = await motor("test", govde);
    resimleriCiz(r.resimler);
    if (r.arka_plan) {
      for (let i = 0; i < 60; i++) {
        await bekle(3000);
        const d = await motor("durum");
        const islem = d.genel?.calisan_islem || {};
        const hedefListe = govde.hesap
          ? (d.hesaplar || []).filter((h) => h.ad === govde.hesap)
          : (d.hesaplar || []).filter((h) => h.aktif);
        const aktif = hedefListe;
        const hazir = aktif.filter((h) => h.proje).length;
        $("log").textContent =
          `${d.proje_adi}: ${hazir}/${aktif.length} hesap tamamlandı (${islem.durum || "çalışıyor"})...`;
        if (islem.durum !== "calisiyor") {
          $("sonuc").textContent = islem.ok
            ? `${baslik}: BAŞARILI (PASS)`
            : `${baslik}: HATA (FAIL)`;
          $("log").textContent = islem.log || $("log").textContent;
          TEST_BUTONLARI.forEach((id) => {
            if ($(id)) $(id).disabled = false;
          });
          return;
        }
      }
      throw new Error("3 dakikada bitmedi; işlem hâlâ sürüyor olabilir.");
    }
    $("sonuc").textContent = `${baslik}: BAŞARILI (PASS)`;
    $("log").textContent = r.log || JSON.stringify(r, null, 2);
  } catch (e) {
    $("sonuc").textContent = `${baslik}: HATA (FAIL)`;
    $("log").textContent = e.yanit?.log || e.message;
    resimleriCiz(e.yanit?.resimler);
  } finally {
    TEST_BUTONLARI.forEach((id) => {
      if ($(id)) $(id).disabled = false;
    });
  }
}

if ($("test-gmail")) {
  $("test-gmail").onclick = () =>
    testCalistir({ tur: "gmail" }, "Gmail / Profil Testi");
}

if ($("test-proje-ilk")) {
  $("test-proje-ilk").onclick = async () => {
    if (!ilkAktifHesap) await ilkHesabiGuncelle();
    if (!ilkAktifHesap) {
      $("sonuc").textContent = "HATA: Aktif hesap bulunamadı.";
      return;
    }
    testCalistir(
      { tur: "proje", hesap: ilkAktifHesap },
      `İlk Hesap Proje (${ilkAktifHesap})`,
      true,
    );
  };
}

if ($("test-proje-tumu")) {
  $("test-proje-tumu").onclick = () =>
    testCalistir({ tur: "proje" }, "Tüm Hesaplar Proje Testi", true);
}

if ($("proje-kaydet")) {
  $("proje-kaydet").onclick = async () => {
    const ad = $("proje-adi").value.trim();
    if (!ad) return ($("sonuc").textContent = "HATA: Proje adı boş olamaz.");
    $("proje-kaydet").disabled = true;
    try {
      const r = await motor("proje", { ad });
      $("sonuc").textContent = `${r.not || "Kaydedildi"} (${ad})`;
    } catch (e) {
      $("sonuc").textContent = "HATA: " + e.message;
    } finally {
      $("proje-kaydet").disabled = false;
    }
  };
}
