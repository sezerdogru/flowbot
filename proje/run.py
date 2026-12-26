"""
Kullanım:
  py run.py                         # = py run.py image (tüm sahneleri yalnızca Sezer üretir)
  py run.py --menu                  # aşamayı menüden seç
  py run.py project                 # 8 hesapta projeyi bul/oluştur (URL'leri data/projects.json'a kaydeder)
  py run.py image                   # görsel üretimi (tüm sahneler, yalnızca Sezer)
  py run.py image --karakter ayse   # karakter adını değiştir (varsayılan: config.IMAGE_CHARACTER = mandy)
  py run.py video                   # videolar.txt'deki promptları N numaralı görsellerle eşleştirip video üret
  py run.py video --parallel 6     # en fazla 6 video hesabını eşzamanlı çalıştır (varsayılan: tüm görevli hesaplar)
  py run.py image --only Sezer      # hesap seçimini komut satırından ez
Yeni aşama eklemek: stages/<ad>_stage.py + bot/<ad>.js yaz, STAGE_MODULES'e ekle, config.STAGES'e ekle.
"""
import os
import sys

if __name__ == "__main__":
    # Her çıktıyı (config import hataları dahil) logs/latest.log'a da yaz: MCP işlemi stdout/stderr'i DEVNULL'a bağlar.
    from core.logtee import install_log_tee
    install_log_tee(os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "latest.log"))

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib
import time
import uuid
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import config
from core.profiles import open_profile_flow, chrome_windows, close_new_windows
from core.server import FlowServer

