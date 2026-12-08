"""Plugin du magasin : Surveillance & alertes — garde un œil sur le PC en arrière-plan
et prévient AVANT que ça coince : processeur ou mémoire saturés trop longtemps, disque
presque plein, température trop haute, batterie faible."""
import json
import os
import subprocess
import sys
import threading
import time
import customtkinter as ctk

try:
    import psutil
except Exception:
    psutil = None

PLUGIN = {
    "name": "Surveillance",
    "icon": "Sécurité",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Surveillance",
    "description": "Vous prévient quand le processeur, la mémoire, le disque ou la température "
                   "atteignent un niveau inquiétant. Tourne en arrière-plan.",
    "background": True,
}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
HISTORY_FILE = os.path.join(APP_DIR, "alertes.json")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SAMPLE_MS = 20_000                 # une mesure toutes les 20 s
COOLDOWN = 20 * 60                 # pas plus d'une alerte du même type toutes les 20 min
GREEN, ORANGE, RED, ACCENT, ACCENT2 = "#22c55e", "#f59e0b", "#ef4444", "#6366f1", "#4f46e5"

# clé: (libellé, unité, défaut, min, max)
RULES = {
    "cpu":  ("Processeur occupé pendant 2 min au-dessus de", "%", 90, 50, 100),
    "ram":  ("Mémoire utilisée au-dessus de", "%", 90, 50, 99),
    "disk": ("Espace libre d'un disque en dessous de", "%", 10, 2, 40),
    "temp": ("Température au-dessus de", "°C", 85, 60, 100),
    "batt": ("Batterie (sur secteur non branché) en dessous de", "%", 15, 5, 50),
}

_st = {"job": None, "running": False, "cpu_win": [], "last": {}, "now": {}, "temp": None,
       "temp_at": 0, "ui": None, "temp_busy": False}


# ── Réglages / historique ──────────────────────────────────────────────
def _cfg(app):
    c = {k: {"on": True, "val": v[2]} for k, v in RULES.items()}
    saved = app.settings.get("surveillance", {}) or {}
    for k, v in saved.items():
        if k in c and isinstance(v, dict):
            c[k].update(v)
    return c


def _save_cfg(app, cfg):
    app.settings["surveillance"] = cfg
    try:
        sys.modules[type(app).__module__].save_settings(app.settings)
    except Exception:
        pass


def _history():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            h = json.load(f)
        return h if isinstance(h, list) else []
    except Exception:
        return []


def _add_history(kind, msg):
    h = _history()
    h.append({"t": time.time(), "kind": kind, "msg": msg})
    h = h[-100:]
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(h, f, ensure_ascii=False)
    except Exception:
        pass


# ── Mesures ────────────────────────────────────────────────────────────
def _fixed_disks():
    out = []
    try:
        for p in psutil.disk_partitions(all=False):
            if "cdrom" in p.opts or not p.fstype:
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
                if u.total < 2 * 1024**3:        # ignore clés minuscules / lecteurs virtuels
                    continue
                out.append((p.mountpoint, 100 - u.percent, u.free))
            except Exception:
                pass
    except Exception:
        pass
    return out


def _read_temp():
    """Température max trouvée (°C) ou None. Lancé dans un thread (PowerShell est lent)."""
    vals = []
    try:
        if hasattr(psutil, "sensors_temperatures"):
            for entries in (psutil.sensors_temperatures() or {}).values():
                vals += [e.current for e in entries if e.current]
    except Exception:
        pass
    if not vals and os.name == "nt":
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
                 "-ErrorAction SilentlyContinue | ForEach-Object { ($_.CurrentTemperature/10)-273.15 }"],
                capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
            for v in r.stdout.split():
                try:
                    f = float(v.replace(",", "."))
                    if 10 < f < 130:
                        vals.append(f)
                except ValueError:
                    pass
        except Exception:
            pass
    return max(vals) if vals else None


def _top_process():
    try:
        procs = []
        for p in psutil.process_iter(["name", "cpu_percent"]):
            procs.append((p.info.get("cpu_percent") or 0, p.info.get("name") or "?"))
        procs.sort(reverse=True)
        for cpu, name in procs:
            if name.lower() not in ("system idle process", "idle"):
                return name
    except Exception:
        pass
    return None


def _alert(app, kind, msg):
    now = time.time()
    if now - _st["last"].get(kind, 0) < COOLDOWN:
        return
    _st["last"][kind] = now
    _add_history(kind, msg)
    try: app._notify_alert(msg)
    except Exception: pass
    try: app._log(msg)
    except Exception: pass
    _refresh_ui()


