const $ = (id) => document.getElementById(id);
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
// Flow motoru: localhost'ta aynı sunucu, GitHub Pages'te Codespace API'si.
const YEREL = ["localhost", "127.0.0.1"].includes(location.hostname);
$("url").value = localStorage.getItem("workerUrl") || "";
$("key").value = localStorage.getItem("panelKey") || "";

$("gh").value = localStorage.getItem("ghToken") || "";
$("gh").onchange = () => {
  localStorage.setItem("ghToken", $("gh").value.trim());
  location.reload();
};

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
  ["url", "key", "gh", "apiurl", "baglan", "baglanti"].forEach(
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
  if (!res.ok || r.ok === false)
    throw new Error(
      []
        .concat(r.hata || r.hatalar || "Sunucu hatası (" + res.status + ")")
        .join(" | "),
    );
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

let ilkAktifHesap = "";

async function ilkHesabiGuncelle() {
  try {
    const d = await motor("durum");
    if (d.proje_adi && $("proje-adi") && !$("proje-adi").value)
      $("proje-adi").value = d.proje_adi;
    const ilk = (d.hesaplar || []).find((h) => h.aktif);
    if (ilk) {
      ilkAktifHesap = ilk.ad;
      if ($("test-proje-ilk"))
        $("test-proje-ilk").textContent = `İlk Hesap (${ilk.ad})`;
    }
  } catch (_) {}
}
if (YEREL || $("apiurl").value.trim()) ilkHesabiGuncelle();

const TEST_BUTONLARI = ["test-gmail", "test-proje-ilk", "test-proje-tumu"];

async function raporResimleriniGoster() {
  const kutu = $("resimler");
  if (!kutu) return;
  kutu.innerHTML =
    "<p class='text-sm text-cyan-200'>Ekran görüntüleri yükleniyor...</p>";
  try {
    const ghToken = $("gh").value.trim();
    const headers = { Accept: "application/vnd.github+json" };
    if (ghToken) headers.Authorization = `Bearer ${ghToken}`;

    const res = await fetch(`https://github.com{Date.now()}`, {
      headers,
      cache: "no-store",
    });
    if (!res.ok)
      throw new Error("Rapor klasörü okunamadı (" + res.status + ")");

    const dosyalar = await res.json();
    const resimler = (Array.isArray(dosyalar) ? dosyalar : []).filter((f) =>
      /\.(png|jpg|jpeg|webp)$/i.test(f.name),
    );

    if (!resimler.length) {
      kutu.innerHTML =
        "<p class='text-sm text-amber-300'>Henüz yüklenmiş ekran görüntüsü yok.</p>";
      return;
    }

    kutu.innerHTML = resimler
      .map(
        (f) => `
        <figure class="neon overflow-hidden p-3 [--n:#22d3ee]">
          <figcaption class="mb-2 font-bold text-cyan-200">${f.name.replace(/\.[^.]+$/, "")}</figcaption>
          <img src="${f.download_url}&t=${Date.now()}" alt="${f.name}" class="w-full rounded-xl border border-cyan-400/30" loading="lazy" />
        </figure>`,
      )
      .join("");
  } catch (e) {
    kutu.innerHTML = `<p class='text-sm text-rose-400'>Görseller alınamadı: ${e.message}</p>`;
  }
}

async function testCalistir(govde, baslik, projeKaydet = false) {
  TEST_BUTONLARI.forEach((id) => {
    if ($(id)) $(id).disabled = true;
  });
  $("sonuc").textContent = `${baslik}: BAŞARILI (PASS)`;
  $("log").textContent = r.log || JSON.stringify(r, null, 2);
  if ($("resimler")) {
    $("resimler").innerHTML = (r.resimler || [])
      .map(
        (img) => `
          <figure class="neon overflow-hidden p-3 [--n:#22d3ee]">
            <figcaption class="mb-2 font-bold text-cyan-200">${img.ad}</figcaption>
            <img src="${img.src}" alt="${img.ad}" class="w-full rounded-xl border border-cyan-400/30" />
          </figure>`,
      )
      .join("");
  }

  if (govde.tur === "gmail") await raporResimleriniGoster();
  try {
    if (projeKaydet) {
      const ad = $("proje-adi").value.trim();
      if (ad) await motor("proje", { ad });
    }
    const r = await motor("test", govde);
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
    }
    $("sonuc").textContent = `${baslik}: BAŞARILI (PASS)`;
    $("log").textContent = r.log || JSON.stringify(r, null, 2);
  } catch (e) {
    $("sonuc").textContent = `${baslik}: HATA (FAIL)`;
    $("log").textContent = e.message;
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