STAGE_MODULES = {
    "project": "stages.project_stage",
    "image": "stages.image_stage",
    "video": "stages.video_stage",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", nargs="?", choices=STAGE_MODULES, default="image")
    ap.add_argument("--menu", action="store_true", help="aşamayı menüden seç")
    ap.add_argument("--only", help="virgülle ayrılmış hesap adları (ör. Sezer,kaplan)")
    ap.add_argument("--karakter", help="görsel aşamasında @ile etiketlenecek karakter adı")
    ap.add_argument("--parallel", type=int, default=None, help="eşzamanlı hesap sınırı (varsayılan: bu aşamadaki tüm hesaplar)")
    ap.add_argument("--stagger", type=float, default=5.0, help="paralel modda hesapları başlatma aralığı, saniye (varsayılan: 5)")
    # video ayarları (config.py / data/ayarlar.json'ı ezer)
    ap.add_argument("--aspect", help="video en-boy, ör. 16:9")
    ap.add_argument("--resolution", help="video çözünürlüğü, ör. 360p / 720p / 1080p")
    ap.add_argument("--duration", type=int, help="video süresi (sn), ör. 4")
    ap.add_argument("--count", type=int, help="çıktı adedi (x1, x2 ...)")
    ap.add_argument("--model", help="video modeli, ör. 'Omni 1.2 Flash'")
    ap.add_argument("--panel-only", action="store_true", help="video/image aşamasında sadece ayar panelini ayarla ve kapat (ajan kapanır; image: Resim modu); üretim yapma")
    ap.add_argument("--upload-only", action="store_true", help="video aşamasında paneli ayarla + plandaki resimleri chatbox'a yükle; prompt yazma, video üretme")
    ap.add_argument("--no-generate", action="store_true", help="video aşamasında resmi yükle + prompt yaz ama Oluştur'a BASMA")
    ap.add_argument("--max-jobs", type=int, help="hesap başına en fazla bu kadar iş (plandaki ilk N sahne)")
    args = ap.parse_args()

    if args.menu:  # menü istenirse
        names = list(STAGE_MODULES)
        for i, n in enumerate(names, 1):
            print(f"  {i}) {n}")
        pick = input("Aşama seç (numara veya ad): ").strip()
        args.stage = names[int(pick) - 1] if pick.isdigit() and 1 <= int(pick) <= len(names) else pick
        if args.stage not in STAGE_MODULES:
            raise SystemExit(f"Geçersiz aşama: {args.stage}")

    if args.stage == "image":
        if args.panel_only:
            config.IMAGE_PANEL_ONLY = True   # sadece paneli ayarla (ajan kapat -> Resim modu -> paneli kapat), görsel üretme
            config.IMAGE_PANEL = True
            print("Görsel: [SADECE PANEL] ajan kapanır, Resim modu seçilip panel kapanır; görsel üretilmez", flush=True)
        if args.karakter:
            config.IMAGE_CHARACTER = args.karakter
        elif sys.stdin.isatty() and not args.panel_only:
            v = input(f"Karakter adı [{config.IMAGE_CHARACTER}]: ").strip()
            if v:
                config.IMAGE_CHARACTER = v
        print(f"Karakter: @{config.IMAGE_CHARACTER}")

    if args.parallel is not None and args.parallel < 1:
        raise SystemExit("--parallel en az 1 olmalı.")

    mod = importlib.import_module(STAGE_MODULES[args.stage])
    if args.stage == "video":
        config.apply_video_settings(
            aspect=args.aspect, resolution=args.resolution, duration=args.duration,
            count=args.count, model=args.model, panel_only=args.panel_only or None,
            upload_only=args.upload_only or None,
            no_generate=args.no_generate or None, max_jobs=args.max_jobs,
        )
        print(
            f"Video ayarları: {config.VIDEO_ASPECT_RATIO} {config.VIDEO_RESOLUTION} "
            f"{config.VIDEO_DURATION_SECONDS}sn x{config.VIDEO_OUTPUT_COUNT} model={config.VIDEO_MODEL_NAME}"
            + ("  [SADECE PANEL]" if config.VIDEO_PANEL_ONLY else "")
            + ("  [PANEL + RESİM YÜKLE, VIDEO ÜRETME]" if config.VIDEO_UPLOAD_ONLY and not config.VIDEO_PANEL_ONLY else "")
            + ("  [NO-GENERATE: resim+prompt, Oluştur'a BASILMAZ]" if config.VIDEO_NO_GENERATE else "")
            + (f"  [hesap başına en fazla {config.VIDEO_MAX_JOBS} iş]" if config.VIDEO_MAX_JOBS else ""),
            flush=True,
        )
    if args.stage == "video" and config.VIDEO_PANEL_ONLY:
        accs = list(config.ACCOUNTS)   # panel modunda plan/resim gerekmez; --only yoksa tüm hesaplar
    else:
        accs = mod.accounts()
    if args.only:
        wanted = {x.strip() for x in args.only.split(",")}
        accs = [a for a in config.ACCOUNTS if a["name"] in wanted]
    if args.stage == "project":
        skip = set(getattr(config, "PROJECT_SKIP_ACCOUNTS", []))
        if skip & {a["name"] for a in accs}:
            print(f"project aşamasında atlanan hesaplar: {sorted(skip & {a['name'] for a in accs})}", flush=True)
        accs = [a for a in accs if a["name"] not in skip]
    if not accs:
        raise SystemExit("Çalışacak hesap yok.")
    parallel = min(args.parallel or len(accs), len(accs))

    timeout = config.STAGES[args.stage]["timeout"]
    srv = FlowServer(config.SERVER_PORT)
    srv.start()
    run_id = uuid.uuid4().hex
    prepared = [(acc, mod.task_for(acc)) for acc in accs]
    for acc, task in prepared:
        srv.set_task(task, acc["name"], run_id)

    def run_account(acc, task):
        account = acc["name"]
        parts = urlsplit(mod.url_for(acc))
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query.update({"flowbot_account": account, "flowbot_run_id": run_id})
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        print(f"\n>>> [{args.stage}] [{account}] açılıyor -> {url}", flush=True)
        before = chrome_windows()
        try:
            open_profile_flow(account, acc["email"], url)
        except Exception as e:
            print(f"[{account}] Hata: {e}", flush=True)
            return False
        done = srv.wait_done(account, run_id, task.get("timeout", timeout))
        if args.stage == "video":
            result = srv.get_result(account, run_id)
            ok = done and isinstance(result, dict) and result.get("ok") is True
            if ok and result.get("panel_only"):
                print(f"[{account}] panel ayarlandı ve kapatıldı; video üretilmedi (kontrol sende).", flush=True)
            elif ok and result.get("upload_only"):
                print(
                    f"[{account}] panel ayarlandı, {result.get('started_jobs', 0)}/{result.get('total_jobs', 0)} resim yüklendi; "
                    "video üretilmedi (kontrol sende).",
                    flush=True,
                )
            elif ok and result.get("no_generate"):
                print(
                    f"[{account}] resim yüklendi + prompt yazıldı ({result.get('started_jobs', 0)}/{result.get('total_jobs', 0)}); "
                    "Oluştur'a basılmadı, video üretilmedi (kontrol sende).",
                    flush=True,
                )
            elif ok:
                print(
                    f"[{account}] tüm videoların üretimi başladı "
                    f"({result.get('started_jobs', 0)}/{result.get('total_jobs', 0)})",
                    flush=True,
                )
            else:
                detail = result.get("error") if isinstance(result, dict) else None
                print(
                    f"[{account}] VIDEO BAŞARISIZ"
                    + (f": {detail}" if detail else (" (zaman aşımı)" if not done else "")),
                    flush=True,
                )
        else:
            result = srv.get_result(account, run_id)
            failed = isinstance(result, dict) and result.get("ok") is False
            ok = done and not failed
            if failed:   # örn. görsel aşamasında ajan kapatılamadı / Resim modu seçilemedi
                detail = result.get("error")
                print(f"[{account}] {args.stage.upper()} BAŞARISIZ" + (f": {detail}" if detail else ""), flush=True)
            else:
                print(f"[{account}] {'tamamlandı' if ok else 'ZAMAN AŞIMI'}", flush=True)
        if args.stage in config.CLOSE_AFTER_STAGES and (args.stage != "video" or ok):
            if parallel > 1:
                print(f"[{account}] paralel modda başka hesap penceresini kapatmamak için pencere açık bırakıldı.", flush=True)
            else:
                time.sleep(config.CLOSE_DELAY)
                n = close_new_windows(before)
                print(f"[{account}] {n} pencere kapatıldı", flush=True)
        elif args.stage == "video" and not ok:
            print(f"[{account}] hata incelenebilsin diye Flow penceresi açık bırakıldı.", flush=True)
        return ok

    if parallel > 1:
        workers = parallel
        print(f"Hesaplar eşzamanlı çalışacak: {workers}", flush=True)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = []
            for n, (acc, task) in enumerate(prepared):
                if n and args.stagger > 0:
                    time.sleep(args.stagger)  # pencereler aynı saniyede açılmasın
                futures.append(pool.submit(run_account, acc, task))
            for future in as_completed(futures):
                future.result()
    else:
        # Tek hesap veya --parallel 1 ise seri çalışır.
        for acc, task in prepared:
            ok = run_account(acc, task)
            if args.stage == "video" and not ok:
                print("Video başarısız olduğu için sonraki hesap açılmadı.", flush=True)
                break
            time.sleep(2)

    if sys.stdin is not None and sys.stdin.isatty():
        input("\nBitti. Kapatmak için Enter'a basın...\n")
    else:
        print("\nBitti.", flush=True)  # MCP/arka plan: Enter beklenmez


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nDurduruldu (Ctrl+C).", flush=True)
        os._exit(1)  # sunucu thread'i ve bekleyen işlemler dahil hemen çık
