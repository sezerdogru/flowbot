// Sahte dağıtım testi: sabit sahte veri; bota, ağa ve kayıtlı video numarasına dokunmaz.
$("dagit-test").onclick = () => {
  const sonuc = paylastir(1, [
    { ad: "sahte1", adet: 2 },
    { ad: "sahte2", adet: 1 },
    { ad: "sahte3", adet: 2 },
  ]);
  const beklenen = ["sahte1: 1–2", "sahte2: 3", "sahte3: 4–5"];
  const gecti =
    sonuc.siradaki === 6 &&
    JSON.stringify(sonuc.satirlar) === JSON.stringify(beklenen);
  $("resimler").replaceChildren();
  $("sonuc").textContent = "Sahte dağıtım sonucu: " + (gecti ? "PASS" : "FAIL");
  $("log").textContent = [...sonuc.satirlar, "Sıradaki video: " + sonuc.siradaki].join("\n");
};
