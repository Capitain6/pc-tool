"""Plugin : Tendances de santé — enregistre l'utilisation CPU / RAM / disque au fil
du temps et trace son évolution (dernière heure, 24 h, 7 jours). Les mesures sont
prises en arrière-plan tant que PC Tool est ouvert."""
import os
import csv
import time
import tkinter as tk
import customtkinter as ctk

try:
    import psutil
except Exception:
    psutil = None

PLUGIN = {
    "name": "Tendances",
    "icon": "Historique",
    "group": "PLUGINS",
    "version": "1.1",
    "category": "Surveillance",
    "description": "Graphiques du processeur, de la mémoire, du disque et du débit Internet dans le temps.",
}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
TRENDS_FILE = os.path.join(APP_DIR, "tendances.csv")
SAMPLE_MS = 60_000           # une mesure par minute
MAX_ROWS = 20_000            # ~14 jours de mesures/minute

COL_CPU = "#6366f1"
COL_RAM = "#8b5cf6"
COL_DISK = "#f59e0b"

PERIODS = [("1 h", 3600), ("24 h", 86400), ("7 j", 604800)]

# ── Débit Internet ──────────────────────────────────────────
SPEED_FILE = os.path.join(APP_DIR, "debit.csv")      # ts, ping_ms, down_mbps, up_mbps
COL_DOWN = "#22c55e"
COL_UP = "#06b6d4"
AUTO_CHOICES = [("Jamais", 0), ("Toutes les 3 h", 3), ("Toutes les 6 h", 6), ("Chaque jour", 24)]
_speed = {"busy": False, "job": None, "redraw": None}


def _load():
    rows = []
    try:
        if os.path.exists(TRENDS_FILE):
            with open(TRENDS_FILE, "r", encoding="utf-8", newline="") as f:
                for r in csv.reader(f):
                    try:
                        rows.append((float(r[0]), float(r[1]), float(r[2]), float(r[3])))
                    except Exception:
                        pass
    except Exception:
        pass
    return rows


def _append(point):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        new = not os.path.exists(TRENDS_FILE)
        with open(TRENDS_FILE, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["ts", "cpu", "ram", "disk"])
            w.writerow(["%.0f" % point[0], "%.1f" % point[1], "%.1f" % point[2], "%.1f" % point[3]])
    except Exception:
        pass


