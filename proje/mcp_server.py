"""FlowOtomasyon MCP sunucusu (stdio).

Beş araç: rename, dagitim, projects, gorsel, video.

Akış (Claude Code üzerinden):
  1) Senaryo -> kural.md'ye göre iki sahne dosyası (girdi/gorseller.txt, girdi/videolar.txt ya da verilen path)
     -> rename: doğrular/kaydeder, İLK dalgayı dağıtır (dagitim), projects aşamasını başlatır (3. aşama)
  2) Project bitince                                 -> gorsel (py run.py; sadece Sezer)
  3) Görselleri VIDEO_IMAGES_DIR'e N.jpg/png koy
  4) Videoları üret (hesaplar paralel)               -> video (py run.py video --parallel N)
  5) Sıradaki sahneler için                          -> dagitim (kaldığı yerden devam; otomatik yeniden dağıtım YOK)
     (+ projects yeni proje adıyla: "projects antik mısır" -> proje adı artık antik mısır)

Başlatma araçları işlemi arka planda başlatıp hemen döner; ilerlemeyi logs/latest.log dosyasından izle.
Project (bul-yoksa-oluştur) ve video hesapları paralel çalışır; görsel aşaması yalnızca Sezer hesabında çalışır.
Sunucu portu sabit (config.SERVER_PORT) olduğu için aynı anda tek aşama çalışır.
"""
import importlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from math import ceil, isfinite

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import config  # noqa: E402
from core import plan, store, scenes as scene_files  # noqa: E402
from stages import image_stage  # noqa: E402

from mcp.server.mcpserver import MCPServer  # noqa: E402

with open(os.path.join(HERE, "kural.md"), encoding="utf-8") as rules_file:
    KURAL_TEXT = rules_file.read()

mcp = MCPServer(
    "flow-otomasyon",
    instructions=(
        "Beş araç: rename (senaryo dosyalarını doğrula/kaydet -> ilk dalgayı dağıt -> projects; dosyadan ya da verilen path'ten okur), "
        "dagitim (son video numarası ve seçili hesap kapasitesine göre kalan sahneleri dağıtır), "
        "projects (dağıtımdaki hesaplarda Flow projesini oluşturur; proje adı verilirse artık o ad kullanılır), "
        "gorsel (tüm sahneleri yalnızca Sezer'de üret), video (dağıtım planına göre paralel üret). "
        "Her aşamadan sonra sonuçtaki 'sor' alanındaki soruyu kullanıcıya sor; onay almadan sonraki aşamaya geçme. "
        "Her video promptunda (videolar.txt, İngilizce) çift tırnaklı replik ZORUNLUDUR. "
        "Kural dosyası:\n\n" + KURAL_TEXT
    ),
)

PY = os.environ.get("FLOW_PYTHON") or sys.executable
INPUT_DIR = config.INPUT_DIR
GORSEL_FILE = os.path.join(INPUT_DIR, "gorseller.txt")
VIDEO_FILE = os.path.join(INPUT_DIR, "videolar.txt")
LOG_FILE = os.path.join(HERE, "logs", "latest.log")
IMG_EXTS = scene_files.IMG_EXTS

_state = {"proc": None, "stage": None, "started": None, "cmd": None}


# ----------------------------------------------------------------------------- yardımcılar
def _overrides() -> dict:
    return config.read_overrides()


def _save_overrides(o: dict) -> None:
    os.makedirs(config.DATA_DIR, exist_ok=True)
    with open(config.AYARLAR_FILE, "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, indent=2)


# config.py / data/ayarlar.json değiştiğinde (mtime) config'in yeniden yüklenmesi için izlenen dosyalar.
_CONFIG_WATCH = (config.__file__, config.AYARLAR_FILE)


def _config_stamp() -> tuple:
    stamp = []
    for path in _CONFIG_WATCH:
        try:
            stamp.append(os.stat(path).st_mtime_ns)
        except OSError:
            stamp.append(None)
    return tuple(stamp)


_config_seen = _config_stamp()


def _cfg(key: str):
    """Değişkenlerin TEK kaynağı config.py. MCP süreci uzun yaşadığı için config.py veya data/ayarlar.json
    değiştiyse (mtime) config yeniden yüklenir; böylece config.py'de yaptığın değişiklik MCP'yi yeniden başlatmadan
    geçerli olur. Değişmediyse yeniden yükleme yapılmaz (eskiden her okumada reload vardı: sahne başına iki kez
    dosya okuyup derliyor ve testlerdeki config yamalarını eziyordu)."""
    global _config_seen
    stamp = _config_stamp()
    if stamp != _config_seen:
        importlib.reload(config)
        _config_seen = stamp
    return getattr(config, key)


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _running() -> bool:
    p = _state["proc"]
    return p is not None and p.poll() is None


def _port_busy() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.SERVER_PORT)) == 0


def _all_names() -> list[str]:
    return [a["name"] for a in _cfg("ACCOUNTS")]


def _check_names(names: list[str] | None, allowed: list[str]) -> tuple[list[str], str | None]:
    names = list(dict.fromkeys(names)) if names else list(allowed)
    unknown = [n for n in names if n not in allowed]
    if unknown:
        return names, f"Bilinmeyen/plan dışı hesap: {unknown}. Geçerli: {allowed}"
    return names, None


def _missing_projects(names: list[str]) -> list[str]:
    hedef = _cfg("HEDEF_PROJE")
    return [n for n in names if not store.get_project_url(n, hedef)]


SOR_GORSEL = ("Projeler hazır olunca görsel üretimine (gorsel, Sezer hesabında) geçeyim mi? "
              "Görselleri ChatGPT'den alacaksan görsel adımını atlayıp video aşamasına geçebiliriz.")


def _sor(res: dict, soru: str) -> dict:
    """Her aşamadan sonra Claude'un kullanıcıya soracağı soru (CLAUDE.md: onaysız sonraki aşamaya geçme)."""
    if isinstance(res, dict) and res.get("ok"):
        res["sor"] = soru
    return res


def _launch(stage: str, names: list[str], extra: list[str] | None = None, aralik_sn: float = 5.0,
            paralel: int | None = None) -> dict:
    if not names:
        return {"ok": False, "hata": "Başlatmak için en az bir hesap seçilmeli."}
    if not isinstance(aralik_sn, (int, float)) or not isfinite(aralik_sn) or aralik_sn < 0:
        return {"ok": False, "hata": "aralik_sn sonlu ve negatif olmayan bir sayı olmalı."}
    if _running():
        return {"ok": False, "hata": f"'{_state['stage']}' aşaması zaten çalışıyor (pid {_state['proc'].pid}). Bitmesini bekle veya durdur()."}
    if _port_busy():
        return {"ok": False, "hata": f"Port {config.SERVER_PORT} dolu: başka bir run.py aşaması çalışıyor olabilir. logs/latest.log dosyasını kontrol et."}
    cmd = [PY, "run.py"]
    if stage != "image":
        cmd.append(stage)
    workers = paralel if paralel and paralel > 0 else max(1, len(names))
    cmd += ["--parallel", str(workers), "--stagger", str(aralik_sn), "--only", ",".join(names)]
    cmd += extra or []
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(cmd, cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, **kw)
    _state.update(proc=proc, stage=stage, started=time.strftime("%H:%M:%S"), cmd=" ".join(cmd))
    return {
        "ok": True, "asama": stage, "pid": proc.pid, "hesaplar": names,
        "paralel": workers, "baslangic": _state["started"],
        "not": "İşlem arka planda başladı. logs/latest.log dosyasından ilerlemeyi takip et.",
    }


