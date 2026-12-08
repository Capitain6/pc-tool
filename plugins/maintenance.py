"""Plugin : Maintenance automatique planifiée.
Crée une tâche hebdomadaire dans le Planificateur de tâches Windows qui lance
un nettoyage (fichiers temporaires + corbeille) même quand l'application est
fermée. Tâche au niveau utilisateur : aucune élévation administrateur requise."""
import os
import sys
import subprocess
import threading
import customtkinter as ctk

PLUGIN = {
    "name": "Maintenance auto",
    "icon": "Démarrage",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Maintenance",
    "description": "Nettoyage automatique chaque semaine, même quand l'app est fermée.",
}

TASK_NAME = "PCTool-Maintenance"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DAYS = [("Lundi", "MON"), ("Mardi", "TUE"), ("Mercredi", "WED"), ("Jeudi", "THU"),
        ("Vendredi", "FRI"), ("Samedi", "SAT"), ("Dimanche", "SUN")]
DAY_FR2CODE = {fr: code for fr, code in DAYS}
DAY_CODE2FR = {code: fr for fr, code in DAYS}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
MAINT_LOG = os.path.join(APP_DIR, "maintenance.log")


def maintenance_target():
    """Commande que la tâche planifiée doit exécuter (app en mode --maintenance)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --maintenance'
    pyexe = sys.executable or "python.exe"
    base = os.path.dirname(pyexe)
    pyw = os.path.join(base, "pythonw.exe")
    if os.path.exists(pyw):
        pyexe = pyw
    script = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    return f'"{pyexe}" "{script}" --maintenance'


def _run(args):
    return subprocess.run(args, capture_output=True, text=True,
                          creationflags=NO_WINDOW)


def task_exists():
    try:
        r = _run(["schtasks", "/Query", "/TN", TASK_NAME])
        return r.returncode == 0
    except Exception:
        return False


def task_info():
    """Jour/heure programmés si la tâche existe, sinon None."""
    try:
        r = _run(["schtasks", "/Query", "/TN", TASK_NAME, "/FO", "LIST", "/V"])
        if r.returncode != 0:
            return None
        day = None
        time_ = None
        for line in r.stdout.splitlines():
            low = line.lower()
            if "start time:" in low or "heure de début" in low:
                time_ = line.split(":", 1)[1].strip()[:5]
            if "days:" in low or "jours" in low:
                val = line.split(":", 1)[1].strip().upper()[:3]
                day = DAY_CODE2FR.get(val, day)
        return {"day": day, "time": time_}
    except Exception:
        return None


def create_task(day_code, hhmm):
    target = maintenance_target()
    args = ["schtasks", "/Create", "/TN", TASK_NAME, "/TR", target,
            "/SC", "WEEKLY", "/D", day_code, "/ST", hhmm, "/F"]
    return _run(args)


def delete_task():
    return _run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])


def run_now():
    """Lance immédiatement le nettoyage (même action que la tâche)."""
    try:
        subprocess.Popen(maintenance_target(), shell=True, creationflags=NO_WINDOW)
        return True
    except Exception:
        return False


def last_run_text():
    try:
        if not os.path.exists(MAINT_LOG):
            return "Jamais exécutée pour l'instant."
        with open(MAINT_LOG, "r", encoding="utf-8", errors="replace") as f:
            lines = [l.rstrip() for l in f if l.strip()]
        for l in reversed(lines):
            if "Terminé" in l:
                return "Dernière exécution — " + l.replace("===", "").strip()
        return lines[-1] if lines else "Jamais exécutée pour l'instant."
    except Exception:
        return ""


def valid_time(s):
    try:
        h, m = s.split(":")
        return 0 <= int(h) <= 23 and 0 <= int(m) <= 59 and len(m) == 2
    except Exception:
        return False


def build(app, page):
    ctk.CTkLabel(page, text="🗓  Maintenance automatique",
                 font=("Segoe UI", 18, "bold"), text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Programmez un nettoyage hebdomadaire qui s'exécute tout seul, même quand "
                 "PC Tool est fermé. Il vide les fichiers temporaires et la corbeille. "
                 "Aucune élévation administrateur n'est requise.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=900, justify="left").pack(anchor="w", padx=16)

    card = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    card.pack(fill="x", padx=16, pady=(14, 8))
    inner = ctk.CTkFrame(card, fg_color="transparent")
    inner.pack(fill="x", padx=16, pady=14)

    status_lbl = ctk.CTkLabel(inner, text="", font=("Segoe UI", 13, "bold"), text_color=app.TEXT, anchor="w")
    status_lbl.pack(anchor="w")
    last_lbl = ctk.CTkLabel(inner, text="", font=("Segoe UI", 11), text_color=app.MUTED, anchor="w")
    last_lbl.pack(anchor="w", pady=(2, 10))

    # Jour + heure
    row = ctk.CTkFrame(inner, fg_color="transparent")
    row.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(row, text="Chaque", font=("Segoe UI", 12), text_color=app.TEXT).pack(side="left", padx=(0, 8))
    day_menu = ctk.CTkOptionMenu(row, values=[fr for fr, _ in DAYS], width=130,
                                 fg_color=app.RAISED, button_color=app.RAISED,
                                 button_hover_color=app.BORDER, text_color=app.TEXT)
    day_menu.set("Lundi")
    day_menu.pack(side="left", padx=(0, 10))
    ctk.CTkLabel(row, text="à", font=("Segoe UI", 12), text_color=app.TEXT).pack(side="left", padx=(0, 8))
    time_entry = ctk.CTkEntry(row, width=80, fg_color=app.RAISED, text_color=app.TEXT,
                              border_color=app.BORDER)
    time_entry.insert(0, "18:00")
    time_entry.pack(side="left")
    ctk.CTkLabel(row, text="(HH:MM)", font=("Segoe UI", 11), text_color=app.MUTED).pack(side="left", padx=(8, 0))

    # Boutons
    btns = ctk.CTkFrame(inner, fg_color="transparent")
    btns.pack(fill="x")

    def refresh():
        info = task_info()
        if info:
            status_lbl.configure(text=f"✅  Activée — chaque {info.get('day') or '?'} à {info.get('time') or '?'}",
                                 text_color="#22c55e")
            if info.get("day"):
                day_menu.set(info["day"])
            if info.get("time") and valid_time(info["time"]):
                time_entry.delete(0, "end"); time_entry.insert(0, info["time"])
        else:
            status_lbl.configure(text="⚪  Désactivée — aucun nettoyage automatique programmé.",
                                 text_color=app.MUTED)
        last_lbl.configure(text=last_run_text())
        _sync_buttons(bool(info))

    def do_enable():
        hhmm = time_entry.get().strip()
        if not valid_time(hhmm):
            status_lbl.configure(text="⚠  Heure invalide (format HH:MM, ex. 18:30).", text_color="#f59e0b")
            return
        code = DAY_FR2CODE.get(day_menu.get(), "MON")
        status_lbl.configure(text="⏳  Création de la tâche…", text_color=app.TEXT)

        def t():
            r = create_task(code, hhmm)
            ok = (r.returncode == 0)
            msg = "" if ok else (r.stderr or r.stdout or "").strip()[:200]
            def done():
                if ok:
                    app._log(f"🗓  Maintenance auto activée : chaque {day_menu.get()} à {hhmm}.")
                else:
                    app._log(f"⚠  Impossible de créer la tâche planifiée : {msg}")
                refresh()
            app.after(0, done)
        threading.Thread(target=t, daemon=True).start()

    def do_disable():
        def t():
            delete_task()
            app.after(0, lambda: (app._log("🗓  Maintenance auto désactivée."), refresh()))
        threading.Thread(target=t, daemon=True).start()

    def do_run_now():
        if run_now():
            app._log("🧹  Nettoyage de maintenance lancé. Résultat dans quelques secondes (journal).")
            app.after(4000, refresh)

    enable_btn = ctk.CTkButton(btns, text="✅  Activer / mettre à jour", command=do_enable,
                               fg_color="#6366f1", hover_color="#4f46e5", text_color="#ffffff",
                               corner_radius=8, height=34, width=200)
    enable_btn.pack(side="left", padx=(0, 8))
    disable_btn = ctk.CTkButton(btns, text="🗑  Désactiver", command=do_disable,
                                fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                                corner_radius=8, height=34, width=130, border_width=1, border_color=app.BORDER)
    disable_btn.pack(side="left", padx=(0, 8))
    ctk.CTkButton(btns, text="🧹  Lancer maintenant", command=do_run_now,
                  fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                  corner_radius=8, height=34, width=170, border_width=1, border_color=app.BORDER).pack(side="left")

    def _sync_buttons(active):
        try:
            disable_btn.configure(state="normal" if active else "disabled")
        except Exception:
            pass

    note = ctk.CTkFrame(page, fg_color="transparent")
    note.pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkLabel(note, text="ℹ  La tâche s'exécute sous votre session Windows. Le nettoyage ne touche que "
                 "les fichiers temporaires et la corbeille — rien de personnel.",
                 font=("Segoe UI", 11), text_color=app.MUTED, wraplength=900, justify="left").pack(anchor="w")

    refresh()
