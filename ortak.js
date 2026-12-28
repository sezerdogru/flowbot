const $ = (id) => document.getElementById(id);
const bekle = (ms) => new Promise((r) => setTimeout(r, ms));
$("url").value = localStorage.getItem("workerUrl") || "";
$("key").value = localStorage.getItem("panelKey") || "";

function sekme() {
  const h = location.hash.slice(1);
  const s = ["akis", "hesaplar"].includes(h) ? h : "gmail";
  document.body.dataset.mod = s;
  $("rozet").classList.toggle("hidden", s !== "gmail");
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

async function durumOku() {
  const res = await api("/api/durum");
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("Durum okunamadı (" + res.status + ")");
  return res.json();
}

$("baglan").onclick = async () => {
  localStorage.setItem("workerUrl", $("url").value.trim());
  $("baglan").disabled = true;
  $("test").disabled = true;
  try {
    for (let i = 0; i < 30; i++) {
      const res = await api("/api/baglan", "POST");
      if (!res.ok) throw new Error("Bağlanılamadı (" + res.status + ")");
      const { state } = await res.json();
      if (state === "Available") {
        $("baglanti").textContent = "Makine açık.";
        $("test").disabled = false;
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
