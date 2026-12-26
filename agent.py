import os
import re
import ast
import sys
import json
import time
import subprocess
import urllib.request
import urllib.error

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
GH_API = "https://api." + "github.com"
MODELLER = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
BASLANGIC_ZAMANI = time.time()

def llm_sor(sistem_mesaji, kullanici_mesaji):
    if not GEMINI_KEY:
        raise RuntimeError("HATA: GEMINI_API_KEY bulunamadi! Repo Secrets kismina ekleyin.")

    for deneme in range(8):
        model = MODELLER[deneme % len(MODELLER)]
        url = f"https://googleapis.com{model}:generateContent?key={GEMINI_KEY}"
        
        payload = json.dumps({
            "systemInstruction": {"parts": [{"text": sistem_mesaji}]},
            "contents": [{"parts": [{"text": kullanici_mesaji}]}],
            "generationConfig": {"temperature": 0.2}
        }).encode("utf-8")

        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                time.sleep(8)  # Dakikada 15 istek free limitini asmamak icin guvenli bekleme
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"[{model}] HTTP {e.code}: {err_body[:150]} -> 65 sn bekleniyor...")
            time.sleep(65)
        except Exception as e:
            print(f"[{model}] Baglanti hatasi: {e} -> 15 sn bekleniyor...")
            time.sleep(15)
    raise RuntimeError("Tum Gemini modellerinde deneme limiti asildi.")

