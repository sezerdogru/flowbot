"""
GERÇEK (canlı) testler — sadece Sezer hesabıyla, gerçek Chrome profili + gerçek Flow ile çalışır. Mock yok.

Her testte sıra aynı: 1) ajan modu KAPANIR  2) panel açılır, mod/ayar seçilir  3) panel KAPANIR (+ etiketten doğrulanır).

  1) GÖRSEL paneli (ücretsiz)  : ajan kapat -> paneli aç -> Resim modu -> paneli kapat           (image --panel-only)
  2) GÖRSEL ÜRET (kredi harcar): ajan kapat -> Resim paneli -> ajanı aç -> 1 sahne üret          (image, 1 sahne)
  3) VİDEO paneli (ücretsiz)   : ajan kapat (2. test ajanı açık bıraktı) -> video ayarları -> kapat (video --panel-only)
  4) VİDEO prompt (üretmez)    : ajan kapat -> panel -> resim sürükle + prompt yaz, Oluştur'a BASMA (video --no-generate)

Varsayılan olarak ATLANIR. PowerShell'de çalıştırmak için:

  $env:FLOW_LIVE = "1"
  py -m unittest tests.test_live_sezer -v

Tek test:  py -m unittest tests.test_live_sezer.LiveSezerTests.test_2_gorsel_uret -v

Not: SADECE 2. test gerçekten görsel üretir (1 sahne, x4 = 4 görsel; kredi harcar). Diğerleri hiçbir şey üretmez.
"""
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest

import config
from core.scenes import split_scenes

ROOT = config.HERE
ACCOUNT = "Sezer"
LIVE = os.environ.get("FLOW_LIVE") == "1"

# run.py'yi config'i yamalayarak çalıştırır: argv[1] = tek sahnelik görsel dosyası, kalanı run.py argümanları.
_IMAGE_RUNNER = (
    "import sys, config; "
    "config.IMAGE_SCENES_FILE = sys.argv[1]; "
    "sys.argv = ['run.py'] + sys.argv[2:]; "
    "import run; run.main()"
)


def _port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _first_scene(path):
    """gorseller.txt içindeki yalnızca ilk sahne bloğunu döndürür (yoksa None). '**SAHNE 1' ve 'SCENE 1:' biçimlerini tanır."""
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    blocks = split_scenes(text)
    return blocks[0] if blocks else None


def _run(cmd, timeout):
    """Gerçek alt süreç (stdin kapalı: Enter beklemez). Çıktıyı döndürür."""
    # Alt süreç pipe'a yazarken Windows kod sayfasını (cp1254) kullanmasın: UTF-8 zorla.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc.stdout


def _assert_panel_flow(test, out):
    """Terminal çıktısında sıra kanıtı: ajan kapalı -> panel açıldı -> panel kapandı -> etiket doğrulandı."""
    tail = out[-2500:]
    for needle in (
        "ajan modu kapalı, normal prompt kutusu hazır",   # 1) ajan modu kapandı
        "ayar paneli açıldı",                              # 2) panel açıldı
        "ayar paneli kapandı",                             # 3) panel kapandı
        "AYAR DOĞRULAMA TAMAM",                            # 4) ayar butonundaki etiket doğru
    ):
        test.assertIn(needle, out, f"çıktıda yok: {needle!r}\n{tail}")
    test.assertLess(out.index("ajan modu kapalı"), out.index("ayar paneli açıldı"), "ajan, panelden ÖNCE kapanmalı\n" + tail)
    test.assertLess(out.index("ayar paneli açıldı"), out.index("ayar paneli kapandı"), tail)
    for bad in ("AYAR DOĞRULAMA HATA", "ayar paneli kapanmadı", "ajan modu kapanmadı", "ZAMAN AŞIMI"):
        test.assertNotIn(bad, out, tail)


