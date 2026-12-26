"""Aşama: image — Sezer hesabında gorseller.txt içindeki tüm sahneleri üretir."""
import os
import re

import config
from core import store
from core.scenes import count_scenes, strip_dialogue
from stages import select_accounts

NAME = "image"


def accounts():
    return select_accounts(NAME)


def _scenes() -> str:
    if not os.path.exists(config.IMAGE_SCENES_FILE):
        raise SystemExit(f"Sahne dosyası yok: {config.IMAGE_SCENES_FILE}")
    with open(config.IMAGE_SCENES_FILE, encoding="utf-8") as f:
        text = strip_dialogue(f.read()).strip()
    if not text:
        raise SystemExit("Sahne dosyası boş.")
    return text


def round_plan(scene_count: int) -> dict:
    """Sahne sayısına göre x2/x4, tur başına sahne ve tur sayısı.

    IMAGE_AUTO_VARIANT açıkken: sahne >= IMAGE_MANY_FROM -> x2 (12 sahne/tur), değilse x4 (6 sahne/tur); tek turda
    IMAGE_IMAGES_PER_ROUND (24) görsel. Kapalıyken IMAGE_PROMPT_PRE + IMAGE_SCENES_PER_BATCH aynen kullanılır.
    """
    count = max(1, int(scene_count))
    pre = config.IMAGE_PROMPT_PRE
    if not config.IMAGE_AUTO_VARIANT:
        per_batch = max(1, int(config.IMAGE_SCENES_PER_BATCH))
        m = re.search(r"x(\d+)", pre)
        x = int(m.group(1)) if m else None
    else:
        x = config.IMAGE_X_MANY if count >= config.IMAGE_MANY_FROM else config.IMAGE_X_FEW
        per_batch = max(1, int(config.IMAGE_IMAGES_PER_ROUND) // x)
        if re.search(r"x\d+", pre):
            pre = re.sub(r"x\d+", f"x{x}", pre, count=1)
        else:
            pre = f"resimleri x{x} üret.\n\n" + pre
    return {
        "sahne_sayisi": count, "x": x, "tur_basina_sahne": per_batch,
        "tur_sayisi": -(-count // per_batch), "pre": pre,
    }


def panel_ui(x) -> dict:
    """Görsel paneli kuralları + adet düğmesi (x4/x2).

    config.IMAGE_OUTPUT_COUNT doluysa o, 0 ise sahne sayısına göre bulunan x (round_plan) paneldeki "x4" düğmesi olarak
    seçilir. Böylece panelde x4 seçili kalır ve prompttaki "resimleri x4 üret" ile tutarlı olur.
    """
    ui = dict(config.IMAGE_UI)
    count = int(config.IMAGE_OUTPUT_COUNT or x or 0)
    extra = [rx for rx in ui.get("extra_regex", []) if not re.fullmatch(r"\^x\d+\$", rx)]
    if count:
        extra.append(rf"^x{count}$")
    ui["extra_regex"] = extra
    return ui


def task_for(acc: dict) -> dict:
    if getattr(config, "IMAGE_PANEL_ONLY", False):
        # Sadece panel: ajan kapanır, Resim modu + x4 seçilip panel kapanır; sahne dosyası gerekmez, görsel üretilmez.
        return {
            "type": "image", "panel_only": True, "timeout": 180,
            "character": config.IMAGE_CHARACTER, "scene_count": 0,
            "panel": True, "ui": panel_ui(config.IMAGE_X_FEW),
        }
    text = _scenes()
    count = count_scenes(text)
    rp = round_plan(count)
    print(
        f"Görsel planı: {rp['sahne_sayisi']} sahne -> x{rp['x']}, tur başına {rp['tur_basina_sahne']} sahne, "
        f"{rp['tur_sayisi']} tur",
        flush=True,
    )
    return {
        "type": "image",
        "character": config.IMAGE_CHARACTER,
        "characters": config.IMAGE_CHARACTERS,
        "character_regex": config.IMAGE_CHARACTER_REGEX,
        "pre": rp["pre"],
        "post": config.IMAGE_PROMPT_POST,
        "continue_text": config.IMAGE_CONTINUE_TEXT,
        "scenes_text": text,
        "scene_count": count,
        "per_batch": rp["tur_basina_sahne"],
        "min_wait": config.IMAGE_MIN_BATCH_WAIT,
        "max_wait": config.IMAGE_MAX_BATCH_WAIT,
        "apply_settings": config.IMAGE_APPLY_SETTINGS,
        "panel": bool(config.IMAGE_PANEL),
        "ui": panel_ui(rp["x"]),
    }


def url_for(acc: dict) -> str:
    return (
        store.get_project_url(acc["name"], config.HEDEF_PROJE)
        or config.IMAGE_PROJECT_URL
        or config.FLOW_URL
    )
