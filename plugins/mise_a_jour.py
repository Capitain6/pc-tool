"""Plugin : Mise à jour automatique — vérifie les nouvelles versions de PC Tool sur
GitHub, télécharge le nouveau timop.exe et le remplace en un clic. Met aussi à jour
les plugins installés depuis le magasin."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import customtkinter as ctk

PLUGIN = {
    "name": "Mises à jour",
    "icon": "Téléchargeur",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Maintenance",
    "description": "Garde PC Tool et ses plugins à jour tout seul, depuis GitHub.",
}

REPO = "Capitain6/pc-tool"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
UPDATE_DIR = os.path.join(APP_DIR, "update")
CHECK_EVERY_MS = 6 * 3600 * 1000          # toutes les 6 heures
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)
GREEN, ORANGE, RED, ACCENT, ACCENT2 = "#22c55e", "#f59e0b", "#ef4444", "#6366f1", "#4f46e5"

DEFAULTS = {"auto_check": True, "auto_plugins": True}

_state = {"latest": None, "release": None, "checked": None, "error": None,
          "downloading": False, "progress": 0.0, "ui": None, "job": None, "notified": None}


# ── Outils ─────────────────────────────────────────────────────────────
def _cfg(app):
    c = dict(DEFAULTS)
    c.update(app.settings.get("mise_a_jour", {}) or {})
    return c


def _save_cfg(app, **kw):
    c = _cfg(app)
    c.update(kw)
    app.settings["mise_a_jour"] = c
    try:
        sys.modules[type(app).__module__].save_settings(app.settings)
    except Exception:
        pass


def _app_version(app):
    return str(getattr(sys.modules.get(type(app).__module__), "VERSION", "0"))


def _vt(v):
    import re
    return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (0,)


def _is_exe():
    return bool(getattr(sys, "frozen", False)) and sys.executable.lower().endswith(".exe")


def _exe_asset(release):
    assets = [a for a in release.get("assets", []) if str(a.get("name", "")).lower().endswith(".exe")]
    for a in assets:                       # on préfère timop.exe s'il existe
        if a["name"].lower() == "timop.exe":
            return a
    return assets[0] if assets else None


def _ui(app, fn):
    try:
        app.after(0, fn)
    except Exception:
        pass


def _log(app, msg):
    try:
        app._log(msg)
    except Exception:
        pass


# ── Vérification ───────────────────────────────────────────────────────
def check(app, manual=False):
    def work():
        try:
            req = urllib.request.Request(API_LATEST, headers={"User-Agent": "PCTool-Update",
                                                              "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                rel = json.loads(r.read().decode("utf-8"))
            _state.update(release=rel, latest=str(rel.get("tag_name", "")).lstrip("vV"),
                          checked=time.time(), error=None)
        except Exception as e:
            code = getattr(e, "code", None)
            _state.update(error=("Aucune version publiée pour l'instant." if code == 404 else
                                 "Impossible de joindre GitHub. Vérifiez votre connexion."),
                          checked=time.time())

        def done():
            newer = _state["latest"] and _vt(_state["latest"]) > _vt(_app_version(app))
            if newer and _state["notified"] != _state["latest"]:
                _state["notified"] = _state["latest"]
                try: app._notify_alert(f"🔔  PC Tool {_state['latest']} est disponible ! Ouvrez « Mises à jour ».")
                except Exception: pass
            elif manual and not newer and not _state["error"]:
                _log(app, f"✔  PC Tool est à jour (version {_app_version(app)}).")
            _refresh_ui()
        _ui(app, done)
        if _cfg(app).get("auto_plugins"):
            _update_plugins(app)
    threading.Thread(target=work, daemon=True).start()


def _update_plugins(app):
    """Installe les mises à jour des plugins (même mécanisme que le magasin)."""
    try:
        import plugin_store
        cache = os.path.join(APP_DIR, "store_cache.json")
        base = app.settings.get("store_url") or plugin_store.DEFAULT_BASE_URL
        catalog, cached = plugin_store.fetch_catalog(base, cache)
        if cached:
            return

        def go():
            installed = {p["id"]: p for p in getattr(app, "_plugins", [])}
            todo = [e for e in catalog if plugin_store.plugin_status(e, installed, _app_version(app)) == "update"
                    and installed[e["id"]].get("enabled", True)]
            app._store_catalog = catalog
            for e in todo:
                app._store_install(e, update=True)
            if todo:
                _log(app, "🔄  Mise à jour auto des plugins : " + ", ".join(e["name"] for e in todo))
        _ui(app, go)
    except Exception:
        pass


def _schedule(app):
    if _state["job"]:
        try: app.after_cancel(_state["job"])
        except Exception: pass
        _state["job"] = None
    if not _cfg(app).get("auto_check"):
        return

    def loop():
        check(app)
        _state["job"] = app.after(CHECK_EVERY_MS, loop)
    _state["job"] = app.after(15_000, loop)        # 15 s après le démarrage


# ── Installation ───────────────────────────────────────────────────────
def download_and_install(app):
    rel = _state["release"]
    asset = _exe_asset(rel or {})
    if not asset:
        _log(app, "✖  Cette version n'a pas de fichier .exe à télécharger.")
        return
    if not _is_exe():
        import webbrowser
        webbrowser.open(rel.get("html_url") or f"https://github.com/{REPO}/releases/latest")
        _log(app, "ℹ  Version de développement : la page de téléchargement a été ouverte.")
        return
    if _state["downloading"]:
        return
    _state.update(downloading=True, progress=0.0)
    _refresh_ui()

    def work():
        err = None
        new = os.path.join(UPDATE_DIR, "timop_new.exe")
        try:
            os.makedirs(UPDATE_DIR, exist_ok=True)
            req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "PCTool-Update"})
            h = hashlib.sha256()
            total, size = 0, int(asset.get("size") or 0)
            with urllib.request.urlopen(req, timeout=30) as r, open(new + ".part", "wb") as f:
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    total += len(chunk)
                    if size:
                        _state["progress"] = total / size
                        _ui(app, _refresh_progress)
            if size and total != size:
                raise IOError("téléchargement incomplet")
            digest = str(asset.get("digest") or "")
            if digest.startswith("sha256:") and digest[7:].lower() != h.hexdigest():
                raise IOError("empreinte du fichier incorrecte")
            os.replace(new + ".part", new)
        except Exception as e:
            err = str(e)

        def done():
            _state["downloading"] = False
            if err:
                _log(app, f"✖  Mise à jour : échec du téléchargement ({err}).")
                _refresh_ui()
                return
            _launch_swap(app, new)
        _ui(app, done)
    threading.Thread(target=work, daemon=True).start()


def _launch_swap(app, new_exe):
    """Écrit un petit script qui attend la fermeture de l'app, remplace l'exe et relance."""
    exe = sys.executable
    pid = os.getpid()
    bat = os.path.join(UPDATE_DIR, "appliquer_maj.bat")
    script = (
        "@echo off\r\n"
        ":attente\r\n"
        f'tasklist /FI "PID eq {pid}" 2>nul | find "{pid}" >nul && (timeout /t 1 /nobreak >nul & goto attente)\r\n'
        "set n=0\r\n"
        ":copie\r\n"
        f'move /y "{new_exe}" "{exe}" >nul 2>&1 || (set /a n+=1 & timeout /t 1 /nobreak >nul & if %n% lss 15 goto copie)\r\n'
        f'start "" "{exe}"\r\n'
        'del "%~f0"\r\n'
    )
    try:
        with open(bat, "w", encoding="mbcs" if os.name == "nt" else "utf-8") as f:
            f.write(script)
        subprocess.Popen(["cmd", "/c", bat], creationflags=NO_WINDOW | DETACHED, close_fds=True)
    except Exception as e:
        _log(app, f"✖  Mise à jour : impossible de lancer l'installation ({e}).")
        return
    _log(app, "🔄  Installation de la mise à jour… PC Tool va redémarrer.")
    app.after(800, lambda: os._exit(0))


# ── Plugin ─────────────────────────────────────────────────────────────
def on_load(app):
    _schedule(app)


def on_unload(app):
    if _state["job"]:
        try: app.after_cancel(_state["job"])
        except Exception: pass
        _state["job"] = None
    _state["ui"] = None


def _refresh_progress():
    ui = _state.get("ui")
    if ui:
        try: ui["bar"].set(_state["progress"])
        except Exception: pass


def _refresh_ui():
    ui = _state.get("ui")
    if ui:
        try: ui["render"]()
        except Exception: pass


def build(app, page):
    ctk.CTkLabel(page, text="🔄  Mises à jour", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="PC Tool vérifie tout seul s'il existe une nouvelle version et vous la propose.",
                 font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w", padx=16)

    card = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    card.pack(fill="x", padx=16, pady=12)
    title = ctk.CTkLabel(card, text="", font=("Segoe UI", 20, "bold"), text_color=app.TEXT)
    title.pack(anchor="w", padx=16, pady=(16, 2))
    sub = ctk.CTkLabel(card, text="", font=("Segoe UI", 12), text_color=app.MUTED, justify="left", wraplength=760)
    sub.pack(anchor="w", padx=16)
    notes = ctk.CTkTextbox(card, height=120, fg_color=app.RAISED, text_color=app.TEXT, corner_radius=8,
                           border_width=1, border_color=app.BORDER, font=("Segoe UI", 12))
    bar = ctk.CTkProgressBar(card, progress_color=ACCENT)
    bar.set(0)
    btns = ctk.CTkFrame(card, fg_color="transparent")
    btns.pack(anchor="w", padx=16, pady=(12, 16))
    main_btn = ctk.CTkButton(btns, text="", width=220, height=36, corner_radius=8,
                             fg_color=ACCENT, hover_color=ACCENT2, text_color="#ffffff")
    main_btn.pack(side="left")
    verify_btn = ctk.CTkButton(btns, text="Vérifier maintenant", width=160, height=36, corner_radius=8,
                  fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                  command=lambda: (sub.configure(text="Vérification…"), check(app, manual=True)))
    verify_btn.pack(side="left", padx=8)

    opts = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    opts.pack(fill="x", padx=16, pady=(0, 14))
    ctk.CTkLabel(opts, text="Réglages", font=("Segoe UI", 14, "bold"), text_color=app.TEXT
                 ).pack(anchor="w", padx=16, pady=(12, 4))
    cfg = _cfg(app)
    v_check = ctk.BooleanVar(value=cfg["auto_check"])
    v_plug = ctk.BooleanVar(value=cfg["auto_plugins"])
    ctk.CTkSwitch(opts, text="Vérifier automatiquement (au démarrage puis toutes les 6 h)", variable=v_check,
                  progress_color=ACCENT, text_color=app.TEXT,
                  command=lambda: (_save_cfg(app, auto_check=v_check.get()), _schedule(app))
                  ).pack(anchor="w", padx=16, pady=4)
    ctk.CTkSwitch(opts, text="Mettre à jour les plugins tout seul", variable=v_plug,
                  progress_color=ACCENT, text_color=app.TEXT,
                  command=lambda: _save_cfg(app, auto_plugins=v_plug.get())
                  ).pack(anchor="w", padx=16, pady=(4, 14))

    def render():
        cur = _app_version(app)
        latest = _state["latest"]
        notes.pack_forget(); bar.pack_forget()
        if _state["downloading"]:
            title.configure(text=f"Téléchargement de la version {latest}…", text_color=app.TEXT)
            sub.configure(text="Ne fermez pas PC Tool. Il redémarrera tout seul à la fin.")
            bar.pack(fill="x", padx=16, pady=(10, 0), before=btns)
            main_btn.configure(state="disabled", text="Téléchargement…")
            return
        main_btn.configure(state="normal")
        if latest and _vt(latest) > _vt(cur):
            title.configure(text=f"🎉  Version {latest} disponible", text_color=GREEN)
            sub.configure(text=f"Vous avez la version {cur}. "
                               + ("Un clic suffit : PC Tool se ferme, se met à jour et se relance."
                                  if _is_exe() else "Version de développement : le bouton ouvre la page de téléchargement."))
            body = str((_state["release"] or {}).get("body") or "").strip()
            if body:
                notes.configure(state="normal"); notes.delete("0.0", "end"); notes.insert("0.0", body)
                notes.configure(state="disabled")
                notes.pack(fill="x", padx=16, pady=(10, 0), before=btns)
            main_btn.configure(text="⬇  Mettre à jour maintenant", command=lambda: download_and_install(app))
            main_btn.pack(side="left", before=verify_btn)
        else:
            title.configure(text=f"✔  PC Tool est à jour (version {cur})", text_color=app.TEXT)
            if _state["error"]:
                sub.configure(text=_state["error"])
            elif _state["checked"]:
                sub.configure(text="Dernière vérification : " + time.strftime("%d/%m à %H:%M", time.localtime(_state["checked"])))
            else:
                sub.configure(text="Pas encore vérifié.")
            main_btn.pack_forget()

    _state["ui"] = {"render": render, "bar": bar}
    render()
