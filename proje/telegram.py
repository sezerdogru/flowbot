"""
Telegram -> Claude Desktop (Windows) kontrol botu

Kurulum:
    pip install pyTelegramBotAPI pywinauto pyautogui pyperclip psutil

ÖNEMLİ (ekranı okuma / sohbet listesi için):
    Claude Desktop bir Electron uygulaması. UIA erişilebilirlik ağacı
    varsayılan olarak boş gelir. Claude'u tamamen kapatıp (sistem
    tepsisinden de çık) şu bayrakla başlat:

        claude.exe --force-renderer-accessibility

    Kısayoluna "Hedef" kısmının sonuna bu bayrağı eklersen kalıcı olur.

Token ve ID'yi ortam değişkeni ile ver (ya da aşağıya yaz):
    set TELEGRAM_BOT_TOKEN=123:ABC
    set TELEGRAM_YETKILI_ID=123456789
"""
import ctypes
import os
import time

import psutil
import pyautogui
import pyperclip
import telebot
import mcp_server
from pywinauto import Desktop
from telebot.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

# .env dosyasını (scriptin yanındaki ya da çalışma klasöründeki) oku
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
    load_dotenv()  # çalışma klasöründeki .env
except ImportError:
    print("python-dotenv yok: pip install python-dotenv (.env okunmayacak)")

# --- Ayarlar -----------------------------------------------------------
# .env içeriği:
#   TELEGRAM_BOT_TOKEN=123456:ABC...
#   TELEGRAM_YETKILI_ID=123456789
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_TOKENINIZ")
YETKILI_ID = int(os.getenv("TELEGRAM_YETKILI_ID", "123456789"))
OTOMATIK_GONDER = False
YAZI_KUTUSU_ALT_BOSLUK = 90  # UIA ile kutu bulunamazsa pencere altından kaç px yukarı tıklanacak
# -----------------------------------------------------------------------

# DPI ölçekleme yüzünden tıklama kaymasın
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

pyautogui.PAUSE = 0.05
pyautogui.FAILSAFE = False

# threaded=False: pywinauto/COM çağrıları hep ana thread'de çalışsın
bot = telebot.TeleBot(TOKEN, threaded=False)


