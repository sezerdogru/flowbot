import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

# Playwright (image_generator.py) profilleri için eski çalışma dizini
BASE_DIR = r"D:\a_kod hayatım\platform upload\yardımcı scriptler\FlowOtomasyon"

# 8 Gmail hesabı
ACCOUNTS = [  
    {"email": "sezer.dogru91@gmail.com", "name": "Sezer","yenilenme":"04:41"},
    {"email": "kaplanmakro@gmail.com", "name": "kaplan","yenilenme":"11:38 PM"},
    {"email": "kvedit443@gmail.com", "name": "kvedit","yenilenme":"1:48"},
    {"email": "harfrakamnoktalama1@gmail.com", "name": "harfrakamnoktalama1","yenilenme":"02:47"},
    {"email": "hun.sezer.91@gmail.com", "name": "hun91","yenilenme":"05:17"},
    {"email": "hun.sezer.16@gmail.com", "name": "hun16","yenilenme":"05:45"},
    {"email": "slifegif@gmail.com", "name": "slifegif","yenilenme":"9:04 PM"},
    {"email": "hun.sezer.91.36@gmail.com", "name": "hun9136","yenilenme":"19:31"},
    {"email": "harfrakamnoktalama2@gmail.com", "name": "harf2","yenilenme":"19:31"},
]

PROFILES_DIR = os.path.join(BASE_DIR, "Profiller")
PROFILES = [
    {"email": a["email"], "name": a["name"], "path": os.path.join(PROFILES_DIR, a["name"])}
    for a in ACCOUNTS
]

FLOW_URL = "https://flow.google.com/"
SERVER_PORT = 8765

DATA_DIR = os.path.join(HERE, "data")
INPUT_DIR = os.path.join(HERE, "girdi")
# rename kaynağı: "rename" -> girdi/gorseller.txt + girdi/videolar.txt, "rename <path>" -> verilen path (sahneler.txt artık yok).

# ---- AŞAMALAR: hangi hesaplarda çalışır, hesap başına en fazla bekleme (sn) ----
STAGES = {
    "project": {"accounts": "all", "timeout": 45},
    "image": {"accounts": ["Sezer"], "timeout": 3600},
    "video": {"accounts": "all", "timeout": 420},   # Her hesaptaki tüm işlerin başlangıcı doğrulanana kadar bekle
}

# ---- project aşaması ----
HEDEF_PROJE = "antik mısır"
# Bu hesaplarda project aşaması çalışmaz. Varsayılan: hepsi çalışır.
# Bir hesabı atlamak istersen aşağıdaki satırı aç (yorumu kaldır):
# PROJECT_SKIP_ACCOUNTS = ["Sezer"]
PROJECT_SKIP_ACCOUNTS = []

# ---- image aşaması ----
# Boş bırakırsan data/projects.json'daki (project aşamasının kaydettiği) URL kullanılır.
IMAGE_PROJECT_URL = "https://flow.google.com/project/e95463fb-b600-461e-805d-64b420b0bb5c"
def _input_file(*names):
    """girdi/ içinde adlardan ilk VAR OLANI döndürür (görseller.txt / gorseller.txt ikisi de olur); yoksa ilk adı."""
    for n in names:
        p = os.path.join(INPUT_DIR, n)
        if os.path.isfile(p):
            return p
    return os.path.join(INPUT_DIR, names[0])


IMAGE_SCENES_FILE = _input_file("gorseller.txt", "görseller.txt")
IMAGE_CHARACTER = "mandy"                       # Karakterler listesindeki öğe adı (@ ile aranır) — varsayılan
IMAGE_CHARACTERS = ["mandy", "eszti"]        # prompttaki @ad yazıları gerçek karakter etiketine çevrilir
# Sahne metninde bu kalıpla eşleşen HER "Karakter/Character" yeri tek tek @<karakter> etiketiyle değiştirilir.
# (JS regex, büyük/küçük harf duyarsız. 1. grup = ek: "karakterin" -> etiket, "character's" -> etiket + 's)
IMAGE_CHARACTER_REGEX = r"\b(?:karakter|character)(in|i|e|le|de|den|'s)?(?![\wçğıöşüÇĞİÖŞÜ])"
IMAGE_PROMPT_PRE = "resimleri x4 üret.\n\n"      # sahnelerden önce yazılan talimat
IMAGE_PROMPT_POST = ""                          # talimat ile sahneler arasına eklenecek ek metin
IMAGE_CONTINUE_TEXT = "kalanı üret"
IMAGE_SCENES_PER_BATCH = 6                      # sadece IMAGE_AUTO_VARIANT=False iken: tur başına sahne (6 sahne x4 = 24 görsel)
# OTOMATİK x2/x4: tek turda IMAGE_IMAGES_PER_ROUND (24) görsel üretilir.
#   sahne sayısı >= IMAGE_MANY_FROM (50) -> x2 -> tur başına 24/2 = 12 sahne
#   sahne sayısı <  IMAGE_MANY_FROM (50) -> x4 -> tur başına 24/4 = 6 sahne
#   tur sayısı = ceil(sahne sayısı / tur başına sahne)   (örn. 50 sahne = 5 tur x2, 30 sahne = 5 tur x4)
# Kapatıp elle yönetmek için: IMAGE_AUTO_VARIANT = False (IMAGE_PROMPT_PRE + IMAGE_SCENES_PER_BATCH kullanılır).
IMAGE_AUTO_VARIANT = True
IMAGE_IMAGES_PER_ROUND = 24
IMAGE_MANY_FROM = 50
IMAGE_X_MANY = 2
IMAGE_X_FEW = 4
IMAGE_MIN_BATCH_WAIT = 90                       # her tur için en az bekleme (sn)
IMAGE_MAX_BATCH_WAIT = 1500                     # her tur için en çok bekleme (sn)
IMAGE_APPLY_SETTINGS = False                    # ajan ayarları adımları (deneysel)

