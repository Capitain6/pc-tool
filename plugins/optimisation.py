"""Plugin : Optimisation Windows façon Winhance — tweaks réversibles + debloat.
Chaque switch lit l'état réel et applique/annule le réglage."""
import winreg
import subprocess
import threading
import customtkinter as ctk

PLUGIN = {"name": "Optimisation", "icon": "Performance", "group": "PLUGINS"}

HKCU = winreg.HKEY_CURRENT_USER
HKLM = winreg.HKEY_LOCAL_MACHINE
ADV  = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
CDM  = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
DARK = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


# ── Registre ─────────────────────────────────────────────────
def _read(hive, path, value):
    try:
        k = winreg.OpenKey(hive, path)
        v, _ = winreg.QueryValueEx(k, value)
        winreg.CloseKey(k)
        return v
    except Exception:
        return None

def _write(hive, path, value, data):
    k = winreg.CreateKey(hive, path)
    winreg.SetValueEx(k, value, 0, winreg.REG_DWORD, int(data))
    winreg.CloseKey(k)


# ── Tweaks spéciaux ──────────────────────────────────────────
CLSID = "{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
CLSID_MENU = rf"Software\Classes\CLSID\{CLSID}\InprocServer32"

def _menu_read():
    try:
        winreg.CloseKey(winreg.OpenKey(HKCU, CLSID_MENU)); return True
    except Exception:
        return False

def _menu_apply(enable):
    if enable:
        k = winreg.CreateKey(HKCU, CLSID_MENU)
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, ""); winreg.CloseKey(k)
    else:
        try:
            winreg.DeleteKey(HKCU, CLSID_MENU)
            winreg.DeleteKey(HKCU, rf"Software\Classes\CLSID\{CLSID}")
        except Exception:
            pass

def _dark_read():  return _read(HKCU, DARK, "AppsUseLightTheme") == 0
def _dark_apply(enable):
    _write(HKCU, DARK, "AppsUseLightTheme", 0 if enable else 1)
    _write(HKCU, DARK, "SystemUsesLightTheme", 0 if enable else 1)


