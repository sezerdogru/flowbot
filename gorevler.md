# Görevler: Gmail Test

## Kurallar (her görevde geçerli)
- `proje/` klasörü yalnızca referanstır: oku, hiçbir dosyasını değiştirme, silme, taşıma.
- Yeni dosyaların hepsini `flowbot` ana dizinine yaz.
- Görevleri sırayla yap, bir seferde yalnızca bir görev.
- Her görevde: test yaz -> çalıştır -> tüm testler geçene kadar düzelt -> commit + push.
- Testler gerçek olacak (mock ile "geçti" sayma). Geçince görevi `- [x]` işaretle.
- Test reposu: `sezerdogru/flow-bulut-test`, workflow: `test.yml`
- Test token'ı: secrets teki TEST_TOKEN
- Testlerde bu token'ı `.env` içindeki `GITHUB_TOKEN` değişkeninden kullan. `.env` ve `gorevler.md` dosyalarını commit/push etme; token'ı koda, teste veya loga yazma.
- Referans: `proje/flow-bulut-test`

## Görev listesi
- [ ] `.gitignore` içine `.env` ekle, `.env.example` oluştur (`GITHUB_TOKEN=`). Test yaz -> hataları bitir -> push et.
- [ ] `index.html` oluştur: solda tab menü (sidebar), ilk sekmenin adı "Gmail Test". Test yaz -> hataları bitir -> push et.
- [ ] Gmail Test sekmesine `repo`, `yaml` ve `token` alanları (token şifre tipinde) ile "Projeye Bağlan" butonu ekle. Test yaz -> hataları bitir -> push et.
- [ ] "Projeye Bağlan" tıklanınca GitHub API ile repo, yaml ve token doğrulansın; başarı veya hata mesajı ekranda görünsün. Gerçek repo ile test yaz -> hataları bitir -> push et.
- [ ] Bağlanınca secrets'taki Gmail hesaplarını listele. GitHub API secret değerlerini vermez, yalnızca adlarını verir: referans projenin Gmail'leri nasıl tuttuğuna bak ve listeyi buna göre çıkar. Şifre veya çerez değerlerini hiçbir yere yazdırma. Gerçek test yaz -> hataları bitir -> push et.
- [ ] Sayfadan `test.yml` workflow'unu `workflow_dispatch` ile başlat (yoksa flow-bulut-test reposuna ekle) ve çalışma durumunu ekranda göster. Gerçek Actions testi yaz -> hataları bitir -> push et.
- [ ] Workflow her Gmail hesabı için ekran görüntüsü alsın ve `ekran_goruntuleri/` klasörüne commit + push etsin. Repo herkese açıksa görüntülerde hassas bilgi kalmamalı. Gerçek test yaz -> hataları bitir -> push et.
- [ ] Sayfada push edilen ekran görüntülerini hesap bazında göster. Gerçek test yaz -> hataları bitir -> push et.
- [ ] Uçtan uca gerçek test: bağlan -> Gmail listesi -> Actions -> ekran görüntüleri repoda. Tüm testler geçene kadar düzelt -> push et.
- [ ] Tüm görevler `[x]` ve tüm testler geçtiyse kısa bir özet yaz ve kendini kapat.