# ---- video aşaması ----
# girdi/video.json:  {"Sezer": [{"image": "resimler/1.jpg", "prompt": "..."}, {"image": "resimler/2.jpg", "prompt": "..."}], "kaplan": [...]}
# Her hesapta işler sırayla yapılır (her iş = 1 resim + 1 prompt = 1 video); hepsi bitince sıradaki hesaba geçilir.
# Sadece JSON'da kaydı olan hesaplar çalışır. image yolu mutlak ya da girdi/ klasörüne göre göreli olabilir.
VIDEO_FILE = os.path.join(INPUT_DIR, "video.json")
VIDEO_SCENES_FILE = os.path.join(INPUT_DIR, "videolar.txt")
# OTOMATİK DAĞITIM: True ise video.json yerine şu çalışır:
#   VIDEO_IMAGES_DIR içindeki 1.jpg, 2.png ... resimleri, videolar.txt'deki SAHNE 1, 2 ... ile eşleşir
#   (resim N -> SAHNE N'in İngilizce metni = prompt) ve hesaplara sırayla (1.->ilk hesap, 2.->ikinci ...) dağıtılır.
VIDEO_AUTO = True
VIDEO_JOBS_PER_ACCOUNT = 2                         # hesap başına ardışık iş sayısı (deneme: 2, normal: 3)
VIDEO_IMAGES_DIR = r"D:\video çalışmaları\antik mısır"
VIDEO_AUTO_ACCOUNTS = [a["name"] for a in ACCOUNTS]   # dağıtılacak hesaplar (sırayla)
VIDEO_PROMPT_PRE = ""                                  # her video promptunun başına eklenecek metin
VIDEO_PROMPT_POST = ""                                 # sona eklenir; {n} = sahne no (normal kutuda gerek yok)
VIDEO_SECONDS_PER_JOB = 300                      # iş başına en çok bekleme (sn); hesap süresi = bu x iş sayısı
VIDEO_ASPECT_RATIO = "16:9"
VIDEO_RESOLUTION = "720p"
VIDEO_DURATION_SECONDS = 8
VIDEO_OUTPUT_COUNT = 1
VIDEO_MODEL_NAME = "Omni 1.2 Flash"
VIDEO_DEFAULT_SETTINGS = {
    "en_boy": VIDEO_ASPECT_RATIO,
    "cozunurluk": VIDEO_RESOLUTION,
    "sure_sn": VIDEO_DURATION_SECONDS,
    "adet": VIDEO_OUTPUT_COUNT,
    "model": VIDEO_MODEL_NAME,
    "ekstra_regex": [],
    "ayar_dokumu": False,
}
# Hesap BAŞARIYLA bitince (tüm videoların üretimi BAŞLADIĞI doğrulanınca) botun açtığı Chrome penceresini kapat.
# Hata/zaman aşımında pencere incelensin diye AÇIK bırakılır. Kapatmak istemezsen: CLOSE_AFTER_STAGES = ()
CLOSE_AFTER_STAGES = ()
CLOSE_DELAY = 8                                  # Başarı bildiriminden sonra kapatmadan önce bekleme (sn)


def _model_regex(model_name):
    """'Omni 1.2 Flash' -> boşlukları esnek, noktaları kaçışlı regex."""
    return r"\s*".join(re.escape(part) for part in model_name.split())


