"""Aşama: video — numaralı görselleri videolar.txt promptlarıyla eşleştirip hesaplara dağıtır."""
import json
import os
from functools import lru_cache

import config
from core import plan, scenes, store

NAME = "video"
MAX_IMAGE_MB = 8
IMG_EXTS = scenes.IMG_EXTS


def _scan_images() -> dict:
    d = config.VIDEO_IMAGES_DIR
    if not os.path.isdir(d):
        raise SystemExit(f"Resim klasörü yok: {d}")
    return scenes.scan_images(d)


def _parse_prompts() -> dict:
    with open(config.VIDEO_SCENES_FILE, encoding="utf-8") as f:
        return scenes.parse_prompts(f.read())


def _entry(path: str, prompt: str, n: int) -> dict:
    return {"image": path, "prompt": config.VIDEO_PROMPT_PRE + prompt + config.VIDEO_PROMPT_POST.format(n=n)}


def _summarize(data: dict) -> None:
    for acc, jobs in data.items():
        print(f"[{acc}] {len(jobs)} iş: " + ", ".join(os.path.basename(j["image"]) for j in jobs))


def _auto_load() -> dict:
    """VIDEO_IMAGES_DIR'deki N.jpg <-> videolar.txt SAHNE N; hesaplara sırayla dağıt."""
    images = _scan_images()
    if not images:
        raise SystemExit(f"Klasörde 1.jpg, 2.png gibi numaralı resim yok: {config.VIDEO_IMAGES_DIR}")
    prompts = _parse_prompts()
    names = config.VIDEO_AUTO_ACCOUNTS
    if not names:
        raise SystemExit("VIDEO_AUTO_ACCOUNTS boş.")
    per_account = max(1, config.VIDEO_JOBS_PER_ACCOUNT)
    data = {}
    for i, n in enumerate(sorted(images)):
        if n not in prompts:
            print(f"Uyarı: {n} numaralı resim için SAHNE {n} bulunamadı, atlandı.")
            continue
        acc = names[(i // per_account) % len(names)]
        data.setdefault(acc, []).append(_entry(images[n], prompts[n], n))
    if not data:
        raise SystemExit("Eşleşen resim/sahne yok.")
    _summarize(data)
    return data


def _plan_load(p: dict | None = None) -> dict:
    """Dağıtım planı (data/dagitim.json): hesabın sahneleri -> N.jpg + videolar.txt SAHNE N promptı."""
    p = p or plan.load()
    images, prompts = _scan_images(), _parse_prompts()
    data = {}
    for acc, nums in p.items():
        for n in nums:
            if n not in images:
                print(f"Uyarı: [{acc}] {n}. sahne için {n}.jpg/png yok, atlandı.")
                continue
            if n not in prompts:
                print(f"Uyarı: [{acc}] videolar.txt'de SAHNE {n} (İngilizce) yok, atlandı.")
                continue
            data.setdefault(acc, []).append(_entry(images[n], prompts[n], n))
    if not data:
        raise SystemExit("Plana göre eşleşen resim/sahne yok.")
    _summarize(data)
    return data


@lru_cache(maxsize=1)
def _load() -> dict:
    """Aşama girdisi {hesap: [{image, prompt}, ...]}. run.py accounts() + her hesap için task_for() çağırır;
    önbellek sayesinde plan/resim/prompt dosyaları süreç başına bir kez okunur ve özet bir kez yazılır."""
    p = plan.load()
    if p:
        return _plan_load(p)
    if config.VIDEO_AUTO:
        return _auto_load()
    if not os.path.exists(config.VIDEO_FILE):
        raise SystemExit(f"Video dosyası yok: {config.VIDEO_FILE}")
    with open(config.VIDEO_FILE, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not data:
        raise SystemExit("video.json boş ya da {hesap: [{image, prompt}, ...]} biçiminde değil.")
    return data


def accounts():
    """video.json'da kaydı olan hesaplar (config.ACCOUNTS sırasıyla)."""
    data = _load()
    names = set(data)
    unknown = names - {a["name"] for a in config.ACCOUNTS}
    if unknown:
        print(f"Uyarı: config.ACCOUNTS'ta olmayan hesaplar atlandı: {', '.join(sorted(unknown))}")
    return [a for a in config.ACCOUNTS if a["name"] in names]


def _job(acc_name: str, entry: dict) -> dict:
    path = entry["image"]
    if not os.path.isabs(path):
        path = os.path.join(config.INPUT_DIR, path)
    if not os.path.exists(path):
        raise SystemExit(f"[{acc_name}] resim yok: {path}")
    if os.path.getsize(path) > MAX_IMAGE_MB * 1024 * 1024:
        raise SystemExit(f"[{acc_name}] resim {MAX_IMAGE_MB} MB'tan büyük: {path}")
    return {
        "image_name": os.path.basename(path),
        "image_path": os.path.abspath(path),
        "prompt": entry["prompt"],
    }


def task_for(acc: dict) -> dict:
    base = {
        "type": "video",
        "characters": config.IMAGE_CHARACTERS,
        "project_name": config.HEDEF_PROJE,
        "ui": config.VIDEO_UI,
        "duration_seconds": config.VIDEO_DURATION_SECONDS,
    }
    if getattr(config, "VIDEO_PANEL_ONLY", False):
        # Sadece panel ayarı: resim/prompt gerekmez, video üretilmez.
        return {**base, "jobs": [], "panel_only": True, "timeout": 180}
    entries = _load().get(acc["name"])
    if not entries:
        raise SystemExit(f"video.json'da '{acc['name']}' için kayıt yok.")
    if isinstance(entries, dict):  # tek iş de olur
        entries = [entries]
    max_jobs = int(getattr(config, "VIDEO_MAX_JOBS", 0) or 0)
    if max_jobs > 0:
        entries = entries[:max_jobs]   # hesap başına ilk N iş
    jobs = [_job(acc["name"], e) for e in entries]
    return {
        **base,
        "jobs": jobs,
        "no_generate": bool(getattr(config, "VIDEO_NO_GENERATE", False)),
        "upload_only": bool(getattr(config, "VIDEO_UPLOAD_ONLY", False)),
        "timeout": config.VIDEO_SECONDS_PER_JOB * len(jobs),
    }


def url_for(acc: dict) -> str:
    return (
        config.VIDEO_PROJECT_URLS.get(acc["name"])
        or store.get_project_url(acc["name"], config.HEDEF_PROJE)
        or config.FLOW_URL
    )