# (section, nom, desc, hive, path, value, on, off, besoin_explorer)
TWEAKS = [
    ("🕶  Confidentialité", "ID de publicité", "Empêche le pistage publicitaire personnalisé.",
     HKCU, r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", 0, 1, False),
    ("🕶  Confidentialité", "Contenu suggéré", "Coupe les suggestions/pubs dans le menu Démarrer et les paramètres.",
     HKCU, CDM, "SystemPaneSuggestionsEnabled", 0, 1, False),
    ("🕶  Confidentialité", "Copilot", "Désactive Windows Copilot.",
     HKCU, r"Software\Policies\Microsoft\Windows\WindowsCopilot", "TurnOffWindowsCopilot", 1, 0, False),
    ("🕶  Confidentialité", "Recall (capture IA)", "Désactive l'analyse des captures Recall.",
     HKCU, r"Software\Policies\Microsoft\Windows\WindowsAI", "DisableAIDataAnalysis", 1, 0, False),
    ("🕶  Confidentialité", "Suggestions Bing (recherche)", "Retire les résultats web Bing de la recherche.",
     HKCU, r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 1, 0, True),
    ("🕶  Confidentialité", "Pubs écran de verrouillage", "Coupe pubs/suggestions sur l'écran de verrouillage.",
     HKCU, CDM, "RotatingLockScreenOverlayEnabled", 0, 1, False),
    ("🕶  Confidentialité", "Conseils Windows", "Coupe les notifications de conseils/astuces.",
     HKCU, CDM, "SubscribedContent-338389Enabled", 0, 1, False),
    ("🕶  Confidentialité", "Télémétrie Windows", "Réduit au minimum la collecte de données.",
     HKLM, r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", 0, 1, False),
    ("🕶  Confidentialité", "Historique d'activité", "Désactive la publication de l'historique d'activité.",
     HKLM, r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", 0, 1, False),

    ("🎨  Interface", "Barre des tâches à gauche", "Aligne les icônes à gauche (style Windows 10).",
     HKCU, ADV, "TaskbarAl", 0, 1, True),
    ("🎨  Interface", "Masquer les Widgets", "Retire le bouton Widgets de la barre des tâches.",
     HKCU, ADV, "TaskbarDa", 0, 1, True),
    ("🎨  Interface", "Masquer la Vue des tâches", "Retire le bouton Vue des tâches.",
     HKCU, ADV, "ShowTaskViewButton", 0, 1, True),
    ("🎨  Interface", "Masquer le bouton Copilot", "Retire l'icône Copilot de la barre des tâches.",
     HKCU, ADV, "ShowCopilotButton", 0, 1, True),
    ("🎨  Interface", "Effets de transparence", "Désactive la transparence (un peu plus de perfs).",
     HKCU, DARK, "EnableTransparency", 0, 1, False),

    ("🚀  Performance", "Apps en arrière-plan", "Empêche les apps du Store de tourner en fond.",
     HKCU, r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", "GlobalUserDisabled", 1, 0, False),
    ("🚀  Performance", "Effets visuels réduits", "Priorité aux performances (anime moins Windows).",
     HKCU, r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects", "VisualFXSetting", 2, 0, False),
    ("🚀  Performance", "Démarrage rapide", "Désactive le fast startup (démarrages plus fiables).",
     HKLM, r"SYSTEM\CurrentControlSet\Control\Session Manager\Power", "HiberbootEnabled", 0, 1, False),
]

SPECIAL = [
    ("🎨  Interface", "Mode sombre", "Thème sombre pour Windows et les apps.", _dark_read, _dark_apply, False),
    ("🎨  Interface", "Menu clic-droit classique", "Restaure le menu contextuel complet de Windows 10.",
     _menu_read, _menu_apply, True),
]

# Preset recommandé (sûr) : noms des tweaks à activer d'un coup
PRESET = {"ID de publicité", "Contenu suggéré", "Copilot", "Recall (capture IA)",
          "Suggestions Bing (recherche)", "Pubs écran de verrouillage", "Conseils Windows",
          "Apps en arrière-plan", "Effets visuels réduits"}

# Apps Windows supprimables (nom affiché, motif Appx)
DEBLOAT_APPS = [
    ("Xbox Game Bar", "Microsoft.XboxGamingOverlay"),
    ("Xbox (app)", "Microsoft.GamingApp"),
    ("Teams (perso)", "MicrosoftTeams"),
    ("Clipchamp", "Clipchamp.Clipchamp"),
    ("Candy Crush", "king.com.CandyCrushSaga"),
    ("Solitaire Collection", "Microsoft.MicrosoftSolitaireCollection"),
    ("Météo", "Microsoft.BingWeather"),
    ("Actualités", "Microsoft.BingNews"),
    ("Cortana", "Microsoft.549981C3F5F10"),
    ("Mobile connecté", "Microsoft.YourPhone"),
    ("Hub de commentaires", "Microsoft.WindowsFeedbackHub"),
    ("Cartes", "Microsoft.WindowsMaps"),
    ("To Do", "Microsoft.Todos"),
    ("Office (hub)", "Microsoft.MicrosoftOfficeHub"),
]


def build(app, page):
    ctk.CTkLabel(page, text="⚡  Optimisation Windows",
                 font=("Segoe UI", 18, "bold"), text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Tweaks réversibles (style Winhance). Chaque interrupteur lit l'état réel ; "
                 "rebascule-le pour revenir en arrière. Les réglages d'interface demandent un redémarrage "
                 "de l'explorateur.", font=("Segoe UI", 12), text_color=app.MUTED,
                 wraplength=900, justify="left").pack(anchor="w", padx=16)

    def restart_explorer():
        try:
            subprocess.Popen("taskkill /f /im explorer.exe & start explorer.exe", shell=True)
            app._log("🔄  Explorateur redémarré.")
        except Exception as e:
            app._log_exc("restart explorer", e)

    preset_fns = []

    def apply_preset():
        n = 0
        for f in preset_fns:
            try: f(); n += 1
            except Exception: pass
        app._log(f"⭐  Preset recommandé appliqué ({n} réglages). Redémarre l'explorateur si besoin.")

    bar = ctk.CTkFrame(page, fg_color="transparent"); bar.pack(fill="x", padx=16, pady=(8, 4))
    ctk.CTkButton(bar, text="⭐  Appliquer le preset recommandé", command=apply_preset,
                  fg_color="#22c55e", hover_color="#16a34a", text_color="#ffffff",
                  corner_radius=8, height=34, width=260).pack(side="left", padx=(0, 8))
    ctk.CTkButton(bar, text="🔄  Redémarrer l'explorateur", command=restart_explorer,
                  fg_color="#6366f1", hover_color="#4f46e5", text_color="#ffffff",
                  corner_radius=8, height=34, width=230).pack(side="left")

    def make_row(parent, title, desc, is_on, on_toggle, admin=False):
        card = ctk.CTkFrame(parent, fg_color=app.RAISED, corner_radius=8); card.pack(fill="x", pady=3)
        ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(fill="x", padx=12, pady=8)
        txt = ctk.CTkFrame(ci, fg_color="transparent"); txt.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(txt, text=title + ("   🛡admin" if admin else ""), font=("Segoe UI", 13, "bold"),
                     text_color=app.TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(txt, text=desc, font=("Segoe UI", 11), text_color=app.MUTED, anchor="w",
                     wraplength=720, justify="left").pack(anchor="w")
        var = ctk.BooleanVar(value=bool(is_on()))
        ctk.CTkSwitch(ci, text="", variable=var, width=48, fg_color=app.BORDER,
                      progress_color="#22c55e", button_color=app.TEXT,
                      command=lambda: on_toggle(var)).pack(side="right", padx=(10, 0))
        return var

    sections = {}
    for tw in TWEAKS:   sections.setdefault(tw[0], []).append(("reg", tw))
    for sp in SPECIAL:  sections.setdefault(sp[0], []).append(("special", sp))

    for section, items in sections.items():
        ctk.CTkLabel(page, text=section, font=("Segoe UI", 14, "bold"),
                     text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
        for kind, data in items:
            if kind == "reg":
                _, name, desc, hive, path, value, on, off, nexp = data
                def is_on(hive=hive, path=path, value=value, on=on): return _read(hive, path, value) == on
                def toggle(var, hive=hive, path=path, value=value, on=on, off=off, name=name):
                    try:
                        _write(hive, path, value, on if var.get() else off)
                        app._log(f"⚡  {name} : {'activé' if var.get() else 'rétabli'}")
                    except PermissionError:
                        var.set(not var.get()); app._log("✖  Accès refusé — lancez en administrateur.")
                    except Exception as e:
                        var.set(not var.get()); app._log_exc(f"tweak {name}", e)
                v = make_row(page, name, desc, is_on, toggle, hive == HKLM)
            else:
                _, name, desc, rfn, afn, nexp = data
                def toggle(var, afn=afn, name=name):
                    try:
                        afn(var.get()); app._log(f"⚡  {name} : {'activé' if var.get() else 'rétabli'}")
                    except Exception as e:
                        var.set(not var.get()); app._log_exc(f"tweak {name}", e)
                v = make_row(page, name, desc, rfn, toggle, False)
            if name in PRESET:
                preset_fns.append(lambda v=v, toggle=toggle: (v.set(True), toggle(v)))

    # ── Debloat ──────────────────────────────────────────────
    ctk.CTkLabel(page, text="🗑  Debloat — apps Windows", font=("Segoe UI", 14, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(16, 2))
    ctk.CTkLabel(page, text="Coche les apps à supprimer (réinstallables via le Store).",
                 font=("Segoe UI", 11), text_color=app.MUTED).pack(anchor="w", padx=16)

    deb_frame = ctk.CTkFrame(page, fg_color=app.RAISED, corner_radius=8)
    deb_frame.pack(fill="x", padx=16, pady=6)
    deb_vars = {}
    grid = ctk.CTkFrame(deb_frame, fg_color="transparent"); grid.pack(fill="x", padx=12, pady=10)
    grid.grid_columnconfigure((0, 1), weight=1)
    for i, (disp, pkg) in enumerate(DEBLOAT_APPS):
        var = ctk.BooleanVar(value=False); deb_vars[pkg] = (var, disp)
        cb = ctk.CTkCheckBox(grid, text=disp, variable=var, font=("Segoe UI", 12),
                             text_color=app.MUTED, fg_color="#ef4444", hover_color="#b91c1c",
                             border_color=app.BORDER)
        cb.grid(row=i // 2, column=i % 2, sticky="w", padx=6, pady=3)
        cb._pkg = pkg; deb_vars[pkg] = (var, disp, cb)

    def detect_installed():
        def task():
            try:
                out = app._ps_run("Get-AppxPackage | Select-Object -ExpandProperty Name", timeout=30).lower()
            except Exception:
                out = ""
            def upd():
                for pkg, (var, disp, cb) in deb_vars.items():
                    present = pkg.lower() in out
                    cb.configure(text=disp + ("" if present else "  (absent)"),
                                 text_color=app.TEXT if present else app.MUTED,
                                 state="normal" if present else "disabled")
            app.after(0, upd)
        threading.Thread(target=task, daemon=True).start()

    def remove_selected():
        picks = [(pkg, disp) for pkg, (var, disp, cb) in deb_vars.items() if var.get()]
        if not picks:
            app._log("✖  Aucune app sélectionnée."); return
        if not app._confirm(f"Supprimer {len(picks)} app(s) Windows ?\n" +
                            "\n".join(f"• {d}" for _, d in picks) +
                            "\n\n(Réinstallables depuis le Microsoft Store.)"):
            return
        def task():
            for pkg, disp in picks:
                try:
                    app._ps_run(f"Get-AppxPackage -Name '{pkg}*' | Remove-AppxPackage", timeout=60)
                    app.after(0, lambda d=disp: app._log(f"🗑  Supprimé : {d}"))
                except Exception as e:
                    app.after(0, lambda d=disp, e=e: app._log(f"✖  {d} : {e}"))
            app.after(0, lambda: (app._log("✔  Debloat terminé.\n"), detect_installed()))
        threading.Thread(target=task, daemon=True).start()

    db = ctk.CTkFrame(page, fg_color="transparent"); db.pack(fill="x", padx=16, pady=(0, 16))
    ctk.CTkButton(db, text="🔄  Détecter les apps installées", command=detect_installed,
                  fg_color=app.RAISED, hover_color=app.CARD, text_color=app.TEXT, corner_radius=8,
                  height=32, width=230, border_width=1, border_color=app.BORDER).pack(side="left", padx=(0, 8))
    ctk.CTkButton(db, text="🗑  Supprimer la sélection", command=remove_selected,
                  fg_color="#ef4444", hover_color="#b91c1c", text_color="#ffffff",
                  corner_radius=8, height=32, width=200).pack(side="left")

    detect_installed()
