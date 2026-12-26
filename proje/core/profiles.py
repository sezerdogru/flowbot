import json
import os
import subprocess
import sys
import time

import config


def find_chrome() -> str:
    for c in [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]:
        if os.path.exists(c):
            return c
    raise RuntimeError("Chrome bulunamadı.")


def chrome_user_data_dir() -> str:
    if sys.platform.startswith("win"):
        return os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")
    if sys.platform.startswith("darwin"):
        return os.path.expanduser("~/Library/Application Support/Google/Chrome")
    return os.path.expanduser("~/.config/google-chrome")


def list_profiles() -> dict:
    path = os.path.join(chrome_user_data_dir(), "Local State")
    # Chrome dosyayı yazarken/kilitlerken Windows'ta kısa süreli PermissionError olabilir: tekrar dene.
    last_err = None
    for _ in range(10):
        try:
            with open(path, encoding="utf-8") as f:
                cache = json.load(f)["profile"]["info_cache"]
            break
        except (PermissionError, json.JSONDecodeError) as e:
            last_err = e
            time.sleep(0.5)
    else:
        raise last_err
    return {k: (v.get("name", ""), v.get("user_name", "")) for k, v in cache.items()}


def resolve_profile(key: str = "", email: str = "") -> str:
    profiles = list_profiles()
    queries = [q.strip().lower() for q in (key, email) if q and q.strip()]
    for pick in (lambda f, n, u: u.lower(), lambda f, n, u: n.lower(), lambda f, n, u: f.lower()):
        for q in queries:
            for folder, (name, user) in profiles.items():
                if q and q == pick(folder, name, user):
                    return folder
    raise RuntimeError(f"Profil bulunamadı: {key or email}. Bulunanlar: {profiles}")


def open_profile_flow(key: str = "", email: str = "", url: str | None = None):
    """Normal Chrome profilini verilen URL ile yeni pencerede açar (eklenti o profilde yüklü olmalı)."""
    chrome = find_chrome()
    profile = resolve_profile(key, email)
    subprocess.Popen([
        chrome, "--silent-debugger-extension-api",
        f"--profile-directory={profile}", "--new-window", url or config.FLOW_URL,
    ])
    print(f"[{key or email}] açıldı -> {profile}")


def chrome_windows() -> set:
    """Açık, görünür Chrome pencerelerinin handle'ları (sadece Windows)."""
    if not sys.platform.startswith("win"):
        return set()
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            title = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, title, 512)
            if cls.value == "Chrome_WidgetWin_1" and "Chrome" in title.value:
                found.add(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found


def close_new_windows(before: set) -> int:
    """'before' anindan sonra açılan Chrome pencerelerini kapatır (sadece botun açtığı pencere)."""
    if not sys.platform.startswith("win"):
        return 0
    import ctypes
    new = chrome_windows() - before
    for h in new:
        ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
    return len(new)
