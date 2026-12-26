import json
import rookiepy

# Profile 1'in sifresi cozulmus Google ve Labs cerezlerini al
db_yolu = r"C:\Users\Sezer\AppData\Local\Google\Chrome\User Data\Profile 1\Network\Cookies"
key_yolu = r"C:\Users\Sezer\AppData\Local\Google\Chrome\User Data\Local State"

cerezler = rookiepy.any_browser(db_path=db_yolu, key_path=key_yolu, domains=["google.com", "labs.google"])

# Playwright / Chrome formatina uygun temiz JSON'a cevir
temiz_liste = []
for c in cerezler:
    temiz_liste.append({
        "name": c["name"],
        "value": c["value"],
        "domain": c["domain"],
        "path": c["path"],
        "secure": bool(c["secure"]),
        "httpOnly": bool(c["http_only"]),
        "sameSite": "None" if c.get("same_site") == 0 else "Lax"
    })

json_metni = json.dumps(temiz_liste)
with open("profile_1_cookies.json", "w", encoding="utf-8") as f:
    f.write(json_metni)

print(f"Basarili! {len(temiz_liste)} cerez alindi. Boyut: {len(json_metni)/1024:.2f} KB")