@unittest.skipUnless(LIVE, "Canlı test: çalıştırmak için $env:FLOW_LIVE = '1' ayarla")
class LiveSezerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if _port_busy(config.SERVER_PORT):
            raise unittest.SkipTest(
                f"{config.SERVER_PORT} portu dolu: başka bir run.py/MCP işlemi çalışıyor, önce onu bitir."
            )
        if ACCOUNT not in [a["name"] for a in config.ACCOUNTS]:
            raise unittest.SkipTest(f"{ACCOUNT} config.ACCOUNTS içinde yok")
        # Bot profili config.PROFILES yolundan değil, normal Chrome'dan (User Data\Local State) e-posta/ad ile bulur.
        from core.profiles import resolve_profile
        email = next(a["email"] for a in config.ACCOUNTS if a["name"] == ACCOUNT)
        try:
            resolve_profile(ACCOUNT, email)
        except Exception as e:
            raise unittest.SkipTest(f"{ACCOUNT} için Chrome profili bulunamadı: {e}")

    def test_1_gorsel_paneli(self):
        """GÖRSEL paneli (üretmez): ajan modu kapanır -> panel açılır -> Resim modu seçilir -> panel kapanır."""
        out = _run(
            [sys.executable, "run.py", "image", "--only", ACCOUNT, "--panel-only", "--karakter", config.IMAGE_CHARACTER],
            timeout=300,
        )
        _assert_panel_flow(self, out)
        self.assertIn("görsel paneli ayarlandı ve kapatıldı", out, out[-2000:])
        self.assertIn("adet/ek ayar ^x4$: seçili", out, out[-2000:])   # panelde x4 seçildi
        self.assertNotIn("GÖRSEL BAŞARISIZ", out, out[-2000:])
        self.assertIn(f"[{ACCOUNT}] tamamlandı", out, out[-2000:])

    def test_2_gorsel_uret(self):
        """Sezer profili -> ajan kapat -> Resim paneli -> ajanı aç -> prompt gir -> görsel üret (gerçek, 1 sahne)."""
        scene = _first_scene(config.IMAGE_SCENES_FILE)
        if scene is None:
            self.skipTest(f"gorseller.txt'de SAHNE bulunamadı: {config.IMAGE_SCENES_FILE}")
        with tempfile.TemporaryDirectory() as tmp:
            one_scene = os.path.join(tmp, "gorseller_tek.txt")
            with open(one_scene, "w", encoding="utf-8") as f:
                f.write(scene)
            out = _run(
                [sys.executable, "-c", _IMAGE_RUNNER, one_scene,
                 "image", "--only", ACCOUNT, "--karakter", config.IMAGE_CHARACTER],
                timeout=config.STAGES["image"]["timeout"],
            )
        self.assertIn("Görsel planı: 1 sahne", out, out[-2000:])
        _assert_panel_flow(self, out)                       # üretimden ÖNCE: ajan kapandı, Resim paneli açılıp kapandı
        self.assertIn("adet/ek ayar ^x4$: seçili", out, out[-2000:])   # 1 sahne (< 50) -> x4 panelde seçili
        self.assertNotIn("GÖRSEL BAŞARISIZ", out, out[-2000:])
        self.assertNotIn("ZAMAN AŞIMI", out, out[-2000:])
        self.assertNotIn("Hata:", out, out[-2000:])
        self.assertIn(f"[{ACCOUNT}] tamamlandı", out, out[-2000:])

    def test_3_video_paneli(self):
        """VİDEO paneli (üretmez): ajan modu kapanır (2. test ajanı açık bırakmıştı) -> video ayarları -> panel kapanır."""
        out = _run(
            [sys.executable, "run.py", "video", "--only", ACCOUNT, "--panel-only"],
            timeout=300,
        )
        _assert_panel_flow(self, out)
        self.assertIn(f"[{ACCOUNT}] panel ayarlandı ve kapatıldı", out, out[-2000:])
        self.assertNotIn("VIDEO BAŞARISIZ", out, out[-2000:])

    def test_4_video_paneli_uretmeden(self):
        """Sezer profili tekrar -> ajan kapat -> video paneli -> resim sürükle + prompt yaz, ÜRETME (--no-generate)."""
        image = os.path.join(config.VIDEO_IMAGES_DIR, "1")
        if not (os.path.isfile(image + ".jpg") or os.path.isfile(image + ".png")):
            self.skipTest(f"1. sahne resmi yok: {config.VIDEO_IMAGES_DIR}")
        out = _run(
            [sys.executable, "run.py", "video", "--only", ACCOUNT, "--max-jobs", "1", "--no-generate"],
            timeout=config.VIDEO_SECONDS_PER_JOB + 300,
        )
        _assert_panel_flow(self, out)
        self.assertNotIn("VIDEO BAŞARISIZ", out, out[-2000:])
        self.assertIn(f"[{ACCOUNT}] resim yüklendi + prompt yazıldı (1/1)", out, out[-2000:])
        self.assertNotIn("tüm videoların üretimi başladı", out, out[-2000:])


if __name__ == "__main__":
    unittest.main()
