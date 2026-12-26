import os
import zipfile

USER_DATA_DIR = r"C:\Users\Sezer\AppData\Local\Google\Chrome\User Data"
PROFIL_ADI = "Profile 1"
HEDEF_ZIP = "profile_1_bulut.zip"

# Sadece oturum ve eklenti verileri icin gerekli kritik dosyalar/klasorler
GEREKLI_YOLLAR = [
    os.path.join(PROFIL_ADI, "Network"),
    os.path.join(PROFIL_ADI, "Local Storage"),
    os.path.join(PROFIL_ADI, "Session Storage"),
    os.path.join(PROFIL_ADI, "IndexedDB"),
    os.path.join(PROFIL_ADI, "Preferences"),
    os.path.join(PROFIL_ADI, "Secure Preferences"),
    "Local State",
]

def paketle():
    if not os.path.exists(os.path.join(USER_DATA_DIR, PROFIL_ADI)):
        print(f"Hata: {PROFIL_ADI} bulunamadi!")
        return

    with zipfile.ZipFile(HEDEF_ZIP, "w", zipfile.ZIP_DEFLATED) as zf:
        for yol in GEREKLI_YOLLAR:
            tam_yol = os.path.join(USER_DATA_DIR, yol)
            if os.path.isfile(tam_yol):
                zf.write(tam_yol, arcname=yol)
            elif os.path.isdir(tam_yol):
                for kok, _, dosyalar in os.walk(tam_yol):
                    for dosya in dosyalar:
                        dosya_yolu = os.path.join(kok, dosya)
                        arsiv_yolu = os.path.relpath(dosya_yolu, USER_DATA_DIR)
                        try:
                            zf.write(dosya_yolu, arcname=arsiv_yolu)
                        except PermissionError:
                            print(f"Atlandi (kilitli): {dosya_yolu}")

    boyut_mb = os.path.getsize(HEDEF_ZIP) / (1024 * 1024)
    print(f"Basarili! {HEDEF_ZIP} olusturuldu ({boyut_mb:.2f} MB).")

if __name__ == "__main__":
    paketle()