# ----------------------------------------------------------------------------- sahne doğrulama
SPLIT = scene_files.SCENE_SPLIT
HEAD = re.compile(r"\*\*SAHNE\s*(\d+)\s*:\s*(.*?)\*\*")
EN = re.compile(r"(?m)^\s*-\s*\*\*İngilizce:\*\*\s*`([^`\r\n]+)`\s*$")
CAMERA = re.compile(r"\b(pans?|zooms?|dolly|tracking shot|camera (?:moves?|pushes|pulls|pans))\b|kamera (?:hareket|yaklaş|uzaklaş)", re.I)
# Video promptunda replik = çift tırnak içinde en az 2 karakterlik konuşma: @mandy says: "Bu da ne?"
DIALOGUE = re.compile(r'"[^"\r\n]{2,}"|“[^”\r\n]{2,}”')


_IMG_EN_PROMPT = re.compile(
    r"(?:Start Scene Görsel Promptu \(EN\)|Start Image Prompt):[ \t]*\n?(.+?)(?=\n[ \t]*-{3,}[ \t]*(?:\n|\Z)|\Z)", re.S | re.I)
_VID_EN_PROMPT = re.compile(
    r"(?:Video Hareket Promptu \(EN\)|Video Prompt):[ \t]*\n?(.+?)(?=\n[ \t]*-{3,}[ \t]*(?:\n|\Z)|\Z)", re.S | re.I)
# Yeni biçimde replik satırı: '[0-8 sn] @MANDY: I have until sunset...'
DIALOGUE_LINE = re.compile(r"(?m)^[ \t]*\[[^\]\r\n]+\][ \t]*[^\r\n:]{1,40}:[ \t]*\S.*$")
_HEAD_PREFIX = re.compile(r"^[ \t]*(?:\*\*)?[ \t]*(?:SAHNE|SCENE)[ \t]*\d+[ \t]*[:.\-]?[ \t]*", re.I)


def _parse_scenes(text: str, dosya: str) -> tuple[list[dict], list[str], list[str]]:
    """Biçimi kendisi seçer: satır başında '**SAHNE N' varsa eski biçim, yoksa yeni 'SCENE N:' biçimi."""
    if re.search(r"(?m)^[ \t]*\*\*SAHNE\s*\d+", text):
        return _parse_scenes_old(text, dosya)
    return _parse_scenes_new(text, dosya)


def _parse_scenes_new(text: str, dosya: str) -> tuple[list[dict], list[str], list[str]]:
    """Yeni biçim: 'SCENE N: Başlık | @mandy' blokları; görselde 'Start Scene Görsel Promptu (EN):',
    videoda 'Video Hareket Promptu (EN):' + '[0-8 sn] @MANDY: ...' replik satırı zorunlu."""
    errors, warnings, scenes = [], [], []
    text = text.lstrip("\ufeff")   # BOM'lu dosyada ilk 'SCENE 1' satır başı sayılmaz
    heads = list(scene_files.SCENE_HEAD.finditer(text))
    pre = text[: heads[0].start()].strip() if heads else ""
    if pre:
        errors.append(f"{dosya}: ilk sahneden önce fazladan metin var: {pre[:60]!r}")
    if re.search(r"^\s*```", text, re.M):
        errors.append(f"{dosya}: kod bloğu çiti (```) olmamalı.")
    is_image_file = dosya == "gorseller.txt"
    if is_image_file:
        char_name = str(_cfg("IMAGE_CHARACTER") or "").strip()
        name_rx = (re.compile(rf"(?<![\wçğıöşüÇĞİÖŞÜ@]){re.escape(char_name)}(?![\wçğıöşüÇĞİÖŞÜ])", re.I)
                   if char_name else None)
        char_rx = re.compile(str(_cfg("IMAGE_CHARACTER_REGEX")), re.I)
        tag_rx = re.compile(r"@[A-Za-z][\w]*")
    for block in scene_files.split_scenes(text):
        m = scene_files.SCENE_HEAD.match(block)
        n = int(m.group(1))
        first_line = block.splitlines()[0]
        title = _HEAD_PREFIX.sub("", first_line, count=1).strip(" *\t")
        tag = f"{dosya} SCENE {n}"
        if not title:
            errors.append(f"{tag}: başlık boş.")
        if is_image_file:
            en = _IMG_EN_PROMPT.search(block)
            if not en or not en.group(1).strip():
                errors.append(f"{tag}: 'Start Image Prompt:' alanı yok/boş.")
            else:
                if cam := CAMERA.search(en.group(1)):
                    warnings.append(f"{tag}: görsel promptunda kamera/video hareketi var gibi: {cam.group(0)!r}")
                if name_rx and name_rx.search(block[len(first_line):]):
                    errors.append(
                        f"{tag}: ana karakter adı '{char_name}' '@'siz yazılmış. '@{char_name}' etiketini olduğu gibi yaz "
                        f"ya da 'Karakter' / 'Character' kullan."
                    )
                elif not char_rx.search(block) and not tag_rx.search(block):
                    warnings.append(f"{tag}: '@etiket' veya 'Karakter'/'Character' yok; bu sahnede karakter etiketi eklenmez.")
        else:
            en = _VID_EN_PROMPT.search(block)
            if not en or not en.group(1).strip():
                errors.append(f"{tag}: 'Video Prompt:' alanı yok/boş.")
            if not DIALOGUE_LINE.search(block):
                errors.append(
                    f"{tag}: REPLİK yok. Her video sahnesinde '[0-8 sn] @MANDY: ...' biçiminde konuşma satırı olmalı."
                )
        scenes.append({"n": n, "title": title})
    nums = [s["n"] for s in scenes]
    if len(set(nums)) != len(nums):
        errors.append(f"{dosya}: tekrar eden sahne numarası var: {sorted({x for x in nums if nums.count(x) > 1})}")
    if nums != sorted(nums):
        errors.append(f"{dosya}: sahne numaraları artan sırada değil.")
    if nums and nums != list(range(1, len(nums) + 1)):
        warnings.append(f"{dosya}: numaralar 1..{len(nums)} sıralı değil: {nums}")
    if not scenes:
        errors.append(f"{dosya}: hiç sahne yok.")
    return scenes, errors, warnings