def _video_ui_rules(g):
    """Ayar panelindeki model/en-boy/çözünürlük/süre/adet düğmelerine uyan regex'ler (g: VIDEO_* değerlerini tutan dict)."""
    ratio = g["VIDEO_ASPECT_RATIO"]
    return {
        "model_regex": _model_regex(g["VIDEO_MODEL_NAME"]),
        "extra_regex": [
            rf"(?:^|\s)(?:{re.escape(ratio)}|crop_{re.escape(ratio.replace(':', '_'))})$",
            rf"(?:^|\s){re.escape(g['VIDEO_RESOLUTION'])}",
            rf"(?:^|\s){g['VIDEO_DURATION_SECONDS']}\s*(?:s|sn\.?|sec)$",
            rf"^x{g['VIDEO_OUTPUT_COUNT']}$",
        ],
    }


# Ayar paneli (kayıtlardaki sıra: Video -> Kareler/Frames -> model -> ekstra düğmeler). Regex'ler büyük/küçük harf duyarsız, TR+EN.
VIDEO_UI = {
    "mode_regex": r"(?:^|\s)video$",
    "frames_regex": r"(?:^|\s)(?:frames|kareler)$",
    **_video_ui_rules(globals()),   # model_regex + extra_regex (yukarıdaki VIDEO_* değerlerinden)
    "dump": False,   # düğme listesini artık görmeye gerek yok
}
# ---- görsel paneli (kayıt: Recording_12_20_2026) ----
# Sıra (video ve görsel aşamasında aynı): 1) ajan modu KAPANIR  2) görselde panel açılır -> "Resim" modu seçilir -> panel KAPANIR
# 3) görsel üretimi için ajan modu tekrar açılır (image.js). Panel hiç kullanılmasın istenirse: IMAGE_PANEL = False
IMAGE_PANEL = True
IMAGE_MODEL_NAME = ""        # örn. "Nano Banana 3"; boş = modele dokunma
IMAGE_ASPECT_RATIO = ""      # örn. "16:9"; boş = en-boya dokunma
IMAGE_OUTPUT_COUNT = 0       # örn. 1 -> "x1" düğmesi; 0 = adede dokunma
IMAGE_PANEL_ONLY = False     # True: görsel aşamasında sadece paneli ayarla ve kapat, görsel üretme (run.py image --panel-only)


def _image_ui_rules(g):
    """Görsel ayar panelindeki düğmelere uyan regex'ler (g: IMAGE_* değerlerini tutan dict). Boş ayar -> regex yok -> dokunulmaz."""
    ui = {
        "mode_regex": r"(?:^|\s)(?:resim|görsel|image)$",   # kayıttaki düğme: "Resim"
        "extra_regex": [],
        "dump": False,
    }
    if g["IMAGE_MODEL_NAME"]:
        ui["model_regex"] = _model_regex(g["IMAGE_MODEL_NAME"])
    if g["IMAGE_ASPECT_RATIO"]:
        ui["aspect_regex"] = rf"(?:^|\s){re.escape(g['IMAGE_ASPECT_RATIO'])}"
    if g["IMAGE_OUTPUT_COUNT"]:
        ui["extra_regex"].append(rf"^x{int(g['IMAGE_OUTPUT_COUNT'])}$")
    return ui


IMAGE_UI = _image_ui_rules(globals())
# Hesap başına proje URL'si. Yoksa data/projects.json'daki (project aşaması) URL kullanılır.
VIDEO_PROJECT_URLS = {}

# Çıktı klasörleri (Playwright aşaması için)
CANDIDATE_IMAGES_DIR = os.path.join(BASE_DIR, "Aday_Gorseller")
SELECTED_IMAGES_DIR = os.path.join(BASE_DIR, "Secilen_Gorseller")
FINAL_VIDEOS_DIR = os.path.join(BASE_DIR, "Final_Videolar")

# ---- MCP katmanı ----
# data/dagitim.json : sahnelerin hesaplara dağıtım planı (core/plan.py)
# data/ayarlar.json : İsteğe bağlı çalışma zamanı ayar ezmeleri
DAGITIM_FILE = os.path.join(DATA_DIR, "dagitim.json")
AYARLAR_FILE = os.path.join(DATA_DIR, "ayarlar.json")
_OVERRIDABLE = (
    "HEDEF_PROJE", "IMAGE_CHARACTER", "IMAGE_CHARACTERS", "IMAGE_PROMPT_PRE", "IMAGE_PROMPT_POST", "IMAGE_SCENES_PER_BATCH",
    "VIDEO_JOBS_PER_ACCOUNT", "VIDEO_PROMPT_PRE", "VIDEO_PROMPT_POST", "VIDEO_IMAGES_DIR",
    "VIDEO_ASPECT_RATIO", "VIDEO_RESOLUTION", "VIDEO_DURATION_SECONDS", "VIDEO_OUTPUT_COUNT", "VIDEO_MODEL_NAME", "VIDEO_UPLOAD_ONLY", "VIDEO_NO_GENERATE", "VIDEO_MAX_JOBS",
)


