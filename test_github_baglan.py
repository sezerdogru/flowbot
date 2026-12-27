"""'Projeye Bağlan' GitHub doğrulaması için Playwright/pytest testleri.

Mock testler GitHub API yanıtlarını taklit eder (çevrimdışı, deterministik);
gerçek repo testleri gerçek api.github.com'a gider, ağ yoksa atlanır (skip).
"""
import base64
import json
import os
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))


class _Sessis(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # noqa: D102
        pass


@pytest.fixture(scope="session")
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a, **kw: _Sessis(*a, directory=ROOT, **kw))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield httpd
    httpd.shutdown()


@pytest.fixture(scope="session")
def pw():
    p = sync_playwright().start()
    yield p
    p.stop()


@pytest.fixture()
def page(pw, server):
    try:
        browser = pw.chromium.launch()
    except Exception:
        pytest.skip("Playwright chromium browser is not installed")
    context = browser.new_context()
    pg = context.new_page()
    pg.goto("http://127.0.0.1:%d/index.html" % server.server_address[1])
    yield pg
    context.close()
    browser.close()


def mock_github(page, routes):
    """routes: {path: (status, payload)}; path exact match."""
    def handler(route):
        url = route.request.url
        path = url.split("api.github.com", 1)[1] if "api.github.com" in url else url
        if path in routes:
            status, payload = routes[path]
            body = json.dumps(payload) if not isinstance(payload, (bytes, str)) else payload
            route.fulfill(status=status, content_type="application/json", body=body)
            return
        route.fulfill(status=404, content_type="application/json", body="{}")
    page.route("https://api.github.com/**", handler)


def b64(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def doldur(page, repo="octocat/Hello-World", yaml="flow.yaml", token="ghp_testtoken123"):
    page.fill("#repo", repo)
    page.fill("#yaml", yaml)
    page.fill("#token", token)


def tikla(page):
    page.click("#projeye-baglan")


def mesaj(page):
    page.wait_for_selector("#baglan-mesaj.ok, #baglan-mesaj.hata", timeout=5000)
    el = page.locator("#baglan-mesaj")
    return el.get_attribute("class") or "", el.inner_text()


def test_basariili_baglanti_mesaji_gosterir(page):
    mock_github(page, {
        "/user": (200, {"login": "testuser"}),
        "/repos/octocat/Hello-World": (200, {"full_name": "octocat/Hello-World"}),
        "/repos/octocat/Hello-World/contents/flow.yaml": (
            200, {"content": b64("name: flow-otomasyon\njobs:\n  - test\n"), "encoding": "base64"}),
    })
    doldur(page)
    tikla(page)
    cls, text = mesaj(page)
    assert "ok" in cls
    assert "bağlandı" in text.lower()
    assert "octocat/Hello-World" in text


def test_gecersiz_token_hata_mesaji_gosterir(page):
    mock_github(page, {"/user": (401, {"message": "Bad credentials"})})
    doldur(page)
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "token" in text.lower()


def test_bulunamayan_repo_hata_mesaji_gosterir(page):
    mock_github(page, {
        "/user": (200, {"login": "testuser"}),
        "/repos/octocat/olmayan-repo-xyz": (404, {"message": "Not Found"}),
    })
    doldur(page, repo="octocat/olmayan-repo-xyz")
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "repo bulunamadı" in text.lower()


def test_bulunamayan_yaml_hata_mesaji_gosterir(page):
    mock_github(page, {
        "/user": (200, {"login": "testuser"}),
        "/repos/octocat/Hello-World": (200, {"full_name": "octocat/Hello-World"}),
        "/repos/octocat/Hello-World/contents/eksik.yaml": (404, {"message": "Not Found"}),
    })
    doldur(page, yaml="eksik.yaml")
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "yaml" in text.lower()
    assert "bulunamadı" in text.lower()


def test_gecersiz_yaml_icerigi_hata_mesaji_gosterir(page):
    mock_github(page, {
        "/user": (200, {"login": "testuser"}),
        "/repos/octocat/Hello-World": (200, {"full_name": "octocat/Hello-World"}),
        "/repos/octocat/Hello-World/contents/flow.yaml": (
            200, {"content": b64("sadece duz metin, kolon yok"), "encoding": "base64"}),
    })
    doldur(page)
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "geçersiz" in text.lower()


def test_bos_alanlar_hata_mesaji_gosterir(page):
    mock_github(page, {})
    doldur(page, repo="", yaml="", token="")
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "doldurun" in text.lower()


def test_yanlis_repo_bicimi_hata_mesaji_gosterir(page):
    mock_github(page, {})
    doldur(page, repo="octocat")
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "biçiminde" in text.lower()


def test_github_erisilemezse_hata_mesaji_gosterir(page):
    mock_github(page, {})
    page.route("https://api.github.com/**", lambda route: route.abort("internetdisconnected"))
    doldur(page)
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "ulaşılamadı" in text.lower() or "hata" in text.lower()


def _ag_var():
    try:
        socket.create_connection(("api.github.com", 443), timeout=4).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _ag_var(), reason="gerçek GitHub API'ye ağ erişimi yok")
def test_gercek_repo_gecersiz_token_hata_mesaji_gosterir(page):
    """Gerçek repo/test: geçersiz token gerçek GitHub API'den 401 alır -> ekranda hata mesajı."""
    doldur(page, repo="octocat/Hello-World", yaml="README", token="ghp_kesinlikle_gecersiz_token_12345")
    tikla(page)
    cls, text = mesaj(page)
    assert "hata" in cls
    assert "token" in text.lower()