def _parse_scenes_old(text: str, dosya: str) -> tuple[list[dict], list[str], list[str]]:
    errors, warnings, scenes = [], [], []
    parts = SPLIT.split(text)
    pre = parts[0].strip()
    if pre:
        errors.append(f"{dosya}: ilk sahneden önce fazladan metin var: {pre[:60]!r}")
    if re.search(r"^\s*```", text, re.M):
        errors.append(f"{dosya}: kod bloğu çiti (```) olmamalı.")
    is_image_file = dosya == "gorseller.txt"
    if is_image_file:   # config okumaları sahne başına değil, bir kez yapılır
        char_name = str(_cfg("IMAGE_CHARACTER") or "").strip()
        # '@' ile başlayan etiketler (@mandy, @eszti ...) olduğu gibi KALIR: hata değil, değiştirilmez.
        # Sadece '@'siz çıplak ad (Mandy) hata sayılır.
        name_rx = (re.compile(rf"(?<![\wçğıöşüÇĞİÖŞÜ@]){re.escape(char_name)}(?![\wçğıöşüÇĞİÖŞÜ])", re.I)
                   if char_name else None)
        char_rx = re.compile(str(_cfg("IMAGE_CHARACTER_REGEX")), re.I)
        tag_rx = re.compile(r"@[A-Za-z][\w]*")
    for part in parts[1:]:
        m = HEAD.match(part)
        if not m:
            errors.append(f"{dosya}: başlık biçimi bozuk (beklenen '**SAHNE N: Başlık**'): {part[:50]!r}")
            continue
        n, title = int(m.group(1)), m.group(2).strip()
        tag = f"{dosya} SAHNE {n}"
        if part.count("**İngilizce:**") != 1:
            errors.append(f"{tag}: tam bir adet '**İngilizce:**' alanı olmalı.")
        en = EN.findall(part)
        if len(en) != 1:
            errors.append(f"{tag}: İngilizce prompt tek bir ters tırnak (`...`) içinde olmalı.")
        elif is_image_file and (cam := CAMERA.search(en[0])):
            warnings.append(f"{tag}: görsel promptunda kamera/video hareketi var gibi: {cam.group(0)!r}")
        elif dosya == "videolar.txt" and not DIALOGUE.search(en[0]):
            errors.append(
                f"{tag}: video promptunda REPLİK yok. Her video promptunda çift tırnaklı konuşma olmalı, "
                f"ör. @mandy says: \"...\"."
            )
        if is_image_file:
            body = part[m.end():]
            if name_rx and name_rx.search(body):
                errors.append(
                    f"{tag}: ana karakter adı '{char_name}' '@'siz yazılmış. Ya '@{char_name}' (veya @{char_name}2) etiketini olduğu gibi yaz "
                    f"ya da 'Karakter' (Türkçe) / 'Character' (İngilizce) kullan."
                )
            elif not char_rx.search(body) and not tag_rx.search(body):
                warnings.append(f"{tag}: '@etiket' veya 'Karakter'/'Character' yok; bu sahnede karakter etiketi eklenmez.")
        scenes.append({"n": n, "title": title})
    nums = [s["n"] for s in scenes]
    if len(set(nums)) != len(nums):
        errors.append(f"{dosya}: tekrar eden sahne numarası var: {sorted({x for x in nums if nums.count(x) > 1})}")
    if nums != sorted(nums):
        errors.append(f"{dosya}: sahne numaraları artan sırada değil.")
    if nums and nums != list(range(1, len(nums) + 1)):
        warnings.append(f"{dosya}: numaralar 1..{len(nums)} sıralı değil: {nums}")
    if not scenes:
        errors.append(f"{dosya}: hiç sahne yok.")
    return scenes, errors, warnings


def _backup_and_write(path: str, content: str) -> None:
    os.makedirs(INPUT_DIR, exist_ok=True)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        bdir = os.path.join(INPUT_DIR, "yedek")
        os.makedirs(bdir, exist_ok=True)
        base, ext = os.path.splitext(os.path.basename(path))
        shutil.copy2(path, os.path.join(bdir, f"{base}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{ext}"))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content.strip() + "\n")


def _tam_yol(path: str) -> str:
    """Birleşmiş senaryonun kopyası (girdi/ üzerine yeni parti yazılsa da öncekiler kaybolmaz)."""
    return os.path.join(os.path.dirname(path), "tam", os.path.basename(path))


def _partiyi_birlestir(yeni: str, path: str) -> tuple[str, str | None]:
    """10'arlı partiler: 'SCENE 11...' metnini kayıtlı senaryoya sahne numarasına göre ekler/günceller.

    1'den başlayan ve kayıtlıyla başlıkları uyuşmayan metin yeni senaryodur (olduğu gibi döner).
    """
    kaynak = _tam_yol(path)
    if not os.path.exists(kaynak):
        kaynak = path
    if not os.path.exists(kaynak):
        return yeni, None

    def bloklar(text):
        out = {}
        for b in scene_files.split_scenes(text.lstrip("\ufeff")):
            n = int(scene_files.SCENE_HEAD.match(b).group(1))
            out[n] = re.sub(r"\n[ \t]*-{3,}[ \t]*$", "", b).strip()
        return out

    eski_text = _read(kaynak)
    if any(re.search(r"(?m)^[ \t]*\*\*SAHNE", t) for t in (eski_text, yeni)):
        return yeni, None
    eski, gelen = bloklar(eski_text), bloklar(yeni)
    if not eski or not gelen:
        return yeni, None
    ilk = min(gelen)
    duzeltme = all(n in eski and eski[n].splitlines()[0] == b.splitlines()[0] for n, b in gelen.items())
    if ilk == 1 and not duzeltme:
        return yeni, None
    if ilk > max(eski) + 1:
        return yeni, f"Parti atlanmış: kayıtlı son sahne {max(eski)}, gelen ilk sahne {ilk}."
    tum = {**eski, **gelen}
    return "\n\n----------\n\n".join(tum[n] for n in sorted(tum)), None


def _scene_numbers() -> tuple[list[int], str | None]:
    """İki sahne dosyasından (eşleşen) sahne numaraları."""
    for p in (GORSEL_FILE, VIDEO_FILE):
        if not os.path.exists(p):
            return [], f"Dosya yok: {p}"
    g, eg, _ = _parse_scenes(_read(GORSEL_FILE), "gorseller.txt")
    v, ev, _ = _parse_scenes(_read(VIDEO_FILE), "videolar.txt")
    if eg or ev:
        return [], "Sahne dosyaları geçersiz: " + " | ".join((eg + ev)[:5])
    if [(s["n"], s["title"]) for s in g] != [(s["n"], s["title"]) for s in v]:
        return [], "gorseller.txt ve videolar.txt sahne numaraları/başlıkları/sırası eşleşmiyor."
    return [s["n"] for s in g], None


def _saved_signature() -> list | None:
    """Diskteki gorseller.txt'nin [(sahne_no, başlık), ...] imzası; dosya yoksa/okunamazsa None."""
    try:
        s, _, _ = _parse_scenes(_read(GORSEL_FILE), "gorseller.txt")
    except OSError:
        return None
    return [(x["n"], x["title"]) for x in s] or None


def _resolve_scene_text(txt: str, yol: str, default_path: str, label: str) -> tuple[str, str | None]:
    """Sahne metni kaynağı: önce verilen metin, sonra verilen path, sonra girdi/ altındaki varsayılan dosya."""
    if txt and txt.strip():
        return txt, None
    path = (yol or "").strip().strip('"') or default_path
    path = os.path.expandvars(os.path.expanduser(path))
    if not os.path.isabs(path):
        path = os.path.join(HERE, path)
    if os.path.isdir(path):   # klasör verildiyse içindeki varsayılan dosya adı (gorseller.txt / videolar.txt)
        path = os.path.join(path, os.path.basename(default_path))
    if not os.path.exists(path) and os.path.basename(path) == "gorseller.txt":
        alt = os.path.join(os.path.dirname(path), "görseller.txt")   # Türkçe karakterli ad da kabul
        if os.path.exists(alt):
            path = alt
    try:
        return _read(path), None
    except OSError as e:
        return "", f"{label} okunamadı: {path} ({e.strerror or e})"


