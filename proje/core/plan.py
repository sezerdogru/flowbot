"""Dağıtım planı ve son video numarası: data/dagitim.json + data/dagitim_durum.json."""
import json
import os
import re
import time

import config

SCENE_SPLIT = re.compile(r"(?=\*\*SAHNE\s*\d+)")
SCENE_HEAD = re.compile(r"\*\*SAHNE\s*(\d+)")


def load() -> dict | None:
    """{hesap: [sahne_no, ...]} döner; plan dosyası yoksa None."""
    try:
        with open(config.DAGITIM_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Dağıtım planı geçerli JSON değil: {config.DAGITIM_FILE}") from e
    except OSError as e:
        raise RuntimeError(f"Dağıtım planı okunamadı: {config.DAGITIM_FILE}: {e}") from e
    if not isinstance(data, dict):
        raise RuntimeError(f"Dağıtım planının kökü JSON nesnesi olmalı: {config.DAGITIM_FILE}")
    hes = data.get("hesaplar")
    if not isinstance(hes, dict) or not hes:
        raise RuntimeError(f"Dağıtım planında boş/geçersiz 'hesaplar' alanı: {config.DAGITIM_FILE}")
    out = {}
    for name, nums in hes.items():
        if not isinstance(name, str) or not name or not isinstance(nums, list):
            raise RuntimeError(f"Dağıtım planında hesap veya sahne listesi geçersiz: {config.DAGITIM_FILE}")
        if any(not str(n).isdigit() or int(n) < 1 for n in nums):
            raise RuntimeError(f"'{name}' hesabının sahne numaraları geçersiz: {config.DAGITIM_FILE}")
        if len(set(map(int, nums))) != len(nums):
            raise RuntimeError(f"'{name}' hesabında yinelenen sahne numarası var: {config.DAGITIM_FILE}")
        if nums:
            out[name] = [int(n) for n in nums]
    if not out:
        raise RuntimeError(f"Dağıtım planında sahne ataması yok: {config.DAGITIM_FILE}")
    return out


def save(hesaplar: dict) -> None:
    os.makedirs(config.DATA_DIR, exist_ok=True)
    with open(config.DAGITIM_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"olusturuldu": time.strftime("%Y-%m-%d %H:%M:%S"), "hesaplar": hesaplar},
            f, ensure_ascii=False, indent=2,
        )


def clear() -> None:
    """Güncel dağıtımı ve son video numarasını sıfırlar (bastan=True)."""
    for path in (config.DAGITIM_FILE, state_path()):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


def start_batch(scene_numbers: list[int]) -> None:
    """Yeni sahne partisini başlatır ve son video numarasını partinin öncesine ayarlar."""
    try:
        os.remove(config.DAGITIM_FILE)
    except FileNotFoundError:
        pass

    if not scene_numbers:
        return
    numbers = sorted(set(scene_numbers))
    save_state({"son_video": max(0, numbers[0] - 1)})


# ---- Son video numarası: data/dagitim_durum.json -----------------------------------------------
def state_path() -> str:
    return os.path.join(os.path.dirname(config.DAGITIM_FILE), "dagitim_durum.json")


def load_state() -> dict | None:
    """{"son_video": N} ya da durum dosyası yoksa None. Bozuk dosya hata verir."""
    try:
        with open(state_path(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Dağıtım durum notu okunamadı/bozuk: {state_path()}: {e}") from e
    if not isinstance(data, dict):
        raise RuntimeError(f"Dağıtım durum notu geçersiz: {state_path()}")
    son_video = data.get("son_video", 0)
    if type(son_video) is not int or son_video < 0:
        raise RuntimeError(f"Dağıtım durum notundaki son video numarası geçersiz: {state_path()}")
    return {"son_video": son_video}


def save_state(state: dict) -> None:
    son_video = state.get("son_video", 0)
    if type(son_video) is not int or son_video < 0:
        raise ValueError("Son video numarası negatif olmayan bir tam sayı olmalı.")
    compact = {"son_video": son_video}
    try:
        with open(state_path(), encoding="utf-8") as f:
            if json.load(f) == compact:
                return
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(state_path()), exist_ok=True)
    tmp = state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(compact, f, ensure_ascii=False, indent=2)
    os.replace(tmp, state_path())


def next_wave(scene_numbers: list[int], names: list[str], per_account: int, start: int = 0,
              ring: list[str] | None = None, sifirdan: bool = False, first: str = "") -> tuple[dict, dict]:
    """Son video ve mevcut plandan sıradaki dağıtımı hesaplar; dosyaya yazmaz.

    Hesap sırası bu çağrının names listesinden alınır; durum dosyasında yalnızca son video tutulur.
    """
    old = load_state() or {"son_video": 0}
    current = None if sifirdan or start > 0 else load()
    already_assigned = [n for nums in (current or {}).values() for n in nums]
    first_scene = min(scene_numbers, default=1)
    cursor = start if start > 0 else (
        first_scene if sifirdan else max(old["son_video"], max(already_assigned, default=0)) + 1
    )
    remaining = [n for n in scene_numbers if n >= cursor]
    take = remaining[: len(names) * per_account]
    account_order = [name for name in (ring or names) if name in names]
    account_order.extend(name for name in names if name not in account_order)
    if first in names:  # elle seçilen başlangıç hesabı
        i = account_order.index(first)
        account_order = account_order[i:] + account_order[:i]
    assign = {}
    for i, name in enumerate(account_order):
        chunk = take[i * per_account:(i + 1) * per_account]
        if chunk:
            assign[name] = chunk
    next_scene = take[-1] + 1 if take else cursor
    left = [n for n in scene_numbers if n >= next_scene]
    state = {
        "son_video": old["son_video"],
        "sonraki_sahne": next_scene,
        "toplam_sahne": len(scene_numbers),
    }
    if assign:
        last_account = next(reversed(assign))
        last_index = account_order.index(last_account)
        state["sonraki_hesap"] = account_order[(last_index + 1) % len(account_order)]
    else:
        state["sonraki_hesap"] = account_order[0] if account_order else "-"
    state["kalan_sahne"] = len(left)
    state["kalan_aralik"] = f"{left[0]}-{left[-1]}" if left else None
    return assign, state


def split_scenes(text: str) -> dict[int, str]:
    """Sahne dosyasını {sahne_no: blok_metni} olarak ayırır (başlık satırı dahil)."""
    blocks = {}
    for part in SCENE_SPLIT.split(text):
        m = SCENE_HEAD.match(part)
        if m:
            blocks[int(m.group(1))] = part.strip()
    return blocks