def _sample(app):
    if psutil is None:
        return
    cfg = _cfg(app)
    now = _st["now"]
    try:
        cpu = psutil.cpu_percent(interval=None)
        win = _st["cpu_win"]
        win.append(cpu)
        del win[:-6]                               # 6 × 20 s = 2 minutes
        now["cpu"] = cpu
        if cfg["cpu"]["on"] and len(win) == 6 and min(win) >= cfg["cpu"]["val"]:
            top = _top_process()
            _alert(app, "cpu", f"⚠  Processeur à {sum(win)/6:.0f}% depuis 2 minutes"
                   + (f" (le plus gourmand : {top})" if top else "") + ".")
        ram = psutil.virtual_memory().percent
        now["ram"] = ram
        if cfg["ram"]["on"] and ram >= cfg["ram"]["val"]:
            _alert(app, "ram", f"⚠  Mémoire presque pleine : {ram:.0f}% utilisée. "
                               "Fermez quelques programmes ou onglets.")
        disks = _fixed_disks()
        if disks:
            worst = min(disks, key=lambda d: d[1])
            now["disk"] = worst[1]
            if cfg["disk"]["on"] and worst[1] <= cfg["disk"]["val"]:
                _alert(app, "disk", f"⚠  Disque {worst[0]} presque plein : plus que "
                                    f"{worst[2] / 1024**3:.1f} Go libres ({worst[1]:.0f}%).")
        try:
            b = psutil.sensors_battery()
        except Exception:
            b = None
        if b is not None:
            now["batt"] = b.percent
            if cfg["batt"]["on"] and not b.power_plugged and b.percent <= cfg["batt"]["val"]:
                _alert(app, "batt", f"🔋  Batterie faible : {b.percent:.0f}%. Branchez le chargeur.")
    except Exception:
        pass

    # Température : toutes les 2 minutes, dans un thread
    if cfg["temp"]["on"] and not _st["temp_busy"] and time.time() - _st["temp_at"] > 120:
        _st["temp_busy"] = True

        def work():
            t = _read_temp()

            def done():
                _st.update(temp=t, temp_at=time.time(), temp_busy=False)
                now["temp"] = t
                if t is not None and t >= _cfg(app)["temp"]["val"]:
                    _alert(app, "temp", f"🌡  Le PC chauffe : {t:.0f}°C. Vérifiez les ventilations "
                                        "et évitez de le poser sur un tissu.")
                _refresh_ui()
            try: app.after(0, done)
            except Exception: _st["temp_busy"] = False
        threading.Thread(target=work, daemon=True).start()
    _refresh_ui()


def _loop(app):
    if not _st["running"]:
        return
    _sample(app)
    _st["job"] = app.after(SAMPLE_MS, lambda: _loop(app))


# ── Plugin ─────────────────────────────────────────────────────────────
def on_load(app):
    if psutil is None:
        return
    _st["running"] = True
    app._surveillance_active = True        # l'app n'envoie plus ses propres alertes CPU/RAM
    try: psutil.cpu_percent(interval=None)
    except Exception: pass
    _st["job"] = app.after(3000, lambda: _loop(app))


def on_unload(app):
    _st["running"] = False
    app._surveillance_active = False
    if _st["job"]:
        try: app.after_cancel(_st["job"])
        except Exception: pass
    _st["job"] = None
    _st["ui"] = None


def _refresh_ui():
    ui = _st.get("ui")
    if ui:
        try: ui()
        except Exception: pass


