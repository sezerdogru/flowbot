# FlowOtomasyon

Google Flow (flow.google.com) üzerinde, birden çok Gmail hesabıyla **proje oluşturma → görsel üretimi → video üretimi** akışını otomatikleştiren Python + Chrome eklentisi sistemi. Claude (MCP) üzerinden üç araçla yönetilir: `rename`, `gorsel`, `video`.

---

## İçindekiler

1. [Genel akış](#genel-akış)
2. [Klasör yapısı](#klasör-yapısı)
3. [Kurulum](#kurulum)
4. [Hesaplar ve ayarlar](#hesaplar-ve-ayarlar)
5. [Sahne dosyaları](#sahne-dosyaları)
6. [Sahne dağıtımı](#sahne-dağıtımı)
7. [MCP araçları](#mcp-araçları)
8. [Komut satırı (run.py)](#komut-satırı-runpy)
9. [Video aşaması](#video-aşaması)
10. [Çalışma modları: normal, panel, yükleme](#çalışma-modları)
11. [Ayar önceliği](#ayar-önceliği)
12. [Yeni aşama eklemek](#yeni-aşama-eklemek)
13. [Sorun giderme](#sorun-giderme)

---

## Genel akış

```
rename  ──►  project aşaması  ──►  gorsel  ──►  (görselleri N.jpg olarak koy)  ──►  video
 │               │                    │                                              │
 │ sahneleri       │ aktif config.ACCOUNTS │ tüm sahneler yalnızca                       │ plandaki her hesapta
 │ doğrula, kaydet,│ hesaplarında paralel │ Sezer hesabında                             │ N.jpg + SAHNE N promptu
 │ hesaplara dağıt │ proje bul/aç; yoksa   │ üretilir                                    │ ile paralel video
 │                 │ oluştur, URL kaydet  │                                             │
```

1. **`rename`**: Claude senaryoyu `kural.md` kurallarına göre iki sahne metnine (`gorseller.txt`, `videolar.txt`) çevirir. Araç doğrular, kaydeder ve sahneleri dağıtır; ardından project aşamasını dağıtım planından bağımsız olarak aktif `config.ACCOUNTS` hesaplarının tümünde paralel başlatır. Her hesapta hedef proje Flow'da aranır; varsa açılır, yoksa oluşturulur.
2. **`gorsel`**: Tüm sahnelerin görsellerini yalnızca **Sezer** hesabında üretir.
3. Üretilen görselleri `VIDEO_IMAGES_DIR` klasörüne sahne numarasıyla koy: `1.jpg`, `2.jpg`, …
4. **`video`**: Dağıtım planındaki her hesapta, sahne görselini `videolar.txt`'deki aynı numaralı İngilizce promptla eşleştirip video üretir (hesaplar paralel).

Aşamalar arka planda başlar; ilerleme `logs/latest.log` dosyasına yazılır. Başlatma yanıtı işin bittiği anlamına **gelmez**.

---

## Klasör yapısı

```
FlowOtomasyon/
├─ run.py                 Giriş noktası: py run.py [project|image|video]
├─ config.py              Tüm ayarlar (hesaplar, aşamalar, görsel ve video ayarları) — değerlerin TEK kaynağı
├─ mcp_server.py          MCP sunucusu (rename, gorsel, video)
├─ kural.md               Senaryo → sahne dosyası kuralları (MCP başlarken talimata gömülür)
├─ CLAUDE.md              Claude iş akışı talimatları
├─ .mcp.json              MCP sunucu tanımı
├─ requirements.txt       mcp>=2.3,<3
├─ core/
│  ├─ server.py           Yerel HTTP sunucusu (görev dağıtır, log/sonuç alır, bot.js üretir)
│  ├─ profiles.py         Chrome profilleri açma/kapatma
│  ├─ store.py            data/projects.json (proje URL'leri; kilitli + atomik yazma)
│  ├─ plan.py             data/dagitim.json (sahne dağıtım planı)
│  ├─ scenes.py           Sahne dosyası / numaralı görsel klasörü ortak yardımcıları
│  └─ logtee.py           stdout/stderr -> logs/latest.log
├─ stages/                Her aşamanın Python tarafı
│  ├─ project_stage.py
│  ├─ image_stage.py
│  └─ video_stage.py
├─ bot/                   Her aşamanın tarayıcı tarafı (sayfaya enjekte edilir)
│  ├─ common.js, projectlib.js
│  └─ project.js, image.js, video.js
├─ flow_bot_ext/          Chrome eklentisi (genel amaçlı, değişmez)
├─ girdi/                 gorseller.txt, videolar.txt (+ yedek/)
├─ data/                  projects.json, dagitim.json, ayarlar.json (+ yedek/)
├─ tests/                 unittest testleri (py -m unittest discover tests)
├─ arsiv/                 Aktif akışta kullanılmayan eski dosyalar (bkz. arsiv/README.md)
├─ logs/latest.log        Son çalıştırmanın çıktısı
└─ Profiller/             Hesap başına Chrome profili (yalnızca eski arsiv/image_generator.py kullanır)
```

---

## Kurulum

1. **Eklenti:** `flow_bot_ext` klasörünü her Chrome profiline yükle (veya var olan unpacked eklentide *Reload*'a bas).
2. **Giriş:** Her profil Flow'a giriş yapmış olmalı.
3. **Python ortamı:**
   ```
   py -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```
4. **MCP bağlantısı:**
   - *Claude Code:* klasörü aç, proje MCP iznini onayla, `/mcp` ile bağlantıyı doğrula.
   - *Claude Desktop:* Settings → Developer → Edit Config. `.mcp.json` içindeki `mcpServers.flow-otomasyon` girdisini Desktop config'indeki `mcpServers` nesnesine kopyala. Claude Desktop'ı tamamen kapatıp aç ve sunucunun bağlandığını doğrula.

> `mcp_server.py` içinde **araç imzası** (parametre ekleme/çıkarma) değiştiğinde Claude Desktop'ın MCP sunucusunu yeniden başlatması gerekir. `config.py`, `run.py`, `stages/` ve `bot/` değişiklikleri ise bir sonraki çalıştırmada otomatik geçerli olur.

---

## Hesaplar ve ayarlar

`config.py` içindeki `ACCOUNTS` listesi **hesap sırasını** belirler. Sahne dağıtımı bu sıraya göre yapılır. Bir hesabı devre dışı bırakmak için satırı `#` ile yorum yap (sıra kayacağı için dağıtımı yeniden yapmayı unutma).

| Ayar | Anlamı | Varsayılan |
|---|---|---|
| `HEDEF_PROJE` | Her hesapta bulunacak/oluşturulacak proje adı | `london` |
| `PROJECT_SKIP_ACCOUNTS` | İstenirse project aşamasında atlanacak hesaplar | `[]` |
| `STAGES` | Aşama başına hesap listesi ve zaman aşımı | project: tümü, image: Sezer, video: tümü |
| `IMAGE_CHARACTER` | Görsel promptlarında `@` ile etiketlenen karakter | `mandy` |
| `IMAGE_SCENES_PER_BATCH` | Görsel turu başına sahne (×4 = 24 eşzamanlı görsel) | `6` |
| `VIDEO_JOBS_PER_ACCOUNT` | Hesap başına ardışık video işi | `3` |
| `VIDEO_IMAGES_DIR` | `N.jpg` / `N.png` görsellerinin klasörü | `D:\video çalışmaları\london` |
| `VIDEO_ASPECT_RATIO` | En-boy | `9:16` |
| `VIDEO_RESOLUTION` | Çözünürlük | `720p` |
| `VIDEO_DURATION_SECONDS` | Süre (sn) | `8` |
| `VIDEO_OUTPUT_COUNT` | Çıktı adedi | `1` |
| `VIDEO_MODEL_NAME` | Video modeli | `Omni 1.2 Flash` |
| `VIDEO_SECONDS_PER_JOB` | İş başına en çok bekleme (sn) | `300` |
| `CLOSE_AFTER_STAGES` | Başarıdan sonra Chrome penceresini kapatan aşamalar | `()` (kapatma) |

Proje URL'leri `data/projects.json` dosyasında hesap → proje adı → URL olarak tutulur. Yoksa `VIDEO_PROJECT_URLS` kullanılır.

---

## Sahne dosyaları

`girdi/gorseller.txt` ve `girdi/videolar.txt` aynı numaralara, başlıklara ve sıraya sahip olmalı. Biçim:

```text
**SAHNE 1: Kısa başlık**
- **Türkçe:** Türkçe prompt
- **İngilizce:** `English prompt`
```

Kurallar (ayrıntı için `kural.md`):

- **`gorseller.txt`:** Her sahne tek, durağan bir kare. Kamera/video hareketi yok. Ana karakter için gerçek ad (ör. Mandy) **asla** yazılmaz; Türkçe alanda `Karakter`, İngilizce alanda `Character` yazılır. Bot bu kelimeyi `@mandy` etiketiyle değiştirir.
- **`videolar.txt`:** Sahne görselinden üretilecek tek, kesintisiz eylem. Karakter adı kullanılabilir. İngilizce prompt tek bir ters tırnak (`` `...` ``) içinde olmalı; video aşaması bu alanı okur.
- Dosyalara açıklama, özet veya kod bloğu çiti eklenmez.
- `rename` yazmadan önce eski dosyaları `girdi/yedek/` altına zaman damgasıyla yedekler.

---

## Sahne dağıtımı

Plan `data/dagitim.json` dosyasındadır:

```json
{
  "olusturuldu": "2026-12-10 17:00:00",
  "hesaplar": {
    "Sezer":  [1, 2, 3],
    "kaplan": [4, 5, 6],
    "kvedit": [7, 8]
  }
}
```

- Sahneler, `ACCOUNTS` sırasıyla ve ardışık bloklar halinde dağıtılır; blok boyu `VIDEO_JOBS_PER_ACCOUNT`. Son dağıtılan hesap kaydedilir; sonraki dalga veya yeni txt partisi sıradaki hesaptan devam eder ve son hesaptan sonra başa sarar.
- `data/dagitim_durum.json` global dalga numarasını, her dalgadaki hesap/sahne atamalarını ve sıradaki hesap/sahneyi saklar. Yeni sahne partisi sahne imlecini başa alır ama hesap sırasını sıfırlamaz. `bastan=True` ikisini de sıfırlar.
- Plan `rename` ile üretilir; aynı sahneler tekrar gönderilirse mevcut dağıtım korunur, yeni sahneler eklendiyse sıradaki dalga atanır.
- Telegram botunda `Hesaplar / Dağıtım` menüsünden hesapları seç; `Dalga önizlemesi` kayıt yapmadan atamayı gösterir, `Dalga N dağıt` seçili hesaplara sıradaki dalgayı kaydeder.
- Paneli `.env` dosyasında `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_YETKILI_ID` ayarladıktan sonra `py telegram.py` ile başlat.
- Plan varsa video aşaması **yalnızca** plandaki hesapları ve o hesaba verilen sahneleri işler.
- Görsel aşaması planı kullanmaz; tüm sahneler Sezer'de üretilir.
- Plan yoksa ve `VIDEO_AUTO=True` ise resimler hesaplara sırayla otomatik dağıtılır.

---

## MCP araçları

Sunucu yalnızca üç araç sunar.

### `rename(gorseller_txt, videolar_txt, hesaplar?, aralik_sn?)`
Sahne metinlerini doğrular, kaydeder, hesaplara dağıtır ve projesi kayıtlı olmayan planlı hesaplarda project aşamasını başlatır. Görsel veya video üretmez.

### `gorsel(karakter?, aralik_sn?)`
`gorseller.txt` içindeki tüm sahneleri yalnızca Sezer'de üretir. Proje URL'si kayıtlı olmalıdır.

### `video(...)`

| Parametre | Anlamı |
|---|---|
| `hesaplar` | Çalışacak hesaplar (hesap adları büyük/küçük harfe duyarlı: `Sezer`, `kaplan`, …) |
| `en_boy`, `cozunurluk`, `sure_sn`, `adet`, `model` | Yalnızca bu çalıştırma için config'i ezer |
| `eksik_gorselle_devam` | Eksik `N.jpg` olsa bile devam et |
| `aralik_sn` | Paralel pencerelerin açılış aralığı (varsayılan 5) |
| `sadece_panel` | Ayar panelini ayarla ve kapat; video üretme (plan/görsel gerekmez) |
| `sadece_yukle` | Paneli ayarla + plandaki resimleri chatbox'a yükle; prompt yazma, video üretme |

Örnekler:

```text
video(hesaplar=["Sezer","kaplan","kvedit"])                                  # normal üretim
video(hesaplar=["Sezer"], sure_sn=10, cozunurluk="720p", sadece_panel=true)  # sadece panel testi
video(hesaplar=["Sezer","kaplan","kvedit"], sadece_yukle=true)               # panel + resim yükle
```

---

## Komut satırı (run.py)

```text
py run.py                         # = image (tüm sahneler, yalnızca Sezer)
py run.py project                 # tüm hesaplarda projeyi bul/oluştur, URL'leri kaydet
py run.py image --karakter ayse   # karakter adını değiştir
py run.py video                   # plana göre video üret
py run.py video --parallel 6      # eşzamanlı hesap sınırı
py run.py video --only Sezer,kaplan
py run.py --menu                  # aşamayı menüden seç
```

Video ayar bayrakları (config ve `data/ayarlar.json`'ı ezer):

| Bayrak | Örnek |
|---|---|
| `--aspect` | `9:16` |
| `--resolution` | `720p` |
| `--duration` | `10` |
| `--count` | `1` |
| `--model` | `"Omni 1.2 Flash"` |
| `--panel-only` | Sadece paneli ayarla, video üretme |
| `--upload-only` | Paneli ayarla + resimleri yükle, video üretme |
| `--parallel N` | En fazla N hesabı eşzamanlı çalıştır |
| `--stagger SN` | Paralel pencere açılış aralığı |

---

## Video aşaması

Her hesap için sırayla:

1. Hesabın Chrome profili, kayıtlı proje URL'siyle açılır.
2. Proje doğrulanır; normal (ajan olmayan) prompt kutusuna geçilir.
3. **Ayar paneli:** Video, Kareler/Frames, model ve ekstra düğmeler (en-boy, çözünürlük, adet) seçilir.
4. **Süre** düğme değil kaydırıcıdır. Kaydırıcı değeri saniye değildir; ayar butonundaki etiketten ofset ölçülür (`saniye = değer + ofset`, gözlenen aralık 3–10 sn). Panel kapandıktan sonra etiket istenenle karşılaştırılır; tutmazsa `AYAR DOĞRULAMA HATA` yazılır.
5. Her iş: görsel CDP ile chatbox'a sürüklenir (yedek: File + drop olayı) → yükleme doğrulanır → prompt yazılır → *Oluştur* → galeride yeni kart görülünce iş başarılı sayılır.
6. Üretim başlangıcı arayüzde doğrulanmadan iş başarılı sayılmaz. Hata/zaman aşımında pencere inceleme için açık kalır; seri modda bir hesap başarısız olursa sonraki hesap açılmaz.

---

## Çalışma modları

| Mod | Ne yapar | Video üretir mi |
|---|---|---|
| Normal | Panel + her iş için resim, prompt, Oluştur | **Evet** |
| `--panel-only` / `sadece_panel` | Sadece paneli ayarlar, kapatır | Hayır |
| `--upload-only` / `sadece_yukle` | Paneli ayarlar, plandaki resimleri sırayla chatbox'a yükler; prompt yazmaz, Oluştur'a basmaz | Hayır |

Yükleme modunda bir resim yüklenemezse sonraki resimlerle devam edilir. Log sonunda `RESİM YÜKLEME BİTTİ: x/n yüklendi` ve varsa `yüklenemeyen: ...` satırı yazılır. Flow "Kareler" modunda chatbox'a aynı anda kabul ettiği resim sayısı sınırlıysa fazla resimler yüklenemeyebilir; bu log'dan anlaşılır.

---

## Ayar önceliği

Düşükten yükseğe:

1. `config.py` varsayılanları
2. `data/ayarlar.json` ezmeleri (yalnızca `config._OVERRIDABLE` listesindeki anahtarlar)
3. Komut satırı / MCP argümanları (`--duration`, `sure_sn`, …)

`data/ayarlar.json` kalıcıdır: içinde eski bir değer (ör. `VIDEO_DURATION_SECONDS: 4`) kalırsa sonraki normal üretimde de geçerli olur. Normal üretimden önce dosyanın temiz (`{}`) olduğundan emin ol ya da süre/çözünürlüğü açıkça ver. `VIDEO_UPLOAD_ONLY: true` bırakılırsa `video` aracı video üretmez, sadece yükler.

---

## Yeni aşama eklemek

1. `bot/<ad>.js` → `async function stageMain(task) { ... }` (`common.js` yardımcıları hazır).
2. `stages/<ad>_stage.py` → `accounts()`, `task_for(acc)`, `url_for(acc)`.
3. `run.py` içindeki `STAGE_MODULES` ve `config.STAGES` sözlüğüne ekle.

`bot/*.js` ve Python dosyaları eklentiyi yenilemeden değiştirilebilir; bot kodu her istekte (`common.js + projectlib.js + <aşama>.js`) taze birleştirilip sayfaya verilir.

---

## Sorun giderme

| Belirti | Olası neden / çözüm |
|---|---|
| `Bilinmeyen/plan dışı hesap` | Hesap adı büyük/küçük harf farkı (`Sezer` ≠ `sezer`) ya da hesap `config.ACCOUNTS` içinde yorum satırı |
| `Proje URL'si kayıtlı değil` | O hesapta project aşaması çalışmamış; `data/projects.json` içine URL ekle ya da project aşamasını çalıştır |
| `Port 8765 dolu` | Başka bir `run.py` açık; `netstat -ano \| findstr :8765` ile PID'yi bulup sonlandır |
| MCP yanıt vermiyor | Claude Desktop'ta bekleyen araç onayı olabilir; yoksa Claude Desktop ve MCP sunucusunu yeniden başlat |
| Yeni MCP argümanı görünmüyor | `mcp_server.py` imzası değişti; Claude Desktop'ı yeniden başlat |
| `AYAR DOĞRULAMA HATA` | Panel etiketi istenen süre/çözünürlük/en-boy ile eşleşmedi; log'daki `süre kaydırıcısı: ... ofset=...` satırına bak |
| `AYAR BUTONU DEBUG` | Ayar butonu bulunamadı; Flow arayüzü değişmiş olabilir, çıktıdaki buton listesine göre `settingsButton()` düzelt |
| Resim chatbox'a eklenmiyor | `DROP DEBUG` bloğunu incele; CDP sürüklemesi başarısız olursa yedek drop yöntemi otomatik denenir |
| Resim yüklenmedi, `video.js` hatası | Flow sayfasında F12 → Console → `[FlowBot]` satırları |
| Son satırda `EOFError` | Etkileşimsiz çalışmada `input()` hatası; zararsız (MCP/arka planda artık beklenmez) |

Beklenen terminal sırası: `<- eklenti istedi: /task`, `/bot.js`, çalışma sonunda `/done` veya `/result`.

Genel not: Flow kaynaklı uyarılar, yükleme sorunları veya üretim hataları kodla önlenemez. Bir aşamanın bittiğini yalnızca `logs/latest.log` içindeki sonuç satırlarından anla.
