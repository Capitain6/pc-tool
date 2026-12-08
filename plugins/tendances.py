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
    "version": "1.0",
    "category": "Surveillance",
    "description": "Graphiques de l'utilisation du processeur, de la mémoire et du disque dans le temps.",
}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
TRENDS_FILE = os.path.join(APP_DIR, "tendances.csv")
SAMPLE_MS = 60_000           # une mesure par minute
MAX_ROWS = 20_000            # ~14 jours de mesures/minute

COL_CPU = "#6366f1"
COL_RAM = "#8b5cf6"
COL_DISK = "#f59e0b"

PERIODS = [("1 h", 3600), ("24 h", 86400), ("7 j", 604800)]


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
