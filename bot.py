import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox

import keyboard
import pyautogui

pyautogui.FAILSAFE = True   # fareyi ekranin SOL UST kosesine goturursan bot aninda durur
pyautogui.PAUSE = 0.05

APP_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "ayarlar.json")

DEFAULT = {
    "window_title": "Knight OnLine Client",  # oyun penceresini one almak icin (bos birakilabilir)
    "interval_min": 3,             # kac dakikada bir envanter kontrol edilsin (3, 5 ...)
    "close_after": True,           # bot actiysa isi bitince kapatsin

    # Her biri ya {"type": "click", "pos": [x, y]} ya da {"type": "key", "key": "i"}
    "act_genie_stop": None,
    "act_inventory": None,
    "act_vip": None,               # VIP canta ACMA tusu / butonu
    "act_vip_close": None,         # VIP canta KAPATMA tusu / butonu (bossa act_vip tekrar kullanilir)
    "act_genie_start": None,

    "genie_enabled": True,
    "genie_restart_sec": 60,       # genie durdurulduktan en az kac sn sonra tekrar baslatilabilir

    "cols": 7,
    "rows": 4,
    "first_slot": [0, 0],          # envanter sol ust slotun ortasi
    "last_slot": [0, 0],           # envanter sag alt slotun ortasi
    # VIP (Warehouse) penceresi acikken cantanin slot izgarasi BASKA yerde gorunur:
    "vip_first_slot": [0, 0],      # VIP acikken sol ust slot
    "vip_last_slot": [0, 0],       # VIP acikken sag alt slot
    "keep_slots": [],              # atilmayacak slotlar ["satir,sutun", ...]

    # Doluluk kontrolu
    "min_empty": 0,                # atilacak slotlardan bos sayisi bu degere ya da altina inince temizle (0 = komple dolunca)
    "occupied_diff": 18,           # slot bos halinden bu kadar farkliysa DOLU sayilir (kucuk = hassas)
    "slot_ref": {},                # kalibrasyon: her slotun bos halinin ornegi
    "calib_geom": [],              # kalibrasyonun yapildigi slot duzeni
    "slot_ref_vip": {},            # VIP acikkenki gorunum icin kalibrasyon (opsiyonel)
    "calib_geom_vip": [],

    # "Acik mi?" kontrolu: pencerenin uzerinde bir nokta ve o noktanin rengi
    "inv_check_pos": [0, 0],
    "inv_check_color": [0, 0, 0],
    "vip_check_pos": [0, 0],
    "vip_check_color": [0, 0, 0],
    "check_tolerance": 40,

    "popup_pos": [0, 0],           # adet penceresindeki "Tamam" butonu
    "popup_color": [0, 0, 0],
    "popup_text": "9999",          # adet kutusuna yazilacak (hepsini tasimak icin)

    "always_on_top": True,         # bot penceresi (kucultulmedikce) her zaman ustte kalsin
    "capture_delay": 5,           # Kaydet'e bastiktan sonra kac sn beklenip oyuna gecilsin (bu surede girdi sayilmaz)
    "key_hold_sec": 0.12,          # tusa basili tutma suresi
    "mouse_hold_sec": 0.2,         # fare tusunu basili tutma suresi
    "step_delay": 0.8,             # pencere acildiktan sonra bekleme
    "hotkey": "f8",
}

# (anahtar, yazi, tur)  tur: action = tus VEYA fare, pos = konum, check = konum + renk
ROWS = [
    ("act_genie_stop", "1) Genie DURDUR  (tus veya fare)", "action"),
    ("act_inventory", "2) Envanteri AC/KAPAT  (tus veya fare)", "action"),
    ("act_vip", "3) VIP cantayi AC  (tus veya fare)", "action"),
    ("act_vip_close", "3b) VIP cantayi KAPAT  (tus veya fare)", "action"),
    ("inv_check_pos", "Envanter ACIK kontrol noktasi", "check"),
    ("vip_check_pos", "VIP (Warehouse) ACIK kontrol noktasi", "check"),
    ("first_slot", "Envanter SOL UST slot", "pos"),
    ("last_slot", "Envanter SAG ALT slot", "pos"),
    ("vip_first_slot", "SOL UST slot (VIP ACIKKEN)", "pos"),
    ("vip_last_slot", "SAG ALT slot (VIP ACIKKEN)", "pos"),
    ("popup_pos", "Adet penceresi: Tamam (opsiyonel)", "check"),
    ("act_genie_start", "4) Genie BASLAT  (tus veya fare)", "action"),
]
KIND = {k: kind for k, _t, kind in ROWS}
LABEL = {k: t for k, t, _kind in ROWS}
CHECK_COLOR = {"inv_check_pos": "inv_check_color", "vip_check_pos": "vip_check_color",
               "popup_pos": "popup_color"}


def load_config():
    cfg = dict(DEFAULT)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def describe_action(act):
    if not act or not act.get("type"):
        return "-"
    if act["type"] == "click":
        return f"Fare {tuple(act['pos'])}"
    return f"Tus: {act['key']}"


