import os
import re
import ast
import sys
import glob
import json
import time
import subprocess
import urllib.request
import urllib.error

sys.stdout.reconfigure(line_buffering=True)

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("GITHUB_REPOSITORY", "")

GH_API = "https://api.github.com"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GROQ_BASE = "https://api.groq.com/openai/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"

BASLANGIC_ZAMANI = time.time()

# Ajanin uzerine yazamayacagi kok dosyalari (kucuk harfle)
KORUNAN_DOSYALAR = {"agent.py", "gorevler.md", "ilerleme_logu.md"}

def kok_dosyasi_mi(yol):
    """Yol, dogrudan kok dizinde duran ve korunmayan bir dosya adi mi?"""
    return (
        os.path.basename(yol) == yol
        and not yol.startswith(".")
        and yol.lower() not in KORUNAN_DOSYALAR
        and not os.path.islink(yol)
    )

def http_get(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def http_post(url, payload_dict, headers):
    data = json.dumps(payload_dict).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

def aktif_modelleri_kesfet():
    saglayicilar = []

    if OPENROUTER_KEY:
        saglayicilar.append(("openrouter", "openrouter/free"))
        try:
            res = http_get(f"{OPENROUTER_BASE}/models", {"Authorization": f"Bearer {OPENROUTER_KEY}"})
            ucretsiz = [
                m["id"] for m in res.get("data", [])
                if ":free" in m.get("id", "") and "vision" not in m.get("id", "").lower() and "image" not in m.get("id", "").lower()
            ]
            for mid in ucretsiz[:8]:
                if ("openrouter", mid) not in saglayicilar:
                    saglayicilar.append(("openrouter", mid))
        except Exception as e:
            print(f"[KESIF] OpenRouter liste hatasi: {e}")

    if GROQ_KEY:
        try:
            res = http_get(f"{GROQ_BASE}/models", {"Authorization": f"Bearer {GROQ_KEY}"})
            modeller = [
                m["id"] for m in res.get("data", [])
                if m.get("active", True) and "whisper" not in m.get("id", "").lower() and "guard" not in m.get("id", "").lower()
            ]
            for mid in modeller[:6]:
                saglayicilar.append(("groq", mid))
        except Exception as e:
            print(f"[KESIF] Groq liste hatasi: {e}")

    if GEMINI_KEY:
        try:
            res = http_get(f"{GEMINI_BASE}/models?key={GEMINI_KEY}", {})
            for m in res.get("models", []):
                if "generateContent" in m.get("supportedGenerationMethods", []):
                    ad = m["name"].replace("models/", "")
                    if "flash" in ad.lower() or "pro" in ad.lower():
                        saglayicilar.append(("gemini", ad))
        except Exception as e:
            print(f"[KESIF] Gemini liste hatasi: {e}")

    print(f"[KESIF] Toplam {len(saglayicilar)} canli model bulundu.")
    return saglayicilar

def llm_sor(sistem_mesaji, kullanici_mesaji, atla=0):
    saglayicilar = aktif_modelleri_kesfet()
    if not saglayicilar:
        raise RuntimeError("HATA: Hicbir aktif API modeli bulunamadi! Anahtarlari kontrol edin.")

    # Her yeni denemede farkli modelden basla
    kaydir = atla % len(saglayicilar)
    saglayicilar = saglayicilar[kaydir:] + saglayicilar[:kaydir]

    for tur in range(2):
        for tip, model in saglayicilar:
            print(f"-> Deneniyor: [{tip.upper()}] {model}...")
            try:
                if tip == "openrouter":
                    res = http_post(
                        f"{OPENROUTER_BASE}/chat/completions",
                        {
                            "model": model,
                            "messages": [
                                {"role": "system", "content": sistem_mesaji},
                                {"role": "user", "content": kullanici_mesaji}
                            ],
                            "temperature": 0.2
                        },
                        {
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {OPENROUTER_KEY}",
                            "HTTP-Referer": "https://github.com/sezerdogru",
                            "X-Title": "FlowBotAutoDev"
                        }
                    )
                    yanit = res["choices"][0]["message"]["content"]
                elif tip == "groq":
                    res = http_post(
                        f"{GROQ_BASE}/chat/completions",
                        {
                            "model": model,
                            "messages": [
                                {"role": "system", "content": sistem_mesaji},
                                {"role": "user", "content": kullanici_mesaji}
                            ],
                            "temperature": 0.2
                        },
                        {"Content-Type": "application/json", "Authorization": f"Bearer {GROQ_KEY}"}
                    )
                    yanit = res["choices"][0]["message"]["content"]
                elif tip == "gemini":
                    res = http_post(
                        f"{GEMINI_BASE}/models/{model}:generateContent?key={GEMINI_KEY}",
                        {
                            "systemInstruction": {"parts": [{"text": sistem_mesaji}]},
                            "contents": [{"parts": [{"text": kullanici_mesaji}]}],
                            "generationConfig": {"temperature": 0.2}
                        },
                        {"Content-Type": "application/json"}
                    )
                    yanit = res["candidates"][0]["content"]["parts"][0]["text"]

                if yanit and len(yanit.strip()) > 0:
                    print(f"[BASARILI] {tip.upper()} -> {model} yanit verdi!")
                    time.sleep(2)
                    return yanit

            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                print(f"[ATLANDI] {tip.upper()} | {model} -> HTTP {e.code}: {err_body[:120]}")
                time.sleep(1)
            except Exception as e:
                print(f"[ATLANDI] {tip.upper()} | {model} -> Hata: {e}")
                time.sleep(1)

        print("Tum canli modeller denendi, 10 sn sonra 2. tur basliyor...")
        time.sleep(10)

    raise RuntimeError("Tum canli modeller denendi ancak yanit alinamadi.")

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
    for f in sorted(os.listdir(".")):
        if os.path.isfile(f) and kok_dosyasi_mi(f) and f.endswith((".py", ".js", ".html", ".json", ".txt", ".md")):
            harita.append(f"- {f}")
    return "\n".join(harita) if harita else "Henuz dosya yok."

def secili_dosyalari_oku(dosya_listesi):
    icerik = []
    for yol in dosya_listesi:
        yol = yol.strip()
        if os.path.exists(yol) and os.path.isfile(yol):
            with open(yol, "r", encoding="utf-8", errors="ignore") as fp:
                icerik.append(f"--- DOSYA: {yol} ---\n{fp.read()}\n")
    return "\n".join(icerik)

def dosyalari_yaz(yanit):
    desenler = [
        # ```dosya:proje/x.py  veya  ```python dosya:proje/x.py
        r"```[^\n`]*?dosya:[ \t]*([^\n`]+)\n(.*?)\n[ \t]*```",
        # ```python  +  ilk satırda "# proje/x.py"
        r"```[\w+-]*[ \t]*\n#[ \t]*(?:dosya:[ \t]*)?([\w./-]+\.(?:py|js|html|json|txt|md))[ \t]*\n(.*?)\n[ \t]*```",
    ]
    yanit = yanit.replace("\r\n", "\n")
    bloklar = []
    for desen in desenler:
        bloklar = re.findall(desen, yanit, re.DOTALL)
        if bloklar:
            break

    if not bloklar:
        # ``` olmadan yalnizca "dosya:yol" satiriyla gelen yanitlar
        parcalar = re.split(r"^[ \t]*dosya:[ \t]*([^\s`]+)[ \t]*$", yanit, flags=re.MULTILINE)
        for yol, kod in zip(parcalar[1::2], parcalar[2::2]):
            kod = kod.strip()
            if kod.startswith("```"):
                kod = kod.partition("\n")[2]
            kod = re.split(r"^```", kod, flags=re.MULTILINE)[0]
            if kod.strip():
                bloklar.append((yol, kod))

    yazilanlar = []
    for yol, kod in bloklar:
        yol = os.path.normpath(yol.strip())
        # proje/ salt okunur: yalnizca kok dizine yazilir
        if not kok_dosyasi_mi(yol):
            print(f"Reddedildi: {yol}")
            continue
        with open(yol, "w", encoding="utf-8") as f:
            f.write(kod.strip() + "\n")
        yazilanlar.append(yol)
        print(f"Yazildi: {yol}")

    if not yazilanlar:
        print(f"[FORMAT HATASI] Dosya bulunamadi. Yanitin basi:\n{yanit[:800]}")
    return yazilanlar

def testi_calistir():
    testler = sorted(set(glob.glob("test_*.py") + glob.glob("*_test.py")))
    if not testler:
        return False, "Kok dizinde test dosyasi yok. test_*.py adinda bir pytest testi yaz."
    # proje/ icine __pycache__ yazilmasin
    ortam = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    sonuc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *testler],
        capture_output=True, text=True, env=ortam
    )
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
    print("=== OTONOM GELISTIRICI AJAN BASLATILDI ===")
    sistem_prompt = (
        "Sen uzman bir Python/Playwright yazilim mimarisin. "
        "'proje/' klasoru salt okunurdur: oradaki kodu okuyabilir ve import edebilirsin ama degistiremezsin. "
        "Tum yeni dosyalari dogrudan kok dizine yaz (alt klasor acma) "
        "ve mutlaka kok dizine test_*.py adinda calisan bir pytest testi yaz. "
        "Ciktida degistirdigin veya olusturdugun HER dosyayi kesinlikle su formatta ver:\n"
        "```dosya:ornek.py\n# kod buraya\n```\n"
        "Terminal veya arac cagirma yetkin yok; <tool_call> yazma, dogrudan dosyalari ver."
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
            print("=== TUM GOREVLER TAMAMLANDI! ===")
            log_ekle("✅ **TUM GOREVLER BASARIYLA TAMAMLANDI!**")
            git_push_yap("AutoDev: Tum gorevler tamamlandi")
            break

        gorev = satirlar[hedef_idx].replace("- [ ]", "").strip()
        print(f"\n>>> GOREV: {gorev}")

        harita = proje_haritasi_cikar()
        secim_yaniti = llm_sor(
            "Sadece virgul ile ayrilmis dosya yollarini dondur, baska hicbir sey yazma. Ornek: proje/a.py, proje/b.py",
            f"GOREV: {gorev}\n\nPROJE HARITASI:\n{harita}\n\n"
            f"Bu gorevi yapmak ve testini yazmak icin hangi mevcut dosyalari okuman gerekiyor? (Hicbiri gerekmiyorsa YOK yaz)"
        )
        adaylar = [os.path.normpath(y.strip()) for y in secim_yaniti.split(",") if y.strip()]
        secilen_yollar = [
            y for y in adaylar
            if os.path.isfile(y) and (y.startswith("proje" + os.sep) or kok_dosyasi_mi(y))
        ]
        ilgili_kodlar = secili_dosyalari_oku(secilen_yollar)

        ek_hata = ""
        basarili = False
        son_dosyalar = []
        son_test_cikti = ""

        for deneme in range(1, 13):
            print(f"Deneme {deneme}/12 (Okunan dosyalar: {secilen_yollar})...")
            soru = f"GOREV: {gorev}\n\nPROJE HARITASI:\n{harita}\n\nILGILI DOSYA ICERIKLERI:\n{ilgili_kodlar}\n{ek_hata}"
            yanit = llm_sor(sistem_prompt, soru, atla=deneme - 1)
            son_dosyalar = dosyalari_yaz(yanit)

            if not son_dosyalar:
                ek_hata = "\nUYARI: Dosyalari ```dosya:yol.py``` formatinda, kok dizine ver."
                continue

            gecti, son_test_cikti = testi_calistir()
            if gecti:
                print(f"[TEST GECTI] {gorev}")
                basarili = True
                break
            else:
                print(f"[TEST HATASI] Kod duzeltiliyor...")
                ek_hata = f"\nPYTEST HATASI ALINDI, DUZELT:\n{son_test_cikti[-2500:]}"
                ilgili_kodlar = secili_dosyalari_oku(list(set(secilen_yollar + son_dosyalar)))

        if basarili:
            satirlar[hedef_idx] = satirlar[hedef_idx].replace("- [ ]", "- [x]", 1)
            with open("gorevler.md", "w", encoding="utf-8") as f:
                f.writelines(satirlar)
            log_ekle(f"✅ **Tamamlandi:** {gorev}\n- **Dosyalar:** {', '.join(son_dosyalar)}\n- **Test:** Gecti")
            git_push_yap(f"AutoDev: {gorev[:50]}")
        else:
            log_ekle(f"❌ **Basarisiz (12 deneme):** {gorev}\n```\n{son_test_cikti[-1000:]}\n```")
            git_push_yap(f"AutoDev Hata: {gorev[:40]}")
            # Actions'ta yesil "succeeded" yerine hata gorunsun
            sys.exit(1)

if __name__ == "__main__":
    calistir()
