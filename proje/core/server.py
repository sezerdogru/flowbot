import json
import mimetypes
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import config
from core import store

BOT_DIR = os.path.join(config.HERE, "bot")


class _Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR aynı porta ikinci bir sunucunun bağlanmasına izin verir; eski run.py
    # açıkken istekler eski sunucuya gider. Windows'ta kapatıp porttaki çakışmayı hata yap.
    allow_reuse_address = not sys.platform.startswith("win")
    daemon_threads = True


def _read(name: str) -> str:
    with open(os.path.join(BOT_DIR, name), encoding="utf-8") as f:
        return f.read()


def build_bot(task_type: str) -> str:
    """common.js + <aşama>.js dosyalarını tek bir script olarak birleştirir (her istekte taze)."""
    if task_type == "video":
        completion = """
let flowResult = { ok: false, error: "Video aşaması sonuç bildirmedi." };
try {
  const result = await stageMain(window.__FLOW_TASK__);
  if (result && typeof result.ok === "boolean") flowResult = result;
  else if (result === true) flowResult = { ok: true };
  else flowResult = { ok: false, error: "Video aşaması başarı sonucu döndürmedi." };
} catch (e) {
  WARN("hata:", e);
  flowResult = { ok: false, error: String(e) };
}
window.postMessage({ source: "flowbot-page", type: "RESULT", data: flowResult }, "*");
"""
    elif task_type == "project":
        completion = """
let flowResult = { ok: false, error: "Proje aşaması sonuç bildirmedi." };
try {
  const result = await stageMain(window.__FLOW_TASK__);
  if (result && typeof result.ok === "boolean") flowResult = result;
  else if (result === true) flowResult = { ok: true };
  else flowResult = { ok: false, error: "Proje aşaması başarı sonucu döndürmedi." };
} catch (e) {
  WARN("hata:", e);
  flowResult = { ok: false, error: String(e) };
}
window.postMessage({ source: "flowbot-page", type: "RESULT", data: flowResult }, "*");
"""
    else:
        completion = """
try { await stageMain(window.__FLOW_TASK__); }
catch (e) { WARN("hata:", e); }
finally { window.postMessage({ source: "flowbot-page", type: "DONE" }, "*"); }
"""
    # panellib.js: ajan kapatma + ayar paneli (video ve görsel aşamaları ortak kullanır)
    panel = (_read("panellib.js") + "\n") if task_type in ("video", "image") else ""
    return (
        "(async () => {\n"
        "if (window.__FLOW_BOT_RAN__) return;\n"
        "window.__FLOW_BOT_RAN__ = true;\n"
        + _read("common.js") + "\n"
        + _read("projectlib.js") + "\n"
        + panel
        + _read(f"{task_type}.js") + "\n"
        + completion
        + "})();"
    )