class BotApp:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.stop_event = threading.Event()
        self.thread = None
        self.running = False
        self.slot_buttons = {}
        self.pos_labels = {}
        self.capture_id = 0

        root.title("Envanter Botu")
        root.resizable(False, False)
        self.build_ui()
        self.refresh_labels()
        self.apply_topmost(save=False)

        try:
            keyboard.add_hotkey(self.cfg["hotkey"], lambda: self.root.after(0, self.toggle))
        except Exception as e:
            self.log(f"Kisayol atanamadi: {e}")

    # ---------------------------------------------------------------- UI
    def build_ui(self):
        pad = {"padx": 6, "pady": 3}
        cfg = self.cfg

        top = tk.LabelFrame(self.root, text="Genel")
        top.grid(row=0, column=0, sticky="we", **pad)
        tk.Label(top, text="Oyun pencere adi:").grid(row=0, column=0, sticky="w")
        self.title_var = tk.StringVar(value=cfg["window_title"])
        tk.Entry(top, textvariable=self.title_var, width=24).grid(row=0, column=1, sticky="w", **pad)
        tk.Label(top, text="Kontrol araligi (dakika):").grid(row=0, column=2, sticky="e")
        self.interval_var = tk.StringVar(value=str(cfg["interval_min"]))
        tk.Entry(top, textvariable=self.interval_var, width=6).grid(row=0, column=3, sticky="w", **pad)
        self.close_var = tk.BooleanVar(value=cfg["close_after"])
        tk.Checkbutton(top, text="Botun actigi cantalari isi bitince kapat", variable=self.close_var).grid(
            row=1, column=0, columnspan=2, sticky="w")
        tk.Label(top, text="Kayit oncesi bekleme (sn):").grid(row=1, column=2, sticky="e")
        self.capdelay_var = tk.StringVar(value=str(cfg["capture_delay"]))
        tk.Entry(top, textvariable=self.capdelay_var, width=6).grid(row=1, column=3, sticky="w", **pad)
        self.topmost_var = tk.BooleanVar(value=cfg["always_on_top"])
        tk.Checkbutton(top, text="Program her zaman ustte kalsin (kucultmedikce)", variable=self.topmost_var,
                       command=self.apply_topmost).grid(row=2, column=0, columnspan=4, sticky="w")

        pos = tk.LabelFrame(self.root, text="Kayitlar - Kaydet'e bas, sonra oyunda TIKLA ya da TUSA bas")
        pos.grid(row=1, column=0, sticky="we", **pad)
        for i, (key, text, _kind) in enumerate(ROWS):
            tk.Label(pos, text=text, width=36, anchor="w").grid(row=i, column=0)
            lbl = tk.Label(pos, text="-", width=16, anchor="w")
            lbl.grid(row=i, column=1)
            self.pos_labels[key] = lbl
            tk.Button(pos, text="Kaydet", command=lambda k=key: self.capture(k)).grid(row=i, column=2, padx=2, pady=2)
            tk.Button(pos, text="Dene", command=lambda k=key: self.try_item(k)).grid(row=i, column=3, padx=2, pady=2)
            tk.Button(pos, text="Sil", command=lambda k=key: self.clear_item(k)).grid(row=i, column=4, padx=2, pady=2)
        n = len(ROWS)
        tk.Label(pos, text="Sutun x Satir:").grid(row=n, column=0, sticky="w")
        self.cols_var = tk.StringVar(value=str(cfg["cols"]))
        self.rows_var = tk.StringVar(value=str(cfg["rows"]))
        f = tk.Frame(pos)
        f.grid(row=n, column=1, columnspan=4, sticky="w")
        tk.Entry(f, textvariable=self.cols_var, width=4).pack(side="left")
        tk.Label(f, text=" x ").pack(side="left")
        tk.Entry(f, textvariable=self.rows_var, width=4).pack(side="left")
        tk.Button(f, text="Izgarayi yenile", command=self.rebuild_grid).pack(side="left", padx=8)
        tk.Label(
            pos, fg="#555", justify="left",
            text=("Tus/fare satirlari: Kaydet'e bas, sonra oyunda o butona TIKLA ya da kullandigin TUSA bas.\n"
                  "Slot ve kontrol noktasi satirlari: tiklamak istemezsen fareyi yerine getirip herhangi bir TUSA bas (ornek Shift).\n"
                  "Kontrol noktasi: ilgili pencere ACIKKEN, pencerenin duz bir yerini sec.\n"
                  "Dene: 2 sn sonra oyuna gecer. Konum satirlarinda fareyi goturur, kontrol satirlarinda\n"
                  "pencerenin acik gorunup gorunmedigini yazar."),
        ).grid(row=n + 1, column=0, columnspan=5, sticky="w")

        fill = tk.LabelFrame(self.root, text="Doluluk kontrolu (ekran goruntusunden okur)")
        fill.grid(row=2, column=0, sticky="we", **pad)
        tk.Label(fill, text="Bos slot sayisi bu kadar ya da az olunca temizle (0 = komple dolunca):").grid(
            row=0, column=0, sticky="w")
        self.min_empty_var = tk.StringVar(value=str(cfg["min_empty"]))
        tk.Entry(fill, textvariable=self.min_empty_var, width=5).grid(row=0, column=1, sticky="w", **pad)
        tk.Label(fill, text="Dolu algilama hassasiyeti (kucuk = hassas):").grid(row=1, column=0, sticky="w")
        self.diff_var = tk.StringVar(value=str(cfg["occupied_diff"]))
        tk.Entry(fill, textvariable=self.diff_var, width=5).grid(row=1, column=1, sticky="w", **pad)
        self.calib_lbl = tk.Label(fill, text="", fg="#555")
        self.calib_lbl.grid(row=2, column=0, sticky="w")
        btns = tk.Frame(fill)
        btns.grid(row=3, column=0, columnspan=2, sticky="w")
        tk.Button(btns, text="Bos slotlari ogren (envanter)", command=self.calibrate).pack(side="left", padx=4)
        tk.Button(btns, text="Tara (test)", command=self.scan_test).pack(side="left", padx=4)
        btns2 = tk.Frame(fill)
        btns2.grid(row=4, column=0, columnspan=2, sticky="w")
        tk.Button(btns2, text="Bos slotlari ogren (VIP acikken, ops.)",
                  command=lambda: self.calibrate(True)).pack(side="left", padx=4)
        tk.Button(btns2, text="Tara (VIP acikken)", command=lambda: self.scan_test(True)).pack(side="left", padx=4)
        tk.Label(
            fill, fg="#555", justify="left",
            text=("Kalibrasyon: envanteri ac, KALACAK slotlar disindakileri bosalt, butona bas.\n"
                  "Bot her slotun bos halini ogrenir; sonra dolu/bos farkini kendisi anlar.\n"
                  "VIP acikken kalibrasyon opsiyonel: yapilirsa bot temizlik sonrasi kontrol eder."),
        ).grid(row=5, column=0, columnspan=2, sticky="w")

        genie = tk.LabelFrame(self.root, text="Genie")
        genie.grid(row=3, column=0, sticky="we", **pad)
        self.genie_var = tk.BooleanVar(value=cfg["genie_enabled"])
        tk.Checkbutton(genie, text="Sadece envanter DOLUYSA genie'yi durdur, temizlik sonrasi tekrar baslat",
                       variable=self.genie_var).grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(genie, text="Tekrar baslatma icin en az bekleme (sn):").grid(row=1, column=0, sticky="w")
        self.genie_sec_var = tk.StringVar(value=str(cfg["genie_restart_sec"]))
        tk.Entry(genie, textvariable=self.genie_sec_var, width=6).grid(row=1, column=1, sticky="w", **pad)

        popup = tk.LabelFrame(self.root, text="Adet penceresi cikarsa")
        popup.grid(row=4, column=0, sticky="we", **pad)
        tk.Label(popup, text="Yazilacak sayi (hepsi icin buyuk sayi):").grid(row=0, column=0, sticky="w")
        self.popup_text_var = tk.StringVar(value=cfg["popup_text"])
        tk.Entry(popup, textvariable=self.popup_text_var, width=8).grid(row=0, column=1, sticky="w", **pad)

        self.grid_frame = tk.LabelFrame(self.root, text="Atilmayacak slotlar (yesil = KALSIN)")
        self.grid_frame.grid(row=5, column=0, sticky="we", **pad)
        self.rebuild_grid()

        bottom = tk.Frame(self.root)
        bottom.grid(row=6, column=0, sticky="we", **pad)
        tk.Button(bottom, text="Ayarlari Kaydet", command=self.save_all).pack(side="left", padx=4)
        tk.Button(bottom, text="Bir Kez Calistir", command=self.run_once).pack(side="left", padx=4)
        self.toggle_btn = tk.Button(bottom, text=f"BASLAT ({cfg['hotkey'].upper()})",
                                    bg="#2e7d32", fg="white", command=self.toggle)
        self.toggle_btn.pack(side="right", padx=4)

        self.status = tk.Label(self.root, text="Hazir", anchor="w", fg="#333", wraplength=560, justify="left")
        self.status.grid(row=7, column=0, sticky="we", padx=8, pady=(0, 6))
        self.update_calib_label()

    def rebuild_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.slot_buttons = {}
        try:
            cols = max(1, int(self.cols_var.get()))
            rows = max(1, int(self.rows_var.get()))
        except ValueError:
            cols, rows = self.cfg["cols"], self.cfg["rows"]
        self.cfg["cols"], self.cfg["rows"] = cols, rows
        for r in range(rows):
            for c in range(cols):
                key = f"{r},{c}"
                b = tk.Button(self.grid_frame, text=f"{r * cols + c + 1}", width=4, height=2,
                              command=lambda k=key: self.toggle_slot(k))
                b.grid(row=r, column=c, padx=1, pady=1)
                self.slot_buttons[key] = b
                self.paint_slot(key)

    def paint_slot(self, key):
        keep = key in self.cfg["keep_slots"]
        self.slot_buttons[key].config(bg="#66bb6a" if keep else "#e0e0e0")

    def toggle_slot(self, key):
        if key in self.cfg["keep_slots"]:
            self.cfg["keep_slots"].remove(key)
        else:
            self.cfg["keep_slots"].append(key)
        self.paint_slot(key)

    def refresh_labels(self):
        for key, lbl in self.pos_labels.items():
            if KIND[key] == "action":
                lbl.config(text=describe_action(self.cfg[key]))
            else:
                p = tuple(self.cfg[key])
                lbl.config(text="-" if p == (0, 0) else str(p))
        self.update_calib_label()

    def update_calib_label(self):
        if not hasattr(self, "calib_lbl"):
            return
        vip_txt = "VIP gorunumu: YAPILDI" if self.calibrated(True) else "VIP gorunumu: yok (opsiyonel)"
        if self.calibrated():
            self.calib_lbl.config(text=f"Kalibrasyon: YAPILDI  |  {vip_txt}", fg="#2e7d32")
        else:
            self.calib_lbl.config(text=f"Kalibrasyon: YOK (ya da slot duzeni degisti, tekrar yap)  |  {vip_txt}",
                                  fg="#c62828")

    def apply_topmost(self, save=True):
        """Bot penceresini her zaman ustte tutar. Simge durumuna kucultunce yine kucultulur."""
        on = bool(self.topmost_var.get())
        try:
            self.root.attributes("-topmost", on)
        except Exception:
            pass
        self.cfg["always_on_top"] = on
        if save:
            save_config(self.cfg)

    def log(self, text):
        self.root.after(0, lambda: self.status.config(text=text))

    # ------------------------------------------------------------ kayit
    def capture(self, key):
        """Kaydet'e basinca bir sonraki SOL TIK ya da TUS basisini kaydeder."""
        self.capture_id += 1
        my_id = self.capture_id
        kind = KIND[key]
        try:
            grace = max(2, int(self.capdelay_var.get()))
        except ValueError:
            grace = self.cfg["capture_delay"]
        self.cfg["capture_delay"] = grace
        self.cfg["window_title"] = self.title_var.get().strip()
        self.status.config(text=f"[{LABEL[key]}] Hazirlaniyor, oyuna geciliyor...")
        ignore = {"alt", "tab", "windows", "left windows", "right windows", "menu"}  # oyuna gecis tuslari

        events = queue.Queue()
        hook = keyboard.hook(lambda e: events.put(e) if e.event_type == "down" else None)

        def worker():
            result = None
            try:
                t0 = time.time()
                self.focus_game()               # oyunu one getir (pencere adi eslesirse)
                # Bekleme suresi: bu surede oyuna kendin de gecebilirsin, hicbir girdi kayda alinmaz
                for n in range(grace, 0, -1):
                    if my_id != self.capture_id:
                        return
                    self.log(f"[{LABEL[key]}] {n} sn sonra kayit baslayacak. Oyuna gec ve hazirlan...")
                    time.sleep(1)
                if kind == "action":
                    self.log(f"[{LABEL[key]}] SIMDI oyunda butona TIKLA ya da kullandigin TUSA bas!")
                else:
                    self.log(f"[{LABEL[key]}] SIMDI fareyi yerine getirip SHIFT'e bas (ya da tikla)!")
                try:
                    import winsound
                    winsound.Beep(1200, 150)    # "kayit basladi" sesi
                except Exception:
                    pass
                while not events.empty():       # bekleme suresindeki tum tuslari at
                    events.get_nowait()
                user32 = ctypes.windll.user32
                t0 = time.time()
                while (user32.GetAsyncKeyState(0x01) & 0x8000) and time.time() - t0 < 2:
                    time.sleep(0.01)            # sol tus basiliysa birakilsin
                t0 = time.time()
                while my_id == self.capture_id and time.time() - t0 < 60:
                    how = name = None
                    if user32.GetAsyncKeyState(0x01) & 0x8000:
                        how = "click"
                    else:
                        try:
                            e = events.get_nowait()
                            if e.name not in ignore:
                                how, name = "key", e.name
                        except queue.Empty:
                            pass
                    if how:
                        x, y = pyautogui.position()
                        color = None
                        if kind == "check":
                            try:
                                color = list(pyautogui.pixel(x, y))
                            except Exception:
                                color = None
                        result = {"how": how, "name": name, "pos": [x, y], "color": color}
                        break
                    time.sleep(0.01)
            finally:
                try:
                    keyboard.unhook(hook)
                except Exception:
                    pass
            if result and my_id == self.capture_id:
                self.root.after(0, lambda: self.finish_capture(key, result))
            elif my_id == self.capture_id:
                self.log("Kayit zaman asimina ugradi, tekrar Kaydet'e bas.")

        threading.Thread(target=worker, daemon=True).start()

    def finish_capture(self, key, res):
        kind = KIND[key]
        if kind == "action":
            if res["how"] == "click":
                self.cfg[key] = {"type": "click", "pos": res["pos"]}
            else:
                self.cfg[key] = {"type": "key", "key": res["name"]}
            what = describe_action(self.cfg[key])
        else:
            self.cfg[key] = res["pos"]
            if kind == "check" and res["color"]:
                self.cfg[CHECK_COLOR[key]] = res["color"]
            what = str(tuple(res["pos"]))
        self.refresh_labels()
        save_config(self.cfg)
        self.status.config(text=f"Kaydedildi: {LABEL[key]} = {what}")

    def clear_item(self, key):
        self.capture_id += 1  # bekleyen kayit varsa iptal
        self.cfg[key] = None if KIND[key] == "action" else [0, 0]
        self.refresh_labels()
        save_config(self.cfg)
        self.status.config(text=f"Silindi: {LABEL[key]}")

    # ------------------------------------------------------------ deneme
    def try_item(self, key):
        kind = KIND[key]
        value = self.cfg[key]
        empty = (not value) if kind == "action" else tuple(value) == (0, 0)
        if empty:
            self.status.config(text="Once bu satiri Kaydet.")
            return
        self.cfg["window_title"] = self.title_var.get().strip()

        def job():
            self.log("2 sn sonra deneniyor...")
            time.sleep(2)
            self.focus_game()
            try:
                if kind == "action":
                    self.do_action(value)
                    self.log(f"Uygulandi: {describe_action(value)}")
                else:
                    pyautogui.moveTo(value[0], value[1], duration=0.3)
                    self.nudge()
                    if kind == "check":
                        now = list(pyautogui.pixel(value[0], value[1]))
                        ref = self.cfg[CHECK_COLOR[key]]
                        ok = self.color_match(now, ref)
                        self.log(f"Simdiki renk {now}, kayitli renk {ref} -> "
                                 + ("ESLESIYOR (pencere ACIK gorunuyor)" if ok
                                    else "ESLESMIYOR (pencere KAPALI gorunuyor)"))
                    else:
                        self.log(f"Fare goturuldu: {tuple(value)}")
            except Exception as e:
                self.log(f"Hata: {e}")
        threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ ayarlar
    def save_all(self):
        try:
            self.cfg["interval_min"] = max(0.5, float(self.interval_var.get().replace(",", ".")))
            self.cfg["cols"] = max(1, int(self.cols_var.get()))
            self.cfg["rows"] = max(1, int(self.rows_var.get()))
            self.cfg["genie_restart_sec"] = max(5, int(self.genie_sec_var.get()))
            self.cfg["min_empty"] = max(0, int(self.min_empty_var.get()))
            self.cfg["occupied_diff"] = max(1, int(self.diff_var.get()))
        except ValueError:
            messagebox.showerror("Hata", "Sure, sutun, satir, bos slot sayisi ve hassasiyet sayi olmali.")
            return False
        self.cfg["window_title"] = self.title_var.get().strip()
        self.cfg["genie_enabled"] = self.genie_var.get()
        self.cfg["close_after"] = self.close_var.get()
        self.cfg["popup_text"] = self.popup_text_var.get().strip()
        save_config(self.cfg)
        self.update_calib_label()
        self.status.config(text="Ayarlar kaydedildi")
        return True

    # ------------------------------------------------- dusuk seviye girdi
    def focus_game(self):
        """Oyun penceresini one getirir; bulunamazsa sessizce gecer."""
        title = self.cfg["window_title"].strip().lower()
        if not title or os.name != "nt":
            return
        try:
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            found = []
            enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

            def cb(hwnd, _lparam):
                if user32.IsWindowVisible(hwnd):
                    n = user32.GetWindowTextLengthW(hwnd)
                    if n:
                        buf = ctypes.create_unicode_buffer(n + 1)
                        user32.GetWindowTextW(hwnd, buf, n + 1)
                        if title in buf.value.lower():
                            found.append(hwnd)
                return True

            user32.EnumWindows(enum_proc(cb), 0)
            if not found:
                self.log(f"'{self.cfg['window_title']}' adli pencere bulunamadi (devam ediliyor)")
                return
            hwnd = found[0]
            user32.keybd_event(0x12, 0, 0, 0)       # ALT: one getirme kisitini asmak icin
            user32.ShowWindow(hwnd, 9)               # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            user32.keybd_event(0x12, 0, 2, 0)
            time.sleep(0.4)
        except Exception:
            pass

    def nudge(self):
        """Oyun fare hareketini gormesi icin gercek (goreli) hareket olayi uretir."""
        if os.name != "nt":
            return
        try:
            for dx in (2, -2):
                ctypes.windll.user32.mouse_event(0x0001, dx, 0, 0, 0)  # MOUSEEVENTF_MOVE
                time.sleep(0.03)
        except Exception:
            pass

    def click_at(self, pos, button="left"):
        """Konuma gider, hareket olayi uretir, fare tusunu basili tutarak tiklar."""
        pyautogui.moveTo(pos[0], pos[1], duration=0.15)
        self.nudge()
        time.sleep(0.12)
        pyautogui.mouseDown(button=button)
        time.sleep(max(0.08, self.cfg["mouse_hold_sec"] / 2))
        pyautogui.mouseUp(button=button)

    def press_key(self, key):
        """Tusa kisa sure basili tutar; bazi oyunlar anlik basisi kacirir."""
        keyboard.press(key)
        time.sleep(self.cfg["key_hold_sec"])
        keyboard.release(key)

    def do_action(self, act):
        """Kaydedilen tus ya da fare tiklamasini uygular."""
        if not act or not act.get("type"):
            return False
        if act["type"] == "click":
            self.click_at(act["pos"])
        else:
            self.press_key(act["key"])
        return True

    def beep(self):
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1000, 300)
        except Exception:
            pass

    # ------------------------------------------------------ kontrol (guvenlik)
    def color_match(self, a, b):
        tol = self.cfg["check_tolerance"]
        return all(abs(x - y) <= tol for x, y in zip(a, b))

    def is_open(self, which):
        """True = acik gorunuyor, False = kapali gorunuyor, None = kontrol noktasi yok."""
        pos = tuple(self.cfg[f"{which}_check_pos"])
        if pos == (0, 0):
            return None
        try:
            px = pyautogui.pixel(pos[0], pos[1])
        except Exception:
            return None
        return self.color_match(px, self.cfg[f"{which}_check_color"])

    def open_window(self, which, act):
        """Pencere kapaliysa acar. Acildigi dogrulanamazsa False doner."""
        if not act:
            return True
        if self.is_open(which) is True:
            return True                      # zaten acik, tusa basarsak kapanirdi
        self.do_action(act)
        time.sleep(self.cfg["step_delay"])
        if self.is_open(which) is None:
            return True                      # dogrulama yok, acildigini varsay
        end = time.time() + 3
        while time.time() < end:
            if self.is_open(which):
                return True
            time.sleep(0.2)
        return False

    def close_window(self, which, act):
        if not act:
            return
        if self.is_open(which) is False:
            return                           # zaten kapali
        self.do_action(act)
        time.sleep(0.4)

    # ------------------------------------------------------------ slotlar
    def slot_pts(self, vip=False):
        """(sol ust, sag alt) slot konumlari. vip=True: VIP penceresi acikkenki izgara."""
        cfg = self.cfg
        if vip:
            return cfg["vip_first_slot"], cfg["vip_last_slot"]
        return cfg["first_slot"], cfg["last_slot"]

    def slot_center(self, r, c, vip=False):
        (fx, fy), (lx, ly) = self.slot_pts(vip)
        cols, rows = self.cfg["cols"], self.cfg["rows"]
        sx = (lx - fx) / (cols - 1) if cols > 1 else 0
        sy = (ly - fy) / (rows - 1) if rows > 1 else 0
        return int(fx + c * sx), int(fy + r * sy)

    def geometry(self, vip=False):
        first, last = self.slot_pts(vip)
        return [self.cfg["cols"], self.cfg["rows"], list(first), list(last)]

    def calibrated(self, vip=False):
        ref_key, geom_key = ("slot_ref_vip", "calib_geom_vip") if vip else ("slot_ref", "calib_geom")
        first, last = self.slot_pts(vip)
        if tuple(first) == (0, 0) or tuple(last) == (0, 0):
            return False
        return bool(self.cfg[ref_key]) and self.cfg[geom_key] == self.geometry(vip)

    def patch_half(self, vip=False):
        cfg = self.cfg
        (fx, fy), (lx, ly) = self.slot_pts(vip)
        pitches = []
        if cfg["cols"] > 1:
            pitches.append(abs((lx - fx) / (cfg["cols"] - 1)))
        if cfg["rows"] > 1:
            pitches.append(abs((ly - fy) / (cfg["rows"] - 1)))
        p = min(pitches) if pitches else 30
        return max(4, int(p * 0.3))

    def move_mouse_away(self, vip=False):
        """Fare slotun uzerinde kalirsa vurgu rengi okumayi bozar; duz bir noktaya cek."""
        pos = tuple(self.cfg["vip_check_pos" if vip else "inv_check_pos"])
        if pos != (0, 0):
            pyautogui.moveTo(pos[0], pos[1], duration=0.2)
            self.nudge()
            time.sleep(0.25)

    def grab_signatures(self, vip=False):
        """Her slotun ortasindan 6x6 nokta orneklenir. Tek ekran goruntusu alinir."""
        cfg = self.cfg
        half = self.patch_half(vip)
        centers = {}
        for r in range(cfg["rows"]):
            for c in range(cfg["cols"]):
                centers[f"{r},{c}"] = self.slot_center(r, c, vip)
        xs = [p[0] for p in centers.values()]
        ys = [p[1] for p in centers.values()]
        ox, oy = min(xs) - half - 2, min(ys) - half - 2
        w, h = max(xs) + half + 3 - ox, max(ys) + half + 3 - oy
        img = pyautogui.screenshot(region=(ox, oy, w, h))
        sig = {}
        for key, (cx, cy) in centers.items():
            vals = []
            for j in range(6):
                for i in range(6):
                    x = int(cx - half + 2 * half * i / 5) - ox
                    y = int(cy - half + 2 * half * j / 5) - oy
                    vals.extend(img.getpixel((x, y))[:3])
            sig[key] = vals
        return sig

    def calibrate_now(self, vip=False):
        self.move_mouse_away(vip)
        ref_key, geom_key = ("slot_ref_vip", "calib_geom_vip") if vip else ("slot_ref", "calib_geom")
        self.cfg[ref_key] = self.grab_signatures(vip)
        self.cfg[geom_key] = self.geometry(vip)
        save_config(self.cfg)

    def scan_inventory(self, vip=False):
        """Doner: {'empty': n, 'total': t, 'occupied': [(r, c), ...]} ya da None (kalibrasyon yok).
        vip=True: VIP penceresi acikkenki izgara taranir."""
        if not self.calibrated(vip):
            return None
        cfg = self.cfg
        refs = cfg["slot_ref_vip" if vip else "slot_ref"]
        self.move_mouse_away(vip)
        cur = self.grab_signatures(vip)
        thr = cfg["occupied_diff"]
        occupied, total = [], 0
        for key, vals in cur.items():
            if key in cfg["keep_slots"]:
                continue
            total += 1
            ref = refs.get(key)
            if not ref:
                continue
            diff = sum(abs(a - b) for a, b in zip(vals, ref)) / len(vals)
            if diff > thr:
                r, c = map(int, key.split(","))
                occupied.append((r, c))
        return {"empty": total - len(occupied), "total": total, "occupied": occupied}

    def slot_numbers(self, cells):
        return ", ".join(str(r * self.cfg["cols"] + c + 1) for r, c in sorted(cells))

    def calibrate(self, vip=False):
        first, last = self.slot_pts(vip)
        if tuple(first) == (0, 0) or tuple(last) == (0, 0):
            self.status.config(text="Once ilgili sol ust ve sag alt slotu kaydet"
                                    + (" (VIP ACIKKEN satirlari)." if vip else "."))
            return
        self.save_all()
        which = "vip" if vip else "inv"
        name = "VIP (Warehouse) penceresi" if vip else "Envanter"

        def job():
            self.log(f"3 sn sonra bos slotlar ogrenilecek. {name} ACIK ve atilacak slotlar BOS olmali...")
            time.sleep(3)
            self.focus_game()
            if self.is_open(which) is False:
                self.log(f"{name} kapali gorunuyor, kalibrasyon yapilmadi. Acip tekrar dene.")
                return
            try:
                self.calibrate_now(vip)
                self.root.after(0, self.update_calib_label)
                self.log("Kalibrasyon tamam. Simdi 'Tara (test)' ile dogrula.")
            except Exception as e:
                self.log(f"Kalibrasyon hatasi: {e}")
        threading.Thread(target=job, daemon=True).start()

    def scan_test(self, vip=False):
        if not self.calibrated(vip):
            self.status.config(text="Once ilgili kalibrasyonu yap.")
            return
        self.save_all()

        def job():
            self.log("2 sn sonra taranacak. Ilgili pencere ACIK olmali...")
            time.sleep(2)
            self.focus_game()
            try:
                res = self.scan_inventory(vip)
                if res is None:
                    self.log("Kalibrasyon yok.")
                    return
                self.log(f"Atilacak {res['total']} slottan {res['empty']} bos, {len(res['occupied'])} dolu. "
                         f"Dolu slotlar: {self.slot_numbers(res['occupied']) or '-'}. "
                         f"Temizleme esigi: bos <= {self.cfg['min_empty']}")
            except Exception as e:
                self.log(f"Tarama hatasi: {e}")
        threading.Thread(target=job, daemon=True).start()

    # --------------------------------------------------------------- bot
    def popup_visible(self):
        pos = tuple(self.cfg["popup_pos"])
        if pos == (0, 0):
            return False
        try:
            px = pyautogui.pixel(pos[0], pos[1])
        except Exception:
            return False
        return self.color_match(px, self.cfg["popup_color"])

    def handle_popup(self):
        time.sleep(0.35)
        if not self.popup_visible():
            return
        text = self.cfg["popup_text"]
        if text:
            keyboard.send("ctrl+a")
            time.sleep(0.05)
            keyboard.write(text)
            time.sleep(0.1)
        self.click_at(self.cfg["popup_pos"])
        time.sleep(0.3)

    def purge_items(self, occupied):
        """VIP'i acar (gerekirse), dolu slotlara sag tiklar. Doner: (tamamlandi_mi, vip_botca_acildi_mi)."""
        cfg = self.cfg
        vip_by_bot = False
        if cfg["act_vip"]:
            if self.is_open("vip") is not True:
                self.log("VIP canta aciliyor...")
                if not self.open_window("vip", cfg["act_vip"]):
                    self.log("VIP canta acilamadi, hicbir esyaya dokunulmadi.")
                    return False, False
                vip_by_bot = True

        for (r, c) in occupied:
            if self.stop_event.is_set():
                return False, vip_by_bot
            # Her sag tiktan once: VIP penceresi hala aciksa tikla (acik degilse dunyaya tiklanmasin).
            # VIP acikken envanter baska duzende gorundugu icin 'envanter acik' kontrolu burada kullanilmaz.
            if self.is_open("vip") is not True:
                self.log("VIP penceresi acik gorunmuyor, guvenlik icin durduruldu.")
                return False, vip_by_bot
            self.log(f"Sag tik: slot {r * cfg['cols'] + c + 1}")
            self.click_at(self.slot_center(r, c, vip=True), button="right")
            self.handle_popup()
            time.sleep(0.2)
        return True, vip_by_bot

    def genie_ready(self):
        return bool(self.cfg["genie_enabled"] and self.cfg["act_genie_stop"] and self.cfg["act_genie_start"])

    def run_cycle(self):
        """
        Doner: 'ok' (temizlendi), 'skip' (dolu degil / islem gerekmedi), 'fail' (sorun var).
        Envanter kapaliysa acar, bakar. Dolu degilse hicbir sey yapmadan geri doner (genie'ye dokunmaz).
        Doluysa: genie durdur -> sag tikla at -> kapat -> en az 1 dk sonra genie baslat.
        """
        cfg = self.cfg
        self.focus_game()

        # 1) Envanteri gor / ac
        opened_by_bot = False
        if self.is_open("inv") is not True:
            self.log("Envanter kapali, aciliyor...")
            if not self.open_window("inv", cfg["act_inventory"]):
                self.log("Envanter acilamadi, bu tur atlandi (hicbir seye dokunulmadi).")
                return "fail"
            opened_by_bot = True

        def close_inv():
            if opened_by_bot and cfg["close_after"]:
                self.close_window("inv", cfg["act_inventory"])

        # 2) Doluluk
        res = self.scan_inventory()
        if res is None:
            self.log("Kalibrasyon yok/gecersiz, tekrar kalibrasyon yap.")
            close_inv()
            return "fail"
        if res["empty"] > cfg["min_empty"]:
            self.log(f"Envanter dolu degil ({res['empty']}/{res['total']} bos). Islem yok, farma devam.")
            close_inv()
            return "skip"

        # 3) Dolu: genie'yi durdur
        use_genie = self.genie_ready()
        t_stop = time.time()
        if use_genie:
            self.log(f"Envanter dolu ({res['empty']}/{res['total']} bos). Genie durduruluyor...")
            self.do_action(cfg["act_genie_stop"])
            t_stop = time.time()
            time.sleep(0.6)
        else:
            self.log(f"Envanter dolu ({res['empty']}/{res['total']} bos). Temizleniyor...")

        # 4) Temizle
        completed, vip_by_bot = self.purge_items(res["occupied"])
        after = None
        if completed:
            time.sleep(0.6)
            if self.calibrated(vip=True):          # VIP acikken tarama (VIP kalibrasyonu yapildiysa)
                after = self.scan_inventory(vip=True)
        if cfg["close_after"]:
            if vip_by_bot:
                self.close_window("vip", cfg["act_vip_close"] or cfg["act_vip"])
            close_inv()

        # 5) Genie: durdurduktan en az N sn sonra baslat (basarisiz tur olsa bile acik birakma)
        if use_genie:
            if self.stop_event.is_set():
                return "fail"
            while True:
                left = int(cfg["genie_restart_sec"] - (time.time() - t_stop))
                if left <= 0:
                    break
                self.log(f"Genie {left} sn sonra tekrar baslayacak")
                if self.stop_event.wait(1):
                    return "fail"
            self.log("Genie baslatiliyor...")
            self.do_action(cfg["act_genie_start"])

        if not completed:
            return "fail"
        if after is not None and after["empty"] <= cfg["min_empty"]:
            self.log("Temizlik sonrasi envanter hala dolu gorunuyor (VIP dolu olabilir).")
            return "fail"
        self.log("Temizlik tamam.")
        return "ok"

    def check_ready(self):
        cfg = self.cfg
        problems = []
        if not cfg["act_inventory"]:
            problems.append("2) Envanteri AC/KAPAT kaydi yok")
        if not cfg["act_vip"]:
            problems.append("3) VIP cantayi AC kaydi yok")
        if not cfg["act_vip_close"]:
            problems.append("3b) VIP cantayi KAPAT kaydi yok")
        if tuple(cfg["first_slot"]) == (0, 0) or tuple(cfg["last_slot"]) == (0, 0):
            problems.append("Envanter sol ust / sag alt slot kaydi yok")
        if tuple(cfg["vip_first_slot"]) == (0, 0) or tuple(cfg["vip_last_slot"]) == (0, 0):
            problems.append("'SOL UST / SAG ALT slot (VIP ACIKKEN)' kaydi yok")
        if tuple(cfg["inv_check_pos"]) == (0, 0):
            problems.append("Envanter ACIK kontrol noktasi yok")
        if tuple(cfg["vip_check_pos"]) == (0, 0):
            problems.append("VIP (Warehouse) ACIK kontrol noktasi yok")
        if not self.calibrated():
            problems.append("Kalibrasyon yok ('Bos slotlari ogren')")
        if cfg["genie_enabled"] and not self.genie_ready():
            problems.append("Genie DURDUR ve BASLAT kaydi yok (ya da genie ozelligini kapat)")
        if problems:
            messagebox.showwarning("Eksik ayar", "\n".join(problems))
            return False
        return True

    def loop(self):
        self.log("3 sn sonra basliyor...")
        if self.stop_event.wait(3):
            return
        fails = 0
        while not self.stop_event.is_set():
            try:
                result = self.run_cycle()
                fails = fails + 1 if result == "fail" else 0
                if fails >= 2:
                    self.log("Ust uste 2 kez sorun yasandi, bot durduruldu. Envanter/VIP'i kontrol et.")
                    self.beep()
                    break
            except pyautogui.FailSafeException:
                self.log("Fail-safe: bot durduruldu")
                break
            except Exception as e:
                self.log(f"Hata: {e}")
            interval = int(self.cfg["interval_min"] * 60)
            for left in range(interval, 0, -1):
                if self.stop_event.wait(1):
                    break
                state = self.is_open("inv")
                txt = "ACIK" if state else ("kapali" if state is False else "?")
                self.log(f"Sonraki envanter kontrolu: {left} sn | Envanter: {txt}")
        self.running = False
        self.stop_event.set()
        self.root.after(0, lambda: self.toggle_btn.config(
            text=f"BASLAT ({self.cfg['hotkey'].upper()})", bg="#2e7d32"))

    def toggle(self):
        if self.running:
            self.stop_event.set()
            return
        if not self.save_all() or not self.check_ready():
            return
        self.stop_event.clear()
        self.running = True
        self.toggle_btn.config(text=f"DURDUR ({self.cfg['hotkey'].upper()})", bg="#c62828")
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def run_once(self):
        if self.running or not self.save_all() or not self.check_ready():
            return

        def job():
            self.log("3 sn sonra basliyor...")
            time.sleep(3)
            try:
                self.stop_event.clear()
                self.run_cycle()
            except Exception as e:
                self.log(f"Hata: {e}")
        threading.Thread(target=job, daemon=True).start()


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    root = tk.Tk()
    BotApp(root)
    root.mainloop()
