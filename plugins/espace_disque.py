"""Plugin : Analyseur d'espace disque — montre ce qui occupe le disque
(dossiers et fichiers les plus volumineux), avec navigation par niveau.
Le calcul des tailles se fait en arrière-plan (annulable)."""
import os
import string
import shutil
import threading
import subprocess
import customtkinter as ctk

PLUGIN = {
    "name": "Espace disque",
    "icon": "Disques",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Maintenance",
    "description": "Voir ce qui prend de la place sur le disque (dossiers et fichiers les plus gros).",
}

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def human(n):
    n = float(n)
    for u in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or u == "To":
            return (f"{n:.0f} {u}" if u == "o" else f"{n:.1f} {u}")
        n /= 1024
    return f"{n:.1f} To"


def dir_size(path, cancel):
    """Taille récursive d'un dossier (octets), en ignorant les erreurs d'accès."""
    total = 0
    try:
        for root, dirs, files in os.walk(path, onerror=lambda e: None):
            if cancel.is_set():
                return total
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except Exception:
                    pass
    except Exception:
        pass
    return total


def build(app, page):
    ctk.CTkLabel(page, text="💽  Analyseur d'espace disque",
                 font=("Segoe UI", 18, "bold"), text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Repérez ce qui occupe le plus de place, puis entrez dans un dossier pour "
                 "descendre niveau par niveau. Le calcul tourne en arrière-plan — vous pouvez l'annuler.",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=900, justify="left").pack(anchor="w", padx=16)

    state = {"path": None, "cancel": None, "rows": [], "last_ui": 0.0}

    # ── Barre de lecteurs ────────────────────────────────────
    bar = ctk.CTkFrame(page, fg_color="transparent")
    bar.pack(fill="x", padx=16, pady=(10, 4))
    drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    for drv in drives:
        ctk.CTkButton(bar, text=f"💽 {drv}", width=64, height=30, corner_radius=8,
                      fg_color=app.RAISED, hover_color=app.CARD, text_color=app.TEXT,
                      border_width=1, border_color=app.BORDER,
                      command=lambda d=drv: scan(d)).pack(side="left", padx=(0, 6))
    ctk.CTkButton(bar, text="🏠 Mon dossier", width=120, height=30, corner_radius=8,
                  fg_color=app.RAISED, hover_color=app.CARD, text_color=app.TEXT,
                  border_width=1, border_color=app.BORDER,
                  command=lambda: scan(os.path.expanduser("~"))).pack(side="left", padx=(0, 6))

    # ── Barre de navigation (remonter + chemin + jauge disque) ─
    nav = ctk.CTkFrame(page, fg_color="transparent")
    nav.pack(fill="x", padx=16, pady=(2, 2))
    up_btn = ctk.CTkButton(nav, text="⬆  Remonter", width=110, height=30, corner_radius=8,
                           fg_color=app.RAISED, hover_color=app.CARD, text_color=app.TEXT,
                           border_width=1, border_color=app.BORDER, command=lambda: go_up())
    up_btn.pack(side="left", padx=(0, 8))
    path_lbl = ctk.CTkLabel(nav, text="Choisissez un lecteur ou un dossier ci-dessus.",
                            font=("Segoe UI", 12, "bold"), text_color=app.TEXT, anchor="w")
    path_lbl.pack(side="left", fill="x", expand=True)
    cancel_btn = ctk.CTkButton(nav, text="⏹  Annuler", width=100, height=30, corner_radius=8,
                               fg_color="#ef4444", hover_color="#dc2626", text_color="#ffffff",
                               command=lambda: cancel_scan())
    cancel_btn.pack(side="right")

    disk_lbl = ctk.CTkLabel(page, text="", font=("Segoe UI", 11), text_color=app.MUTED, anchor="w")
    disk_lbl.pack(anchor="w", padx=16, pady=(0, 2))

    status = ctk.CTkLabel(page, text="", font=("Segoe UI", 12), text_color=app.MUTED, anchor="w")
    status.pack(anchor="w", padx=16, pady=(2, 2))

    # ── Zone de résultats ────────────────────────────────────
    results = ctk.CTkScrollableFrame(page, fg_color=app.BG, height=420)
    results.pack(fill="both", expand=True, padx=12, pady=(4, 12))

    def set_cancel_visible(on):
        try:
            if on: cancel_btn.pack(side="right")
            else: cancel_btn.pack_forget()
        except Exception:
            pass

    def cancel_scan():
        if state["cancel"]:
            state["cancel"].set()
        status.configure(text="⏹  Analyse annulée.")
        set_cancel_visible(False)

    def go_up():
        p = state["path"]
        if not p:
            return
        parent = os.path.dirname(p.rstrip("\\/"))
        if parent and parent != p and os.path.exists(parent):
            scan(parent)

    def open_in_explorer(p):
        try:
            subprocess.Popen(["explorer", os.path.normpath(p)], creationflags=NO_WINDOW)
        except Exception as e:
            app._log_exc("ouvrir dossier", e)

    def clear_rows():
        for w in results.winfo_children():
            w.destroy()
        state["rows"] = []

    def disk_info(path):
        try:
            drive = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
            u = shutil.disk_usage(drive)
            pct = u.used / u.total * 100 if u.total else 0
            disk_lbl.configure(text=f"Lecteur {drive} — {human(u.used)} utilisés sur {human(u.total)} "
                                    f"({pct:.0f} %) · {human(u.free)} libres")
        except Exception:
            disk_lbl.configure(text="")

    def render(items, total, done):
        """items = liste (name, path, is_dir, size) déjà triée desc."""
        clear_rows()
        maxs = items[0][3] if items else 1
        maxs = max(maxs, 1)
        shown = items[:60]
        for name, p, is_dir, size in shown:
            row = ctk.CTkFrame(results, fg_color=app.CARD, corner_radius=8)
            row.pack(fill="x", pady=2)
            inner = ctk.CTkFrame(row, fg_color="transparent")
            inner.pack(fill="x", padx=12, pady=7)

            top = ctk.CTkFrame(inner, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(top, text=("📁" if is_dir else "📄"), font=("Segoe UI", 14),
                         width=26).pack(side="left")
            nm = ctk.CTkLabel(top, text=name, font=("Segoe UI", 13, "bold"),
                              text_color=app.TEXT, anchor="w")
            nm.pack(side="left", fill="x", expand=True)
            pctxt = (size / total * 100) if total else 0
            ctk.CTkLabel(top, text=f"{human(size)}   ·   {pctxt:.0f} %",
                         font=("Segoe UI", 12, "bold"), text_color=app.TEXT).pack(side="right")

            prog = ctk.CTkProgressBar(inner, height=6, corner_radius=3,
                                      progress_color=("#6366f1" if is_dir else "#22c55e"),
                                      fg_color=app.BORDER)
            prog.set(size / maxs)
            prog.pack(fill="x", pady=(5, 0))

            btns = ctk.CTkFrame(inner, fg_color="transparent")
            btns.pack(fill="x", pady=(5, 0))
            if is_dir:
                ctk.CTkButton(btns, text="➜  Entrer", width=90, height=26, corner_radius=6,
                              fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                              font=("Segoe UI", 11), command=lambda pp=p: scan(pp)).pack(side="left", padx=(0, 6))
            ctk.CTkButton(btns, text="📂  Ouvrir", width=90, height=26, corner_radius=6,
                          fg_color=app.RAISED, hover_color=app.BORDER, text_color=app.TEXT,
                          font=("Segoe UI", 11), command=lambda pp=p: open_in_explorer(pp)).pack(side="left")

        tail = len(items) - len(shown)
        head = "✔  Analyse terminée" if done else "… analyse en cours"
        extra = f" · {tail} autre(s) élément(s) plus petits non affichés" if tail > 0 else ""
        status.configure(text=f"{head} — {len(items)} éléments · {human(total)} au total{extra}")

    def scan(path):
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            status.configure(text="⚠  Dossier introuvable.")
            return
        # annule le scan précédent
        if state["cancel"]:
            state["cancel"].set()
        ev = threading.Event()
        state["cancel"] = ev
        state["path"] = path
        path_lbl.configure(text=path)
        disk_info(path)
        clear_rows()
        status.configure(text="⏳  Lecture du contenu…")
        set_cancel_visible(True)

        def work():
            try:
                base = []
                with os.scandir(path) as it:
                    for e in it:
                        if ev.is_set():
                            return
                        try:
                            if e.is_file(follow_symlinks=False):
                                base.append([e.name, e.path, False, e.stat(follow_symlinks=False).st_size])
                            elif e.is_dir(follow_symlinks=False):
                                base.append([e.name, e.path, True, 0])
                        except Exception:
                            pass
                dirs = [b for b in base if b[2]]
                ndirs = len(dirs)
                for i, b in enumerate(dirs, 1):
                    if ev.is_set():
                        break
                    b[3] = dir_size(b[1], ev)
                    import time as _t
                    now = _t.time()
                    if now - state["last_ui"] > 0.5 or i == ndirs:
                        state["last_ui"] = now
                        snapshot = sorted(base, key=lambda x: x[3], reverse=True)
                        total = sum(x[3] for x in base)
                        app.after(0, lambda s=[tuple(x) for x in snapshot], t=total, i=i:
                                  (render(s, t, False),
                                   status.configure(text=f"⏳  Analyse… {i}/{ndirs} dossiers")))
                if ev.is_set():
                    return
                final = sorted(base, key=lambda x: x[3], reverse=True)
                total = sum(x[3] for x in base)
                app.after(0, lambda: (render([tuple(x) for x in final], total, True),
                                      set_cancel_visible(False)))
            except Exception as e:
                app.after(0, lambda: (status.configure(text="⚠  Erreur pendant l'analyse."),
                                      app._log_exc("espace disque scan", e),
                                      set_cancel_visible(False)))

        threading.Thread(target=work, daemon=True).start()

    set_cancel_visible(False)