class ClaudeController:
    def __init__(self):
        self.pencere = None
        self.son_elementler = {}

    # ---------- Pencere bulma / odaklama ----------
    def _pencere_bul(self):
        adaylar = []
        for w in Desktop(backend="uia").windows(class_name="Chrome_WidgetWin_1"):
            try:
                ad = psutil.Process(w.process_id()).name().lower()
                if ad == "claude.exe":
                    r = w.rectangle()
                    adaylar.append((r.width() * r.height(), w))
            except Exception:
                continue
        if not adaylar:
            return None
        adaylar.sort(key=lambda x: x[0], reverse=True)  # en büyük ana pencere
        return adaylar[0][1]

    def baglan(self):
        try:
            self.pencere = self._pencere_bul()
            if self.pencere is None:
                print("Hata: claude.exe penceresi bulunamadı.")
                return False
            if self.pencere.is_minimized():
                self.pencere.restore()
                time.sleep(0.3)
            try:
                self.pencere.set_focus()
            except Exception:
                # Windows ön plan kilidi: Alt tuşu hilesi
                pyautogui.press("alt")
                self.pencere.set_focus()
            time.sleep(0.3)
            return True
        except Exception as e:
            print(f"Bağlantı hatası: {e}")
            return False

    # ---------- Yardımcılar ----------
    def _elemanlar(self):
        try:
            return self.pencere.descendants()
        except Exception:
            return []

    @staticmethod
    def _ad(e):
        try:
            return (e.element_info.name or "").strip()
        except Exception:
            return ""

    def _isimle_bul(self, isimler):
        isimler = {i.lower() for i in isimler}
        for e in self._elemanlar():
            if self._ad(e).lower() in isimler:
                return e
        return None

    def _yazi_kutusuna_tikla(self):
        for e in self._elemanlar():
            try:
                if e.element_info.control_type == "Edit" and e.is_visible():
                    e.click_input()
                    time.sleep(0.2)
                    return True
            except Exception:
                continue
        # Yedek: pencerenin altına doğru tıkla
        r = self.pencere.rectangle()
        pyautogui.click((r.left + r.right) // 2, r.bottom - YAZI_KUTUSU_ALT_BOSLUK)
        time.sleep(0.2)
        return False

    # ---------- Komutlar ----------
    def yeni_sohbet(self):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        btn = self._isimle_bul(["New chat", "New Chat", "Yeni sohbet"])
        if btn is not None:
            try:
                btn.click_input()
                time.sleep(0.6)
                return "✅ Yeni sohbet açıldı."
            except Exception:
                pass
        pyautogui.hotkey("ctrl", "n")
        time.sleep(0.6)
        return "✅ Yeni sohbet açıldı (kısayol)."

    def sol_menu_ac_kapat(self):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        btn = self._isimle_bul(
            ["Toggle sidebar", "Open sidebar", "Close sidebar", "Sidebar"]
        )
        if btn is not None:
            try:
                btn.click_input()
                time.sleep(0.5)
                return "↔️ Sol menü tetiklendi."
            except Exception:
                pass
        pyautogui.hotkey("ctrl", "shift", "s")
        time.sleep(0.5)
        return "↔️ Sol menü tetiklendi (kısayol)."

    def mesaj_yaz(self, metin):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        self._yazi_kutusuna_tikla()
        pyperclip.copy(metin)
        time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        if OTOMATIK_GONDER:
            pyautogui.press("enter")
            return "🚀 Yazıldı ve GÖNDERİLDİ."
        return "✍️ Kutuya YAZILDI (göndermek için 📤 Gönder)."

    def gonder(self):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        self._yazi_kutusuna_tikla()
        pyautogui.press("enter")
        return "📤 Gönderildi."

    def ekrani_oku(self):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        elems = self._elemanlar()
        if len(elems) < 20:
            return (
                "⚠️ UIA ağacı boş. Claude'u şu bayrakla yeniden başlat:\n"
                "claude.exe --force-renderer-accessibility"
            )
        metinler = []
        goruldu = set()
        for e in elems:
            ad = self._ad(e)
            if len(ad) > 1 and ad not in goruldu:
                goruldu.add(ad)
                metinler.append(ad)
        if not metinler:
            return "⚠️ Metin okunamadı."
        return f"📄 Ekran:\n\n{chr(10).join(metinler)[-3500:]}"

    def arayuz_testi(self):
        if not self.baglan():
            return "❌ Claude penceresi bulunamadı."
        elems = self._elemanlar()
        okunan = sum(1 for e in elems if self._ad(e))
        mod = "Açık" if OTOMATIK_GONDER else "Kapalı"
        uyari = ""
        if len(elems) < 20:
            uyari = "\n⚠️ Ağaç boş: --force-renderer-accessibility ile başlat."
        return (
            f"🛠️ Test Sonucu:\n"
            f"• Bağlantı: ✅\n"
            f"• Element: {len(elems)}\n"
            f"• Okunan Metin: {okunan}\n"
            f"• Oto Gönder: {mod}{uyari}"
        )

    def sohbet_listesi_getir(self):
        """Sol menüde 'Chats and tasks' başlığının altındaki ilk 5 sohbet (Hyperlink)."""
        if not self.baglan():
            return []
        p = self.pencere.rectangle()
        sol_sinir = p.left + int(p.width() * 0.38)
        elems = self._elemanlar()

        # Çıpa: "Chats and tasks" başlığı (yoksa "Pinned" bölümü)
        cipa = None
        for adlar in (("chats and tasks",), ("pinned",)):
            for e in elems:
                if self._ad(e).lower() in adlar:
                    try:
                        r = e.rectangle()
                        if r.left < sol_sinir and r.width() > 0:
                            cipa = max(cipa or 0, r.bottom)
                    except Exception:
                        pass
            if cipa is not None:
                break
        if cipa is None:
            cipa = p.top + 300

        yasak_adlar = {"get apps and extensions", "new", "projects", "your library",
                       "explore beta", "plugins"}
        adaylar = []
        for e in elems:
            try:
                if e.element_info.control_type != "Hyperlink":
                    continue
                ad = self._ad(e)
                if not ad or ad.lower() in yasak_adlar:
                    continue
                r = e.rectangle()
                if r.width() <= 0 or r.height() <= 0 or r.left >= sol_sinir:
                    continue
                if r.top < cipa:
                    continue
                adaylar.append((r.top, ad, e))
            except Exception:
                continue

        adaylar.sort(key=lambda x: x[0])
        self.son_elementler.clear()
        sohbetler = []
        for _, ad, e in adaylar:
            if ad not in self.son_elementler:
                self.son_elementler[ad] = e
                sohbetler.append(ad)
            if len(sohbetler) == 5:
                break
        return sohbetler

    def sol_dokum(self):
        """Teşhis: sol taraftaki tüm adlı öğeleri (tip | ad | y) listeler."""
        if not self.baglan():
            return "❌ Claude bulunamadı."
        p = self.pencere.rectangle()
        sol_sinir = p.left + int(p.width() * 0.38)
        satirlar = []
        for e in self._elemanlar():
            ad = self._ad(e)
            if not ad:
                continue
            try:
                r = e.rectangle()
                if r.width() <= 0 or r.height() <= 0 or r.left >= sol_sinir:
                    continue
                tip = e.element_info.control_type
                satirlar.append((r.top, f"{tip} | {ad[:40]} | y={r.top - p.top}"))
            except Exception:
                continue
        satirlar.sort(key=lambda x: x[0])
        if not satirlar:
            return "⚠️ Sol tarafta adlı öğe yok."
        return "🔎 Sol taraf:\n" + "\n".join(s for _, s in satirlar)[:3800]

    def sohbete_tikla(self, baslik):
        if not self.baglan():
            return "❌ Claude bulunamadı."
        elem = None
        for e in self._elemanlar():
            try:
                if self._ad(e) == baslik and e.element_info.control_type == "Hyperlink":
                    elem = e
                    break
            except Exception:
                continue
        if elem is None:
            return "❌ Sohbet bulunamadı (liste değişmiş olabilir)."
        try:
            elem.click_input()
            time.sleep(0.6)
            return f"🔄 '{baslik}' açıldı."
        except Exception as err:
            return f"❌ Tıklama hatası: {err}"


claude = ClaudeController()
aktif_liste = []
dagitim_secili_hesaplar = None


# ---------- Telegram arayüzü ----------
def alt_klavye():
    m = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    m.add(
        KeyboardButton("➕ New Chat"),
        KeyboardButton("🗂️ Son 5 Sohbet"),
        KeyboardButton("👁️ Ekranı Oku"),
        KeyboardButton("↔️ Sol Menü"),
        KeyboardButton("📤 Gönder"),
        KeyboardButton("🛠️ Test Yap"),
        KeyboardButton("👥 Hesaplar / Dağıtım"),
    )
    return m


def inline_butonlar():
    m = InlineKeyboardMarkup(row_width=2)
    m.add(
        InlineKeyboardButton("➕ New Chat", callback_data="new"),
        InlineKeyboardButton("🗂️ Son 5 Sohbet", callback_data="list"),
        InlineKeyboardButton("👁️ Ekranı Oku", callback_data="read"),
        InlineKeyboardButton("↔️ Sol Menü", callback_data="side"),
        InlineKeyboardButton("📤 Gönder", callback_data="send"),
        InlineKeyboardButton("🛠️ Test Yap", callback_data="test"),
        InlineKeyboardButton("👥 Hesaplar / Dağıtım", callback_data="dist_menu"),
    )
    return m


def dagitim_hesaplari():
    global dagitim_secili_hesaplar
    names = mcp_server._all_names()
    if dagitim_secili_hesaplar is None:
        dagitim_secili_hesaplar = set(names)
    else:
        dagitim_secili_hesaplar.intersection_update(names)
    return names


def dagitim_menu_metni(names):
    state = mcp_server.plan.load_state() or {}
    plan = mcp_server.plan.load() or {}
    assigned = [n for scenes in plan.values() for n in scenes]
    next_scene = max([state.get("son_video", 0), *assigned], default=0) + 1
    selected = [name for name in names if name in dagitim_secili_hesaplar]
    return (
        "👥 HESAPLAR / DAĞITIM\n\n"
        f"Seçili hesaplar: {', '.join(selected) if selected else 'yok'}\n"
        f"Son video: {state.get('son_video', 0)} · Sonraki sahne: {next_scene}\n"
        "Hesap sırası ve sahneler her işlemde seçime göre hesaplanır."
    )


def dagitim_menu_klavyesi(names):
    markup = InlineKeyboardMarkup(row_width=2)
    row = []
    for name in names:
        mark = "✅" if name in dagitim_secili_hesaplar else "⬜"
        row.append(InlineKeyboardButton(f"{mark} {name}", callback_data=f"dist_toggle:{name}"))
        if len(row) == 2:
            markup.add(*row)
            row = []
    if row:
        markup.add(*row)
    markup.add(
        InlineKeyboardButton("🧪 Dağıtım önizlemesi", callback_data="dist_preview"),
        InlineKeyboardButton("🚀 Dağıt", callback_data="dist_run"),
    )
    markup.add(InlineKeyboardButton("🔄 Yenile", callback_data="dist_menu"))
    return markup


def dagitim_paneli(chat_id, message_id=None):
    names = dagitim_hesaplari()
    text = dagitim_menu_metni(names)
    markup = dagitim_menu_klavyesi(names)
    if message_id is None:
        bot.send_message(chat_id, text, reply_markup=markup)
    else:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=markup)