def _trim_if_needed():
    try:
        rows = _load()
        if len(rows) > MAX_ROWS:
            rows = rows[-MAX_ROWS:]
            with open(TRENDS_FILE, "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["ts", "cpu", "ram", "disk"])
                for r in rows:
                    w.writerow(["%.0f" % r[0], "%.1f" % r[1], "%.1f" % r[2], "%.1f" % r[3]])
    except Exception:
        pass


def _system_drive():
    return os.environ.get("SystemDrive", "C:") + "\\"


def build(app, page):
    ctk.CTkLabel(page, text="📈  Tendances de santé",
                 font=("Segoe UI", 18, "bold"), text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Évolution de l'utilisation du processeur, de la mémoire et du disque. "
                 "Une mesure est prise chaque minute tant que PC Tool reste ouvert — la courbe "
                 "se remplit au fil du temps.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=900, justify="left").pack(anchor="w", padx=16)

    # ── Échantillonnage en arrière-plan (démarré une seule fois) ──
    if psutil is not None and not getattr(app, "_trends_started", False):
        app._trends_started = True
        try:
            psutil.cpu_percent(interval=None)   # amorce la mesure CPU
        except Exception:
            pass
        tick = {"n": 0}

        def sample():
            try:
                cpu = psutil.cpu_percent(interval=None)
                ram = psutil.virtual_memory().percent
                try:
                    disk = psutil.disk_usage(_system_drive()).percent
                except Exception:
                    disk = 0.0
                _append((time.time(), cpu, ram, disk))
                tick["n"] += 1
                if tick["n"] % 60 == 0:
                    _trim_if_needed()
            except Exception:
                pass
            try:
                app.after(SAMPLE_MS, sample)
            except Exception:
                pass
        # première mesure après 2 s, puis chaque minute
        app.after(2000, sample)

    if psutil is None:
        ctk.CTkLabel(page, text="⚠  psutil n'est pas disponible : les mesures ne peuvent pas être prises.",
                     font=("Segoe UI", 12), text_color="#ef4444").pack(anchor="w", padx=16, pady=10)
        return

    state = {"period": 3600}

    # ── Barre période + rafraîchir ───────────────────────────
    bar = ctk.CTkFrame(page, fg_color="transparent")
    bar.pack(fill="x", padx=16, pady=(10, 4))
    ctk.CTkLabel(bar, text="Période :", font=("Segoe UI", 12), text_color=app.TEXT).pack(side="left", padx=(0, 8))
    seg = ctk.CTkSegmentedButton(bar, values=[p[0] for p in PERIODS],
                                 fg_color=app.RAISED, selected_color=COL_CPU, selected_hover_color="#4f46e5",
                                 unselected_color=app.RAISED, unselected_hover_color=app.CARD,
                                 text_color=app.TEXT, height=30,
                                 command=lambda v: _set_period(v))
    seg.set("1 h")
    seg.pack(side="left")
    ctk.CTkButton(bar, text="🔄  Rafraîchir", width=120, height=30, corner_radius=8,
                  fg_color=app.RAISED, hover_color=app.CARD, text_color=app.TEXT,
                  border_width=1, border_color=app.BORDER, command=lambda: draw()).pack(side="right")

    # Légende
    leg = ctk.CTkFrame(page, fg_color="transparent")
    leg.pack(fill="x", padx=16, pady=(0, 2))
    for name, col in (("CPU", COL_CPU), ("RAM", COL_RAM), ("Disque", COL_DISK)):
        item = ctk.CTkFrame(leg, fg_color="transparent")
        item.pack(side="left", padx=(0, 16))
        ctk.CTkFrame(item, width=14, height=14, corner_radius=4, fg_color=col).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(item, text=name, font=("Segoe UI", 12), text_color=app.MUTED).pack(side="left")

    # ── Graphe ───────────────────────────────────────────────
    dark = app.settings.get("theme", "dark") == "dark"
    bg = "#0f1115" if dark else "#f1f3f8"
    grid = "#242836" if dark else "#d5d9e2"
    axis = "#8b93a7" if dark else "#5b6170"
    canvas = tk.Canvas(page, height=300, bg=bg, highlightthickness=1,
                       highlightbackground=app.BORDER, bd=0)
    canvas.pack(fill="both", expand=True, padx=16, pady=(6, 6))

    # ── Stats ────────────────────────────────────────────────
    stats = ctk.CTkFrame(page, fg_color="transparent")
    stats.pack(fill="x", padx=16, pady=(0, 12))
    stat_lbls = {}
    for key, name, col in (("cpu", "CPU", COL_CPU), ("ram", "RAM", COL_RAM), ("disk", "Disque", COL_DISK)):
        card = ctk.CTkFrame(stats, fg_color=app.CARD, corner_radius=10, border_width=1, border_color=app.BORDER)
        card.pack(side="left", expand=True, fill="x", padx=(0, 8))
        ctk.CTkLabel(card, text=name, font=("Segoe UI", 12, "bold"), text_color=col).pack(anchor="w", padx=12, pady=(8, 0))
        l = ctk.CTkLabel(card, text="moy. — · max —", font=("Segoe UI", 11), text_color=app.MUTED)
        l.pack(anchor="w", padx=12, pady=(0, 8))
        stat_lbls[key] = l

    def _set_period(v):
        for name, secs in PERIODS:
            if name == v:
                state["period"] = secs
        draw()

    def draw(_evt=None):
        canvas.delete("all")
        W = canvas.winfo_width() or 800
        H = canvas.winfo_height() or 300
        padL, padR, padT, padB = 44, 14, 14, 26
        x0, y0, x1, y1 = padL, padT, W - padR, H - padB

        # grille horizontale 0..100
        for pct in (0, 25, 50, 75, 100):
            y = y1 - (y1 - y0) * pct / 100
            canvas.create_line(x0, y, x1, y, fill=grid)
            canvas.create_text(x0 - 8, y, text=f"{pct}", anchor="e", fill=axis, font=("Segoe UI", 9))

        now = time.time()
        period = state["period"]
        rows = [r for r in _load() if r[0] >= now - period]

        if len(rows) < 2:
            canvas.create_text((x0 + x1) / 2, (y0 + y1) / 2,
                               text="Pas encore assez de mesures.\nLaissez PC Tool ouvert quelques minutes.",
                               fill=axis, font=("Segoe UI", 12), justify="center")
            for k in stat_lbls:
                stat_lbls[k].configure(text="moy. — · max —")
            return

        t_min = now - period
        t_max = now

        def X(t):
            return x0 + (x1 - x0) * (t - t_min) / max(t_max - t_min, 1)

        def Y(v):
            return y1 - (y1 - y0) * max(0, min(100, v)) / 100

        series = {"cpu": (1, COL_CPU), "ram": (2, COL_RAM), "disk": (3, COL_DISK)}
        for key, (idx, col) in series.items():
            pts = []
            for r in rows:
                pts.extend((X(r[0]), Y(r[idx])))
            if len(pts) >= 4:
                canvas.create_line(*pts, fill=col, width=2, smooth=True)
            vals = [r[idx] for r in rows]
            moy = sum(vals) / len(vals)
            stat_lbls[key].configure(text=f"moy. {moy:.0f}%  ·  max {max(vals):.0f}%")

        # étiquettes d'axe x (début / fin)
        import datetime as _dt
        fmt = "%H:%M" if period <= 86400 else "%d/%m"
        canvas.create_text(x0, y1 + 13, text=_dt.datetime.fromtimestamp(t_min).strftime(fmt),
                           anchor="w", fill=axis, font=("Segoe UI", 9))
        canvas.create_text(x1, y1 + 13, text="maintenant", anchor="e", fill=axis, font=("Segoe UI", 9))

    canvas.bind("<Configure>", draw)
    app.after(300, draw)

    build_speed_section(app, page)


# ════════════════════════════════════════════════════════════
# DÉBIT INTERNET — test + historique
# ════════════════════════════════════════════════════════════
def load_speed():
    rows = []
    try:
        with open(SPEED_FILE, "r", encoding="utf-8", newline="") as f:
            for r in csv.reader(f):
                try:
                    rows.append((float(r[0]), float(r[1]) if r[1] else None,
                                 float(r[2]) if r[2] else None, float(r[3]) if r[3] else None))
                except Exception:
                    pass
    except Exception:
        pass
    return rows


def append_speed(ping, down, up):
    """Enregistre un résultat (utilisé aussi par la page Outils réseau)."""
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        new = not os.path.exists(SPEED_FILE)
        with open(SPEED_FILE, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["ts", "ping", "down", "up"])
            fmt = lambda v: "" if v is None else "%.1f" % v
            w.writerow(["%.0f" % time.time(), fmt(ping), fmt(down), fmt(up)])
    except Exception:
        pass


def _run_speedtest():
    """Mesure ping / téléchargement / envoi via Cloudflare. Retourne (ping, down, up)."""
    import socket
    import urllib.request
    ping = None
    try:
        ts = []
        for _ in range(4):
            t = time.perf_counter()
            socket.create_connection(("speed.cloudflare.com", 443), timeout=3).close()
            ts.append((time.perf_counter() - t) * 1000)
        ping = min(ts)
    except Exception:
        pass
    down = up = None
    try:
        req = urllib.request.Request("https://speed.cloudflare.com/__down?bytes=25000000",
                                     headers={"User-Agent": "PCTool"})
        t0, n = time.perf_counter(), 0
        with urllib.request.urlopen(req, timeout=15) as r:
            while True:
                c = r.read(65536)
                if not c:
                    break
                n += len(c)
                if time.perf_counter() - t0 > 15:
                    break
        down = n * 8 / max(time.perf_counter() - t0, 1e-6) / 1e6
    except Exception:
        pass
    try:
        size = 8 * 1024 * 1024
        req = urllib.request.Request("https://speed.cloudflare.com/__up", data=b"\0" * size, method="POST",
                                     headers={"User-Agent": "PCTool", "Content-Type": "application/octet-stream"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
        up = size * 8 / max(time.perf_counter() - t0, 1e-6) / 1e6
    except Exception:
        pass
    return ping, down, up


def start_speedtest(app, on_done=None):
    if _speed["busy"]:
        return
    _speed["busy"] = True
    import threading

    def work():
        ping, down, up = _run_speedtest()
        if down is not None or up is not None:
            append_speed(ping, down, up)

        def done():
            _speed["busy"] = False
            try:
                app._log("📶  Débit : " + (f"↓ {down:.1f} Mb/s" if down else "↓ n/a") + "  "
                         + (f"↑ {up:.1f} Mb/s" if up else "↑ n/a") + (f"  · ping {ping:.0f} ms" if ping else ""))
            except Exception:
                pass
            if on_done:
                on_done(ping, down, up)
            if _speed["redraw"]:
                try: _speed["redraw"]()
                except Exception: pass
        try: app.after(0, done)
        except Exception: _speed["busy"] = False
    threading.Thread(target=work, daemon=True).start()


def _auto_hours(app):
    try:
        return int(app.settings.get("tendances_debit_auto", 0))
    except Exception:
        return 0


def _schedule_speed(app):
    if _speed["job"]:
        try: app.after_cancel(_speed["job"])
        except Exception: pass
        _speed["job"] = None

    def check():
        h = _auto_hours(app)
        if h:
            rows = load_speed()
            last = rows[-1][0] if rows else 0
            if time.time() - last >= h * 3600:
                start_speedtest(app)
        _speed["job"] = app.after(10 * 60 * 1000, check)     # revérifie toutes les 10 min
    _speed["job"] = app.after(60_000, check)


def on_load(app):
    app._tendances_append_speed = append_speed      # la page Outils réseau y enregistre ses tests
    _schedule_speed(app)


def on_unload(app):
    if _speed["job"]:
        try: app.after_cancel(_speed["job"])
        except Exception: pass
    _speed["job"] = None
    _speed["redraw"] = None
    try: del app._tendances_append_speed
    except Exception: pass


def build_speed_section(app, page):
    ctk.CTkLabel(page, text="📶  Débit Internet", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(18, 2))
    ctk.CTkLabel(page, text="Testez votre connexion et suivez son évolution. Pratique pour vérifier que "
                 "votre fournisseur tient ses promesses.", font=("Segoe UI", 12),
                 text_color=app.MUTED, wraplength=900, justify="left").pack(anchor="w", padx=16)

    bar = ctk.CTkFrame(page, fg_color="transparent")
    bar.pack(fill="x", padx=16, pady=(10, 4))
    btn = ctk.CTkButton(bar, text="▶  Tester maintenant", width=170, height=32, corner_radius=8,
                        fg_color=COL_CPU, hover_color="#4f46e5", text_color="#ffffff")
    btn.pack(side="left")
    status = ctk.CTkLabel(bar, text="", font=("Segoe UI", 12), text_color=app.MUTED)
    status.pack(side="left", padx=10)
    cur = _auto_hours(app)
    auto = ctk.CTkOptionMenu(bar, values=[a[0] for a in AUTO_CHOICES], width=150, height=30,
                             fg_color=app.RAISED, button_color=app.BORDER, text_color=app.TEXT)
    auto.set(next((a[0] for a in AUTO_CHOICES if a[1] == cur), "Jamais"))
    auto.pack(side="right", padx=(8, 0))
    ctk.CTkLabel(bar, text="Test automatique :", font=("Segoe UI", 12), text_color=app.TEXT).pack(side="right")

    def on_auto(v):
        h = next((a[1] for a in AUTO_CHOICES if a[0] == v), 0)
        app.settings["tendances_debit_auto"] = h
        try:
            import sys
            sys.modules[type(app).__module__].save_settings(app.settings)
        except Exception:
            pass
        _schedule_speed(app)
    auto.configure(command=on_auto)

    leg = ctk.CTkFrame(page, fg_color="transparent")
    leg.pack(fill="x", padx=16, pady=(4, 2))
    for name, col in (("Téléchargement", COL_DOWN), ("Envoi", COL_UP)):
        item = ctk.CTkFrame(leg, fg_color="transparent")
        item.pack(side="left", padx=(0, 16))
        ctk.CTkFrame(item, width=14, height=14, corner_radius=4, fg_color=col).pack(side="left", padx=(0, 5))
        ctk.CTkLabel(item, text=name, font=("Segoe UI", 12), text_color=app.MUTED).pack(side="left")

    dark = app.settings.get("theme", "dark") == "dark"
    bg = "#0f1115" if dark else "#f1f3f8"
    grid = "#242836" if dark else "#d5d9e2"
    axis = "#8b93a7" if dark else "#5b6170"
    canvas = tk.Canvas(page, height=240, bg=bg, highlightthickness=1, highlightbackground=app.BORDER, bd=0)
    canvas.pack(fill="both", expand=True, padx=16, pady=(6, 6))

    stats = ctk.CTkFrame(page, fg_color="transparent")
    stats.pack(fill="x", padx=16, pady=(0, 14))
    lbls = {}
    for key, name, col in (("last", "Dernier test", app.TEXT), ("down", "Téléchargement moyen", COL_DOWN),
                           ("up", "Envoi moyen", COL_UP), ("ping", "Ping moyen", COL_RAM)):
        card = ctk.CTkFrame(stats, fg_color=app.CARD, corner_radius=10, border_width=1, border_color=app.BORDER)
        card.pack(side="left", expand=True, fill="x", padx=(0, 8))
        ctk.CTkLabel(card, text=name, font=("Segoe UI", 12, "bold"), text_color=col).pack(anchor="w", padx=12, pady=(8, 0))
        l = ctk.CTkLabel(card, text="—", font=("Segoe UI", 11), text_color=app.MUTED)
        l.pack(anchor="w", padx=12, pady=(0, 8))
        lbls[key] = l

    def draw(_evt=None):
        try:
            canvas.delete("all")
        except Exception:
            return
        W = canvas.winfo_width() or 800
        H = canvas.winfo_height() or 240
        x0, y0, x1, y1 = 52, 14, W - 14, H - 26
        rows = [r for r in load_speed() if r[0] >= time.time() - 30 * 86400][-60:]
        vals = [v for r in rows for v in (r[2], r[3]) if v]
        top = max(vals) * 1.15 if vals else 100
        for i in range(5):
            v = top * i / 4
            y = y1 - (y1 - y0) * i / 4
            canvas.create_line(x0, y, x1, y, fill=grid)
            canvas.create_text(x0 - 8, y, text=f"{v:.0f}", anchor="e", fill=axis, font=("Segoe UI", 9))
        canvas.create_text(x0 - 8, y0 - 6, text="Mb/s", anchor="e", fill=axis, font=("Segoe UI", 8))
        if not rows:
            canvas.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="Aucun test pour l'instant.\n"
                               "Cliquez sur « Tester maintenant » ou activez le test automatique.",
                               fill=axis, font=("Segoe UI", 12), justify="center")
            for l in lbls.values():
                l.configure(text="—")
            return
        n = len(rows)
        X = lambda i: x0 + (x1 - x0) * (i / max(n - 1, 1) if n > 1 else 0.5)
        Y = lambda v: y1 - (y1 - y0) * v / top
        for idx, col in ((2, COL_DOWN), (3, COL_UP)):
            pts = [(X(i), Y(r[idx])) for i, r in enumerate(rows) if r[idx]]
            if len(pts) >= 2:
                canvas.create_line(*[c for p in pts for c in p], fill=col, width=2, smooth=True)
            for x, y in pts:
                canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=col, outline=col)
        import datetime as _dt
        canvas.create_text(x0, y1 + 13, text=_dt.datetime.fromtimestamp(rows[0][0]).strftime("%d/%m %H:%M"),
                           anchor="w", fill=axis, font=("Segoe UI", 9))
        canvas.create_text(x1, y1 + 13, text=_dt.datetime.fromtimestamp(rows[-1][0]).strftime("%d/%m %H:%M"),
                           anchor="e", fill=axis, font=("Segoe UI", 9))
        avg = lambda i: (lambda v: sum(v) / len(v) if v else None)([r[i] for r in rows if r[i]])
        last = rows[-1]
        lbls["last"].configure(text=_dt.datetime.fromtimestamp(last[0]).strftime("%d/%m à %H:%M") + "  ·  "
                               + (f"↓ {last[2]:.0f}" if last[2] else "↓ —") + " / "
                               + (f"↑ {last[3]:.0f} Mb/s" if last[3] else "↑ —"))
        for key, i, unit in (("down", 2, "Mb/s"), ("up", 3, "Mb/s"), ("ping", 1, "ms")):
            a = avg(i)
            lbls[key].configure(text=f"{a:.0f} {unit}  ·  {len(rows)} tests" if a else "—")

    def run():
        btn.configure(state="disabled", text="Test en cours…")
        status.configure(text="Ça prend environ 20 secondes.")

        def done(ping, down, up):
            btn.configure(state="normal", text="▶  Tester maintenant")
            if down is None and up is None:
                status.configure(text="✖  Test impossible : êtes-vous connecté à Internet ?", text_color="#ef4444")
            else:
                status.configure(text="✔  " + (f"↓ {down:.1f} Mb/s" if down else "↓ n/a") + "   "
                                 + (f"↑ {up:.1f} Mb/s" if up else "↑ n/a"), text_color=app.MUTED)
        start_speedtest(app, done)
    btn.configure(command=run)
    canvas.bind("<Configure>", draw)
    _speed["redraw"] = draw
    app.after(400, draw)
