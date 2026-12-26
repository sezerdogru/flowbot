import json, re, shutil, sys
from pathlib import Path
from urllib.request import Request, urlopen

KLASOR = Path(__file__).parent / "bölüm resimleri"
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Language": "tr", "Cookie": "SOCS=CAI"}

def indir(url):
    with urlopen(Request(url, headers=HEADERS), timeout=30) as r:
        return r.read()

def bul(veri):
    if isinstance(veri, dict):
        if "macroMarkersListItemRenderer" in veri:
            yield veri["macroMarkersListItemRenderer"]
        veri = list(veri.values())
    if isinstance(veri, list):
        for x in veri:
            yield from bul(x)

link = sys.argv[1] if len(sys.argv) > 1 else input("YouTube linki: ").strip()

shutil.rmtree(KLASOR, ignore_errors=True)
KLASOR.mkdir()

html = indir(link).decode("utf-8")
m = re.search(r"ytInitialData\s*=\s*", html)
if not m:
    sys.exit("Sayfa verisi okunamadı.")
data, _ = json.JSONDecoder().raw_decode(html, m.end())

bolumler = {}
for b in bul(data):
    if "thumbnail" in b:
        zaman = b["timeDescription"]["simpleText"]
        bolumler.setdefault(zaman, b)

if not bolumler:
    sys.exit("Bölüm bulunamadı.")

for i, (zaman, b) in enumerate(bolumler.items(), 1):
    baslik = re.sub(r'[\\/:*?"<>|\n]', "_", b["title"]["simpleText"])[:100]
    resim = max(b["thumbnail"]["thumbnails"], key=lambda t: t.get("width", 0))
    (KLASOR / f"{i:02d} - {baslik}.jpg").write_bytes(indir(resim["url"]))
    print(f"{i:02d} - {zaman} - {baslik}")