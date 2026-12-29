// Sahne yükleme: seçilen iki dosya motora gönderilir; seçim yoksa girdi/ klasörü doğrulanır.
if ($("yukle")) {
  $("yukle").onclick = async () => {
    const yaz = (m) => ($("yukle-durum").textContent = m);
    $("yukle").disabled = true;
    yaz("Kontrol ediliyor…");
    try {
      const govde = {};
      for (const dosya of $("sahne-dosya").files) {
        const ad = dosya.name.toLocaleLowerCase("tr");
        const tur = ad.includes("video")
          ? "videolar"
          : /g[oö]rsel/.test(ad)
            ? "gorseller"
            : "";
        if (!tur || govde[tur])
          throw new Error("Bir görseller ve bir videolar dosyası seç.");
        govde[tur] = await dosya.text();
      }
      yaz((await motor("yukle", govde)).not);
    } catch (e) {
      yaz(e.message);
    } finally {
      $("yukle").disabled = false;
    }
  };
}