# ----------------------------------------------------------------------------- ARAÇLAR: sahneler
def sahneleri_kaydet(gorseller_txt: str, videolar_txt: str) -> dict:
    """kural.md biçimindeki iki sahne dosyasını doğrulayıp girdi/gorseller.txt ve girdi/videolar.txt olarak yazar.

    Her iki metinde de sahne numaraları, başlıklar ve sıra birebir aynı olmalı. Hata varsa HİÇBİR dosya yazılmaz.
    Eski dosyalar girdi/yedek/ altına yedeklenir. Yeni sahne partisinde sahne imleci başa alınır;
    hesap imleci ve dalga geçmişi korunur.
    """
    g, eg, wg = _parse_scenes(gorseller_txt, "gorseller.txt")
    v, ev, wv = _parse_scenes(videolar_txt, "videolar.txt")
    errors = eg + ev
    if not errors and [(s["n"], s["title"]) for s in g] != [(s["n"], s["title"]) for s in v]:
        errors.append("İki dosyanın sahne numaraları/başlıkları/sırası eşleşmiyor.")
    if errors:
        return {"ok": False, "yazildi": False, "hatalar": errors, "uyarilar": wg + wv}
    gorseller_txt, h1 = _partiyi_birlestir(gorseller_txt, GORSEL_FILE)
    videolar_txt, h2 = _partiyi_birlestir(videolar_txt, VIDEO_FILE)
    if h1 or h2:
        return {"ok": False, "yazildi": False, "hatalar": [h for h in (h1, h2) if h], "uyarilar": []}
    g, eg, wg = _parse_scenes(gorseller_txt, "gorseller.txt")
    v, ev, wv = _parse_scenes(videolar_txt, "videolar.txt")
    if eg or ev or [(s["n"], s["title"]) for s in g] != [(s["n"], s["title"]) for s in v]:
        return {"ok": False, "yazildi": False, "uyarilar": wg + wv,
                "hatalar": eg + ev or ["Birleşen iki dosyanın sahneleri eşleşmiyor."]}
    kayitli = _tam_yol(GORSEL_FILE)
    if os.path.exists(kayitli):
        old_sig = [(s["n"], s["title"]) for s in _parse_scenes(_read(kayitli), "gorseller.txt")[0]]
    else:
        old_sig = _saved_signature()
    new_sig = [(s["n"], s["title"]) for s in g]
    _backup_and_write(GORSEL_FILE, gorseller_txt)
    _backup_and_write(VIDEO_FILE, videolar_txt)
    # Aynı sahne kümesindeki prompt düzeltmesinde ilerlemeyi koru.
    state = plan.load_state()
    same = bool(old_sig) and new_sig[:len(old_sig)] == old_sig and state is not None
    eklenen = len(new_sig) - len(old_sig) if same else len(new_sig)
    if not same:
        plan.start_batch([n for n, _ in new_sig])
    elif len(new_sig) > len(old_sig):
        plan.save_state(state)
    for path, metin in ((GORSEL_FILE, gorseller_txt), (VIDEO_FILE, videolar_txt)):
        os.makedirs(os.path.dirname(_tam_yol(path)), exist_ok=True)
        with open(_tam_yol(path), "w", encoding="utf-8", newline="\n") as f:
            f.write(metin.strip() + "\n")
    if same and eklenen:
        not_ = f"{eklenen} yeni sahne eklendi; son video numarası korundu."
    elif same:
        not_ = "Sahne no/başlıklar değişmedi: son video numarası korundu."
    else:
        not_ = "Yeni parti için sahne dağıtımı baştan hesaplanır."
    return {"ok": True, "yazildi": True, "sahne_sayisi": len(g), "eklenen_sahne_sayisi": eklenen,
            "uyarilar": wg + wv, "ayni_senaryo": same, "not": not_}


def sahneleri_dagit(sahne_per_hesap: int = 0, hesaplar: list[str] | None = None,
                    bastan: bool = False, baslangic_sahne: int = 0, baslangic_hesap: str = "") -> dict:
    """Sıradaki sahneleri hesaplara dağıtır ve data/dagitim.json'a yazar.

    Kapasite = seçili hesap sayısı x VIDEO_JOBS_PER_ACCOUNT. İlerleme son video ve mevcut plandan,
    hesap sırası da her çağrıda seçili hesaplardan hesaplanır.
    bastan=True -> ilk sahneden başla. baslangic_sahne=N -> bu sefer N. sahneden başla.
    """
    if sahne_per_hesap < 0 or baslangic_sahne < 0:
        return {"ok": False, "hata": "sahne_per_hesap ve baslangic_sahne negatif olamaz."}
    names, err = _check_names(hesaplar, _all_names())
    if err:
        return {"ok": False, "hata": err}
    per = sahne_per_hesap if sahne_per_hesap > 0 else int(_cfg("VIDEO_JOBS_PER_ACCOUNT"))
    if per < 1:
        return {"ok": False, "hata": "VIDEO_JOBS_PER_ACCOUNT (hesap başına iş) en az 1 olmalı."}
    if baslangic_hesap and baslangic_hesap not in names:
        return {"ok": False, "hata": f"Başlangıç hesabı aktif değil: {baslangic_hesap}"}
    nums, err = _scene_numbers()   # sahne numaraları txt dosyalarından
    if err:
        return {"ok": False, "hata": err}
    if bastan:
        plan.clear()  # ilk sahne, seçili ilk hesap
    start = baslangic_sahne if baslangic_sahne or bastan else 0
    dist, state = plan.next_wave(nums, names, per, start=start,
                                 ring=_all_names(), first=baslangic_hesap)
    if not dist:
        return {"ok": True, "tamamlandi": True, "dagitim": plan.load(), "toplam_sahne": len(nums),
                "not": "Dağıtılacak sahne kalmadı (hepsi dağıtıldı). Baştan başlamak için bastan=True, belirli sahneden "
                       "başlamak için baslangic_sahne=N ver."}
    plan.save(dist)
    plan.save_state(state)
    return {"ok": True, "sahne_per_hesap": per, "dagitim": dist,
            "toplam_sahne": len(nums), "sonraki_sahne": state["sonraki_sahne"], "kalan_sahne": state["kalan_sahne"],
            "kalan_aralik": state.get("kalan_aralik"), "sonraki_hesap": state.get("sonraki_hesap"),
            "not": f"Sonraki dağıtım: {state['sonraki_hesap']} hesabı, {state['sonraki_sahne']}. sahne."}


