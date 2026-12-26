
# FlowOtomasyon Claude workflow

Read `kural.md` before preparing or changing scene prompts. Read `config.py` first for duration/resolution/model (scenes are `VIDEO_DURATION_SECONDS` = 8 s); never hard-code another duration in prompts.

## Akış (5 MCP aracı: `rename`, `dagitim`, `projects`, `gorsel`, `video`)

**Her aşamadan sonra dur ve kullanıcıya bir sonraki aşamaya geçip geçmeyeceğini sor** (araç sonucundaki `sor` alanı soruyu verir). Onay almadan sonraki aşamayı başlatma. Bir aşama arka planda çalışır; `logs/latest.log`'dan bittiğini doğrulamadan "bitti" deme.

1. `rename` = `dagitim` + `projects` birlikte.
   - Kaynak: kullanıcı `rename` derse `girdi/gorseller.txt` + `girdi/videolar.txt` okunur; `rename <path>` derse verilen path (klasör ya da dosya) okunur. `sahneler.txt` artık yok.
   - Claude bu iki dosyayı `kural.md`'ye göre doğrular. Dosyalar yoksa ya da kullanıcı senaryo metni verdiyse `gorseller` ve `videolar` sahne metinlerini üretir. `videolar` içinde İngilizce SESLENDİRME (çift tırnaklı replik, aynı anda tek konuşmacı) ZORUNLU.
   - Metinleri `gorseller_txt` / `videolar_txt` olarak ver (uzunsa `girdi/gorseller.txt` + `girdi/videolar.txt` dosyalarına yazıp `gorseller_yol` / `videolar_yol` ile veya parametresiz çağır). Araç doğrular ve kaydeder; İLK dalgayı dağıtır, ardından project aşamasını dağıtım planından bağımsız şekilde aktif `config.ACCOUNTS` hesaplarının hepsinde paralel başlatır.
   - Sonra sor: görsel üretimine (Sezer) geçeyim mi? (Görseller ChatGPT'den gelecekse görsel adımı atlanır, video'ya geçilir.)
2. `dagitim`: Her çağrı tek dalgadır; en fazla aktif hesap sayısı x `VIDEO_JOBS_PER_ACCOUNT` sahne dağıtır. Hesap imleci kısmi dalgada son atanan hesabın sonrasına kayar ve yeni txt partilerinde de korunur; son hesaptan sonra başa sarar. `data/dagitim_durum.json` dalga geçmişini, her hesabın sahnelerini, sonraki sahneyi ve sonraki hesabı kaydeder. Otomatik yeniden dağıtım yok; yeni parti geldiğinde sahneler partinin başından, hesaplar kaldığı yerden devam eder. `bastan=True` hem sahne hem hesap sırasını sıfırlar.
3. `projects` (isteğe bağlı ad: `projects antik mısır`): aktif `config.ACCOUNTS` hesaplarının hepsinde paralel çalışır; Flow'da hedef proje varsa açar, yoksa oluşturur. Dağıtım planı ve kayıtlı URL'ler hesapları atlamak için kullanılmaz. Sezer dahil tüm hesaplar çalışır (isteğe bağlı atlama için config.py'de `PROJECT_SKIP_ACCOUNTS`).
4. `gorsel`: `gorseller.txt` sahnelerini yalnızca Sezer hesabında üretir; dağıtım planını kullanmaz. x2/x4 ve tur sayısı sahne sayısına göre OTOMATİK (config.py `IMAGE_AUTO_VARIANT`): tek turda 24 görsel; sahne >= 50 -> x2 (12 sahne/tur), < 50 -> x4 (6 sahne/tur); tur sayısı = sahne sayısı / tur başına sahne.
5. `video`: dağıtım planındaki hesaplarda PARALEL üretir. Hesap başına iş sayısı `VIDEO_JOBS_PER_ACCOUNT` (config.py). Görseller `VIDEO_IMAGES_DIR` içinde `N.jpg`/`N.png` olmalı. Bitince sor: kalan sahneler için sıradaki `dagitim`'ı yapayım mı?

## Kurallar

- Character tags `@mandy` and `@eszti` (with the `@`) are written as-is in BOTH `gorseller_txt` and `videolar_txt`; the tool and the bot do not replace or alter them. Never write the bare name `Mandy` without `@`. Do not write `Karakter`/`Character` in video prompts.
- Before the `gorsel` tool, check `girdi/gorseller.txt`: every scene must contain an `@mandy`/`@eszti` tag (or `Karakter`/`Character`) and none may contain the bare name without `@`. Fix the file first if not. Call `gorsel` without a `karakter` argument unless the user names a different character.
- These MCP tools start work in the background. Do not claim that a stage or render completed based only on the start response.
- Do not start a later stage until its prerequisites have completed and the user approved it. The user can inspect `logs/latest.log`.
- The MCP server exposes exactly five tools: `rename`, `dagitim`, `projects`, `gorsel`, and `video`.
- Flow home UI (project stage): `flow.google.com` -> click the "Projeler" tab (`#flow-home-page-N-tab-projects`) -> project cards live in `#flow-home-page-N-panel-projects > flow-projects-grid`; the first cell is the "Yeni proje" button (`bot/projectlib.js`).
- Prompt-box panel order (video AND image stage, `bot/panellib.js`): 1) `ensureAgentOff()` closes Flow ajanı first (agent mode still has an outer `flow-prompt-box` + editor, so the check is `flow-creative-agent-prompt-box` being gone); 2) image: `applyImagePanel(ui)` opens the settings panel, picks "Resim", closes it (then `image.js` turns the agent back on to generate); video: `applyVideoPanel(ui)` sets the video settings and closes the panel. `py run.py image --panel-only` / `py run.py video --panel-only` run only these steps. Image panel options live in `config.py` (`IMAGE_PANEL`, `IMAGE_MODEL_NAME`, `IMAGE_ASPECT_RATIO`, `IMAGE_OUTPUT_COUNT`; empty = untouched).
- Tests: `py -m unittest discover -s tests -t .` (offline, includes `tests/test_panel.py`); real Flow: `$env:FLOW_LIVE="1"; py -m unittest tests.test_live_sezer -v` (only test_2 generates an image and spends credits).