def dagitim_sonuc_metni(result, preview=False):
    if not result.get("ok"):
        return "❌ Dağıtım yapılamadı:\n" + str(result.get("hata", "Bilinmeyen hata"))
    if result.get("tamamlandi"):
        return "ℹ️ Dağıtılacak sahne kalmadı. Önizleme hiçbir dosyayı değiştirmedi." if preview else \
            "ℹ️ Dağıtılacak sahne kalmadı."
    title = "🧪 ÖNİZLEME — kaydedilmedi" if preview else "✅ DAĞITILDI"
    rows = [title, "", "Hesap                   Sahneler"]
    rows.append("─" * 36)
    for name, scenes in result["dagitim"].items():
        rows.append(f"{name:<23} {', '.join(map(str, scenes))}")
    rows.extend([
        "",
        f"Sonraki sahne: {result['sonraki_sahne']}",
        f"Sonraki hesap: {result.get('sonraki_hesap', '-')}",
        f"Kalan sahne: {result['kalan_sahne']}",
    ])
    return "\n".join(rows)


def dagitim_sonuc_klavyesi():
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("↩️ Hesap seçimine dön", callback_data="dist_menu"))
    return markup


def dagitim_onizle(chat_id, message_id):
    names = dagitim_hesaplari()
    selected = [name for name in names if name in dagitim_secili_hesaplar]
    try:
        result = mcp_server.dagitim_onizle(selected)
    except (OSError, RuntimeError, ValueError) as exc:
        result = {"ok": False, "hata": str(exc)}
    bot.edit_message_text(
        dagitim_sonuc_metni(result, preview=True), chat_id, message_id,
        reply_markup=dagitim_sonuc_klavyesi(),
    )