class FlowServer:
    def __init__(self, port: int):
        self.port = port
        self.tasks: dict[tuple[str, str], dict] = {}
        self.results: dict[tuple[str, str], dict] = {}
        self.done_events: dict[tuple[str, str], threading.Event] = {}
        self._state_lock = threading.Lock()
        try:
            self._srv = _Server(("127.0.0.1", port), self._make_handler())
        except OSError as e:
            raise SystemExit(
                f"Port {port} zaten kullanımda ({e}). Eski bir run.py hala açık olabilir: "
                f"onun terminalini kapatın (Enter'a basın) ya da PID'yi bulup sonlandırın: "
                f"netstat -ano | findstr :{port}  ->  taskkill /PID <pid> /F"
            )

    def start(self):
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        print(f"Sunucu: http://localhost:{self.port}")

    @staticmethod
    def _key(account: str, run_id: str) -> tuple[str, str]:
        return account, run_id

    def set_task(self, task: dict, account: str, run_id: str):
        key = self._key(account, run_id)
        with self._state_lock:
            self.tasks[key] = task
            self.results.pop(key, None)
            self.done_events[key] = threading.Event()

    def get_task(self, account: str, run_id: str) -> dict | None:
        with self._state_lock:
            return self.tasks.get(self._key(account, run_id))

    def get_result(self, account: str, run_id: str) -> dict | None:
        with self._state_lock:
            return self.results.get(self._key(account, run_id))

    def wait_done(self, account: str, run_id: str, timeout: float) -> bool:
        with self._state_lock:
            event = self.done_events.get(self._key(account, run_id))
        if event is None:
            return False
        # Kısa dilimlerle bekle: Windows'ta uzun Event.wait() sırasında Ctrl+C çalışmaz.
        end = time.time() + timeout
        while time.time() < end:
            if event.wait(0.5):
                return True
        return event.is_set()

    def _context(self, request_path: str) -> tuple[str | None, str | None]:
        query = parse_qs(urlparse(request_path).query)
        account = (query.get("account") or [None])[0]
        run_id = (query.get("run_id") or [None])[0]
        return account, run_id

    def _has_task(self, account: str | None, run_id: str | None) -> bool:
        if not account or not run_id:
            return False
        with self._state_lock:
            return self._key(account, run_id) in self.tasks

    def _set_result(self, account: str, run_id: str, result: dict):
        key = self._key(account, run_id)
        with self._state_lock:
            if key not in self.tasks:
                return False
            self.results[key] = result
            event = self.done_events[key]
        event.set()
        return True

    def _signal_done(self, account: str, run_id: str):
        key = self._key(account, run_id)
        with self._state_lock:
            if key not in self.tasks:
                return False
            if self.tasks[key].get("type") == "video" and key not in self.results:
                self.results[key] = {
                    "ok": False,
                    "error": "Video botu sonuç bildirmeden sonlandı.",
                }
            event = self.done_events[key]
        event.set()
        return True

    def _make_handler(self):
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _cors(self):
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Access-Control-Allow-Private-Network", "true")

            def _send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self._cors()
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self):
                self._send(200)

            def do_GET(self):
                path = urlparse(self.path).path
                account, run_id = srv._context(self.path)
                if path in ("/task", "/bot.js", "/done"):
                    print(
                        f"  <- {time.strftime('%H:%M:%S')} eklenti istedi: "
                        f"[{account or 'bilinmeyen hesap'}] {path}",
                        flush=True,
                    )
                if path == "/task":
                    task = srv.get_task(account, run_id) if account and run_id else None
                    if task is None:
                        self.send_error(404, "Task not found")
                        return
                    self._send(200, json.dumps(task).encode(), "application/json")
                elif path == "/bot.js":
                    task = srv.get_task(account, run_id) if account and run_id else None
                    if task is None:
                        self.send_error(404, "Task not found")
                        return
                    try:
                        code = build_bot(task.get("type", "project"))
                        self._send(200, code.encode("utf-8"), "application/javascript; charset=utf-8")
                    except Exception as e:
                        print("  !! bot.js üretilemedi:", e)
                        self._send(500, str(e).encode())
                elif path == "/file":
                    # Yedek sürükleme için resim baytları — SADECE aktif görevdeki resim yolları
                    q = parse_qs(urlparse(self.path).query)
                    want = os.path.abspath((q.get("p") or [""])[0])
                    task = srv.get_task(account, run_id) if account and run_id else None
                    allowed = {
                        os.path.abspath(j.get("image_path", ""))
                        for j in ((task or {}).get("jobs") or [])
                        if j.get("image_path")
                    }
                    if want in allowed and os.path.isfile(want):
                        ctype = mimetypes.guess_type(want)[0] or "application/octet-stream"
                        with open(want, "rb") as f:
                            self._send(200, f.read(), ctype)
                    else:
                        self.send_error(403)
                elif path == "/done":
                    if not account or not run_id or not srv._signal_done(account, run_id):
                        self.send_error(404, "Task not found")
                        return
                    self._send(200, b"ok")
                else:
                    self.send_error(404)

            def do_POST(self):
                path = urlparse(self.path).path
                account, run_id = srv._context(self.path)
                n = int(self.headers.get("Content-Length", 0))
                try:
                    data = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    data = {}
                if path == "/log":
                    if not srv._has_task(account, run_id):
                        self.send_error(404, "Task not found")
                        return
                    print(f"  [{account}] {data.get('msg', '')}", flush=True)
                    self._send(200, b"ok")
                elif path == "/report":
                    if not account or not run_id or not srv._has_task(account, run_id):
                        self.send_error(404, "Task not found")
                        return
                    name, url = data.get("name"), data.get("url")
                    if name and url:
                        try:
                            store.save_project(account, name, url)
                        except (OSError, RuntimeError) as e:
                            print(f"  !! proje kaydedilemedi: [{account}] {name}: {e}", flush=True)
                            self._send(500, str(e).encode())
                            return
                        print(f"  <- proje kaydedildi: [{account}] {name} -> {url}", flush=True)
                    self._send(200, b"ok")
                elif path == "/result":
                    if not account or not run_id:
                        self.send_error(400, "Missing account or run_id")
                        return
                    result = data if isinstance(data, dict) else {
                        "ok": False,
                        "error": "Geçersiz sonuç verisi.",
                    }
                    if not srv._set_result(account, run_id, result):
                        self.send_error(404, "Task not found")
                        return
                    kind = (srv.get_task(account, run_id) or {}).get("type", "video")
                    print(
                        f"[{account}] {kind} sonucu: "
                        f"{'başarılı' if result.get('ok') is True else 'başarısız'}"
                        + (f" — {result.get('error')}" if result.get("error") else ""),
                        flush=True,
                    )
                    self._send(200, b"ok")
                else:
                    self.send_error(404)

        return Handler
