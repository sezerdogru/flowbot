# FlowOtomasyon senaryo ve akış kuralları

Bu dosyayı uygulayan AI, kullanıcının verdiği senaryodan FlowOtomasyon'da kullanılacak iki ayrı sahne dosyası hazırlar. Kullanıcı `rename` istediğinde AI bu kurallara göre iki sahne metnini üretir ve MCP `rename` aracına verir. Araç metinleri doğrular, kaydeder, hesaplara dağıtır ve proje oluşturmayı başlatır.

## Kullanıcı akışı

- `py run.py`: Görsel aşamasını yalnızca Sezer'de çalıştırır; tüm `gorseller.txt` sahnelerini üretir.
- `py run.py project`: Tüm hesaplarda Flow projesini bulur/oluşturur. Bu CLI argümanı korunur.
- `py run.py video`: Video aşamasını çalıştırır; dağıtım planındaki hesaplarda paralel işler.
- MCP sırası: `rename` (kaynak: `girdi/gorseller.txt` + `girdi/videolar.txt` ya da `rename <path>`; sahneleri bölüp dağıtır, sonra dağıtım planından bağımsız olarak aktif `config.ACCOUNTS` hesaplarının hepsinde paralel proje bul/oluştur başlatır) -> her aşamadan sonra kullanıcıya sonraki aşamayı sor -> project aşamasının tamamlanmasını bekle -> `gorsel` (tüm sahneler, yalnızca Sezer) -> `video` (paralel) -> kalan sahneler için `dagitim` (kaldığı yerden).
- Görseller hazır olup `VIDEO_IMAGES_DIR` içine sahne numarasıyla (`N.jpg`/`N.png`) konduktan sonra `video` aracını çağır.
- Video aşaması `VIDEO_IMAGES_DIR` klasöründeki `N.jpg`/`N.png` görselini `videolar.txt` içindeki `SAHNE N` ile eşleştirir.
- Video işleri sahne dağıtım planına göre uygun hesaplarda paralel yürür. Sahne dağıtım planı `data/dagitim.json`, dalga ve hesap devam imleci `data/dagitim_durum.json` dosyasında tutulur.
- Dağıtımda hesap başına `VIDEO_JOBS_PER_ACCOUNT` sahne verilir. Kısmi dalgada sonraki parti, son atanan hesabın ardından devam eder; hesap listesi bitince başa sarar. Yeni txt partisi sahne imlecini başlatır, hesap imlecini korur. `bastan=True` ikisini de sıfırlar.
- Görsel aşaması: tek turda 24 görsel. Sahne >= 50 ise x2 (tur başına 12 sahne), < 50 ise x4 (tur başına 6 sahne); tur sayısı = sahne / tur başına sahne (`config.py` IMAGE_AUTO_VARIANT). Kalan sahneleri mevcut “kalanı üret” akışı işler.
- Süre, çözünürlük ve model sabit değildir. Varsayılanlar tek yerde, `config.py`'dedir (VIDEO_DURATION_SECONDS, VIDEO_RESOLUTION, VIDEO_MODEL_NAME); burada değer yazma, gerekirse config.py'ye bak.

## İki çıktı dosyasının biçimi

Sahne dosyalarında promptlar ve replikler İngilizcedir. İki dosyada da sahne numaraları, başlık satırı ve sıra birebir aynıdır. Sahneler `----------` ile ayrılır. `Dialogue:` bölümü iki dosyada birebir aynıdır.

`girdi/gorseller.txt`:

```text
SCENE 1: Başlık (0:00 - 0:08) | @mandy
Dialogue:
[0-4 s] @MANDY: ...
Start Image Prompt:
...
```

`girdi/videolar.txt`:

```text
SCENE 1: Başlık (0:00 - 0:08) | @mandy
Dialogue:
[0-4 s] @MANDY: ...
Video Prompt:
...
```

Bot, görsel üretiminde `Dialogue:` bölümünü çıkarır; video üretiminde replikleri `Video Prompt` metninin sonuna ekler.

### `girdi/gorseller.txt`

- Her sahne için tek, durağan bir görsel karesini tarif et.
- Karakterleri, konumu, kadrajı, ortamı, dönem ayrıntılarını, ışığı ve görsel sürekliliği belirt.
- Video hareketi, kamera hareketi, zaman çizelgesi veya sahne geçişi talimatı ekleme.
- Karakter etiketleri `@mandy` (normal karakter) ve `@eszti` (komple dönem görünümü) başında `@` ile, OLDUĞU GİBİ yazılır. `rename` aracı ve bot bu etiketleri değiştirmez. Çıplak `Mandy` (`@`'siz) yazma; araç bunu hata sayar. Hangi sahnede hangi etiketin kullanılacağını senaryo belirler (ör. sahne 1-65 `@mandy`, 66-82 `@eszti`).
- `Karakter` / `Character` kelimesi kullanılırsa bot onu varsayılan karakter etiketiyle değiştirir; etiketi sabit tutmak için doğrudan `@mandy` / `@eszti` yaz.
- Süre prompta yazılmaz; config.py'den okunur (şu an VIDEO_DURATION_SECONDS = 8, yani sahneler 8 saniyedir).

### `girdi/videolar.txt`

- Aynı sahne numarasına karşılık gelen, o sahne görselinden üretilecek kısa video promptunu yaz.
- Görseldeki karakterleri, kıyafetleri, konumu ve ortamı koru; yeni karakter veya yeni sahne ekleme.
- Tek, kesintisiz eylem tarif et; süre ve model seçimini Flow ayarları (`config.py`) belirler. Eylemi ve gerekiyorsa ölçülü kamera hareketini açıkça belirt.
- Her sahnede tek bir `Video Prompt:` alanı olmalı.
- SESLENDİRME ZORUNLU: her video sahnesinde `Dialogue:` altında `[0-4 s] @MANDY: ...` biçiminde İngilizce replik olmalı. Aynı anda sadece tek kişi konuşur. Sahne süresine sığan kısa replik yaz.
- Video promptlarında `Character` / `Karakter` yazma; karakteri her zaman `@` ile `@mandy` / `@eszti` olarak an.

## Partiler (30 sahneden uzun senaryo)

Senaryo 10'arlı partiler halinde gelir. Her partiyi geldiği gibi (sahne numaraları devam ederek: 11-20, 21-30) `rename`'e ver; araç öncekilerin sonuna ekler, dağıtımı ve kalınan yeri korur. `gorsel` aracını tüm partiler geldikten sonra bir kez çalıştır.

## Senaryodan sahne dosyaları hazırlama

- Kullanıcının olay örgüsünü, karakterleri, tarihsel ayrıntıları ve sahne sırasını koru; senaryoda olmayan önemli olay veya karakter uydurma.
- Uzun senaryoyu anlamlı, üretilebilir sahnelere böl. Görsel ve video dosyalarında sahne sayısı, numaralar ve sıra birebir eşleşmeli.
- Promptları kısa, somut ve görsel olarak üretilebilir yaz. Her sahnede tek ana eylem olsun.
- İki dosyanın sahne numaraları birebir aynı olmalı. `gorseller.txt` görsel üretimi, `videolar.txt` video üretimi içindir.
- Çıktılara açıklama, özet, kod bloğu çiti veya sahne dışı metin ekleme; yalnızca dosyalara kaydedilecek sahne bloklarını üret.
- Dosya oluşturma yetkisi yoksa iki dosyanın içeriğini ayrı başlıklarla göster. Kullanıcının verdiği kaynak senaryoyu değiştirme veya silme.