def dagitim_baslat(chat_id, message_id):
    names = dagitim_hesaplari()
    selected = [name for name in names if name in dagitim_secili_hesaplar]
    if not selected:
        bot.edit_message_text(
            "❌ Dağıtım için en az bir hesap seç.",
            chat_id, message_id, reply_markup=dagitim_menu_klavyesi(names),
        )
        return
    try:
        result = mcp_server.sahneleri_dagit(hesaplar=selected)
    except (OSError, RuntimeError, ValueError) as exc:
        result = {"ok": False, "hata": str(exc)}
    bot.edit_message_text(
        dagitim_sonuc_metni(result), chat_id, message_id,
        reply_markup=dagitim_sonuc_klavyesi(),
    )


def sohbetleri_gonder(chat_id):
    global aktif_liste
    aktif_liste = claude.sohbet_listesi_getir()
    if not aktif_liste:
        bot.send_message(
            chat_id,
            "⚠️ Sohbet bulunamadı. Sol menüyü açıp tekrar dene "
            "(ve --force-renderer-accessibility ile başlattığından emin ol).",
            reply_markup=inline_butonlar(),
        )
        return
    m = InlineKeyboardMarkup(row_width=1)
    for i, b in enumerate(aktif_liste):
        m.add(InlineKeyboardButton(f"💬 {b[:35]}", callback_data=f"sec_{i}"))
    bot.send_message(chat_id, "Son 5 sohbetten birini seç:", reply_markup=m)


def bildirim_at(chat_id):
    mod = "Açık" if OTOMATIK_GONDER else "Kapalı (Sadece Yazar)"
    bot.send_message(
        chat_id,
        f"🚀 Claude Bot Aktif!\n⚙️ Oto Gönderim: {mod}\n/otomatik ile değiştir.",
        reply_markup=alt_klavye(),
    )
    bot.send_message(chat_id, "⚡ Hızlı Butonlar:", reply_markup=inline_butonlar())


