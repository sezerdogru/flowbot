"""Basit kalıcı kayıt: data/projects.json  ->  {hesap: {proje_adı: url}}

Project aşamasında hesaplar paralel çalışır ve her biri ayrı bir sunucu thread'inden /report ile kayıt yazar.
Bu yüzden yazma kilit altında ve atomiktir (geçici dosya + os.replace). Bozuk dosya sessizce sıfırlanmaz: hata verir.
"""
import json
import os
import threading

import config

_lock = threading.Lock()


def _path() -> str:
    return os.path.join(config.DATA_DIR, "projects.json")


def load() -> dict:
    path = _path()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Proje kaydı okunamadı veya bozuk: {path}: {e}") from e
    if not isinstance(data, dict):
        raise RuntimeError(f"Proje kaydının kökü JSON nesnesi olmalı: {path}")
    return data


def save_project(account: str, name: str, url: str):
    with _lock:
        data = load()
        data.setdefault(account, {})[name] = url
        os.makedirs(config.DATA_DIR, exist_ok=True)
        path = _path()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def get_project_url(account: str, name: str) -> str | None:
    return load().get(account, {}).get(name)
