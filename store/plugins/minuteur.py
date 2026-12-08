"""Plugin du magasin : Minuteur d'extinction — éteint ou redémarre le PC après un délai
choisi (pratique pour un téléchargement ou un film qui se termine)."""
import subprocess
import time
import customtkinter as ctk

PLUGIN = {
    "name": "Minuteur",
    "icon": "Démarrage",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Outils",
    "description": "Éteint ou redémarre le PC automatiquement après le délai de votre choix.",
}

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
PRESETS = [("15 min", 15), ("30 min", 30), ("1 h", 60), ("2 h", 120)]
ACTIONS = {"Éteindre": "/s", "Redémarrer": "/r"}
ACCENT, ACCENT2 = "#6366f1", "#4f46e5"


def _run(args):
    try:
        r = subprocess.run(["shutdown"] + args, capture_output=True, text=True,
                           creationflags=NO_WINDOW, timeout=10)
        return r.returncode == 0, (r.stderr or r.stdout or "").strip()
    except Exception as e:
        return False, str(e)


def build(app, page):
    state = {"end": None, "action": None, "job": None}

    ctk.CTkLabel(page, text="⏲  Minuteur d'extinction", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Choisissez quoi faire et dans combien de temps. "
                 "Vous pouvez annuler à tout moment.", font=("Segoe UI", 12),
                 text_color=app.MUTED).pack(anchor="w", padx=16)

    card = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1,
                        border_color=app.BORDER)
    card.pack(fill="x", padx=16, pady=12)

    action = ctk.StringVar(value="Éteindre")
    ctk.CTkSegmentedButton(card, values=list(ACTIONS), variable=action,
                           selected_color=ACCENT, selected_hover_color=ACCENT2
                           ).pack(anchor="w", padx=16, pady=(16, 10))

    row = ctk.CTkFrame(card, fg_color="transparent")
    row.pack(fill="x", padx=16)
    custom = ctk.CTkEntry(row, width=90, placeholder_text="minutes")

    countdown = ctk.CTkLabel(card, text="Aucun minuteur en cours.", font=("Segoe UI", 22, "bold"),
                             text_color=app.MUTED)
    status = ctk.CTkLabel(card, text="", font=("Segoe UI", 12), text_color=app.MUTED)

    def tick():
        if state["end"] is None:
            return
        left = max(0, int(state["end"] - time.time()))
        h, rem = divmod(left, 3600)
        m, s = divmod(rem, 60)
        txt = f"{h} h {m:02d} min {s:02d} s" if h else f"{m} min {s:02d} s"
        countdown.configure(text=f"{state['action']} dans {txt}", text_color=app.TEXT)
        state["job"] = app.after(1000, tick)

    def start(minutes):
        try:
            minutes = int(minutes)
        except (TypeError, ValueError):
            status.configure(text="Entrez un nombre de minutes.", text_color="#f59e0b")
            return
        if not 1 <= minutes <= 1440:
            status.configure(text="Choisissez entre 1 minute et 24 heures.", text_color="#f59e0b")
            return
        _run(["/a"])                                   # annule un minuteur précédent
        ok, err = _run([ACTIONS[action.get()], "/t", str(minutes * 60)])
        if not ok:
            status.configure(text=f"✖  Impossible de programmer : {err}", text_color="#ef4444")
            return
        state.update(end=time.time() + minutes * 60, action=action.get())
        status.configure(text="✔  Programmé. Pensez à enregistrer votre travail.",
                         text_color="#22c55e")
        try: app._log(f"⏲  {action.get()} programmé dans {minutes} min.")
        except Exception: pass
        if state["job"]:
            app.after_cancel(state["job"])
        tick()

    def cancel():
        _run(["/a"])
        if state["job"]:
            app.after_cancel(state["job"])
        state.update(end=None, action=None, job=None)
        countdown.configure(text="Aucun minuteur en cours.", text_color=app.MUTED)
        status.configure(text="Minuteur annulé.", text_color=app.MUTED)
        try: app._log("⏲  Minuteur d'extinction annulé.")
        except Exception: pass

    for label, mins in PRESETS:
        ctk.CTkButton(row, text=label, width=80, height=34, corner_radius=8,
                      fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                      command=lambda m=mins: start(m)).pack(side="left", padx=(0, 6))
    custom.pack(side="left", padx=(12, 6))
    ctk.CTkButton(row, text="Lancer", width=80, height=34, corner_radius=8,
                  fg_color=ACCENT, hover_color=ACCENT2, text_color="#ffffff",
                  command=lambda: start(custom.get())).pack(side="left")

    countdown.pack(anchor="w", padx=16, pady=(18, 4))
    status.pack(anchor="w", padx=16)
    ctk.CTkButton(card, text="Annuler le minuteur", width=180, height=34, corner_radius=8,
                  fg_color="#b91c1c", hover_color="#ef4444", text_color="#ffffff",
                  command=cancel).pack(anchor="w", padx=16, pady=(10, 16))
