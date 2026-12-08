"""Plugin du magasin : Bloqueur de pubs & pisteurs — bloque les publicités, les pisteurs
et les sites malveillants pour TOUT le PC (navigateurs, applis, jeux) grâce au fichier
hosts de Windows. Listes publiques reconnues, mises à jour chaque semaine."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import customtkinter as ctk

PLUGIN = {
    "name": "Bloqueur de pubs",
    "icon": "Confidentialité",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Sécurité",
    "description": "Bloque les pubs, les pisteurs et les sites dangereux sur tout le PC, "
                   "en un interrupteur.",
    "background": True,
}

LISTS = {
    "leger": ("Léger (recommandé)", "≈ 6 000 adresses de pub et de pistage",
              "https://adaway.org/hosts.txt"),
    "complet": ("Complet", "≈ 80 000 adresses : pubs, pistage, logiciels malveillants",
                "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"),
}
HOSTS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
BACKUP_DIR = os.path.join(APP_DIR, "hosts_backups")
BEGIN = "# >>> PC Tool - Bloqueur de pubs (ne pas modifier ce bloc) >>>"
END = "# <<< PC Tool - Bloqueur de pubs <<<"
REFRESH_DAYS = 7
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z]{2,63}$")
SKIP = {"localhost", "localhost.localdomain", "local", "broadcasthost", "ip6-localhost",
        "ip6-loopback", "0.0.0.0"}
GREEN, ORANGE, RED, ACCENT, ACCENT2 = "#22c55e", "#f59e0b", "#ef4444", "#6366f1", "#4f46e5"
DEFAULTS = {"on": False, "list": "leger", "allow": [], "updated": 0, "count": 0}

_st = {"busy": False, "ui": None, "job": None}


def _cfg(app):
    c = dict(DEFAULTS)
    c.update(app.settings.get("bloqueur_pub", {}) or {})
    return c


def _save_cfg(app, **kw):
    c = _cfg(app); c.update(kw)
    app.settings["bloqueur_pub"] = c
    try:
        sys.modules[type(app).__module__].save_settings(app.settings)
    except Exception:
        pass


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ── Fichier hosts ──────────────────────────────────────────────────────
def _read_hosts():
    with open(HOSTS, "rb") as f:
        return f.read().decode("utf-8", errors="replace").replace("\r\n", "\n")


def _strip_block(text):
    return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", text, flags=re.S).rstrip("\n") + "\n"


def _write_hosts(text):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    try:
        shutil.copy2(HOSTS, os.path.join(BACKUP_DIR, "hosts_" + time.strftime("%Y%m%d_%H%M%S")))
        olds = sorted(os.listdir(BACKUP_DIR))
        for old in olds[:-10]:                       # garde les 10 dernières sauvegardes
            try: os.remove(os.path.join(BACKUP_DIR, old))
            except Exception: pass
    except Exception:
        pass
    with open(HOSTS, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\n", "\r\n"))
    try:
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=15, creationflags=NO_WINDOW)
    except Exception:
        pass


def parse_list(raw, allow=()):
    """Extrait les domaines d'une liste au format hosts. Retourne une liste triée."""
    allow = {a.strip().lower() for a in allow if a.strip()}
    out = set()
    for line in raw.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2 or parts[0] not in ("0.0.0.0", "127.0.0.1"):
            continue
        for d in parts[1:]:
            d = d.lower().rstrip(".")
            if d in SKIP or d in allow or not DOMAIN_RE.match(d):
                continue
            if any(d == a or d.endswith("." + a) for a in allow):
                continue
            out.add(d)
    return sorted(out)


def _block_text(domains):
    lines = [BEGIN, f"# {len(domains)} adresses bloquées — mis à jour le {time.strftime('%d/%m/%Y')}"]
    # 8 domaines par ligne : Windows l'accepte et le fichier reste léger
    for i in range(0, len(domains), 8):
        lines.append("0.0.0.0 " + " ".join(domains[i:i + 8]))
    lines.append(END)
    return "\n".join(lines) + "\n"


