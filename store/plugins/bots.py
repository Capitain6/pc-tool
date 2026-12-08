"""Plugin du magasin : Mes bots — démarre, arrête et surveille vos bots Discord (ou tout
autre script) depuis PC Tool : état en direct, journal, dernière erreur, redémarrage
automatique en cas de plantage et lancement avec PC Tool."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
import customtkinter as ctk
from tkinter import filedialog

try:
    import psutil
except Exception:
    psutil = None

PLUGIN = {
    "name": "Mes bots",
    "icon": "PC Distant",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Outils",
    "description": "Démarrez, arrêtez et surveillez vos bots Discord : état, journal, erreurs, "
                   "redémarrage automatique s'ils plantent.",
    "background": True,
}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
BOTS_DIR = os.path.join(APP_DIR, "bots")
STATE_FILE = os.path.join(BOTS_DIR, "etat.json")       # PID des bots lancés (survit au redémarrage de l'app)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
TICK_MS = 3000
MAX_RESTARTS = 5                     # au-delà de 5 plantages en 10 min, on arrête de relancer
GREEN, ORANGE, RED, ACCENT, ACCENT2 = "#22c55e", "#f59e0b", "#ef4444", "#6366f1", "#4f46e5"
ERR_RE = re.compile(r"(traceback|error|exception|erreur|unhandled|fatal|discord\.errors|ECONN|ENOTFOUND)", re.I)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
READY_RE = re.compile(r"(logged in as|connect[ée] en tant que|is ready|bot is online|ready!|en ligne)", re.I)

_st = {"procs": {}, "job": None, "ui": None, "crashes": {}, "stopping": set(), "selected": None}


# ── Configuration ──────────────────────────────────────────────────────
def _bots(app):
    b = app.settings.get("bots", [])
    return b if isinstance(b, list) else []


def _save_bots(app, bots):
    app.settings["bots"] = bots
    try:
        sys.modules[type(app).__module__].save_settings(app.settings)
    except Exception:
        pass


def _log_path(bot_id):
    return os.path.join(BOTS_DIR, f"{bot_id}.log")


def _load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state():
    st = {}
    for bid, p in _st["procs"].items():
        try:
            st[bid] = {"pid": p.pid, "created": p.create_time(), "started": getattr(p, "_started", time.time())}
        except Exception:
            pass
    try:
        os.makedirs(BOTS_DIR, exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f)
    except Exception:
        pass


# ── Lancement ──────────────────────────────────────────────────────────
def _python():
    """Trouve un Python installé (l'exe de PC Tool ne peut pas lancer de script .py)."""
    for cand in (["py", "-3"], ["python"], ["python3"]):
        exe = shutil.which(cand[0])
        if exe and "windowsapps" not in exe.lower():
            return [exe] + cand[1:]
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    return None


def build_command(bot):
    path = bot["path"]
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        py = _python()
        if not py:
            raise RuntimeError("Python est introuvable sur ce PC. Installez-le depuis python.org.")
        return py + ["-u", path]
    if ext in (".js", ".mjs", ".cjs"):
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js est introuvable sur ce PC. Installez-le depuis nodejs.org.")
        return [node, path]
    if ext in (".bat", ".cmd"):
        return ["cmd", "/c", path]
    return [path]


def start(app, bot):
    bid = bot["id"]
    if is_running(bid):
        return None
    try:
        cmd = build_command(bot)
        os.makedirs(BOTS_DIR, exist_ok=True)
        log = open(_log_path(bid), "a", encoding="utf-8", errors="replace")
        log.write(f"\n===== Démarrage {time.strftime('%d/%m/%Y %H:%M:%S')} =====\n")
        log.flush()
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", FORCE_COLOR="0",
                   NO_COLOR="1", PYTHON_COLORS="0")
        p = subprocess.Popen(cmd, cwd=os.path.dirname(bot["path"]) or None, stdout=log,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env,
                             creationflags=NO_WINDOW | NEW_GROUP)
        log.close()
        proc = psutil.Process(p.pid) if psutil else p
        proc._popen = p
        proc._started = time.time()
        _st["procs"][bid] = proc
        _st["stopping"].discard(bid)
        _save_state()
        try: app._log(f"🤖  Bot « {bot['name']} » démarré.")
        except Exception: pass
        return None
    except Exception as e:
        try: app._log(f"✖  Bot « {bot['name']} » : {e}")
        except Exception: pass
        return str(e)