def proje_haritasi_cikar():
    harita = []
    for root, _, files in os.walk("proje"):
        if "__pycache__" in root or ".git" in root:
            continue
        for f in files:
            yol = os.path.join(root, f)
            if f.endswith(".py"):
                try:
                    with open(yol, "r", encoding="utf-8") as fp:
                        agac = ast.parse(fp.read())
                    ogeler = [n.name for n in agac.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
                    harita.append(f"- {yol} (Sinif/Fonksiyonlar: {', '.join(ogeler)})")
                except Exception:
                    harita.append(f"- {yol}")
            elif f.endswith((".js", ".html", ".json", ".txt", ".md")):
                harita.append(f"- {yol}")
    return "\n".join(harita) if harita else "Henuz proje/ icinde dosya yok."

def secili_dosyalari_oku(dosya_listesi):
    icerik = []
    for yol in dosya_listesi:
        yol = yol.strip()
        if os.path.exists(yol) and os.path.isfile(yol):
            with open(yol, "r", encoding="utf-8", errors="ignore") as fp:
                icerik.append(f"--- DOSYA: {yol} ---\n{fp.read()}\n")
    return "\n".join(icerik)

def dosyalari_yaz(yanit):
    bloklar = re.findall(r"```dosya:([^\n]+)\n(.*?)```", yanit, re.DOTALL)
    yazilanlar = []
    for yol, kod in bloklar:
        yol = yol.strip()
        os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
        with open(yol, "w", encoding="utf-8") as f:
            f.write(kod.strip() + "\n")
        yazilanlar.append(yol)
        print(f"Yazildi: {yol}")
    return yazilanlar

def testi_calistir():
    os.makedirs("proje/tests", exist_ok=True)
    sonuc = subprocess.run([sys.executable, "-m", "pytest", "proje/tests"], capture_output=True, text=True)
    return sonuc.returncode == 0, sonuc.stdout + "\n" + sonuc.stderr

def git_push_yap(mesaj):
    subprocess.run(["git", "config", "--global", "user.name", "AutoDevAgent"])
    subprocess.run(["git", "config", "--global", "user.email", "sezer.dogru91@gmail.com"])
    subprocess.run(["git", "add", "."])
    subprocess.run(["git", "commit", "-m", mesaj])
    subprocess.run(["git", "push"])

def kendini_yeniden_tetikle():
    if not REPO or not GH_TOKEN:
        return
    url = f"{GH_API}/repos/{REPO}/actions/workflows/auto_dev.yml/dispatches"
    req = urllib.request.Request(
        url,
        data=json.dumps({"ref": "main"}).encode("utf-8"),
        headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github.v3+json"},
        method="POST"
    )
    try:
        urllib.request.urlopen(req, timeout=30)
    except Exception as e:
        print(f"Yeniden tetikleme hatasi: {e}")

def log_ekle(metin):
    with open("ILERLEME_LOGU.md", "a", encoding="utf-8") as f:
        f.write(f"### {time.strftime('%Y-%m-%d %H:%M:%S')}\n{metin}\n\n---\n\n")

def calistir():
    sistem_prompt = (
        "Sen uzman bir Python/Playwright yazilim mimarisin. "
        "Verilen gorevi 'proje/' klasorundeki mevcut yapiyi bozmadan kodla "
        "ve mutlaka 'proje/tests/' altina calisan bir pytest testi yaz. "
        "Ciktida degistirdigin veya olusturdugun HER dosyayi kesinlikle su formatta ver:\n"
        "```dosya:proje/ornek.py\n# kod buraya\n```\n"
        "Testlerde gercek tarayici acmak yerine unittest.mock kullan."
    )

    while True:
        if time.time() - BASLANGIC_ZAMANI > 18000:
            log_ekle("🔄 5 saat doldu, yeni oturum baslatiliyor...")
            git_push_yap("AutoDev: Oturum devri")
            kendini_yeniden_tetikle()
            break

        with open("gorevler.md", "r", encoding="utf-8") as f:
            satirlar = f.readlines()

        hedef_idx = next((i for i, s in enumerate(satirlar) if s.strip().startswith("- [ ]")), None)
        if hedef_idx is None:
            log_ekle("✅ **TUM GOREVLER BASARIYLA TAMAMLANDI!**")
            git_push_yap("AutoDev: Tum gorevler tamamlandi")
            break

        gorev = satirlar[hedef_idx].replace("- [ ]", "").strip()
        print(f"\n>>> GOREV: {gorev}")

        harita = proje_haritasi_cikar()
        secim_yaniti = llm_sor(
            "Sadece virgul ile ayrilmis dosya yollarini dondur, baska hicbir sey yazma. Ornek: proje/a.py, proje/b.py",
            f"GOREV: {gorev}\n\nPROJE HARITASI:\n{harita}\n\nBu gorevi yapmak ve testini yazmak icin hangi mevcut dosyalari okuman gerekiyor? (Hicbiri gerekmiyorsa YOK yaz)"
        )
        secilen_yollar = [y.strip() for y in secim_yaniti.split(",") if y.strip().startswith("proje/")]
        ilgili_kodlar = secili_dosyalari_oku(secilen_yollar)

        ek_hata = ""
        basarili = False
        son_dosyalar = []
        son_test_cikti = ""

        for deneme in range(1, 5):
            print(f"Deneme {deneme}/4 (Okunan dosyalar: {secilen_yollar})...")
            soru = f"GOREV: {gorev}\n\nPROJE HARITASI:\n{harita}\n\nILGILI DOSYA ICERIKLERI:\n{ilgili_kodlar}\n{ek_hata}"
            yanit = llm_sor(sistem_prompt, soru)
            son_dosyalar = dosyalari_yaz(yanit)

            if not son_dosyalar:
                ek_hata = "\nUYARI: Dosyalari ```dosya:proje/yol.py``` formatinda ver."
                continue

            gecti, son_test_cikti = testi_calistir()
            if gecti:
                basarili = True
                break
            else:
                ek_hata = f"\nPYTEST HATASI ALINDI, DUZELT:\n{son_test_cikti[-2500:]}"
                ilgili_kodlar = secili_dosyalari_oku(list(set(secilen_yollar + son_dosyalar)))

        if basarili:
            satirlar[hedef_idx] = satirlar[hedef_idx].replace("- [ ]", "- [x]", 1)
            with open("gorevler.md", "w", encoding="utf-8") as f:
                f.writelines(satirlar)
            log_ekle(f"✅ **Tamamlandi:** {gorev}\n- **Dosyalar:** {', '.join(son_dosyalar)}\n- **Test:** Gecti")
            git_push_yap(f"AutoDev: {gorev[:50]}")
        else:
            log_ekle(f"❌ **Basarisiz (4 deneme):** {gorev}\n```\n{son_test_cikti[-1000:]}\n```")
            git_push_yap(f"AutoDev Hata: {gorev[:40]}")
            break

if __name__ == "__main__":
    calistir()
