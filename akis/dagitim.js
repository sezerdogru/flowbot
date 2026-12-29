// Gerçek dağıtım: sonuç onay penceresinde gösterilir. Bot tarafı henüz bağlı değil.
const gercekDagitim = dagitimBileseni($("hesap-dagitim"), async (sonuc, hata) => {
  if (hata) return gercekDagitim.durum(hata);
  if (!confirm(dagitimMetni(sonuc) + "\n\nOnaylıyor musunuz?")) return;
  // Onaylanınca motorun data/dagitim.json dosyasına yazılır.
  try {
    await gercekDagitim.kaydet({ dagitim: sonuc.dagitim });
  } catch (e) {
    await gercekDagitim.yenile();
    return gercekDagitim.durum(e.message);
  }
  await gercekDagitim.yenile();
  gercekDagitim.durum("dagitim.json kaydedildi.");
});

$("dagit").onclick = () => (location.hash = "#hesaplar");