def stop(app, bot):
    bid = bot["id"]
    proc = _st["procs"].get(bid)
    _st["stopping"].add(bid)
    if proc is None:
        return
    try:
        procs = proc.children(recursive=True) + [proc] if psutil else [proc]
        for p in procs:
            try: p.terminate()
            except Exception: pass
        if psutil:
            _gone, alive = psutil.wait_procs(procs, timeout=5)
            for p in alive:
                try: p.kill()
                except Exception: pass
    except Exception:
        pass
    _st["procs"].pop(bid, None)
    _save_state()
    try:
        with open(_log_path(bid), "a", encoding="utf-8") as f:
            f.write(f"===== Arrêté par vous {time.strftime('%d/%m/%Y %H:%M:%S')} =====\n")
    except Exception:
        pass
    try: app._log(f"🤖  Bot « {bot['name']} » arrêté.")
    except Exception: pass


def is_running(bid):
    p = _st["procs"].get(bid)
    if p is None:
        return False
    try:
        if psutil:
            return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
        return p.poll() is None
    except Exception:
        return False


def _exit_code(p):
    try:
        return p._popen.poll()
    except Exception:
        return None


def tail(bid, n=200):
    try:
        with open(_log_path(bid), "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 64 * 1024))
            data = ANSI_RE.sub("", f.read().decode("utf-8", errors="replace"))
        return data.splitlines()[-n:]
    except Exception:
        return []


def last_error(lines):
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith("====="):
            continue
        if ERR_RE.search(lines[i]):
            return lines[i].strip()[:220]
    return None


def is_ready(lines):
    for line in reversed(lines):
        if line.startswith("===== Démarrage"):
            return False
        if READY_RE.search(line):
            return True
    return False


# ── Boucle de surveillance ─────────────────────────────────────────────
def _tick(app):
    for bot in _bots(app):
        bid = bot["id"]
        proc = _st["procs"].get(bid)
        if proc is None or is_running(bid):
            continue
        code = _exit_code(proc)
        _st["procs"].pop(bid, None)
        _save_state()
        if bid in _st["stopping"]:
            continue
        lines = tail(bid, 60)
        err = last_error(lines)
        try:
            with open(_log_path(bid), "a", encoding="utf-8") as f:
                f.write(f"===== Le bot s'est arrêté (code {code}) {time.strftime('%d/%m/%Y %H:%M:%S')} =====\n")
        except Exception:
            pass
        now = time.time()
        hist = [t for t in _st["crashes"].get(bid, []) if now - t < 600] + [now]
        _st["crashes"][bid] = hist
        msg = f"🤖  Le bot « {bot['name']} » s'est arrêté" + (f" : {err}" if err else ".")
        if bot.get("autorestart") and len(hist) <= MAX_RESTARTS:
            msg += " Redémarrage automatique…"
            start(app, bot)
        elif bot.get("autorestart"):
            msg += " Trop de plantages, redémarrage automatique suspendu."
        try: app._notify_alert(msg)
        except Exception: pass
        try: app._log(msg)
        except Exception: pass
    _refresh_ui()
    _st["job"] = app.after(TICK_MS, lambda: _tick(app))


def on_load(app):
    # Récupère les bots encore en marche (lancés avant un redémarrage de PC Tool)
    if psutil:
        for bid, info in _load_state().items():
            try:
                p = psutil.Process(info["pid"])
                if abs(p.create_time() - info["created"]) < 2:
                    p._started = info.get("started", p.create_time())
                    _st["procs"][bid] = p
            except Exception:
                pass
    for bot in _bots(app):
        if bot.get("autostart") and not is_running(bot["id"]) and os.path.exists(bot.get("path", "")):
            start(app, bot)
    _st["job"] = app.after(TICK_MS, lambda: _tick(app))


def on_unload(app):
    if _st["job"]:
        try: app.after_cancel(_st["job"])
        except Exception: pass
    _st["job"] = None
    _st["ui"] = None
    # Les bots continuent de tourner : ils seront retrouvés au prochain chargement.


def _refresh_ui():
    ui = _st.get("ui")
    if ui:
        try: ui()
        except Exception: pass


# ── Page ───────────────────────────────────────────────────────────────
def _fmt_uptime(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400); h, r = divmod(r, 3600); m, _s = divmod(r, 60)
    return (f"{d} j " if d else "") + (f"{h} h " if h or d else "") + f"{m} min"


def build(app, page):
    ctk.CTkLabel(page, text="🤖  Mes bots", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Ajoutez vos bots Discord (fichier .py, .js, .bat ou .exe) et pilotez-les d'ici. "
                 "Ils continuent de tourner même si vous fermez PC Tool.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=860, justify="left").pack(anchor="w", padx=16)

    # Formulaire d'ajout
    add = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    add.pack(fill="x", padx=16, pady=12)
    row = ctk.CTkFrame(add, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=12)
    name_e = ctk.CTkEntry(row, placeholder_text="Nom du bot (ex. : Bot musique)", width=220)
    name_e.pack(side="left")
    path_var = ctk.StringVar(value="")
    path_lbl = ctk.CTkLabel(row, text="Aucun fichier choisi", font=("Segoe UI", 11), text_color=app.MUTED,
                            width=260, anchor="w")
    add_msg = ctk.CTkLabel(add, text="", font=("Segoe UI", 12), text_color=ORANGE)

    def pick():
        p = filedialog.askopenfilename(title="Fichier principal du bot", parent=app,
                                       filetypes=[("Bots", "*.py *.js *.mjs *.bat *.cmd *.exe"), ("Tous", "*.*")])
        if p:
            path_var.set(p)
            path_lbl.configure(text=os.path.basename(p), text_color=app.TEXT)
            if not name_e.get().strip():
                name_e.insert(0, os.path.splitext(os.path.basename(os.path.dirname(p)) or os.path.basename(p))[0])

    def add_bot():
        name, path = name_e.get().strip(), path_var.get()
        if not name or not path:
            add_msg.configure(text="Donnez un nom et choisissez le fichier du bot.")
            add_msg.pack(anchor="w", padx=16, pady=(0, 10)); return
        bots = _bots(app) + [{"id": uuid.uuid4().hex[:10], "name": name[:40], "path": path,
                              "autostart": False, "autorestart": True}]
        _save_bots(app, bots)
        name_e.delete(0, "end"); path_var.set(""); path_lbl.configure(text="Aucun fichier choisi", text_color=app.MUTED)
        add_msg.pack_forget()
        _st["selected"] = bots[-1]["id"]
        render(full=True)

    ctk.CTkButton(row, text="📂  Choisir le fichier…", width=170, height=32, corner_radius=8, fg_color=app.RAISED,
                  hover_color=app.BORDER, text_color=app.TEXT, command=pick).pack(side="left", padx=8)
    path_lbl.pack(side="left")
    ctk.CTkButton(row, text="➕  Ajouter", width=110, height=32, corner_radius=8, fg_color=ACCENT,
                  hover_color=ACCENT2, text_color="#ffffff", command=add_bot).pack(side="right")

    lst = ctk.CTkFrame(page, fg_color="transparent")
    lst.pack(fill="x", padx=16)

    # Journal du bot sélectionné
    logcard = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    logcard.pack(fill="both", expand=True, padx=16, pady=(6, 14))
    log_title = ctk.CTkLabel(logcard, text="Journal", font=("Segoe UI", 14, "bold"), text_color=app.TEXT)
    log_title.pack(anchor="w", padx=16, pady=(12, 2))
    err_lbl = ctk.CTkLabel(logcard, text="", font=("Segoe UI", 12), text_color=RED, wraplength=860,
                           justify="left", anchor="w")
    err_lbl.pack(anchor="w", padx=16)
    logbox = ctk.CTkTextbox(logcard, height=240, fg_color=app.RAISED, text_color=app.TEXT, corner_radius=8,
                            font=("Consolas", 11), border_width=1, border_color=app.BORDER)
    logbox.pack(fill="both", expand=True, padx=16, pady=(6, 14))
    try:
        logbox._textbox.tag_config("err", foreground=RED)
        logbox._textbox.tag_config("sys", foreground=ACCENT)
    except Exception:
        pass

    cards = {}
    last_log = {"bid": None, "n": None}

    def toggle(bot, key, var):
        bots = _bots(app)
        for b in bots:
            if b["id"] == bot["id"]:
                b[key] = bool(var.get())
        _save_bots(app, bots)

    def remove(bot):
        if is_running(bot["id"]):
            stop(app, bot)
        _save_bots(app, [b for b in _bots(app) if b["id"] != bot["id"]])
        if _st["selected"] == bot["id"]:
            _st["selected"] = None
        render(full=True)

    def select(bid):
        _st["selected"] = bid
        last_log["n"] = None
        render()

    def render(full=False):
        bots = _bots(app)
        if full or set(cards) != {b["id"] for b in bots}:
            for w in lst.winfo_children():
                w.destroy()
            cards.clear()
            if not bots:
                ctk.CTkLabel(lst, text="Aucun bot pour l'instant. Ajoutez-en un ci-dessus 👆",
                             font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w", pady=8)
            for bot in bots:
                c = ctk.CTkFrame(lst, fg_color=app.CARD, corner_radius=10, border_width=1, border_color=app.BORDER)
                c.pack(fill="x", pady=(0, 6))
                dot = ctk.CTkLabel(c, text="●", font=("Segoe UI", 18), width=26)
                dot.pack(side="left", padx=(12, 0))
                col = ctk.CTkFrame(c, fg_color="transparent")
                col.pack(side="left", fill="x", expand=True, padx=8, pady=8)
                ctk.CTkButton(col, text=bot["name"], font=("Segoe UI", 14, "bold"), fg_color="transparent",
                              hover_color=app.RAISED, text_color=app.TEXT, anchor="w", height=24,
                              command=lambda b=bot["id"]: select(b)).pack(anchor="w")
                info = ctk.CTkLabel(col, text="", font=("Segoe UI", 11), text_color=app.MUTED, anchor="w")
                info.pack(anchor="w", padx=4)
                opts = ctk.CTkFrame(col, fg_color="transparent")
                opts.pack(anchor="w", padx=4, pady=(2, 0))
                v_auto = ctk.BooleanVar(value=bot.get("autostart", False))
                v_rest = ctk.BooleanVar(value=bot.get("autorestart", True))
                ctk.CTkCheckBox(opts, text="Lancer avec PC Tool", variable=v_auto, font=("Segoe UI", 11),
                                text_color=app.MUTED, checkbox_width=16, checkbox_height=16, fg_color=ACCENT,
                                command=lambda b=bot, v=v_auto: toggle(b, "autostart", v)).pack(side="left", padx=(0, 14))
                ctk.CTkCheckBox(opts, text="Relancer s'il plante", variable=v_rest, font=("Segoe UI", 11),
                                text_color=app.MUTED, checkbox_width=16, checkbox_height=16, fg_color=ACCENT,
                                command=lambda b=bot, v=v_rest: toggle(b, "autorestart", v)).pack(side="left")
                right = ctk.CTkFrame(c, fg_color="transparent")
                right.pack(side="right", padx=12)
                main = ctk.CTkButton(right, text="", width=110, height=32, corner_radius=8, text_color="#ffffff")
                main.pack(side="left")
                ctk.CTkButton(right, text="🔄", width=36, height=32, corner_radius=8, fg_color=app.RAISED,
                              hover_color=app.BORDER, text_color=app.TEXT,
                              command=lambda b=bot: (stop(app, b), start(app, b), render())).pack(side="left", padx=4)
                ctk.CTkButton(right, text="🗑", width=36, height=32, corner_radius=8, fg_color=app.RAISED,
                              hover_color=app.BORDER, text_color=app.MUTED,
                              command=lambda b=bot: remove(b)).pack(side="left")
                cards[bot["id"]] = (c, dot, info, main)
            if bots and _st["selected"] not in cards:
                _st["selected"] = bots[0]["id"]

        for bot in bots:
            c, dot, info, main = cards[bot["id"]]
            running = is_running(bot["id"])
            lines = tail(bot["id"], 40)
            if running:
                p = _st["procs"][bot["id"]]
                extra = ""
                try:
                    mem = sum(x.memory_info().rss for x in [p] + p.children(recursive=True)) / 1024**2
                    extra = f"  ·  {mem:.0f} Mo de mémoire"
                except Exception:
                    pass
                ready = is_ready(lines)
                info.configure(text=("Connecté à Discord  ·  " if ready else "En marche  ·  ")
                               + "depuis " + _fmt_uptime(time.time() - getattr(p, "_started", time.time())) + extra)
                dot.configure(text_color=GREEN)
                main.configure(text="■  Arrêter", fg_color="#b91c1c", hover_color=RED,
                               command=lambda b=bot: (stop(app, b), render()))
            else:
                err = last_error(lines) if lines and not lines[-1].startswith("===== Arrêté") else None
                info.configure(text=("Arrêté  ·  " + (f"dernière erreur : {err[:90]}" if err else os.path.basename(bot["path"]))))
                dot.configure(text_color=RED if err else app.MUTED)
                main.configure(text="▶  Démarrer", fg_color=GREEN, hover_color="#16a34a",
                               command=lambda b=bot: (start(app, b), render()))
            c.configure(border_color=ACCENT if bot["id"] == _st["selected"] else app.BORDER)

        sel = next((b for b in bots if b["id"] == _st["selected"]), None)
        if sel is None:
            log_title.configure(text="Journal"); err_lbl.configure(text="")
            logbox.delete("0.0", "end")
            return
        lines = tail(sel["id"], 200)
        log_title.configure(text=f"Journal — {sel['name']}")
        err = last_error(lines)
        err_lbl.configure(text=f"Dernière erreur : {err}" if err else "")
        if last_log["bid"] != sel["id"] or last_log["n"] != (len(lines), lines[-1] if lines else ""):
            last_log.update(bid=sel["id"], n=(len(lines), lines[-1] if lines else ""))
            logbox.delete("0.0", "end")
            if not lines:
                logbox.insert("end", "Le journal est vide. Démarrez le bot pour voir ce qu'il affiche ici.")
            for line in lines:
                tag = "sys" if line.startswith("=====") else ("err" if ERR_RE.search(line) else None)
                logbox.insert("end", line + "\n", tag) if tag else logbox.insert("end", line + "\n")
            logbox.see("end")

    _st["ui"] = render
    render(full=True)