def dagitim_onizle(hesaplar: list[str], bastan: bool = False, baslangic_sahne: int = 0,
                   baslangic_hesap: str = "") -> dict:
    """Seçili hesaplar için sıradaki dalgayı hesaplar, dosyalara yazmaz."""
    if not hesaplar:
        return {"ok": False, "hata": "Önizleme için en az bir hesap seçilmeli."}
    names, err = _check_names(hesaplar, _all_names())
    if err:
        return {"ok": False, "hata": err}
    per = int(_cfg("VIDEO_JOBS_PER_ACCOUNT"))
    if per < 1:
        return {"ok": False, "hata": "VIDEO_JOBS_PER_ACCOUNT (hesap başına iş) en az 1 olmalı."}
    if baslangic_hesap and baslangic_hesap not in names:
        return {"ok": False, "hata": f"Başlangıç hesabı aktif değil: {baslangic_hesap}"}
    nums, err = _scene_numbers()
    if err:
        return {"ok": False, "hata": err}
    start = baslangic_sahne if baslangic_sahne or bastan else 0
    dist, state = plan.next_wave(nums, names, per, start=start,
                                 ring=_all_names(), sifirdan=bastan, first=baslangic_hesap)
    if not dist:
        return {"ok": True, "tamamlandi": True, "onizleme": True, "dagitim": {},
                "toplam_sahne": len(nums), "not": "Dağıtılacak sahne kalmadı."}
    return {
        "ok": True, "onizleme": True,
        "sahne_per_hesap": per, "dagitim": dist, "toplam_sahne": len(nums),
        "sonraki_sahne": state["sonraki_sahne"], "kalan_sahne": state["kalan_sahne"],
        "kalan_aralik": state.get("kalan_aralik"), "sonraki_hesap": state.get("sonraki_hesap"),
    }


def senaryo_akisini_baslat(gorseller_txt: str = "", videolar_txt: str = "", sahne_per_hesap: int = 0,
                           hesaplar: list[str] | None = None, aralik_sn: float = 0.0,
                           gorseller_yol: str = "", videolar_yol: str = "", proje_adi: str = "") -> dict:
    """Sahne dosyalarını (metin / verilen path / girdi/ varsayılanı) doğrular+kaydeder, İLK dalgayı dağıtır, projects'i başlatır.

    Görsel üretimini başlatmaz; project aşaması tamamlanınca gorsel aracı çağrılır.
    Sahne kümesi değişmediyse (ör. prompt düzeltmesi) dağıtım korunur; yeni sahneler eklendiyse
    ilerleme son video numarası ve seçili hesap kapasitesinden hesaplanır.
    """
    names, err = _check_names(hesaplar, _all_names())
    if err:
        return {"ok": False, "adim": "hesap doğrulama", "hata": err}
    if sahne_per_hesap < 0:
        return {"ok": False, "adim": "sahne dağıtımı", "hata": "sahne_per_hesap negatif olamaz."}
    gorseller_txt, e1 = _resolve_scene_text(gorseller_txt, gorseller_yol, GORSEL_FILE, "gorseller")
    videolar_txt, e2 = _resolve_scene_text(videolar_txt, videolar_yol, VIDEO_FILE, "videolar")
    if e1 or e2:
        return {"ok": False, "adim": "dosya okuma", "hatalar": [e for e in (e1, e2) if e]}
    g, eg, _ = _parse_scenes(gorseller_txt, "gorseller.txt")
    v, ev, _ = _parse_scenes(videolar_txt, "videolar.txt")
    if eg or ev or [(s["n"], s["title"]) for s in g] != [(s["n"], s["title"]) for s in v]:
        return {
            "ok": False,
            "adim": "sahne doğrulama",
            "hatalar": eg + ev + (["İki dosyanın sahne numaraları/başlıkları/sırası eşleşmiyor."]
                                      if not eg and not ev else []),
        }
    saved = sahneleri_kaydet(gorseller_txt, videolar_txt)
    if not saved["ok"]:
        return {"ok": False, "adim": "sahne doğrulama", "sonuc": saved}
    if saved.get("ayni_senaryo") and not saved.get("eklenen_sahne_sayisi"):
        # Dağıtımı yeniden yapma: mevcut plan + kaldığı yer korunur.
        distribution = {"ok": True, "korundu": True, "dagitim": plan.load(), "durum": plan.load_state()}
        if not distribution["dagitim"]:
            distribution = sahneleri_dagit(sahne_per_hesap=sahne_per_hesap, hesaplar=names)
    else:
        distribution = sahneleri_dagit(sahne_per_hesap=sahne_per_hesap, hesaplar=names)
    if not distribution["ok"]:
        return {"ok": False, "adim": "sahne dağıtımı", "sahneler_kaydedildi": True, "sonuc": distribution}
    projects = proje_olustur(proje_adi=proje_adi, aralik_sn=aralik_sn)
    return {
        "ok": projects.get("ok", False),
        "sahneler": saved,
        "dagitim": distribution,
        "projeler": projects,
        "sonraki_adim": "Project işlemi tamamlanınca gorsel aracını çağır.",
        "sor": SOR_GORSEL,
    }


def proje_olustur(proje_adi: str = "", aralik_sn: float = 0.0, zorla: bool = False) -> dict:
    """Tüm aktif hesaplarda Flow projesini oluşturur.

    proje_adi verilirse artık o ad kullanılır (data/ayarlar.json -> HEDEF_PROJE); verilmezse config.py'deki HEDEF_PROJE.
    Kayıtlı proje URL'leri hesapların atlanmasına neden olmaz; zorla parametresi geriye uyumluluk içindir.
    """
    proje_adi = (proje_adi or "").strip()
    if proje_adi and proje_adi != _cfg("HEDEF_PROJE"):
        o = _overrides()
        o["HEDEF_PROJE"] = proje_adi
        _save_overrides(o)
    plan_names = _all_names()   # dağıtım planından bağımsız: tüm aktif hesaplar
    need = plan_names
    hedef = _cfg("HEDEF_PROJE")
    if not need:
        return {"ok": True, "atlandi": True, "hesaplar": [], "proje": hedef,
                "not": f"Aktif hesapların hepsinde '{hedef}' projesi zaten kayıtlı; project aşaması çalıştırılmadı (zorla=True ile yeniden bul/oluştur).",
                "sor": SOR_GORSEL}
    res = proje_baslat(hesaplar=need, aralik_sn=aralik_sn)
    res["proje"] = hedef
    res["zaten_kayitli_atlananlar"] = [n for n in plan_names if n not in need]
    return _sor(res, SOR_GORSEL)


@mcp.tool()
def rename(gorseller_txt: str = "", videolar_txt: str = "",
           gorseller_yol: str = "", videolar_yol: str = "", proje_adi: str = "",
           hesaplar: list[str] | None = None, aralik_sn: float = 0.0) -> dict:
    """Sohbetteki senaryoyu kural.md kurallarına göre iki sahne metnine dönüştürüp akışı başlat.

    Claude: olay sırasını koru; görsel ve video listelerinde başlık/numara/sıra aynı olsun.
    Her sahne biçimi (sahneler '----------' ile ayrılır):
    SCENE N: Başlık (Başlangıç - Bitiş) | @mandy
    Dialogue:
    [0-4 s] @MANDY: ...
    Start Image Prompt:   (videolar metninde: Video Prompt:)
    ...
    Görsel İngilizcesi tek durağan kare olmalı (kamera/zaman hareketi yok); video İngilizcesi
    aynı sahnede tek kesintisiz eylem olmalı. Yeni olay/karakter uydurma; sahne dışı metin veya kod çiti ekleme.
    ÖNEMLİ: karakter etiketleri @mandy ve @eszti (başında @ ile) hem gorseller_txt hem videolar_txt içinde OLDUĞU GİBİ
    yazılır; araç ve bot bunları değiştirmez. Çıplak "Mandy" (@'siz) yazma. Süre/çözünürlük/model prompta yazılmaz,
    config.py'den okunur (şu an VIDEO_DURATION_SECONDS=8; prompta "8-second" yazılabilir ama başka süre yazma).
    Kaynak: "rename" -> girdi/gorseller.txt + girdi/videolar.txt okunur; "rename <path>" -> verilen path (dosya ya da klasör)
    okunur. sahneler.txt artık yok. Dosyalar hazırsa Claude metin üretmez, araç dosyaları doğrudan okur; yoksa kullanıcının
    senaryosundan gorseller + videolar sahne metinlerini üretir. videolar içinde İngilizce replik satırı zorunlu.
    Metin üretildiyse gorseller_txt ve videolar_txt alanlarına gönderilir.
    Kullanıcı hazır dosya verdiyse metni kopyalamak yerine gorseller_yol / videolar_yol (dosya yolu) verilir;
    metin ve yol ikisi de boşsa girdi/gorseller.txt ve girdi/videolar.txt okunur. proje_adi verilirse proje adı o olur.
    Araç doğrular, dosyalara kaydeder, dağıtır ve project aşamasını başlatır; görsel/video üretmez.
    """
    # Hesap başına sahne sayısı config.py -> VIDEO_JOBS_PER_ACCOUNT'tan gelir (rename'de ayrıca verilmez).
    return senaryo_akisini_baslat(
        gorseller_txt, videolar_txt,
        hesaplar=hesaplar, aralik_sn=aralik_sn,
        gorseller_yol=gorseller_yol, videolar_yol=videolar_yol, proje_adi=proje_adi,
    )