def enable(app, on_done=None):
    """Télécharge la liste choisie et l'écrit dans le fichier hosts."""
    if _st["busy"]:
        return
    _st["busy"] = True
    _refresh_ui()
    cfg = _cfg(app)

    def work():
        err, n = None, 0
        try:
            url = LISTS.get(cfg["list"], LISTS["leger"])[2]
            req = urllib.request.Request(url, headers={"User-Agent": "PCTool-Bloqueur"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read(30 * 1024 * 1024).decode("utf-8", errors="replace")
            domains = parse_list(raw, cfg["allow"])
            if len(domains) < 100:
                raise ValueError("liste reçue vide ou invalide")
            n = len(domains)
            _write_hosts(_strip_block(_read_hosts()) + "\n" + _block_text(domains))
        except PermissionError:
            err = "PC Tool doit être lancé en administrateur pour bloquer les pubs."
        except Exception as e:
            err = f"Échec : {e}"

        def done():
            _st["busy"] = False
            if err:
                try: app._log("✖  Bloqueur de pubs : " + err)
                except Exception: pass
            else:
                _save_cfg(app, on=True, updated=time.time(), count=n)
                try: app._log(f"🛡  Bloqueur de pubs actif : {n} adresses bloquées.")
                except Exception: pass
            _refresh_ui(err)
            if on_done: on_done(err)
        app.after(0, done)
    threading.Thread(target=work, daemon=True).start()


def disable(app):
    if _st["busy"]:
        return
    try:
        _write_hosts(_strip_block(_read_hosts()))
        _save_cfg(app, on=False)
        try: app._log("🛡  Bloqueur de pubs désactivé.")
        except Exception: pass
        _refresh_ui()
    except PermissionError:
        _refresh_ui("PC Tool doit être lancé en administrateur.")
    except Exception as e:
        _refresh_ui(f"Échec : {e}")


def _is_active():
    try:
        return BEGIN in _read_hosts()
    except Exception:
        return False


# ── Plugin ─────────────────────────────────────────────────────────────
def on_load(app):
    def check():
        c = _cfg(app)
        if c["on"] and time.time() - c.get("updated", 0) > REFRESH_DAYS * 86400:
            enable(app)                     # rafraîchit la liste une fois par semaine
        _st["job"] = app.after(6 * 3600 * 1000, check)
    _st["job"] = app.after(30_000, check)


def on_unload(app):
    if _st["job"]:
        try: app.after_cancel(_st["job"])
        except Exception: pass
    _st["job"] = None
    _st["ui"] = None
    # Les blocages restent en place : on ne touche pas au fichier hosts en silence.


def _refresh_ui(err=None):
    ui = _st.get("ui")
    if ui:
        try: ui(err)
        except Exception: pass


def build(app, page):
    ctk.CTkLabel(page, text="🛡  Bloqueur de pubs & pisteurs", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Bloque les publicités, les pisteurs et les sites dangereux pour tout le PC : "
                 "navigateurs, applications et jeux. Rien à installer dans le navigateur.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=860, justify="left").pack(anchor="w", padx=16)

    card = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    card.pack(fill="x", padx=16, pady=12)
    top = ctk.CTkFrame(card, fg_color="transparent")
    top.pack(fill="x", padx=16, pady=(16, 4))
    state_lbl = ctk.CTkLabel(top, text="", font=("Segoe UI", 20, "bold"), text_color=app.TEXT)
    state_lbl.pack(side="left")
    sw_var = ctk.BooleanVar(value=False)
    sw = ctk.CTkSwitch(top, text="", variable=sw_var, progress_color=GREEN, switch_width=56, switch_height=28)
    sw.pack(side="right")
    info = ctk.CTkLabel(card, text="", font=("Segoe UI", 12), text_color=app.MUTED, justify="left", wraplength=820)
    info.pack(anchor="w", padx=16)
    msg = ctk.CTkLabel(card, text="", font=("Segoe UI", 12), text_color=RED, justify="left", wraplength=820)
    msg.pack(anchor="w", padx=16, pady=(4, 0))

    lst = ctk.CTkFrame(card, fg_color="transparent")
    lst.pack(fill="x", padx=16, pady=(10, 4))
    ctk.CTkLabel(lst, text="Liste :", font=("Segoe UI", 12, "bold"), text_color=app.TEXT).pack(side="left", padx=(0, 8))
    list_var = ctk.StringVar(value=_cfg(app)["list"])
    for key, (name, desc, _u) in LISTS.items():
        ctk.CTkRadioButton(lst, text=f"{name} — {desc}", variable=list_var, value=key, fg_color=ACCENT,
                           text_color=app.TEXT, command=lambda: on_list()).pack(side="left", padx=(0, 16))
    btn_row = ctk.CTkFrame(card, fg_color="transparent")
    btn_row.pack(anchor="w", padx=16, pady=(8, 16))
    upd_btn = ctk.CTkButton(btn_row, text="🔄  Mettre à jour la liste", width=200, height=34, corner_radius=8,
                            fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                            command=lambda: enable(app))
    upd_btn.pack(side="left")

    # Liste blanche
    wcard = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    wcard.pack(fill="x", padx=16, pady=(0, 10))
    ctk.CTkLabel(wcard, text="Sites à ne jamais bloquer", font=("Segoe UI", 14, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(12, 2))
    ctk.CTkLabel(wcard, text="Si un site ou une appli ne marche plus, ajoutez son adresse ici (ex. : "
                 "exemple.com), puis cliquez sur « Mettre à jour la liste ».", font=("Segoe UI", 12),
                 text_color=app.MUTED, wraplength=820, justify="left").pack(anchor="w", padx=16)
    wrow = ctk.CTkFrame(wcard, fg_color="transparent")
    wrow.pack(fill="x", padx=16, pady=8)
    went = ctk.CTkEntry(wrow, placeholder_text="exemple.com", width=260)
    went.pack(side="left")
    wlist = ctk.CTkFrame(wcard, fg_color="transparent")
    wlist.pack(fill="x", padx=16, pady=(0, 12))

    def add_allow():
        d = went.get().strip().lower().replace("https://", "").replace("http://", "").split("/")[0]
        if not DOMAIN_RE.match(d):
            msg.configure(text="Adresse invalide.", text_color=ORANGE); return
        a = sorted(set(_cfg(app)["allow"]) | {d})
        _save_cfg(app, allow=a); went.delete(0, "end"); render_allow()

    def rm_allow(d):
        _save_cfg(app, allow=[x for x in _cfg(app)["allow"] if x != d]); render_allow()

    ctk.CTkButton(wrow, text="Ajouter", width=90, height=30, corner_radius=8, fg_color=ACCENT,
                  hover_color=ACCENT2, text_color="#ffffff", command=add_allow).pack(side="left", padx=8)

    def render_allow():
        for w in wlist.winfo_children():
            w.destroy()
        for d in _cfg(app)["allow"]:
            r = ctk.CTkFrame(wlist, fg_color=app.RAISED, corner_radius=8)
            r.pack(side="left", padx=(0, 6), pady=2)
            ctk.CTkLabel(r, text=d, font=("Segoe UI", 12), text_color=app.TEXT).pack(side="left", padx=(10, 2))
            ctk.CTkButton(r, text="✕", width=24, height=24, fg_color="transparent", hover_color=app.BORDER,
                          text_color=app.MUTED, command=lambda d=d: rm_allow(d)).pack(side="left", padx=2)

    ctk.CTkLabel(page, text="ℹ  Astuce : si votre navigateur utilise le « DNS sécurisé », certaines pubs peuvent "
                 "passer. Vous pouvez le désactiver dans ses paramètres (Confidentialité > Sécurité).",
                 font=("Segoe UI", 11), text_color=app.MUTED, wraplength=860, justify="left"
                 ).pack(anchor="w", padx=16, pady=(0, 14))

    def on_switch():
        msg.configure(text="")
        if sw_var.get():
            enable(app)
        else:
            disable(app)

    def on_list():
        _save_cfg(app, list=list_var.get())
        if _is_active():
            enable(app)

    sw.configure(command=on_switch)

    def render(err=None):
        c = _cfg(app)
        active = _is_active()
        if _st["busy"]:
            state_lbl.configure(text="⏳  Téléchargement de la liste…", text_color=app.TEXT)
            sw.configure(state="disabled"); upd_btn.configure(state="disabled")
        else:
            sw.configure(state="normal"); upd_btn.configure(state="normal" if active else "disabled")
            state_lbl.configure(text="✔  Protection active" if active else "Protection désactivée",
                                text_color=GREEN if active else app.MUTED)
        sw_var.set(active or _st["busy"])
        if active and c.get("count"):
            info.configure(text=f"{c['count']:,} adresses bloquées".replace(",", " ")
                           + " · liste mise à jour le " + time.strftime("%d/%m/%Y", time.localtime(c["updated"]))
                           + " (renouvelée chaque semaine)")
        else:
            info.configure(text="Activez l'interrupteur pour bloquer les pubs sur tout le PC.")
        if err:
            msg.configure(text="✖  " + err, text_color=RED)
        elif not _is_admin() and os.name == "nt":
            msg.configure(text="⚠  Lancez PC Tool en administrateur pour pouvoir activer le bloqueur.",
                          text_color=ORANGE)

    _st["ui"] = render
    render()
    render_allow()