def guvenli(fonk, *args):
    """Hata olursa botu çökertme, Telegram'a bildir."""
    try:
        return fonk(*args)
    except Exception as e:
        return f"❌ Hata: {e}"


@bot.message_handler(commands=["start", "menu"])
def cmd_start(msg):
    if msg.from_user.id == YETKILI_ID:
        bildirim_at(msg.chat.id)


@bot.message_handler(commands=["dump"])
def cmd_dump(msg):
    if msg.from_user.id != YETKILI_ID:
        return
    bot.send_message(msg.chat.id, guvenli(claude.sol_dokum), reply_markup=inline_butonlar())


@bot.message_handler(commands=["otomatik"])
def cmd_otomatik(msg):
    global OTOMATIK_GONDER
    if msg.from_user.id != YETKILI_ID:
        return
    OTOMATIK_GONDER = not OTOMATIK_GONDER
    durum = "AÇIK 🚀" if OTOMATIK_GONDER else "KAPALI ✍️"
    bot.send_message(msg.chat.id, f"Otomatik gönderim: {durum}", reply_markup=inline_butonlar())


@bot.message_handler(content_types=["text"])
def msg_handler(msg):
    if msg.from_user.id != YETKILI_ID:
        return
    t = msg.text or ""
    cid = msg.chat.id
    if t == "➕ New Chat":
        sonuc = guvenli(claude.yeni_sohbet)
    elif t == "↔️ Sol Menü":
        sonuc = guvenli(claude.sol_menu_ac_kapat)
    elif t == "👁️ Ekranı Oku":
        sonuc = guvenli(claude.ekrani_oku)
    elif t == "🛠️ Test Yap":
        sonuc = guvenli(claude.arayuz_testi)
    elif t == "📤 Gönder":
        sonuc = guvenli(claude.gonder)
    elif t == "🗂️ Son 5 Sohbet":
        guvenli(sohbetleri_gonder, cid)
        return
    elif t == "👥 Hesaplar / Dağıtım":
        dagitim_paneli(cid)
        return
    else:
        sonuc = guvenli(claude.mesaj_yaz, t)
    bot.send_message(cid, sonuc, reply_markup=inline_butonlar())


@bot.callback_query_handler(func=lambda c: True)
def cb_handler(call):
    if call.from_user.id != YETKILI_ID:
        return
    bot.answer_callback_query(call.id)
    cid = call.message.chat.id
    d = call.data
    if d == "dist_menu":
        dagitim_paneli(cid, call.message.message_id)
        return
    if d.startswith("dist_toggle:"):
        name = d.split(":", 1)[1]
        names = dagitim_hesaplari()
        if name in names:
            if name in dagitim_secili_hesaplar:
                dagitim_secili_hesaplar.remove(name)
            else:
                dagitim_secili_hesaplar.add(name)
        dagitim_paneli(cid, call.message.message_id)
        return
    if d == "dist_preview":
        dagitim_onizle(cid, call.message.message_id)
        return
    if d == "dist_run":
        dagitim_baslat(cid, call.message.message_id)
        return
    if d == "list":
        guvenli(sohbetleri_gonder, cid)
        return
    if d.startswith("sec_"):
        try:
            idx = int(d.split("_")[1])
        except ValueError:
            return
        if 0 <= idx < len(aktif_liste):
            sonuc = guvenli(claude.sohbete_tikla, aktif_liste[idx])
        else:
            sonuc = "❌ Liste eskimiş, tekrar 🗂️ Son 5 Sohbet'e bas."
    else:
        eylem = {
            "new": claude.yeni_sohbet,
            "side": claude.sol_menu_ac_kapat,
            "read": claude.ekrani_oku,
            "test": claude.arayuz_testi,
            "send": claude.gonder,
        }.get(d)
        if eylem is None:
            return
        sonuc = guvenli(eylem)
    bot.send_message(cid, sonuc, reply_markup=inline_butonlar())


if __name__ == "__main__":
    bot.remove_webhook()
    time.sleep(0.5)
    try:
        bildirim_at(YETKILI_ID)
    except Exception as e:
        print(f"Bildirim hatası (önce bota /start yaz): {e}")
    print("telegram.py dinlemede...")
    bot.infinity_polling(skip_pending=True)