@mcp.tool()
def dagitim(hesaplar: list[str] | None = None, bastan: bool = False, baslangic_sahne: int = 0) -> dict:
    """Sıradaki sahneleri hesaplara BİR KEZ dağıtır (tek dalga) ve kaldığı yeri not eder.

    Dalga büyüklüğü seçili hesap sayısı x VIDEO_JOBS_PER_ACCOUNT'tır. Son video numarası tutulur;
    sahne ve hesap sırası her çağrıda mevcut dağıtım planı ve seçili hesaplardan hesaplanır.
    bastan=True: dağıtımı ilk sahneden başlat. baslangic_sahne=N: bu sefer N. sahneden başla.
    """
    res = sahneleri_dagit(hesaplar=hesaplar, bastan=bastan, baslangic_sahne=baslangic_sahne)
    if res.get("ok") and not res.get("tamamlandi"):
        eksik = _missing_projects(list(res["dagitim"]))
        if eksik:
            res["sor"] = f"Dağıtım tamam. {eksik} hesaplarında proje yok: projeleri oluşturayım mı (projects)?"
        else:
            res["sor"] = ("Dağıtım tamam, projeler hazır. Görselleri VIDEO_IMAGES_DIR'e N.jpg/png olarak koyduysan "
                          "video üretimine geçeyim mi?")
    elif res.get("ok"):
        res["sor"] = "Dağıtılacak sahne kalmadı. Baştan başlayayım mı (bastan=True) ya da belirli bir sahneden mi?"
    return res


@mcp.tool()
def projects(proje_adi: str = "", aralik_sn: float = 0.0, zorla: bool = False) -> dict:
    """Tüm aktif hesaplarda Flow projesini paralel bulur, yoksa oluşturur (create or find).

    Kayıtlı URL'ler hesapları atlamak için kullanılmaz. zorla parametresi geriye uyumluluk içindir.
    proje_adi verilirse (ör. "antik mısır") proje adı artık o olur; verilmezse config.py'deki HEDEF_PROJE kullanılır.
    """
    return proje_olustur(proje_adi=proje_adi, aralik_sn=aralik_sn, zorla=zorla)


# ----------------------------------------------------------------------------- ARAÇLAR: aşamalar
def proje_baslat(hesaplar: list[str] | None = None, aralik_sn: float = 0.0) -> dict:
    """Her hesapta Flow projesini (HEDEF_PROJE) bulur, yoksa oluşturur ve URL'sini data/projects.json'a yazar. Hesaplar paralel çalışır.

    hesaplar verilmezse tüm hesaplar. Görsel/video aşamasından önce bir kez çalıştırılmalı.
    """
    names, err = _check_names(hesaplar, _all_names())
    if err:
        return {"ok": False, "hata": err}
    return _launch("project", names, aralik_sn=aralik_sn)


def gorselleri_uret(karakter: str = "", aralik_sn: float = 5.0) -> dict:
    """Gorseller.txt içindeki tüm sahneleri yalnızca Sezer hesabında üretir."""
    if not os.path.exists(GORSEL_FILE):
        return {"ok": False, "hata": f"Dosya yok: {GORSEL_FILE}"}
    names, err = _check_names(["Sezer"], _all_names())
    if err:
        return {"ok": False, "hata": err}
    miss = _missing_projects(names)
    if miss:
        return {"ok": False, "hata": f"Proje URL'si kayıtlı değil: {miss}. Önce rename aracındaki project aşaması tamamlanmalı."}
    res = _launch("image", names, ["--karakter", karakter or str(_cfg("IMAGE_CHARACTER"))], aralik_sn)
    if res.get("ok"):
        try:
            g, _, _ = _parse_scenes(_read(GORSEL_FILE), "gorseller.txt")
            res["gorsel_plani"] = {k: v for k, v in image_stage.round_plan(len(g)).items() if k != "pre"}
        except OSError:
            pass
    return _sor(res, "Görseller bitip VIDEO_IMAGES_DIR'e N.jpg/png olarak konunca video üretimine geçeyim mi?")


def videolari_uret(hesaplar: list[str] | None = None, eksik_gorselle_devam: bool = False, aralik_sn: float = 5.0,
                   en_boy: str = "", cozunurluk: str = "", sure_sn: int = 0, adet: int = 0, model: str = "",
                   sadece_panel: bool = False, sadece_yukle: bool = False) -> dict:
    """Dağıtım planındaki her hesapta, sahne görseli (VIDEO_IMAGES_DIR/N.jpg|png) + videolar.txt promptuyla video üretir (paralel).

    Görseller önceden VIDEO_IMAGES_DIR'e N.jpg/N.png olarak konmuş olmalı. Eksik görsel varsa
    eksik_gorselle_devam=True olmadıkça başlatılmaz. Video ayarları config.py'den alınır;
    en_boy/cozunurluk/sure_sn/adet/model verilirse sadece bu çalıştırma için config'i ezer.
    sadece_panel=True: hesaplar verilmeli; sadece ayar paneli ayarlanıp kapatılır, video ÜRETİLMEZ (plan/görsel gerekmez).
    sadece_yukle=True: plan + görseller gerekir; panel ayarlanır, plandaki resimler chatbox'a yüklenir, prompt yazılmaz, video ÜRETİLMEZ.
    """
    if min(sure_sn, adet) < 0:
        return {"ok": False, "hata": "sure_sn ve adet negatif olamaz."}
    extra = []
    for flag, val in (("--aspect", en_boy), ("--resolution", cozunurluk), ("--duration", sure_sn),
                      ("--count", adet), ("--model", model)):
        if val:
            extra += [flag, str(val)]
    if sadece_yukle and not sadece_panel:
        extra.append("--upload-only")
    if sadece_panel:
        if not hesaplar:
            return {"ok": False, "hata": "sadece_panel için hesaplar belirtilmeli."}
        names, err = _check_names(hesaplar, _all_names())
        if err:
            return {"ok": False, "hata": err}
        miss = _missing_projects(names)
        if miss:
            return {"ok": False, "hata": f"Proje URL'si kayıtlı değil: {miss}."}
        return _launch("video", names, extra + ["--panel-only"], aralik_sn)
    p = plan.load()
    if not p:
        return {"ok": False, "hata": "Dağıtım planı yok. Önce rename aracını kullan."}
    names, err = _check_names(hesaplar, list(p))
    if err:
        return {"ok": False, "hata": err}
    miss = _missing_projects(names)
    if miss:
        return {"ok": False, "hata": f"Proje URL'si kayıtlı değil: {miss}. Önce rename aracındaki project aşaması tamamlanmalı."}
    d = str(_cfg("VIDEO_IMAGES_DIR"))
    if not os.path.isdir(d):
        return {"ok": False, "hata": f"Resim klasörü yok: {d}"}
    nums, scene_error = _scene_numbers()
    have = set(scene_files.scan_images(d))
    want = [n for name in names for n in p[name]]
    missing = [n for n in want if n not in have]
    if missing and not eksik_gorselle_devam:
        return {"ok": False, "hata": f"{d} içinde eksik görseller (sahne no): {missing}. Görselleri koy ya da eksik_gorselle_devam=True ver."}
    if len(missing) == len(want):
        return {"ok": False, "hata": f"{d} içinde plandaki hiçbir sahnenin görseli yok."}
    last_assigned = max((n for assigned in p.values() for n in assigned), default=0)
    remaining_scenes = None if scene_error else [n for n in nums if n > last_assigned]
    res = _launch("video", names, extra, aralik_sn=aralik_sn)
    if res.get("ok") and missing:
        res["atlanan_sahneler"] = missing
    if res.get("ok") and not (sadece_panel or sadece_yukle) and remaining_scenes is not None:
        res["kalan_sahneler"] = remaining_scenes
    elif res.get("ok") and not (sadece_panel or sadece_yukle):
        res["kalan_sahneler_hata"] = scene_error
    return res


