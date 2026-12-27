async function resimEkle(hesap) {
  const res = await api("/api/ekran/" + hesap);
  if (!res.ok) return;
  const figure = document.createElement("figure");
  const img = document.createElement("img");
  const yazi = document.createElement("figcaption");
  img.src = URL.createObjectURL(await res.blob());
  img.alt = hesap + " ekran görüntüsü";
  img.className = "w-full rounded-xl";
  figure.className = "neon rounded-2xl p-2 [--n:#67e8f9]";
  yazi.textContent = hesap;
  yazi.className = "p-2 text-center font-semibold";
  figure.append(img, yazi);
  $("resimler").append(figure);
}

$("test").onclick = async () => {
  $("test").disabled = true;
  $("resimler").replaceChildren();
  $("sonuc").textContent = "Test isteği gönderiliyor...";
  $("log").textContent = "";
  try {
    const eski = (await durumOku())?.zaman;
    const res = await api("/api/test", "POST");
    if (!res.ok)
      throw new Error("Test başlatılamadı (" + res.status + ")");
    $("sonuc").textContent = "Bot bekleniyor...";

    const bitis = Date.now() + 5 * 60 * 1000;
    while (Date.now() < bitis) {
      await bekle(4000);
      const d = await durumOku();
      if (!d || d.zaman === eski) continue;
      $("log").textContent = d.loglar.join("\n");
      $("log").scrollTop = $("log").scrollHeight;
      $("sonuc").textContent =
        d.durum === "calisiyor"
          ? "Test çalışıyor..."
          : "Sonuç: " + d.durum;
      if (d.durum === "calisiyor") continue;

      for (const satir of d.loglar) {
        const hesap = satir.match(
          / ([\w-]+): ekran goruntusu yuklendi/,
        )?.[1];
        if (hesap) await resimEkle(hesap);
      }
      return;
    }
    throw new Error(
      "5 dakikada sonuç gelmedi. Botun çalıştığını kontrol et.",
    );
  } catch (e) {
    $("sonuc").textContent = e.message;
  } finally {
    $("test").disabled = false;
  }
};