def build(app, page):
    ctk.CTkLabel(page, text="🛡  Surveillance & alertes", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="PC Tool surveille votre PC en arrière-plan et vous prévient si quelque chose "
                 "devient inquiétant. Réglez les seuils comme vous voulez.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=860, justify="left"
                 ).pack(anchor="w", padx=16)

    tiles = ctk.CTkFrame(page, fg_color="transparent")
    tiles.pack(fill="x", padx=16, pady=(12, 4))
    tile_lbls = {}
    for key, name in (("cpu", "Processeur"), ("ram", "Mémoire"), ("disk", "Disque libre (le + plein)"),
                      ("temp", "Température"), ("batt", "Batterie")):
        t = ctk.CTkFrame(tiles, fg_color=app.CARD, corner_radius=10, border_width=1, border_color=app.BORDER)
        t.pack(side="left", expand=True, fill="x", padx=(0, 8))
        ctk.CTkLabel(t, text=name, font=("Segoe UI", 11), text_color=app.MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        l = ctk.CTkLabel(t, text="—", font=("Segoe UI", 20, "bold"), text_color=app.TEXT)
        l.pack(anchor="w", padx=12, pady=(0, 8))
        tile_lbls[key] = l

    card = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    card.pack(fill="x", padx=16, pady=8)
    ctk.CTkLabel(card, text="Quand me prévenir ?", font=("Segoe UI", 14, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(12, 6))
    cfg = _cfg(app)
    for key, (label, unit, _d, lo, hi) in RULES.items():
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=3)
        var_on = ctk.BooleanVar(value=cfg[key]["on"])
        val_lbl = ctk.CTkLabel(row, text=f"{cfg[key]['val']} {unit}", width=60, font=("Segoe UI", 12, "bold"),
                               text_color=app.TEXT)

        def on_toggle(k=key, v=var_on):
            c = _cfg(app); c[k]["on"] = bool(v.get()); _save_cfg(app, c)

        def on_slide(x, k=key, u=unit, lbl=val_lbl):
            c = _cfg(app); c[k]["val"] = int(round(x)); _save_cfg(app, c)
            lbl.configure(text=f"{int(round(x))} {u}")

        ctk.CTkSwitch(row, text=label, variable=var_on, command=on_toggle, progress_color=ACCENT,
                      text_color=app.TEXT, width=420).pack(side="left")
        s = ctk.CTkSlider(row, from_=lo, to=hi, number_of_steps=hi - lo, width=200,
                          button_color=ACCENT, progress_color=ACCENT, command=on_slide)
        s.set(cfg[key]["val"])
        s.pack(side="left", padx=10)
        val_lbl.pack(side="left")
    ctk.CTkLabel(card, text="ℹ  La température n'est pas lisible sur tous les PC (dépend des capteurs).",
                 font=("Segoe UI", 11), text_color=app.MUTED).pack(anchor="w", padx=16, pady=(6, 12))

    hcard = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    hcard.pack(fill="x", padx=16, pady=(0, 14))
    hhead = ctk.CTkFrame(hcard, fg_color="transparent")
    hhead.pack(fill="x", padx=16, pady=(12, 4))
    ctk.CTkLabel(hhead, text="Dernières alertes", font=("Segoe UI", 14, "bold"), text_color=app.TEXT).pack(side="left")
    hlist = ctk.CTkFrame(hcard, fg_color="transparent")
    hlist.pack(fill="x", padx=16, pady=(0, 12))

    def clear():
        try: os.remove(HISTORY_FILE)
        except Exception: pass
        render()
    ctk.CTkButton(hhead, text="Effacer", width=80, height=28, corner_radius=8, fg_color=app.RAISED,
                  hover_color=app.BORDER, text_color=app.TEXT, command=clear).pack(side="right")

    shown = {"n": -1}

    def render():
        n = _st["now"]
        fmt = {"cpu": lambda v: f"{v:.0f} %", "ram": lambda v: f"{v:.0f} %", "disk": lambda v: f"{v:.0f} %",
               "temp": lambda v: f"{v:.0f} °C", "batt": lambda v: f"{v:.0f} %"}
        c = _cfg(app)
        for k, l in tile_lbls.items():
            v = n.get(k)
            if v is None:
                l.configure(text="—" if k != "temp" or not _st["temp_at"] else "n/d", text_color=app.MUTED)
                continue
            bad = (v <= c[k]["val"]) if k in ("disk", "batt") else (v >= c[k]["val"])
            l.configure(text=fmt[k](v), text_color=RED if bad else app.TEXT)
        h = _history()
        if len(h) == shown["n"]:
            return
        shown["n"] = len(h)
        for w in hlist.winfo_children():
            w.destroy()
        if not h:
            ctk.CTkLabel(hlist, text="✔  Aucune alerte pour l'instant. Tout va bien.", font=("Segoe UI", 12),
                         text_color=GREEN).pack(anchor="w")
        for a in reversed(h[-15:]):
            ctk.CTkLabel(hlist, text=time.strftime("%d/%m %H:%M", time.localtime(a["t"])) + "   " + a["msg"],
                         font=("Segoe UI", 12), text_color=app.TEXT, anchor="w", justify="left",
                         wraplength=860).pack(anchor="w", pady=1)

    _st["ui"] = render
    render()
    if psutil is None:
        ctk.CTkLabel(page, text="⚠  psutil indisponible : surveillance impossible.", text_color=RED).pack()