@mcp.tool()
def gorsel(karakter: str = "", aralik_sn: float = 5.0) -> dict:
    """py run.py image ile tüm sahnelerin görsel üretimini yalnızca Sezer hesabında başlatır."""
    return gorselleri_uret(karakter=karakter, aralik_sn=aralik_sn)


@mcp.tool()
def video(hesaplar: list[str] | None = None, eksik_gorselle_devam: bool = False,
          aralik_sn: float = 5.0, en_boy: str = "", cozunurluk: str = "", sure_sn: int = 0,
          adet: int = 0, model: str = "", sadece_panel: bool = False, sadece_yukle: bool = False) -> dict:
    """Numaralı sahne görselleriyle video üretimini paralel başlatır. Görseller VIDEO_IMAGES_DIR içinde olmalı.

    en_boy ('16:9'), cozunurluk ('360p'), sure_sn (4), adet (1), model: sadece bu çalıştırma için config'i ezer.
    sadece_panel=True: ayar panelini ayarla ve kapat, video üretme (hesaplar şart).
    sadece_yukle=True: panel ayarla + plandaki resimleri chatbox'a yükle; prompt yazma, video üretme."""
    res = videolari_uret(
        hesaplar=hesaplar, eksik_gorselle_devam=eksik_gorselle_devam, aralik_sn=aralik_sn,
        en_boy=en_boy, cozunurluk=cozunurluk, sure_sn=sure_sn, adet=adet, model=model, sadece_panel=sadece_panel,
        sadece_yukle=sadece_yukle,
    )
    if res.get("ok") and not (sadece_panel or sadece_yukle):
        scene_error = res.pop("kalan_sahneler_hata", None)
        remaining_scenes = res.pop("kalan_sahneler", [])
        if scene_error:
            res["sor"] = f"Videolar başladı, ancak kalan sahneler hesaplanamadı: {scene_error}"
        elif remaining_scenes:
            res["sor"] = (f"Videolar başladı. Kalan {len(remaining_scenes)} sahne "
                          f"({remaining_scenes[0]}-{remaining_scenes[-1]}) için sıradaki dağıtımı yapayım mı (dagitim)?")
        else:
            res["sor"] = "Videolar başladı. Tüm sahneler dağıtıldı; başka yapmam gereken bir adım var mı?"
    return res


# ----------------------------------------------------------------------------- ARAÇLAR: izleme
def _tail(n: int) -> str:
    try:
        with open(LOG_FILE, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-max(1, n):])
    except FileNotFoundError:
        return "(log yok)"


def durum(log_satir: int = 15) -> dict:
    """Genel durum: çalışan aşama, hesap/proje URL'leri, sahne dosyaları, dağıtım planı, görsel klasörü, ayarlar, log sonu."""
    proc = _state["proc"]
    calisan = None
    if proc is not None:
        rc = proc.poll()
        calisan = {"asama": _state["stage"], "baslangic": _state["started"],
                   "durum": "çalışıyor" if rc is None else f"bitti (çıkış kodu {rc})"}
    hedef = _cfg("HEDEF_PROJE")
    out = {
        "calisan_islem": calisan,
        "port_dolu": _port_busy(),
        "projeler": {n: store.get_project_url(n, hedef) for n in _all_names()},
        "dagitim": plan.load(),
    }
    nums, err = _scene_numbers()
    out["sahneler"] = {"sayi": len(nums), "numaralar": nums} if not err else {"hata": err}
    d = str(_cfg("VIDEO_IMAGES_DIR"))
    if os.path.isdir(d):
        out["video_gorselleri"] = sorted(scene_files.scan_images(d))
    out["video_gorsel_klasoru"] = d
    o = _overrides()
    out["ayar_ezmeleri"] = o or "yok (config.py varsayılanları)"
    out["log_sonu"] = _tail(log_satir)
    return out


def log_oku(satir: int = 80) -> str:
    """logs/latest.log'un son N satırını döndürür (son çalıştırmanın çıktısı)."""
    return _tail(satir)


def durdur() -> dict:
    """MCP'nin başlattığı run.py sürecini sonlandırır (açılmış Chrome pencerelerine dokunmaz)."""
    if not _running():
        return {"ok": True, "not": "Bu MCP oturumunda çalışan işlem yok." + (" (Port yine de dolu: başka bir run.py olabilir.)" if _port_busy() else "")}
    _state["proc"].terminate()
    return {"ok": True, "durdurulan": _state["stage"]}


# ----------------------------------------------------------------------------- ARAÇLAR: ayarlar
def _build_video_ui(v: dict) -> dict:
    extra = []
    if v.get("en_boy"):
        ratio = str(v["en_boy"])
        ratio_alias = "crop_" + ratio.replace(":", "_")
        extra.append(rf"(?:^|\s)(?:{re.escape(ratio)}|{re.escape(ratio_alias)})$")
    if v.get("cozunurluk"):
        extra.append(rf"^{re.escape(str(v['cozunurluk']))}")
    if v.get("sure_sn"):
        extra.append(rf"(?:^|\s){int(v['sure_sn'])}\s*(?:sn\.?|s|sec)$")
    if v.get("adet"):
        extra.append(rf"^x{int(v['adet'])}$")
    extra += list(v.get("ekstra_regex") or [])
    ui = {"extra_regex": extra}
    if v.get("model"):
        ui["model_regex"] = r"\s*".join(re.escape(w) for w in str(v["model"]).split())
    if "ayar_dokumu" in v:
        ui["dump"] = bool(v["ayar_dokumu"])
    return ui