def read_overrides():
    """data/ayarlar.json içeriği (dosya yoksa {}). Bozuk/geçersizse RuntimeError. mcp_server da bunu kullanır."""
    import json
    try:
        with open(AYARLAR_FILE, encoding="utf-8") as f:
            o = json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Ayar dosyası geçerli JSON değil: {AYARLAR_FILE}") from e
    except OSError as e:
        raise RuntimeError(f"Ayar dosyası okunamadı: {AYARLAR_FILE}: {e}") from e
    if not isinstance(o, dict):
        raise RuntimeError(f"Ayar dosyasının kökü JSON nesnesi olmalı: {AYARLAR_FILE}")
    if "VIDEO_UI" in o and not isinstance(o["VIDEO_UI"], dict):
        raise RuntimeError(f"VIDEO_UI ayarı JSON nesnesi olmalı: {AYARLAR_FILE}")
    return o


def _apply_overrides():
    o = read_overrides()
    if not o:
        return
    g = globals()
    for k in _OVERRIDABLE:
        if k in o:
            g[k] = o[k]
    for key in ("VIDEO_ASPECT_RATIO", "VIDEO_RESOLUTION", "VIDEO_MODEL_NAME"):
        if not isinstance(g[key], str) or not g[key].strip():
            raise RuntimeError(f"{key} ayarı boş olmayan metin olmalı: {AYARLAR_FILE}")
    for key in ("VIDEO_DURATION_SECONDS", "VIDEO_OUTPUT_COUNT"):
        if type(g[key]) is not int or g[key] < 1:
            raise RuntimeError(f"{key} pozitif tam sayı olmalı: {AYARLAR_FILE}")
    ui = {**g["VIDEO_UI"], **_video_ui_rules(g)}
    if "VIDEO_UI" in o:
        extra = o["VIDEO_UI"].get("extra_regex", ui["extra_regex"])
        if not isinstance(extra, list) or not all(isinstance(rx, str) for rx in extra):
            raise RuntimeError(f"VIDEO_UI.extra_regex metin listesi olmalı: {AYARLAR_FILE}")
        ui.update(o["VIDEO_UI"])
    g["VIDEO_UI"] = ui


def apply_video_settings(aspect=None, resolution=None, duration=None, count=None, model=None, panel_only=None, upload_only=None, no_generate=None, max_jobs=None):
    """Komut satırı argı (run.py --aspect/--resolution/--duration/--count/--model/--panel-only) ile video ayarlarını ez.
    config.py ve data/ayarlar.json'dan SONRA uygulanır; VIDEO_UI regex'leri yeniden üretilir."""
    g = globals()
    if aspect:
        g["VIDEO_ASPECT_RATIO"] = str(aspect)
    if resolution:
        g["VIDEO_RESOLUTION"] = str(resolution)
    if duration:
        g["VIDEO_DURATION_SECONDS"] = int(duration)
    if count:
        g["VIDEO_OUTPUT_COUNT"] = int(count)
    if model:
        g["VIDEO_MODEL_NAME"] = str(model)
    if panel_only is not None:
        g["VIDEO_PANEL_ONLY"] = bool(panel_only)
    if upload_only is not None:
        g["VIDEO_UPLOAD_ONLY"] = bool(upload_only)
    if no_generate is not None:
        g["VIDEO_NO_GENERATE"] = bool(no_generate)
    if max_jobs:
        g["VIDEO_MAX_JOBS"] = int(max_jobs)
    g["VIDEO_UI"] = {**g["VIDEO_UI"], **_video_ui_rules(g)}


VIDEO_PANEL_ONLY = False   # True: video aşamasında sadece paneli ayarla ve kapat, video üretme (run.py --panel-only)
VIDEO_UPLOAD_ONLY = False  # True: paneli ayarla + plandaki resimleri chatbox'a yükle; prompt yazma, video üretme (run.py --upload-only)
VIDEO_NO_GENERATE = False  # True: resim yükle + prompt yaz ama Oluştur'a BASMA (run.py --no-generate)
VIDEO_MAX_JOBS = 0         # >0: hesap başına en fazla bu kadar iş (plandaki ilk N sahne) (run.py --max-jobs N)

_apply_overrides()

# Panelden kapatılan hesaplar (data/ayarlar.json -> PASIF_HESAPLAR)
TUM_HESAPLAR = list(ACCOUNTS)
_pasif = set(read_overrides().get("PASIF_HESAPLAR", []))
ACCOUNTS = [a for a in TUM_HESAPLAR if a["name"] not in _pasif]
VIDEO_AUTO_ACCOUNTS = [a["name"] for a in ACCOUNTS]