def _default_video_settings() -> dict:
    return dict(config.VIDEO_DEFAULT_SETTINGS)


def _configured_video_settings(o: dict) -> dict:
    settings = _default_video_settings()
    for key, config_key in (
        ("en_boy", "VIDEO_ASPECT_RATIO"),
        ("cozunurluk", "VIDEO_RESOLUTION"),
        ("sure_sn", "VIDEO_DURATION_SECONDS"),
        ("adet", "VIDEO_OUTPUT_COUNT"),
        ("model", "VIDEO_MODEL_NAME"),
    ):
        if config_key in o:
            settings[key] = o[config_key]
    saved = o.get("video") or {}
    if not isinstance(saved, dict):
        raise RuntimeError("data/ayarlar.json içindeki 'video' alanı nesne olmalı.")
    settings.update(saved)
    return settings


def video_ayarlari(en_boy: str = "", cozunurluk: str = "", sure_sn: int = 0, adet: int = 0, model: str = "",
                   ekstra_regex: list[str] | None = None, hesap_basina_is: int = 0,
                   prompt_oneki: str | None = None, prompt_soneki: str | None = None,
                   gorsel_klasoru: str = "", ayar_dokumu: bool | None = None, sifirla: bool = False) -> dict:
    """Video ayarlarını okur/değiştirir (data/ayarlar.json; config.py'ye dokunmaz).

    Varsayılanlar config.py'de VIDEO_ASPECT_RATIO, VIDEO_RESOLUTION, VIDEO_DURATION_SECONDS,
    VIDEO_OUTPUT_COUNT ve VIDEO_MODEL_NAME olarak tutulur. Örnek: cozunurluk='720p', sure_sn=6, model='Veo 3.1'.
    Hiçbir şey verilmezse mevcut ayarları gösterir.
    ekstra_regex: ayar panelindeki düğme etiketlerine uyan ham regex'ler (en_boy/cozunurluk/sure/adet'in yanına eklenir)
    hesap_basina_is, prompt_oneki/soneki, gorsel_klasoru (N.jpg klasörü) | ayar_dokumu=True: panel düğme etiketlerini loga yazar
    (etiketler tutmazsa bunu açıp log_oku ile gerçek etiketlere bak) | sifirla=True: tüm video ayarlarını varsayılana döndür.
    Ayarlar sonraki çalıştırmada geçerli olur. Değer verilmeyenler olduğu gibi kalır.
    """
    if sure_sn < 0 or adet < 0 or hesap_basina_is < 0:
        return {"ok": False, "hata": "sure_sn, adet ve hesap_basina_is negatif olamaz."}
    o = _overrides()
    changed = sifirla
    if sifirla:
        for k in (
            "video", "VIDEO_UI", "VIDEO_JOBS_PER_ACCOUNT", "VIDEO_PROMPT_PRE", "VIDEO_PROMPT_POST",
            "VIDEO_IMAGES_DIR", "VIDEO_ASPECT_RATIO", "VIDEO_RESOLUTION", "VIDEO_DURATION_SECONDS",
            "VIDEO_OUTPUT_COUNT", "VIDEO_MODEL_NAME",
        ):
            o.pop(k, None)
    else:
        v = _configured_video_settings(o)
        for key, val in (("en_boy", en_boy), ("cozunurluk", cozunurluk), ("sure_sn", sure_sn),
                         ("adet", adet), ("model", model)):
            if val:
                v[key] = val
                changed = True
        if ekstra_regex is not None:
            v["ekstra_regex"] = ekstra_regex
            changed = True
        if ayar_dokumu is not None:
            v["ayar_dokumu"] = ayar_dokumu
            changed = True
        if v:
            for rx in v.get("ekstra_regex") or []:
                re.compile(rx)  # geçersiz regex'i baştan yakala
        if hesap_basina_is > 0:
            o["VIDEO_JOBS_PER_ACCOUNT"] = hesap_basina_is
            changed = True
        if prompt_oneki is not None:
            o["VIDEO_PROMPT_PRE"] = prompt_oneki
            changed = True
        if prompt_soneki is not None:
            o["VIDEO_PROMPT_POST"] = prompt_soneki
            changed = True
        if gorsel_klasoru:
            o["VIDEO_IMAGES_DIR"] = gorsel_klasoru
            changed = True
        if changed:
            o["video"] = v
            for key, config_key in (
                ("en_boy", "VIDEO_ASPECT_RATIO"),
                ("cozunurluk", "VIDEO_RESOLUTION"),
                ("sure_sn", "VIDEO_DURATION_SECONDS"),
                ("adet", "VIDEO_OUTPUT_COUNT"),
                ("model", "VIDEO_MODEL_NAME"),
            ):
                o[config_key] = v[key]
            o["VIDEO_UI"] = _build_video_ui(v)
    if changed:
        _save_overrides(o)
    effective = _configured_video_settings(o)
    effective_ui = {
        "mode_regex": config.VIDEO_UI["mode_regex"],
        "frames_regex": config.VIDEO_UI["frames_regex"],
        **_build_video_ui(effective),
    }
    effective_ui.update(o.get("VIDEO_UI") or {})
    return {
        "ok": True,
        "video": effective,
        "uygulanan_VIDEO_UI": effective_ui,
        "hesap_basina_is": o.get("VIDEO_JOBS_PER_ACCOUNT", config.VIDEO_JOBS_PER_ACCOUNT),
        "gorsel_klasoru": o.get("VIDEO_IMAGES_DIR", config.VIDEO_IMAGES_DIR),
        "not": "Seçimler Flow ayar panelindeki düğme etiketlerine regex ile eşlenir; ilk denemede log_oku ile 'ayar seçildi/bulunamadı' satırlarını kontrol et.",
    }


def gorsel_ayarlari(karakter: str = "", tur_basina_sahne: int = 0, prompt_oneki: str | None = None,
                    prompt_soneki: str | None = None, proje_adi: str = "", sifirla: bool = False) -> dict:
    """Görsel aşaması ayarlarını okur/değiştirir: @ile etiketlenecek karakter, tur başına sahne (varsayılan 6), prompt ön/son eki,
    proje adı (HEDEF_PROJE; değişirse proje_baslat yeniden çalıştırılmalı). Hiçbir şey verilmezse mevcut ayarı gösterir."""
    o = _overrides()
    keys = ("IMAGE_CHARACTER", "IMAGE_SCENES_PER_BATCH", "IMAGE_PROMPT_PRE", "IMAGE_PROMPT_POST", "HEDEF_PROJE")
    if sifirla:
        for k in keys:
            o.pop(k, None)
    else:
        if karakter:
            o["IMAGE_CHARACTER"] = karakter
        if tur_basina_sahne > 0:
            o["IMAGE_SCENES_PER_BATCH"] = tur_basina_sahne
        if prompt_oneki is not None:
            o["IMAGE_PROMPT_PRE"] = prompt_oneki
        if prompt_soneki is not None:
            o["IMAGE_PROMPT_POST"] = prompt_soneki
        if proje_adi:
            o["HEDEF_PROJE"] = proje_adi
    _save_overrides(o)
    return {"ok": True, **{k: o.get(k, getattr(config, k)) for k in keys}}


if __name__ == "__main__":
    mcp.run()
