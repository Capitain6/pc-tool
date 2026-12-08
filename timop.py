import os
import sys
import subprocess
import threading
import string
import random
import socket
import hashlib
import hmac
import logging
import re
import secrets
import tempfile
import urllib.request
import urllib.error
import json
import time
import queue
import psutil
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import plugin_store
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from collections import deque
from logging.handlers import RotatingFileHandler

try:
    import pystray
    from PIL import Image, ImageDraw
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.units import cm
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

try:
    from pytubefix import YouTube
    YT_AVAILABLE = True
except ImportError:
    YT_AVAILABLE = False

if getattr(sys, 'frozen', False):
    try:
        os.chdir(os.path.expanduser("~"))
    except Exception:
        pass

try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass

VERSION     = "1.5"
APP_NAME    = "PC Tool"
GITHUB_REPO = "Capitain6/pc-tool"
APP_DIR     = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
LOG_FILE    = os.path.join(APP_DIR, "historique.log")
ERR_LOG_FILE = os.path.join(APP_DIR, "erreurs.log")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
REMOTE_DEFAULT_PORT  = 9876
TICK_INTERVAL        = 1500
CPU_ALERT_THRESHOLD  = 90
RAM_ALERT_THRESHOLD  = 90

PROTECTED_PROCESSES = {
    "System", "System Idle Process", "Registry",
    "svchost.exe", "explorer.exe", "dwm.exe", "csrss.exe",
    "winlogon.exe", "lsass.exe", "services.exe", "smss.exe",
    "wininit.exe", "fontdrvhost.exe", "sihost.exe", "taskhostw.exe",
    "spoolsv.exe", "SearchIndexer.exe", "MsMpEng.exe", "NisSrv.exe",
    "SecurityHealthService.exe", "SgrmBroker.exe", "WmiPrvSE.exe",
    "python.exe", "pythonw.exe", "pc_tool.exe", "timop.exe", "PC Tool.exe", "PCTool.exe",
}

DEFAULT_SETTINGS = {
    "theme":            "dark",
    "lang":             "fr",
    "accent":           "#6366f1",
    "tick_interval":    TICK_INTERVAL,
    "eco_mode":         False,
    "cpu_alert":        CPU_ALERT_THRESHOLD,
    "ram_alert":        RAM_ALERT_THRESHOLD,
    "dns_primary":      "1.1.1.1",
    "dns_secondary":    "1.0.0.1",
    "tray_enabled":     True,
    "sched_enabled":    False,
    "sched_day":        "Lundi",
    "sched_hour":       "08:00",
    "startup_page":     "Accueil",
    "ui_mode":          "simple",     # "simple" (débutant) ou "expert" (toutes les pages)
    "welcome_seen":     False,        # écran de bienvenue au 1er lancement
    "remote_port":      REMOTE_DEFAULT_PORT,
    "remote_password":  "",          # généré aléatoirement au 1er lancement
    "wol_hosts":        [],
    "remote_allow_cmd": False,       # autorise run_cmd (shell) depuis un PC distant
}

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_DEBUG = os.environ.get("PCTOOL_DEBUG") == "1"
_LOG = logging.getLogger("pctool")
_LOG_SEEN = {}

def _setup_logging():
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        h = RotatingFileHandler(ERR_LOG_FILE, maxBytes=256 * 1024, backupCount=1, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
        _LOG.addHandler(h)
        _LOG.setLevel(logging.DEBUG if _DEBUG else logging.WARNING)
        _LOG.propagate = False
    except Exception:
        pass

def log_ignored():
    """À appeler dans un except : trace l'erreur ignorée dans erreurs.log (dédupliqué)."""
    try:
        et, ev, _ = sys.exc_info()
        if et is None:
            return
        fr = sys._getframe(1)
        key = (fr.f_code.co_name, fr.f_lineno, et.__name__)
        now = time.time()
        if now - _LOG_SEEN.get(key, 0) < 60:
            return
        _LOG_SEEN[key] = now
        _LOG.warning("%s:%d  %s: %s", key[0], key[1], et.__name__, ev, exc_info=_DEBUG)
    except Exception:
        pass

_setup_logging()

def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

_HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,252}$")
def valid_host(h):
    return bool(h and _HOST_RE.match(h))

THEMES = {
    "dark": {
        "BG": "#0d0e13", "SURFACE": "#15171f", "RAISED": "#1c1f29",
        "CARD": "#232735", "BORDER": "#2e3340", "TEXT": "#e9ebf2", "MUTED": "#8b90a3",
    },
    "light": {
        "BG": "#f3f4f7", "SURFACE": "#ffffff", "RAISED": "#eceef3",
        "CARD": "#e4e7ef", "BORDER": "#d3d7e1", "TEXT": "#15161c", "MUTED": "#5c6274",
    },
}

# ── Palette moderne (indigo + neutres bleutés) ──────────────────
GREEN  = "#22c55e"; GREEN2 = "#16a34a"
ORANGE = "#f59e0b"; RED    = "#ef4444"; RED2 = "#b91c1c"
BLUE   = "#6366f1"; BLUE2  = "#4f46e5"
PURPLE = "#a855f7"; CYAN   = "#06b6d4"

UI_FONT    = "Segoe UI"
FONT_TITLE = (UI_FONT, 24, "bold")
FONT_HEAD  = (UI_FONT, 15, "bold")
FONT_BODY  = (UI_FONT, 13)
FONT_SMALL = (UI_FONT, 12)
FONT_TINY  = (UI_FONT, 10)
FONT_MONO  = ("Consolas", 12)
FONT_BIG   = (UI_FONT, 34, "bold")
FONT_MED   = (UI_FONT, 20, "bold")


def render_nav_icon(key, size=20, color=(170, 178, 197, 255)):
    """Dessine une icône de navigation ligne/monochrome (style Lucide). Retourne une image PIL."""
    from PIL import Image, ImageDraw
    import math
    ss = 4
    S = size * ss
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    C = color
    w = max(2, int(S * 0.055))

    def rr(x0, y0, x1, y1, rad): d.rounded_rectangle([x0, y0, x1, y1], radius=rad, outline=C, width=w)

    if key == "Dashboard":
        g = int(S*0.14); m = int(S*0.20); mid = S//2
        rr(m, m, mid-g//2, mid-g//2, int(S*0.04)); rr(mid+g//2, m, S-m, mid-g//2, int(S*0.04))
        rr(m, mid+g//2, mid-g//2, S-m, int(S*0.04)); rr(mid+g//2, mid+g//2, S-m, S-m, int(S*0.04))
    elif key == "Système":
        m = int(S*0.26); rr(m, m, S-m, S-m, int(S*0.06)); inr = int(S*0.37)
        rr(inr, inr, S-inr, S-inr, int(S*0.03))
        for i in range(3):
            x = m + (S-2*m)*(i+1)/4
            d.line([x, int(S*0.14), x, m], fill=C, width=w); d.line([x, S-m, x, int(S*0.86)], fill=C, width=w)
            d.line([int(S*0.14), x, m, x], fill=C, width=w); d.line([S-m, x, int(S*0.86), x], fill=C, width=w)
    elif key == "Nettoyage":
        m = int(S*0.26)
        d.line([m, int(S*0.30), S-m, int(S*0.30)], fill=C, width=w)
        d.line([int(S*0.42), int(S*0.20), int(S*0.58), int(S*0.20)], fill=C, width=w)
        d.line([int(S*0.30), int(S*0.30), int(S*0.34), S-m], fill=C, width=w)
        d.line([S-m, int(S*0.30), int(S*0.66), S-m], fill=C, width=w)
        d.line([int(S*0.34), S-m, int(S*0.66), S-m], fill=C, width=w)
    elif key == "Performance":
        m = int(S*0.20); d.arc([m, m, S-m, S-m+int(S*0.1)], 180, 360, fill=C, width=w)
        cx, cy = S//2, int(S*0.62); d.line([cx, cy, int(S*0.66), int(S*0.34)], fill=C, width=w)
        d.ellipse([cx-int(S*0.04), cy-int(S*0.04), cx+int(S*0.04), cy+int(S*0.04)], fill=C)
    elif key == "Démarrage":
        m = int(S*0.22); d.arc([m, m, S-m, S-m], 300, 240, fill=C, width=w)
        d.line([S//2, int(S*0.16), S//2, int(S*0.46)], fill=C, width=w)
    elif key == "Désinstalleur":
        m = int(S*0.22); rr(m, int(S*0.30), S-m, S-m, int(S*0.05))
        d.line([m, int(S*0.30), S//2, int(S*0.16)], fill=C, width=w)
        d.line([S-m, int(S*0.30), S//2, int(S*0.16)], fill=C, width=w)
        d.line([int(S*0.38), int(S*0.58), int(S*0.62), int(S*0.58)], fill=C, width=w)
    elif key == "Applications":
        m = int(S*0.22); g = int(S*0.12); mid = S//2
        for (a, b) in [(m, m), (mid+g//2, m), (m, mid+g//2), (mid+g//2, mid+g//2)]:
            rr(a, b, a+(mid-g//2-m), b+(mid-g//2-m), int(S*0.05))
    elif key == "Disques":
        m = int(S*0.18); d.ellipse([m, int(S*0.20), S-m, int(S*0.34)], outline=C, width=w)
        d.line([m, int(S*0.27), m, int(S*0.73)], fill=C, width=w)
        d.line([S-m, int(S*0.27), S-m, int(S*0.73)], fill=C, width=w)
        d.arc([m, int(S*0.66), S-m, int(S*0.80)], 0, 180, fill=C, width=w)
    elif key == "Sécurité":
        m = int(S*0.24)
        pts = [(S//2, int(S*0.14)), (S-m, int(S*0.26)), (S-m, int(S*0.56)), (S//2, S-m), (m, int(S*0.56)), (m, int(S*0.26))]
        d.line(pts+[pts[0]], fill=C, width=w, joint="curve")
        d.line([int(S*0.40), S//2, int(S*0.48), int(S*0.60)], fill=C, width=w)
        d.line([int(S*0.48), int(S*0.60), int(S*0.62), int(S*0.42)], fill=C, width=w)
    elif key == "Confidentialité":
        m = int(S*0.14); d.arc([m, int(S*0.26), S-m, int(S*0.74)], 20, 160, fill=C, width=w)
        d.arc([m, int(S*0.26), S-m, int(S*0.74)], 200, 340, fill=C, width=w)
        d.ellipse([int(S*0.42), int(S*0.42), int(S*0.58), int(S*0.58)], outline=C, width=w)
    elif key == "Services":
        cx, cy = S//2, S//2; R = int(S*0.26); r = int(S*0.12)
        d.ellipse([cx-R, cy-R, cx+R, cy+R], outline=C, width=w)
        d.ellipse([cx-r, cy-r, cx+r, cy+r], outline=C, width=w)
        for a in range(0, 360, 45):
            x1 = cx + R*math.cos(math.radians(a)); y1 = cy + R*math.sin(math.radians(a))
            x2 = cx + (R+int(S*0.10))*math.cos(math.radians(a)); y2 = cy + (R+int(S*0.10))*math.sin(math.radians(a))
            d.line([x1, y1, x2, y2], fill=C, width=w)
    elif key == "Réseau":
        m = int(S*0.18); d.ellipse([m, m, S-m, S-m], outline=C, width=w)
        d.ellipse([int(S*0.36), m, int(S*0.64), S-m], outline=C, width=w)
        d.line([m, S//2, S-m, S//2], fill=C, width=w)
    elif key == "Outils réseau":
        cx = S//2; by = int(S*0.78)
        d.ellipse([cx-int(S*0.05), by-int(S*0.05), cx+int(S*0.05), by+int(S*0.05)], fill=C)
        for rad in (int(S*0.16), int(S*0.30), int(S*0.44)):
            d.arc([cx-rad, by-rad, cx+rad, by+rad], 210, 330, fill=C, width=w)
    elif key == "PC Distant":
        m = int(S*0.16); rr(m, int(S*0.22), S-m, int(S*0.62), int(S*0.05))
        d.line([S//2, int(S*0.62), S//2, int(S*0.76)], fill=C, width=w)
        d.line([int(S*0.36), int(S*0.80), int(S*0.64), int(S*0.80)], fill=C, width=w)
    elif key == "Maison":
        m = int(S*0.18)
        d.line([S//2, m, S-m, int(S*0.44)], fill=C, width=w); d.line([S//2, m, m, int(S*0.44)], fill=C, width=w)
        d.line([int(S*0.26), int(S*0.40), int(S*0.26), S-m], fill=C, width=w)
        d.line([int(S*0.74), int(S*0.40), int(S*0.74), S-m], fill=C, width=w)
        d.line([int(S*0.26), S-m, int(S*0.74), S-m], fill=C, width=w)
        rr(int(S*0.44), int(S*0.62), int(S*0.56), S-m, int(S*0.02))
    elif key == "Outils Windows":
        d.line([int(S*0.30), int(S*0.70), int(S*0.66), int(S*0.34)], fill=C, width=int(w*1.4))
        d.arc([int(S*0.54), int(S*0.14), int(S*0.86), int(S*0.46)], 120, 360, fill=C, width=w)
        d.arc([int(S*0.14), int(S*0.54), int(S*0.46), int(S*0.86)], 300, 180, fill=C, width=w)
    elif key == "Pilotes":
        m = int(S*0.24); rr(m, m, S-m, S-m, int(S*0.05))
        d.ellipse([S//2-int(S*0.08), m-int(S*0.08), S//2+int(S*0.08), m+int(S*0.08)], outline=C, width=w)
    elif key == "Téléchargeur":
        d.line([S//2, int(S*0.16), S//2, int(S*0.62)], fill=C, width=w)
        d.line([int(S*0.34), int(S*0.46), S//2, int(S*0.64)], fill=C, width=w)
        d.line([int(S*0.66), int(S*0.46), S//2, int(S*0.64)], fill=C, width=w)
        d.line([int(S*0.26), int(S*0.80), int(S*0.74), int(S*0.80)], fill=C, width=w)
    elif key == "Rapport":
        m = int(S*0.24); rr(m, int(S*0.16), S-m, S-m, int(S*0.05))
        for yy in (0.40, 0.56, 0.72):
            d.line([int(S*0.36), int(S*yy), int(S*0.64), int(S*yy)], fill=C, width=w)
    elif key == "Historique":
        m = int(S*0.18); d.ellipse([m, m, S-m, S-m], outline=C, width=w)
        d.line([S//2, S//2, S//2, int(S*0.28)], fill=C, width=w)
        d.line([S//2, S//2, int(S*0.66), S//2], fill=C, width=w)
    elif key == "Magasin":
        # Sac de courses : corps arrondi + anse
        rr(int(S*0.20), int(S*0.36), int(S*0.80), int(S*0.84), int(S*0.07))
        d.arc([int(S*0.34), int(S*0.14), int(S*0.66), int(S*0.50)], 180, 360, fill=C, width=w)
    elif key == "Accueil":
        m = int(S*0.16); d.ellipse([m, m, S-m, S-m], outline=C, width=w)
        cx, cy = S//2, S//2
        pts = [(cx, int(S*0.30)), (int(S*0.60), cy), (cx, int(S*0.70)), (int(S*0.40), cy)]
        d.line(pts + [pts[0]], fill=C, width=w, joint="curve")
        d.ellipse([cx-int(S*0.035), cy-int(S*0.035), cx+int(S*0.035), cy+int(S*0.035)], fill=C)
    else:
        # Icône "plugin / extension" : pièce de puzzle stylisée
        m = int(S*0.24); rr(m, int(S*0.34), S-m, S-m, int(S*0.05))
        d.arc([int(S*0.38), int(S*0.18), int(S*0.62), int(S*0.42)], 180, 360, fill=C, width=w)
        d.line([int(S*0.38), int(S*0.30), int(S*0.38), int(S*0.34)], fill=C, width=w)
        d.line([int(S*0.62), int(S*0.30), int(S*0.62), int(S*0.34)], fill=C, width=w)
    return img.resize((size, size), Image.LANCZOS)


class Tooltip:
    """Petite bulle d'aide qui apparaît au survol d'un widget (explication simple)."""
    def __init__(self, widget, text, app=None, delay=450):
        self.widget = widget
        self.text = text
        self.app = app
        self.delay = delay
        self.tip = None
        self._after = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _=None):
        self._cancel()
        try:
            self._after = self.widget.after(self.delay, self._show)
        except Exception:
            self._after = None

    def _cancel(self):
        if self._after:
            try: self.widget.after_cancel(self._after)
            except Exception: pass
            self._after = None

    def _show(self):
        if self.tip or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 14
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except Exception:
            return
        if self.app is not None:
            bg, fg, bd = self.app.CARD, self.app.TEXT, self.app.BORDER
        else:
            bg, fg, bd = "#1b1e27", "#e6e9f0", "#33384a"
        try:
            self.tip = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            try: tw.attributes("-topmost", True)
            except Exception: pass
            outer = tk.Frame(tw, bg=bd)
            outer.pack()
            tk.Label(outer, text=self.text, bg=bg, fg=fg, font=("Segoe UI", 9),
                     justify="left", wraplength=300, padx=10, pady=6, bd=0).pack(padx=1, pady=1)
        except Exception:
            self.tip = None

    def _hide(self, _=None):
        self._cancel()
        if self.tip:
            try: self.tip.destroy()
            except Exception: pass
            self.tip = None


BLOATWARE = [
    "mcafee","norton","avast","avg","coupon","babylon","conduit",
    "opencandy","mywebsearch","ask toolbar","weatherbug","bonzi",
    "gator","kazaa","limewire","zango","hotbar","ilivid","yontoo",
    "delta search","sweet page","browser manager","rocket tab",
    "search protect","spigot","crossrider","wajam","lollipop",
    "superfish","shopper","deals","savings","optimizer pro",
    "advanced systemcare","iobit","reimage","pckeeper","mackeeper",
    "registry cleaner","speedupmypc","driver booster","driver easy",
    "regclean","winzip driver","pc speed up",
]

LANGS = {
    "fr": {
        "dashboard": "Dashboard", "monitor": "Moniteur", "system": "Système",
        "clean": "Nettoyage", "security": "Sécurité", "network": "Réseau",
        "tools": "Outils Windows", "history": "Historique",
        "uninstaller": "Désinstalleur", "remote": "PC Distant", "drivers": "Pilotes",
        "health": "Score de santé", "calc_health": "🧮  Calculer santé",
        "quick_actions": "⚡  Actions rapides", "alerts": "🔔  Alertes système",
        "no_alert": "✅  Aucune alerte — PC en bonne santé",
        "emergency": "MODE URGENCE", "settings": "⚙️  Paramètres",
        "about": "ℹ️  À propos", "save": "💾  Sauvegarder",
        "close": "✕  Fermer", "launch": "▶  Lancer", "open": "▶  Ouvrir",
        "result_console": "CONSOLE DE RÉSULTATS",
        "save_log": "Sauvegarder", "clear": "Effacer",
        "theme_light": "☀️  Clair", "theme_dark": "🌙  Sombre",
        "ready": "Prêt", "done": "✔  Terminé !",
        "repair_all": "▶  Tout réparer maintenant",
        "scan_now": "🔍  Scanner maintenant",
        "bloat_title": "🕵️  Détection bloatware",
        "pdf_report": "📄  Exporter en PDF",
        "refresh": "🔄  Actualiser",
        "kill_proc": "✖",
        "sort_by": "Trier par :",
        "filter": "Filtrer :",
        "auto_refresh": "Auto-refresh",
        "confirm_title": "Confirmation",
        "confirm_clean_temp": "Supprimer tous les fichiers temporaires ?\nCette action est irréversible.",
        "confirm_recycle": "Vider définitivement la corbeille ?\nCette action est irréversible.",
        "confirm_chkdsk": "Lancer la vérification disque ?\nLe PC devra peut-être redémarrer.",
        "confirm_restore": "Supprimer les anciens points de restauration ?\nSeul le dernier sera conservé.",
        "confirm_repair": "Lancer la réparation complète ?\n(Temp + Corbeille + DNS + SFC + DISM)\nCela peut prendre plusieurs minutes.",
        "confirm_emergency": "⚠️  Activer le MODE URGENCE ?\nDes processus gourmands seront fermés de force.",
        "confirm_winget": "Mettre à jour TOUS les logiciels ?\nCela peut prendre plusieurs minutes.",
        "warn_wifi": "⚠️  Les mots de passe WiFi s'affichent en clair.\nAssurez-vous qu'aucun tiers ne voit votre écran.",
    },
    "en": {
        "dashboard": "Dashboard", "monitor": "Monitor", "system": "System",
        "clean": "Cleaning", "security": "Security", "network": "Network",
        "tools": "Windows Tools", "history": "History",
        "uninstaller": "Uninstaller", "remote": "Remote PC", "drivers": "Drivers",
        "health": "PC Health Score", "calc_health": "🧮  Calculate health",
        "quick_actions": "⚡  Quick actions", "alerts": "🔔  System alerts",
        "no_alert": "✅  No alerts — PC is healthy",
        "emergency": "EMERGENCY MODE", "settings": "⚙️  Settings",
        "about": "ℹ️  About", "save": "💾  Save",
        "close": "✕  Close", "launch": "▶  Launch", "open": "▶  Open",
        "result_console": "RESULTS CONSOLE",
        "save_log": "Save log", "clear": "Clear",
        "theme_light": "☀️  Light", "theme_dark": "🌙  Dark",
        "ready": "Ready", "done": "✔  Done!",
        "repair_all": "▶  Fix everything now",
        "scan_now": "🔍  Scan now",
        "bloat_title": "🕵️  Bloatware detection",
        "pdf_report": "📄  Export as PDF",
        "refresh": "🔄  Refresh",
        "kill_proc": "✖",
        "sort_by": "Sort by:",
        "filter": "Filter:",
        "auto_refresh": "Auto-refresh",
        "confirm_title": "Confirmation",
        "confirm_clean_temp": "Delete all temporary files?\nThis action cannot be undone.",
        "confirm_recycle": "Empty the recycle bin permanently?\nThis action cannot be undone.",
        "confirm_chkdsk": "Run disk check?\nThe PC may need to restart.",
        "confirm_restore": "Delete old restore points?\nOnly the latest will be kept.",
        "confirm_repair": "Run full repair?\n(Temp + Recycle + DNS + SFC + DISM)\nThis may take several minutes.",
        "confirm_emergency": "⚠️  Activate EMERGENCY MODE?\nHigh-usage processes will be force-closed.",
        "confirm_winget": "Update ALL software?\nThis may take several minutes.",
        "warn_wifi": "⚠️  WiFi passwords will be shown in plain text.\nMake sure no one else can see your screen.",
    }
}

ACCENT_COLORS = {
    "Indigo": "#6366f1",
    "Bleu":   "#3b82f6",
    "Émeraude": "#10b981",
    "Violet": "#a855f7",
    "Ambre":  "#f59e0b",
    "Cyan":   "#06b6d4",
    "Rose":   "#ec4899",
    "Rouge":  "#ef4444",
}

# ── Mode Jeu : services sûrs à mettre en pause temporairement ────
GAME_MODE_SERVICES = ["SysMain", "WSearch"]
# GUID des plans d'alimentation Windows standards
POWER_PLAN_HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
POWER_PLAN_BALANCED  = "381b4222-f694-41f0-9685-ff5bb260df2e"

# ── Priorités de processus disponibles ────────────────────────────
PROCESS_PRIORITIES = {
    "Basse":              "IDLE_PRIORITY_CLASS",
    "Sous-normale":       "BELOW_NORMAL_PRIORITY_CLASS",
    "Normale":            "NORMAL_PRIORITY_CLASS",
    "Au-dessus normale":  "ABOVE_NORMAL_PRIORITY_CLASS",
    "Haute":              "HIGH_PRIORITY_CLASS",
}

# ════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════
def ensure_dir():
    os.makedirs(APP_DIR, exist_ok=True)

def _resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)

def get_local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        try: s.close()
        except Exception: log_ignored()
    return ip

def T(key, settings):
    lang = settings.get("lang", "fr")
    return LANGS.get(lang, LANGS["fr"]).get(key, LANGS["fr"].get(key, key))

def load_settings():
    ensure_dir()
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            s = json.load(f)
    except Exception:
        s = {}
    # Migration vers la nouvelle interface : les réglages d'avant le redesign
    # (sans la clé "welcome_seen") qui pointaient encore sur l'ancien défaut
    # "Dashboard" basculent sur la page d'Accueil guidée.
    if "welcome_seen" not in s and s.get("startup_page") == "Dashboard":
        s["startup_page"] = "Accueil"
    for k, v in DEFAULT_SETTINGS.items():
        s.setdefault(k, v)
    if s.get("remote_password") in ("", "pctool", None):
        s["remote_password"] = secrets.token_urlsafe(9)
        try:
            save_settings(s)
        except Exception:
            log_ignored()
    return s

def save_settings(s):
    ensure_dir()
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)

def get_theme_colors(theme_name):
    t = THEMES.get(theme_name, THEMES["dark"])
    return t["BG"], t["SURFACE"], t["RAISED"], t["CARD"], t["BORDER"], t["TEXT"], t["MUTED"]

def hex_to_rgb(hex_color):
    try:
        h = hex_color.lstrip("#")
        if len(h) != 6:
            raise ValueError
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 33, 150, 243

def darken_hex(hex_color, factor=0.7):
    r, g, b = hex_to_rgb(hex_color)
    return f"#{int(r*factor):02x}{int(g*factor):02x}{int(b*factor):02x}"

def make_alpha_hex(hex_color, alpha_pct=40):
    try:
        h = hex_color.lstrip("#")
        if len(h) != 6:
            return hex_color
        r, g, b = int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)
        a = alpha_pct / 100
        return f"#{int(r*a):02x}{int(g*a):02x}{int(b*a):02x}"
    except Exception:
        return hex_color

def toast_notify(title, message):
    def esc(x):
        x = str(x)
        for q in "\u2018\u2019\u201a\u201b":
            x = x.replace(q, "'")
        return x.replace("'", "''")
    try:
        script = (
            f"Add-Type -AssemblyName System.Windows.Forms; "
            f"$n = New-Object System.Windows.Forms.NotifyIcon; "
            f"$n.Icon = [System.Drawing.SystemIcons]::Information; "
            f"$n.Visible = $true; "
            f"$n.ShowBalloonTip(4000, '{esc(title)}', '{esc(message)}', "
            f"[System.Windows.Forms.ToolTipIcon]::Warning); "
            f"Start-Sleep 5; $n.Dispose()"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except Exception:
        log_ignored()

# ════════════════════════════════════════════════════════════
# SPLASH SCREEN
# ════════════════════════════════════════════════════════════
class SplashScreen(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.overrideredirect(True)
        w, h = 460, 260
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x  = (sw - w) // 2
        y  = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        BGC = "#0d0e13"
        self.configure(bg=BGC)
        self.lift()
        self.attributes("-topmost", True)

        tk.Frame(self, bg=BLUE, bd=0).place(x=0, y=0, width=w, height=3)
        try:
            from PIL import Image as _PILImage, ImageTk as _ImageTk
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            self._logo_tk = _ImageTk.PhotoImage(
                _PILImage.open(os.path.join(base, "logo_mark.png")).resize((72, 72), _PILImage.LANCZOS))
            tk.Label(self, image=self._logo_tk, bg=BGC).place(x=w//2-36, y=26)
        except Exception:
            tk.Label(self, text="🖥", font=(UI_FONT, 48), bg=BGC, fg=BLUE).place(x=w//2-32, y=30)
        tk.Label(self, text="PC Tool", font=(UI_FONT, 28, "bold"),
                 bg=BGC, fg="#e9ebf2").place(x=w//2-62, y=108)
        tk.Label(self, text=f"Version {VERSION}  —  Outil système & domotique",
                 font=(UI_FONT, 11), bg=BGC, fg="#8b90a3").place(x=w//2-158, y=148)
        self._status = tk.Label(self, text="Démarrage…",
                                font=(UI_FONT, 10), bg=BGC, fg="#5c6274")
        self._status.place(x=w//2-40, y=200)
        tk.Frame(self, bg="#232735", height=4).place(x=40, y=228, width=w-80, height=4)
        self._bar = tk.Frame(self, bg=BLUE, height=4)
        self._bar.place(x=40, y=228, width=0, height=4)
        self._progress = 0
        self._animate()

    def set_status(self, text):
        self._status.configure(text=text)

    def _animate(self):
        if self._progress < 380:
            self._progress += 6
            self._bar.place(x=40, y=228, width=self._progress, height=4)
            self.after(12, self._animate)

    def set_done(self):
        self._bar.place(x=40, y=228, width=380, height=4)


# ════════════════════════════════════════════════════════════
# REMOTE SERVER
# ════════════════════════════════════════════════════════════
class RemoteServer:
    """TCP server — accepts JSON commands from remote PC Tool clients."""

    def __init__(self, app, port: int, password: str):
        self._app      = app
        self._port     = port
        self._password = password
        self._sock     = None
        self._running  = False
        self._lock     = threading.Lock()
        self._client_count = 0
        self._fails    = {}      # ip -> [nb_échecs, verrouillé_jusqu_à]

    MAX_FAILS  = 5
    LOCK_SECS  = 300

    def _is_locked(self, ip):
        with self._lock:
            rec = self._fails.get(ip)
            return bool(rec and rec[1] > time.time())

    def _register_fail(self, ip):
        with self._lock:
            rec = self._fails.setdefault(ip, [0, 0.0])
            rec[0] += 1
            if rec[0] >= self.MAX_FAILS:
                rec[1] = time.time() + self.LOCK_SECS
                rec[0] = 0

    def _reset_fails(self, ip):
        with self._lock:
            self._fails.pop(ip, None)

    @property
    def client_count(self):
        return self._client_count

    def start(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("", self._port))
        self._sock.listen(5)
        self._sock.settimeout(1.0)
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def stop(self):
        self._running = False
        try:
            if self._sock:
                self._sock.close()
                self._sock = None
        except Exception:
            log_ignored()
        with self._lock:
            self._client_count = 0

    def _accept_loop(self):
        while self._running:
            try:
                conn, addr = self._sock.accept()
                with self._lock:
                    self._client_count += 1
                threading.Thread(target=self._handle_client,
                                 args=(conn, addr), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                break

    def _handle_client(self, conn, addr):
        ip = addr[0]
        conn.settimeout(15)            # 15 s pour s'authentifier
        authenticated = False
        buf = bytearray()
        try:
            if self._is_locked(ip):
                self._send(conn, {"type": "auth_fail", "msg": "locked"})
                return
            while self._running:
                raw = self._recv_line(conn, buf, None if authenticated else 4096)
                if raw is None:
                    break
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    self._send(conn, {"type": "error", "msg": "invalid JSON"})
                    continue

                if not authenticated:
                    pw = str(msg.get("password", "")).encode("utf-8", errors="replace")
                    if (msg.get("type") == "auth"
                            and hmac.compare_digest(pw, self._password.encode("utf-8"))):
                        authenticated = True
                        self._reset_fails(ip)
                        conn.settimeout(120)
                        self._send(conn, {
                            "type": "auth_ok",
                            "hostname": socket.gethostname(),
                            "version": VERSION,
                        })
                    else:
                        self._register_fail(ip)
                        time.sleep(1)
                        self._send(conn, {"type": "auth_fail"})
                        break
                    continue

                self._send(conn, self._dispatch(msg))
        except Exception:
            log_ignored()
        finally:
            with self._lock:
                self._client_count = max(0, self._client_count - 1)
            try:
                conn.close()
            except Exception:
                log_ignored()

    def _dispatch(self, msg):
        cmd = msg.get("type", "")

        if cmd == "ping":
            return {"type": "pong"}

        if cmd == "get_stats":
            cpu = psutil.cpu_percent(interval=0.1)
            ram = psutil.virtual_memory()
            try:
                disk = psutil.disk_usage("C:\\").percent
            except Exception:
                disk = 0
            return {
                "type": "stats",
                "cpu":  cpu,
                "ram":  ram.percent,
                "disk": disk,
                "ram_total_go": ram.total // 1024**3,
                "ram_used_mo":  ram.used  // 1024**2,
                "hostname":     socket.gethostname(),
            }

        if cmd == "get_processes":
            procs = []
            for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
                try:
                    procs.append({
                        "pid":  p.info["pid"],
                        "name": p.info["name"] or "?",
                        "cpu":  round(p.info["cpu_percent"] or 0, 1),
                        "ram":  round(p.info["memory_percent"] or 0, 1),
                        "prot": p.info["name"] in PROTECTED_PROCESSES,
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            procs.sort(key=lambda x: x["cpu"], reverse=True)
            return {"type": "processes", "data": procs[:50]}

        if cmd == "kill_proc":
            pid  = msg.get("pid")
            name = msg.get("name", "?")
            if name in PROTECTED_PROCESSES:
                return {"type": "result", "ok": False, "msg": f"Protégé: {name}"}
            try:
                p = psutil.Process(pid)
                p.terminate()
                try:
                    p.wait(timeout=3)
                except psutil.TimeoutExpired:
                    p.kill()
                return {"type": "result", "ok": True, "msg": f"Terminé: {name}"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "clean_temp":
            import shutil
            temp = os.environ.get("TEMP", "")
            protected = os.path.normcase(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False) else ""
            count = 0
            try:
                for f in os.listdir(temp):
                    try:
                        fp = os.path.join(temp, f)
                        if protected and os.path.normcase(fp).startswith(protected): continue
                        if f.upper().startswith("_MEI"): continue
                        if os.path.isfile(fp):
                            os.remove(fp); count += 1
                        elif os.path.isdir(fp):
                            shutil.rmtree(fp, ignore_errors=True); count += 1
                    except Exception:
                        log_ignored()
            except Exception:
                log_ignored()
            return {"type": "result", "ok": True, "msg": f"{count} éléments supprimés"}

        if cmd == "flush_dns":
            try:
                subprocess.run("ipconfig /flushdns", shell=True,
                               capture_output=True, timeout=15)
            except Exception:
                log_ignored()
            return {"type": "result", "ok": True, "msg": "Cache DNS vidé"}

        if cmd == "get_uptime":
            try:
                up = datetime.now() - datetime.fromtimestamp(psutil.boot_time())
                h, r = divmod(int(up.total_seconds()), 3600)
                m, s = divmod(r, 60)
                return {"type": "uptime", "h": h, "m": m, "s": s}
            except Exception as e:
                return {"type": "error", "msg": str(e)}

        if cmd == "screenshot":
            try:
                from PIL import ImageGrab, ImageDraw
                import io, base64
                img = ImageGrab.grab().convert("RGB")
                real_w, real_h = img.size
                try:
                    import ctypes
                    class _PT(ctypes.Structure):
                        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
                    pt = _PT()
                    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                    cx, cy = pt.x, pt.y
                    if 0 <= cx < real_w and 0 <= cy < real_h:
                        d = ImageDraw.Draw(img)
                        arrow = [(cx, cy), (cx, cy+22), (cx+6, cy+16), (cx+10, cy+24),
                                 (cx+13, cy+23), (cx+9, cy+15), (cx+16, cy+15)]
                        d.polygon(arrow, fill=(255, 255, 255), outline=(0, 0, 0))
                except Exception:
                    log_ignored()
                maxw = msg.get("maxw", 1280)
                if real_w > maxw:
                    ratio = maxw / real_w
                    img = img.resize((maxw, int(real_h * ratio)))
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=msg.get("quality", 55))
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return {"type": "screenshot", "ok": True, "img": b64,
                        "w": img.size[0], "h": img.size[1],
                        "real_w": real_w, "real_h": real_h}
            except ImportError:
                return {"type": "screenshot", "ok": False, "msg": "Pillow non installé sur le serveur"}
            except Exception as e:
                return {"type": "screenshot", "ok": False, "msg": str(e)}

        if cmd == "remote_input":
            action = msg.get("action", "")
            try:
                import ctypes
                u = ctypes.windll.user32
                if action == "move":
                    u.SetCursorPos(int(msg["x"]), int(msg["y"]))
                elif action == "click":
                    u.SetCursorPos(int(msg["x"]), int(msg["y"]))
                    btn = msg.get("button", "left")
                    down, up = (0x0008, 0x0010) if btn == "right" else (0x0002, 0x0004)
                    u.mouse_event(down, 0, 0, 0, 0); u.mouse_event(up, 0, 0, 0, 0)
                    if msg.get("double"):
                        u.mouse_event(down, 0, 0, 0, 0); u.mouse_event(up, 0, 0, 0, 0)
                elif action == "scroll":
                    u.mouse_event(0x0800, 0, 0, int(msg.get("dy", 0)), 0)
                elif action == "key":
                    vk = int(msg.get("vk", 0))
                    if vk:
                        ctrl = msg.get("ctrl"); shift = msg.get("shift"); alt = msg.get("alt")
                        if ctrl:  u.keybd_event(0x11, 0, 0, 0)
                        if shift: u.keybd_event(0x10, 0, 0, 0)
                        if alt:   u.keybd_event(0x12, 0, 0, 0)
                        u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)
                        if alt:   u.keybd_event(0x12, 0, 2, 0)
                        if shift: u.keybd_event(0x10, 0, 2, 0)
                        if ctrl:  u.keybd_event(0x11, 0, 2, 0)
                elif action == "text":
                    for ch in msg.get("text", ""):
                        res = u.VkKeyScanW(ord(ch))
                        vk = res & 0xFF
                        shift = (res >> 8) & 1
                        if vk == 0xFF: continue
                        if shift: u.keybd_event(0x10, 0, 0, 0)
                        u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)
                        if shift: u.keybd_event(0x10, 0, 2, 0)
                return {"type": "result", "ok": True}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "get_clipboard":
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard"],
                    capture_output=True, timeout=8, creationflags=NO_WINDOW)
                text = (r.stdout or b"").decode("utf-8", errors="replace").rstrip("\r\n")
                return {"type": "clipboard", "ok": True, "text": text}
            except Exception as e:
                return {"type": "clipboard", "ok": False, "msg": str(e)}

        if cmd == "set_clipboard":
            text = msg.get("text", "")
            try:
                fd, tf = tempfile.mkstemp(suffix=".pctxt")
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(text)
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:PCTOOL_TF)"],
                    env={**os.environ, "PCTOOL_TF": tf},
                    capture_output=True, timeout=8, creationflags=NO_WINDOW)
                try: os.remove(tf)
                except Exception: log_ignored()
                return {"type": "result", "ok": True, "msg": "Presse-papier distant mis à jour"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "power":
            action = msg.get("action", "")
            cmds = {
                "shutdown": "shutdown /s /t 30 /c \"Arret demande a distance par PC Tool\"",
                "restart":  "shutdown /r /t 30 /c \"Redemarrage demande a distance par PC Tool\"",
                "logoff":   "shutdown /l",
                "lock":     "rundll32.exe user32.dll,LockWorkStation",
                "sleep":    "rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
                "abort":    "shutdown /a",
            }
            if action not in cmds:
                return {"type": "result", "ok": False, "msg": f"Action inconnue: {action}"}
            try:
                subprocess.run(cmds[action], shell=True, capture_output=True, timeout=10)
                labels = {"shutdown": "Arrêt dans 30s", "restart": "Redémarrage dans 30s",
                          "logoff": "Déconnexion", "lock": "Verrouillé",
                          "sleep": "Mise en veille", "abort": "Arrêt annulé"}
                return {"type": "result", "ok": True, "msg": labels.get(action, action)}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "message":
            text  = msg.get("text", "")
            title = msg.get("title", "PC Tool — Message distant")
            try:
                import ctypes
                threading.Thread(
                    target=lambda: ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x1000),
                    daemon=True).start()
                return {"type": "result", "ok": True, "msg": "Message affiché sur le PC distant"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "run_cmd":
            if not self._app.settings.get("remote_allow_cmd", False):
                return {"type": "cmd_result", "ok": False,
                        "output": "Commandes distantes désactivées sur ce PC "
                                  "(Paramètres → « Autoriser les commandes distantes »)."}
            command = msg.get("cmd", "")
            if not command:
                return {"type": "cmd_result", "ok": False, "output": "Commande vide"}
            try:
                try: tmo = max(1, min(int(msg.get("timeout", 30)), 60))
                except (TypeError, ValueError): tmo = 30
                p = subprocess.Popen(command, shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=tmo)
                return {"type": "cmd_result", "ok": True,
                        "output": out.decode("cp850", errors="replace")[:8000]}
            except subprocess.TimeoutExpired:
                try: p.kill()
                except Exception: log_ignored()
                return {"type": "cmd_result", "ok": False, "output": "⏱ Timeout dépassé"}
            except Exception as e:
                return {"type": "cmd_result", "ok": False, "output": str(e)}

        if cmd == "sysinfo":
            info = {}
            try:
                import platform
                info["os"]       = f"{platform.system()} {platform.release()}"
                info["version"]  = platform.version()
                info["machine"]  = platform.machine()
                info["cores"]    = psutil.cpu_count(logical=False) or 0
                info["threads"]  = psutil.cpu_count(logical=True) or 0
                info["cpu_freq"] = round((psutil.cpu_freq().current if psutil.cpu_freq() else 0))
                info["ram_go"]   = round(psutil.virtual_memory().total / 1024**3, 1)
                info["hostname"] = socket.gethostname()
                try: info["user"] = os.getlogin()
                except Exception: info["user"] = os.environ.get("USERNAME", "?")
                try: info["ip"] = get_local_ip()
                except Exception: info["ip"] = "?"
                disks = []
                for part in psutil.disk_partitions():
                    try:
                        u = psutil.disk_usage(part.mountpoint)
                        disks.append(f"{part.mountpoint} {u.used//1024**3}/{u.total//1024**3} Go ({u.percent}%)")
                    except Exception:
                        log_ignored()
                info["disks"] = disks
                bat = psutil.sensors_battery()
                if bat:
                    info["battery"] = f"{bat.percent:.0f}% {'(branché)' if bat.power_plugged else '(batterie)'}"
            except Exception as e:
                info["error"] = str(e)
            return {"type": "sysinfo", "data": info}

        if cmd == "open":
            target = msg.get("target", "")
            if not target:
                return {"type": "result", "ok": False, "msg": "Cible vide"}
            try:
                if target.startswith(("http://", "https://", "www.")):
                    import webbrowser
                    webbrowser.open(target)
                else:
                    os.startfile(target)
                return {"type": "result", "ok": True, "msg": f"Ouvert: {target}"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "list_dir":
            path = msg.get("path") or os.path.expanduser("~")
            try:
                if not os.path.isdir(path):
                    return {"type": "dir_list", "ok": False, "msg": "Dossier introuvable"}
                entries = []
                for name in os.listdir(path):
                    full = os.path.join(path, name)
                    try:
                        is_dir = os.path.isdir(full)
                        sz = 0 if is_dir else os.path.getsize(full)
                        entries.append({"name": name, "dir": is_dir, "size": sz})
                    except Exception:
                        log_ignored()
                entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
                drives = []
                try:
                    import string as _s
                    for d in _s.ascii_uppercase:
                        dp = f"{d}:\\"
                        if os.path.exists(dp): drives.append(dp)
                except Exception:
                    log_ignored()
                return {"type": "dir_list", "ok": True, "path": os.path.abspath(path),
                        "entries": entries, "drives": drives}
            except Exception as e:
                return {"type": "dir_list", "ok": False, "msg": str(e)}

        if cmd == "download_chunk":
            path   = msg.get("path", "")
            offset = msg.get("offset", 0)
            size   = msg.get("size", 1024 * 1024)
            try:
                import base64
                total = os.path.getsize(path)
                with open(path, "rb") as f:
                    f.seek(offset)
                    data = f.read(size)
                return {"type": "file_chunk", "ok": True,
                        "data": base64.b64encode(data).decode("ascii"),
                        "offset": offset, "total": total,
                        "eof": (offset + len(data) >= total)}
            except Exception as e:
                return {"type": "file_chunk", "ok": False, "msg": str(e)}

        if cmd == "upload_chunk":
            dest  = msg.get("dest", "")
            first = msg.get("first", False)
            data_b64 = msg.get("data", "")
            try:
                import base64
                data = base64.b64decode(data_b64) if data_b64 else b""
                with open(dest, "wb" if first else "ab") as f:
                    f.write(data)
                return {"type": "upload_ack", "ok": True}
            except Exception as e:
                return {"type": "upload_ack", "ok": False, "msg": str(e)}

        if cmd == "volume":
            action = msg.get("action", "")
            try:
                import ctypes
                APPCOMMAND = {"up": 0x0A0000, "down": 0x090000, "mute": 0x080000}
                if action not in APPCOMMAND:
                    return {"type": "result", "ok": False, "msg": "Action volume inconnue"}
                hwnd = ctypes.windll.user32.GetForegroundWindow()
                steps = msg.get("steps", 1) if action != "mute" else 1
                for _ in range(steps):
                    ctypes.windll.user32.SendMessageW(hwnd, 0x319, hwnd, APPCOMMAND[action])
                return {"type": "result", "ok": True, "msg": f"Volume: {action}"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        if cmd == "chat_send":
            sender = msg.get("from", "Client")
            text = msg.get("text", "")
            if text:
                self._app.after(0, lambda: self._app._host_chat_incoming(sender, text))
            return {"type": "result", "ok": True}

        if cmd == "chat_poll":
            since = int(msg.get("since", 0))
            try:
                with self._app._chat_lock:
                    total = len(self._app._chat_log)
                    new = self._app._chat_log[since:]
                return {"type": "chat", "since": since, "total": total, "messages": new}
            except Exception:
                return {"type": "chat", "since": since, "total": 0, "messages": []}

        return {"type": "error", "msg": f"Commande inconnue: {cmd}"}

    @staticmethod
    def _recv_line(conn, buf, limit=None):
        MAX = limit or 64 * 1024 * 1024
        while b"\n" not in buf:
            try:
                chunk = conn.recv(65536)
            except socket.timeout:
                return None
            except Exception:
                return None
            if not chunk:
                return None
            buf.extend(chunk)
            if len(buf) > MAX:
                return None
        idx = buf.index(b"\n")
        line = bytes(buf[:idx])
        del buf[:idx + 1]
        return line.decode("utf-8", errors="replace").strip()

    @staticmethod
    def _send(conn, data):
        try:
            conn.sendall((json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8"))
        except Exception:
            log_ignored()


# ════════════════════════════════════════════════════════════
# REMOTE CLIENT
# ════════════════════════════════════════════════════════════
class RemoteClient:
    """TCP client connecting to a remote RemoteServer."""

    def __init__(self):
        self._sock     = None
        self._buf      = bytearray()
        self._lock     = threading.Lock()
        self.connected = False
        self.hostname  = ""

    def connect(self, host: str, port: int, password: str):
        self.disconnect()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(8)
            s.connect((host, port))
            self._sock = s
            self._send_raw({"type": "auth", "password": password})
            resp = self._recv_raw()
            if resp is None:
                self.disconnect()
                return False, "Pas de réponse du serveur"
            if resp.get("type") == "auth_ok":
                self.connected = True
                self.hostname  = resp.get("hostname", host)
                return True, self.hostname
            self.disconnect()
            return False, "Mot de passe incorrect"
        except socket.timeout:
            self.disconnect()
            return False, "Délai dépassé — vérifiez l'IP/port"
        except ConnectionRefusedError:
            self.disconnect()
            return False, "Connexion refusée — serveur démarré ?"
        except Exception as e:
            self.disconnect()
            return False, str(e)

    def disconnect(self):
        self.connected = False
        self.hostname  = ""
        self._buf      = bytearray()
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                log_ignored()
            self._sock = None

    def send(self, data: dict, timeout: int = 10):
        if not self.connected:
            return None
        with self._lock:
            try:
                self._send_raw(data)
                resp = self._recv_raw(timeout)
                if resp is None:
                    self.connected = False
                return resp
            except Exception:
                self.connected = False
                return None

    def _send_raw(self, data: dict):
        self._sock.sendall((json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8"))

    def _recv_raw(self, timeout: int = 10):
        MAX = 64 * 1024 * 1024
        self._sock.settimeout(timeout)
        while b"\n" not in self._buf:
            try:
                chunk = self._sock.recv(65536)
            except Exception:
                return None
            if not chunk:
                return None
            self._buf.extend(chunk)
            if len(self._buf) > MAX:
                return None
        idx = self._buf.index(b"\n")
        line = bytes(self._buf[:idx])
        del self._buf[:idx + 1]
        if not line:
            return None
        try:
            return json.loads(line.decode("utf-8", errors="replace"))
        except Exception:
            return None


# ════════════════════════════════════════════════════════════
# APPLICATION PRINCIPALE
# ════════════════════════════════════════════════════════════
# ════════════════════════════════════════════════════════════
# v1.3 — BRIQUES COMMUNES (historique, tableaux, tweaks, réseau…)
# ════════════════════════════════════════════════════════════
import csv
import ipaddress
import shutil
import stat
import uuid
from tkinter import ttk, filedialog

try:
    import winreg
except ImportError:          # hors Windows (tests)
    winreg = None

# ── Exécution de commandes sans shell ────────────────────────
def run_capture(args, timeout=30, env=None, enc="cp850"):
    """Lance une commande SANS shell. Renvoie (code, texte)."""
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout,
                           creationflags=NO_WINDOW, env=env)
        out = (r.stdout or b"") + (r.stderr or b"")
        return r.returncode, out.decode(enc, errors="replace")
    except subprocess.TimeoutExpired:
        return -1, "⏱ Délai dépassé"
    except FileNotFoundError:
        return -1, f"Commande introuvable : {args[0]}"
    except Exception as e:
        return -1, str(e)


def ps_json(script, env=None, timeout=60):
    """Exécute un script PowerShell et renvoie (liste_json | None, erreur | None)."""
    full = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            "$ProgressPreference='SilentlyContinue'; " + script)
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", full],
            capture_output=True, timeout=timeout, creationflags=NO_WINDOW,
            env={**os.environ, **(env or {})})
    except subprocess.TimeoutExpired:
        return None, "Délai dépassé"
    except FileNotFoundError:
        return None, "PowerShell introuvable"
    except Exception as e:
        return None, str(e)
    out = (r.stdout or b"").decode("utf-8", errors="replace").strip()
    err = (r.stderr or b"").decode("utf-8", errors="replace").strip()
    if r.returncode != 0 and not out:
        return None, err or f"code {r.returncode}"
    if not out:
        return [], None
    try:
        data = json.loads(out)
    except ValueError:
        return None, "Réponse PowerShell illisible"
    if isinstance(data, dict):
        data = [data]
    return data, None


def human_size(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "—"
    for unit in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or unit == "To":
            return f"{n:.0f} {unit}" if unit == "o" else f"{n:.1f} {unit}"
        n /= 1024


def human_duration(sec):
    if sec is None:
        return "—"
    if sec < 1:
        return "<1 s"
    if sec < 60:
        return f"{sec:.0f} s"
    m, s = divmod(int(sec), 60)
    if m < 60:
        return f"{m} min {s:02d} s"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min"


# ════════════════════════════════════════════════════════════
# HISTORIQUE STRUCTURÉ
# ════════════════════════════════════════════════════════════
HISTORY_FILE = os.path.join(APP_DIR, "historique.jsonl")
HISTORY_MAX  = 5000
_HCTX = threading.local()
_GENERIC_LABELS = {"lancer", "ouvrir", "ok", "annuler", "fermer", "oui", "non",
                   "exécuter", "valider", "appliquer", "actualiser", "rafraîchir"}


def clean_label(label):
    s = re.sub(r"^[^0-9A-Za-zÀ-ÿ]+", "", str(label or "")).strip()
    return "" if s.lower() in _GENERIC_LABELS else s


class HistoryStore:
    """Historique des actions, une ligne JSON par action (historique.jsonl)."""
    def __init__(self, path=None):
        self.path = path or HISTORY_FILE
        self._lock = threading.Lock()
        self.entries = []
        self._load()

    def _load(self):
        self.entries = []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and "ts" in e:
                        self.entries.append(e)
        except FileNotFoundError:
            pass
        except Exception:
            log_ignored()
        if len(self.entries) > HISTORY_MAX * 1.2:
            self.entries = self.entries[-HISTORY_MAX:]
            self._rewrite()

    def _rewrite(self):
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                for e in self.entries:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            os.replace(tmp, self.path)
        except Exception:
            log_ignored()

    def add(self, entry):
        with self._lock:
            self.entries.append(entry)
            try:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception:
                log_ignored()

    def snapshot(self):
        with self._lock:
            return list(self.entries)

    def clear(self):
        with self._lock:
            self.entries = []
            try:
                if os.path.exists(self.path):
                    os.remove(self.path)
            except Exception:
                log_ignored()


class HistCtx:
    """Suit UNE action utilisateur (même si elle lance plusieurs threads)."""
    def __init__(self, store, label, cat, on_change=None):
        self.store, self.label, self.cat, self.on_change = store, label, cat, on_change
        self.t0 = time.time()
        self.lines, self.err, self.warn = [], 0, 0
        self.spawned = 0
        self._running = 0
        self._returned = False
        self._done = False
        self._lk = threading.RLock()

    def add_line(self, msg):
        with self._lk:
            for raw in str(msg).splitlines():
                s = raw.strip()
                if not s:
                    continue
                if "✖" in s:
                    self.err += 1
                elif "⚠" in s:
                    self.warn += 1
                if len(self.lines) < 60:
                    self.lines.append(s[:300])

    def thread_started(self):
        with self._lk:
            self.spawned += 1
            self._running += 1

    def thread_finished(self):
        with self._lk:
            self._running -= 1
            ready = self._returned and self._running <= 0
        if ready:
            self._finish()

    def invoker_returned(self):
        with self._lk:
            self._returned = True
            ready = self._running <= 0
        if ready:
            self._finish()

    def force(self):
        self._finish()

    @property
    def done(self):
        return self._done

    def _finish(self):
        with self._lk:
            if self._done:
                return
            self._done = True
            if not self.lines and not self.spawned:
                return
            status = "error" if self.err else ("warn" if self.warn else "ok")
            entry = {
                "id": uuid.uuid4().hex[:8],
                "ts": datetime.fromtimestamp(self.t0).strftime("%Y-%m-%d %H:%M:%S"),
                "cat": self.cat, "action": self.label, "status": status,
                "dur": round(time.time() - self.t0, 1), "lines": list(self.lines),
            }
        self.store.add(entry)
        if self.on_change:
            try:
                self.on_change()
            except Exception:
                log_ignored()


_THREAD_PATCHED = False
def install_history_thread_hook():
    """Les threads (daemon) lancés pendant une action héritent de son contexte."""
    global _THREAD_PATCHED
    if _THREAD_PATCHED:
        return
    _THREAD_PATCHED = True
    orig_init = threading.Thread.__init__

    def patched(self, *a, **kw):
        orig_init(self, *a, **kw)
        ctx = getattr(_HCTX, "cur", None)
        tgt = getattr(self, "_target", None)
        if ctx is not None and tgt is not None and self.daemon:
            ctx.thread_started()
            def wrapped(*args, **kwargs):
                _HCTX.cur = ctx
                try:
                    return tgt(*args, **kwargs)
                finally:
                    _HCTX.cur = None
                    ctx.thread_finished()
            self._target = wrapped
    threading.Thread.__init__ = patched


# ════════════════════════════════════════════════════════════
# TABLEAU (ttk.Treeview habillé aux couleurs du thème)
# ════════════════════════════════════════════════════════════
def style_tree(app):
    st = ttk.Style()
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure("PC.Treeview", background=app.CARD, fieldbackground=app.CARD,
                 foreground=app.TEXT, rowheight=28, borderwidth=0, relief="flat",
                 font=(UI_FONT, 11))
    st.configure("PC.Treeview.Heading", background=app.RAISED, foreground=app.TEXT,
                 relief="flat", font=(UI_FONT, 11, "bold"), padding=(8, 6), borderwidth=0)
    st.map("PC.Treeview", background=[("selected", BLUE)], foreground=[("selected", "#ffffff")])
    st.map("PC.Treeview.Heading", background=[("active", app.BORDER)])
    st.layout("PC.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


class DataTable(ctk.CTkFrame):
    """columns = [(clé, titre, largeur, ancrage)]"""
    def __init__(self, master, app, columns, height=10, selectmode="browse", on_select=None):
        super().__init__(master, fg_color=app.CARD, corner_radius=10,
                         border_width=1, border_color=app.BORDER)
        style_tree(app)
        self.columns = columns
        self._keys = [c[0] for c in columns]
        self._rows = {}
        self._sort_state = {}
        self.tree = ttk.Treeview(self, columns=self._keys, show="headings",
                                 style="PC.Treeview", height=height, selectmode=selectmode)
        widest = max(range(len(columns)), key=lambda i: columns[i][2])
        for i, (key, title, width, anchor) in enumerate(columns):
            self.tree.heading(key, text=title, anchor=anchor,
                              command=lambda k=key: self.sort_by(k))
            self.tree.column(key, width=width, minwidth=40, anchor=anchor,
                             stretch=(i == widest))
        sb = ctk.CTkScrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=4)
        sb.pack(side="right", fill="y", padx=(0, 2), pady=4)
        self.tree.tag_configure("ok", foreground=GREEN)
        self.tree.tag_configure("warn", foreground=ORANGE)
        self.tree.tag_configure("error", foreground=RED)
        self.tree.tag_configure("muted", foreground=app.MUTED)
        if on_select:
            self.tree.bind("<<TreeviewSelect>>", lambda e: on_select(self.selected()))

    def set_rows(self, rows, tag_fn=None):
        self.tree.delete(*self.tree.get_children())
        self._rows = {}
        for i, row in enumerate(rows):
            iid = str(i)
            self._rows[iid] = row
            tags = (tag_fn(row),) if tag_fn and tag_fn(row) else ()
            self.tree.insert("", "end", iid=iid,
                             values=[row.get(k, "") for k in self._keys], tags=tags)

    def selected(self):
        sel = self.tree.selection()
        return self._rows.get(sel[0]) if sel else None

    def selected_all(self):
        return [self._rows[i] for i in self.tree.selection() if i in self._rows]

    def __len__(self):
        return len(self._rows)

    def sort_by(self, key):
        rev = not self._sort_state.get(key, False)
        self._sort_state = {key: rev}
        def keyf(iid):
            v = self.tree.set(iid, key)
            try:
                return (0, float(str(v).replace(",", ".").split()[0]))
            except (ValueError, IndexError):
                return (1, str(v).lower())
        items = sorted(self.tree.get_children(""), key=keyf, reverse=rev)
        for i, iid in enumerate(items):
            self.tree.move(iid, "", i)


# ════════════════════════════════════════════════════════════
# NAVIGATEURS : nettoyage cache / cookies / historique
# ════════════════════════════════════════════════════════════
CHROMIUM_ITEMS = {
    "cache":   ["Cache", "Code Cache", "GPUCache", "Service Worker/CacheStorage",
                "Service Worker/ScriptCache"],
    "cookies": ["Network/Cookies", "Network/Cookies-journal", "Cookies", "Cookies-journal"],
    "history": ["History", "History-journal", "Visited Links", "Top Sites",
                "Top Sites-journal", "Archived History", "Archived History-journal"],
}
BROWSER_PROCS = {"Chrome": "chrome.exe", "Edge": "msedge.exe", "Brave": "brave.exe",
                 "Opera": "opera.exe", "Firefox": "firefox.exe"}


def browser_definitions():
    la = os.environ.get("LOCALAPPDATA", "")
    ra = os.environ.get("APPDATA", "")
    return {
        "Chrome":  {"kind": "chromium", "root": os.path.join(la, "Google", "Chrome", "User Data")},
        "Edge":    {"kind": "chromium", "root": os.path.join(la, "Microsoft", "Edge", "User Data")},
        "Brave":   {"kind": "chromium", "root": os.path.join(la, "BraveSoftware", "Brave-Browser", "User Data")},
        "Opera":   {"kind": "opera", "root": os.path.join(ra, "Opera Software", "Opera Stable"),
                    "local": os.path.join(la, "Opera Software", "Opera Stable")},
        "Firefox": {"kind": "firefox", "roaming": os.path.join(ra, "Mozilla", "Firefox", "Profiles"),
                    "local": os.path.join(la, "Mozilla", "Firefox", "Profiles")},
    }


def detect_browsers():
    found = []
    for name, d in browser_definitions().items():
        probe = d.get("root") or d.get("roaming")
        if probe and os.path.isdir(probe):
            found.append(name)
    return found


def _subdirs(path):
    try:
        return [os.path.join(path, n) for n in os.listdir(path)
                if os.path.isdir(os.path.join(path, n))]
    except OSError:
        return []


def browser_paths(name, kinds):
    """Chemins (genre, chemin) à nettoyer. L'historique Firefox n'est volontairement pas
    proposé : il partage sa base avec les favoris."""
    d = browser_definitions().get(name)
    out = []
    if not d:
        return out
    if d["kind"] in ("chromium", "opera"):
        if d["kind"] == "opera":
            profiles = [d["root"]] + ([d["local"]] if d.get("local") else [])
        else:
            profiles = [p for p in _subdirs(d["root"])
                        if os.path.basename(p) == "Default" or os.path.basename(p).startswith("Profile ")]
        for prof in profiles:
            for kind in kinds:
                for rel in CHROMIUM_ITEMS.get(kind, []):
                    p = os.path.join(prof, *rel.split("/"))
                    if os.path.exists(p):
                        out.append((kind, p))
        if "cache" in kinds and d["kind"] == "chromium":
            for extra in ("ShaderCache", "GrShaderCache", "DawnCache"):
                p = os.path.join(d["root"], extra)
                if os.path.exists(p):
                    out.append(("cache", p))
    elif d["kind"] == "firefox":
        if "cache" in kinds:
            for prof in _subdirs(d["local"]):
                for n in ("cache2", "startupCache"):
                    p = os.path.join(prof, n)
                    if os.path.exists(p):
                        out.append(("cache", p))
        if "cookies" in kinds:
            for prof in _subdirs(d["roaming"]):
                for n in ("cookies.sqlite", "cookies.sqlite-wal", "cookies.sqlite-shm"):
                    p = os.path.join(prof, n)
                    if os.path.exists(p):
                        out.append(("cookies", p))
    return out


def path_size(p):
    try:
        if os.path.isfile(p):
            return os.path.getsize(p)
    except OSError:
        return 0
    total = 0
    for root, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def delete_contents(p):
    """Supprime un fichier ou le CONTENU d'un dossier. Renvoie (octets_libérés, erreurs)."""
    freed = errs = 0
    if os.path.isfile(p) or os.path.islink(p):
        try:
            s = os.path.getsize(p)
            os.remove(p)
            return s, 0
        except OSError:
            return 0, 1
    for root, dirs, files in os.walk(p, topdown=False):
        for f in files:
            fp = os.path.join(root, f)
            try:
                s = os.path.getsize(fp)
                os.remove(fp)
                freed += s
            except OSError:
                errs += 1
        for dd in dirs:
            dp = os.path.join(root, dd)
            try:
                os.rmdir(dp)
            except OSError:
                errs += 1
    return freed, errs


# ════════════════════════════════════════════════════════════
# BROYEUR DE FICHIERS
# ════════════════════════════════════════════════════════════
def shred_file(path, passes=1, chunk=1 << 20):
    size = os.path.getsize(path)
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    with open(path, "r+b", buffering=0) as f:
        for p in range(max(1, passes)):
            f.seek(0)
            remaining = size
            zero = (p % 2 == 1)
            while remaining > 0:
                n = min(chunk, remaining)
                f.write(b"\x00" * n if zero else os.urandom(n))
                remaining -= n
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        f.truncate(0)
    new = os.path.join(os.path.dirname(path) or ".", uuid.uuid4().hex)
    os.rename(path, new)
    os.remove(new)
    return size


def collect_files(paths):
    files, dirs = [], []
    for p in paths:
        if os.path.isdir(p):
            dirs.append(p)
            for root, ds, fs in os.walk(p):
                dirs.extend(os.path.join(root, d) for d in ds)
                files.extend(os.path.join(root, f) for f in fs)
        elif os.path.isfile(p):
            files.append(p)
    return files, dirs


def shred_paths(paths, passes, progress=None, cancel=lambda: False):
    """Renvoie (fichiers_détruits, octets, erreurs)."""
    files, dirs = collect_files(paths)
    done = nbytes = errs = 0
    for i, fp in enumerate(files):
        if cancel():
            break
        try:
            nbytes += shred_file(fp, passes)
            done += 1
        except OSError:
            errs += 1
        if progress:
            progress(i + 1, len(files))
    for d in sorted(set(dirs), key=len, reverse=True):
        try:
            os.rmdir(d)
        except OSError:
            pass
    return done, nbytes, errs


# ════════════════════════════════════════════════════════════
# TWEAKS DE CONFIDENTIALITÉ (registre, réversibles)
# ════════════════════════════════════════════════════════════
PRIVACY_BACKUP = os.path.join(APP_DIR, "privacy_backup.json")
_CDM = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"

def _cdm_ops():
    names = ["SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled",
             "SubscribedContent-310093Enabled", "SubscribedContent-353694Enabled",
             "SubscribedContent-353696Enabled", "SystemPaneSuggestionsEnabled",
             "SilentInstalledAppsEnabled", "SoftLandingEnabled", "OemPreInstalledAppsEnabled",
             "PreInstalledAppsEnabled", "RotatingLockScreenOverlayEnabled", "ContentDeliveryAllowed"]
    return [("HKCU", _CDM, n, "DWORD", 0) for n in names]

PRIVACY_TWEAKS = [
    dict(id="telemetry", title="Réduire la télémétrie Windows",
         desc="Limite les données de diagnostic envoyées à Microsoft (stratégie AllowTelemetry).",
         admin=True,
         ops=[("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\DataCollection", "AllowTelemetry", "DWORD", 0)]),
    dict(id="diagtrack", title="Désactiver les services de suivi (DiagTrack)",
         desc="Désactive « Expériences des utilisateurs connectés » et dmwappushservice.",
         admin=True, stop=["DiagTrack", "dmwappushservice"],
         ops=[("HKLM", r"SYSTEM\CurrentControlSet\Services\DiagTrack", "Start", "DWORD", 4),
              ("HKLM", r"SYSTEM\CurrentControlSet\Services\dmwappushservice", "Start", "DWORD", 4)]),
    dict(id="adid", title="Désactiver l'identifiant publicitaire",
         desc="Empêche les applis d'utiliser votre ID publicitaire.", admin=False,
         ops=[("HKCU", r"Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo", "Enabled", "DWORD", 0)]),
    dict(id="suggestions", title="Supprimer suggestions et publicités Windows",
         desc="Démarrer, écran de verrouillage, notifications « astuces », applis préinstallées.",
         admin=False, ops=_cdm_ops()),
    dict(id="bing", title="Retirer Bing de la recherche Windows",
         desc="La recherche du menu Démarrer reste locale.", admin=False,
         ops=[("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search", "BingSearchEnabled", "DWORD", 0),
              ("HKCU", r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", "DWORD", 1)]),
    dict(id="activity", title="Désactiver l'historique d'activités (Timeline)",
         desc="Plus de synchronisation des activités avec votre compte Microsoft.", admin=True,
         ops=[("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "EnableActivityFeed", "DWORD", 0),
              ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "PublishUserActivities", "DWORD", 0),
              ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\System", "UploadUserActivities", "DWORD", 0)]),
    dict(id="wer", title="Désactiver le rapport d'erreurs Windows",
         desc="Les plantages ne sont plus envoyés à Microsoft.", admin=True,
         ops=[("HKLM", r"SOFTWARE\Microsoft\Windows\Windows Error Reporting", "Disabled", "DWORD", 1)]),
    dict(id="tailored", title="Désactiver les expériences personnalisées",
         desc="Pas de conseils/pubs basés sur vos données de diagnostic.", admin=False,
         ops=[("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Privacy",
               "TailoredExperiencesWithDiagnosticDataEnabled", "DWORD", 0)]),
    dict(id="trackprogs", title="Ne plus suivre les programmes lancés",
         desc="Windows n'enregistre plus vos applis les plus utilisées.", admin=False,
         ops=[("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "Start_TrackProgs", "DWORD", 0)]),
]


def _hive(name):
    return {"HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCU": winreg.HKEY_CURRENT_USER,
            "HKCR": winreg.HKEY_CLASSES_ROOT}[name]

def _rtype(name):
    return {"DWORD": winreg.REG_DWORD, "SZ": winreg.REG_SZ}[name]

def reg_get(hive, path, name):
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, name)
    except OSError:
        return None

def reg_set(hive, path, name, rtype, value):
    with winreg.CreateKeyEx(_hive(hive), path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
        winreg.SetValueEx(k, name, 0, rtype, value)

def reg_del(hive, path, name):
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def tweak_applied(tw):
    if winreg is None:
        return False
    for hive, path, name, vt, val in tw["ops"]:
        cur = reg_get(hive, path, name)
        if cur is None or cur[0] != val:
            return False
    return True


def load_privacy_backup():
    try:
        with open(PRIVACY_BACKUP, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def save_privacy_backup(b):
    try:
        os.makedirs(os.path.dirname(PRIVACY_BACKUP) or ".", exist_ok=True)
        with open(PRIVACY_BACKUP, "w", encoding="utf-8") as f:
            json.dump(b, f, indent=2)
    except Exception:
        log_ignored()


def apply_tweak(tw):
    """Applique un tweak en sauvegardant l'ancienne valeur. Renvoie (ok, message)."""
    if winreg is None:
        return False, "Registre indisponible (Windows requis)"
    if tw.get("admin") and not is_admin():
        return False, "droits administrateur requis"
    backup = load_privacy_backup()
    if tw["id"] not in backup:
        saved = []
        for hive, path, name, vt, val in tw["ops"]:
            cur = reg_get(hive, path, name)
            saved.append({"hive": hive, "path": path, "name": name,
                          "old": None if cur is None else cur[0],
                          "type": None if cur is None else cur[1]})
        backup[tw["id"]] = saved
        save_privacy_backup(backup)
    try:
        for hive, path, name, vt, val in tw["ops"]:
            reg_set(hive, path, name, _rtype(vt), val)
        for svc in tw.get("stop", []):
            run_capture(["sc", "stop", svc], timeout=15)
    except OSError as e:
        return False, str(e)
    return True, "appliqué"


def revert_tweak(tw):
    if winreg is None:
        return False, "Registre indisponible (Windows requis)"
    backup = load_privacy_backup()
    saved = backup.get(tw["id"])
    if not saved:
        return False, "aucune sauvegarde (rien à restaurer)"
    if tw.get("admin") and not is_admin():
        return False, "droits administrateur requis"
    try:
        for s in saved:
            if s["old"] is None:
                reg_del(s["hive"], s["path"], s["name"])
            else:
                reg_set(s["hive"], s["path"], s["name"], s["type"], s["old"])
    except OSError as e:
        return False, str(e)
    backup.pop(tw["id"], None)
    save_privacy_backup(backup)
    return True, "restauré"


# ════════════════════════════════════════════════════════════
# MENU CONTEXTUEL : extensions du shell
# ════════════════════════════════════════════════════════════
CM_LOCATIONS = [
    (r"*\shellex\ContextMenuHandlers", "Fichiers"),
    (r"Directory\shellex\ContextMenuHandlers", "Dossiers"),
    (r"Directory\Background\shellex\ContextMenuHandlers", "Arrière-plan"),
    (r"Folder\shellex\ContextMenuHandlers", "Dossiers (Folder)"),
    (r"AllFilesystemObjects\shellex\ContextMenuHandlers", "Tous les objets"),
]
CM_BLOCKED = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Shell Extensions\Blocked"
_GUID_RE = re.compile(r"^\{[0-9A-Fa-f-]{36}\}$")


def _enum_subkeys(hive, path):
    names = []
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            i = 0
            while True:
                try:
                    names.append(winreg.EnumKey(k, i))
                    i += 1
                except OSError:
                    break
    except OSError:
        pass
    return names


def _enum_values(hive, path):
    names = []
    try:
        with winreg.OpenKey(_hive(hive), path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            i = 0
            while True:
                try:
                    names.append(winreg.EnumValue(k, i)[0])
                    i += 1
                except OSError:
                    break
    except OSError:
        pass
    return names


def list_context_handlers():
    if winreg is None:
        return []
    blocked = {n.upper() for n in _enum_values("HKLM", CM_BLOCKED)}
    rows = []
    for loc, label in CM_LOCATIONS:
        for n in _enum_subkeys("HKCR", loc):
            cur = reg_get("HKCR", loc + "\\" + n, "")
            clsid = (cur[0] if cur and cur[0] else n).strip()
            if not _GUID_RE.match(clsid):
                continue
            friendly = reg_get("HKCR", "CLSID\\" + clsid, "")
            rows.append({"name": n, "friendly": (friendly[0] if friendly and friendly[0] else n),
                         "clsid": clsid, "loc": label,
                         "state": "Bloqué" if clsid.upper() in blocked else "Actif"})
    return rows


def set_context_handler_blocked(clsid, blocked):
    if winreg is None:
        return False, "Registre indisponible (Windows requis)"
    if not _GUID_RE.match(clsid or ""):
        return False, "CLSID invalide"
    if not is_admin():
        return False, "droits administrateur requis"
    try:
        if blocked:
            reg_set("HKLM", CM_BLOCKED, clsid, winreg.REG_SZ, "")
        else:
            reg_del("HKLM", CM_BLOCKED, clsid)
    except OSError as e:
        return False, str(e)
    return True, "ok"


# ════════════════════════════════════════════════════════════
# TREEMAP (carte de l'espace disque)
# ════════════════════════════════════════════════════════════
def squarify(values, x, y, w, h):
    """Treemap « squarified ». values > 0 triées par ordre décroissant."""
    total = float(sum(values))
    if not values:
        return []
    if total <= 0 or w <= 0 or h <= 0:
        return [(x, y, 0, 0)] * len(values)
    scale = w * h / total
    areas = [v * scale for v in values]

    def worst(row, side):
        s = sum(row)
        return max(max(side * side * r / (s * s), (s * s) / (side * side * r)) for r in row)

    rects, i = [], 0
    while i < len(areas):
        side = min(w, h)
        row, j = [areas[i]], i + 1
        while j < len(areas) and worst(row + [areas[j]], side) <= worst(row, side):
            row.append(areas[j])
            j += 1
        s = sum(row)
        if w >= h:
            cw = s / h
            cy = y
            for a in row:
                rh = a / cw
                rects.append((x, cy, cw, rh))
                cy += rh
            x += cw
            w -= cw
        else:
            rh = s / w
            cx = x
            for a in row:
                rw = a / rh
                rects.append((cx, y, rw, rh))
                cx += rw
            y += rh
            h -= rh
        i = j
    return rects


def scan_children(path, cancel=lambda: False, state=None):
    """Taille de chaque enfant direct de `path`. Renvoie [(nom, taille, est_dossier)]."""
    state = state if state is not None else {"files": 0, "bytes": 0}
    items = []
    try:
        entries = list(os.scandir(path))
    except OSError:
        return items

    def reparse(e):
        try:
            return bool(getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)
        except OSError:
            return True

    for e in entries:
        if cancel():
            break
        try:
            if e.is_symlink() or reparse(e):
                continue
            if e.is_dir(follow_symlinks=False):
                total, stack = 0, [e.path]
                while stack:
                    if cancel():
                        break
                    cur = stack.pop()
                    try:
                        with os.scandir(cur) as it:
                            for c in it:
                                try:
                                    if c.is_symlink() or reparse(c):
                                        continue
                                    if c.is_dir(follow_symlinks=False):
                                        stack.append(c.path)
                                    else:
                                        sz = c.stat(follow_symlinks=False).st_size
                                        total += sz
                                        state["files"] += 1
                                        state["bytes"] += sz
                                except OSError:
                                    pass
                    except OSError:
                        pass
                items.append((e.name, total, True))
            else:
                sz = e.stat(follow_symlinks=False).st_size
                state["files"] += 1
                state["bytes"] += sz
                items.append((e.name, sz, False))
        except OSError:
            continue
    return items


# ════════════════════════════════════════════════════════════
# OUTILS RÉSEAU
# ════════════════════════════════════════════════════════════
COMMON_PORTS = [20, 21, 22, 23, 25, 53, 67, 68, 69, 80, 88, 110, 111, 123, 135, 137, 138, 139,
                143, 161, 389, 443, 445, 465, 514, 587, 631, 636, 873, 993, 995, 1080, 1194,
                1433, 1521, 1723, 1883, 2049, 2375, 3000, 3306, 3389, 5000, 5060, 5432, 5555,
                5900, 5985, 6379, 8000, 8008, 8080, 8443, 8888, 9000, 9090, 9100, 9200, 10000, 27017]


def parse_ports(spec):
    ports = set()
    for part in re.split(r"[,\s;]+", (spec or "").strip()):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a), int(b)
            if a > b:
                a, b = b, a
            if a < 1 or b > 65535:
                raise ValueError("Ports valides : 1 à 65535")
            ports.update(range(a, b + 1))
        else:
            p = int(part)
            if p < 1 or p > 65535:
                raise ValueError("Ports valides : 1 à 65535")
            ports.add(p)
    if not ports:
        raise ValueError("Aucun port indiqué")
    return sorted(ports)


def scan_ports(host, ports, cancel=lambda: False, progress=None, timeout=0.4, workers=200):
    def probe(p):
        if cancel():
            return None
        try:
            with socket.create_connection((host, p), timeout=timeout):
                return p
        except OSError:
            return None
    found = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for i, r in enumerate(ex.map(probe, ports)):
            if r:
                found.append(r)
            if progress and (i % 25 == 0 or i == len(ports) - 1):
                progress(i + 1, len(ports))
    return sorted(found)


def service_name(port):
    try:
        return socket.getservbyport(port, "tcp")
    except OSError:
        return "—"


def valid_ip(s):
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


def parse_mac(s):
    h = re.sub(r"[^0-9A-Fa-f]", "", s or "")
    if len(h) != 12:
        raise ValueError("Adresse MAC invalide (12 caractères hexadécimaux)")
    return bytes.fromhex(h)


def magic_packet(mac):
    return b"\xff" * 6 + parse_mac(mac) * 16


def send_wol(mac, broadcast="255.255.255.255", port=9):
    if not valid_ip(broadcast):
        raise ValueError("Adresse de broadcast invalide")
    pkt = magic_packet(mac)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(pkt, (broadcast, port))


def format_mac(mac):
    return "-".join(f"{b:02X}" for b in parse_mac(mac))


def parse_arp(text):
    rows = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:[-:][0-9a-fA-F]{2}){5})\s+(\S+)", line)
        if not m:
            continue
        ip, mac, typ = m.groups()
        mac = mac.replace(":", "-").upper()
        if mac.startswith(("FF-FF", "01-00-5E", "33-33")):
            continue
        rows.append({"ip": ip, "mac": mac, "type": typ})
    return rows


def speed_latency(host="speed.cloudflare.com", port=443, n=5, timeout=3):
    times = []
    for _ in range(n):
        t = time.perf_counter()
        try:
            socket.create_connection((host, port), timeout=timeout).close()
            times.append((time.perf_counter() - t) * 1000)
        except OSError:
            pass
    return sum(times) / len(times) if times else None


def speed_download(url, max_seconds=15, progress=None):
    req = urllib.request.Request(url, headers={"User-Agent": "PCTool/1.3"})
    t0, total = time.perf_counter(), 0
    with urllib.request.urlopen(req, timeout=15) as r:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            total += len(chunk)
            el = time.perf_counter() - t0
            if progress:
                progress(total, el)
            if el > max_seconds:
                break
    el = max(time.perf_counter() - t0, 1e-6)
    return total * 8 / el / 1e6


def speed_upload(url, nbytes=8 * 1024 * 1024):
    req = urllib.request.Request(url, data=b"\0" * nbytes, method="POST",
                                 headers={"User-Agent": "PCTool/1.3",
                                          "Content-Type": "application/octet-stream"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    el = max(time.perf_counter() - t0, 1e-6)
    return nbytes * 8 / el / 1e6


# ════════════════════════════════════════════════════════════
# ÉCRANS BLEUS
# ════════════════════════════════════════════════════════════
BUGCHECKS = {
    0x0A:  ("IRQL_NOT_LESS_OR_EQUAL", "Pilote ou matériel défectueux : mettez à jour les pilotes, testez la RAM."),
    0x19:  ("BAD_POOL_HEADER", "Corruption mémoire : pilote fautif ou RAM."),
    0x1A:  ("MEMORY_MANAGEMENT", "Souvent la RAM : lancez MemTest86 / Diagnostic de mémoire Windows."),
    0x1E:  ("KMODE_EXCEPTION_NOT_HANDLED", "Pilote en mode noyau : mettre à jour/retirer le dernier pilote installé."),
    0x3B:  ("SYSTEM_SERVICE_EXCEPTION", "Pilote ou logiciel de sécurité/graphique : mettre à jour les pilotes GPU."),
    0x50:  ("PAGE_FAULT_IN_NONPAGED_AREA", "RAM défectueuse ou pilote : testez la mémoire."),
    0x7A:  ("KERNEL_DATA_INPAGE_ERROR", "Disque ou câble SATA/NVMe : vérifiez la santé du disque (SMART)."),
    0x7E:  ("SYSTEM_THREAD_EXCEPTION_NOT_HANDLED", "Pilote (souvent graphique/réseau) : mise à jour ou retour arrière."),
    0x9F:  ("DRIVER_POWER_STATE_FAILURE", "Pilote et gestion d'énergie : désactivez le démarrage rapide, mettez à jour."),
    0xC2:  ("BAD_POOL_CALLER", "Pilote qui utilise mal la mémoire : mettre à jour les pilotes."),
    0xD1:  ("DRIVER_IRQL_NOT_LESS_OR_EQUAL", "Pilote réseau/périphérique : mettre à jour ou réinstaller."),
    0xEF:  ("CRITICAL_PROCESS_DIED", "Processus système critique arrêté : lancez sfc /scannow et DISM."),
    0xF4:  ("CRITICAL_OBJECT_TERMINATION", "Disque système ou processus critique : vérifiez le disque."),
    0x101: ("CLOCK_WATCHDOG_TIMEOUT", "Processeur : BIOS à jour, overclock à retirer, température."),
    0x124: ("WHEA_UNCORRECTABLE_ERROR", "Erreur matérielle (CPU, RAM, alimentation, surchauffe)."),
    0x133: ("DPC_WATCHDOG_VIOLATION", "Pilote ou firmware SSD : mettre à jour les pilotes de stockage."),
    0x139: ("KERNEL_SECURITY_CHECK_FAILURE", "Corruption mémoire/pilote : mettre à jour pilotes et Windows."),
    0x154: ("UNEXPECTED_STORE_EXCEPTION", "Disque ou pilote de stockage : vérifiez le disque."),
}


def parse_bugcheck(msg):
    """Renvoie (code_int|None, nom, conseil)."""
    m = re.search(r"0x[0-9a-fA-F]{8}", msg or "")
    if not m:
        return None, "Inconnu", ""
    code = int(m.group(0), 16)
    name, tip = BUGCHECKS.get(code, ("Code inconnu", "Recherchez ce code d'arrêt sur le site de Microsoft."))
    return code, name, tip


# ════════════════════════════════════════════════════════════
# CATALOGUE D'APPLICATIONS (winget)
# ════════════════════════════════════════════════════════════
APP_CATALOG = {
    "Navigateurs": [
        ("Google.Chrome", "Google Chrome", "Navigateur de Google"),
        ("Mozilla.Firefox", "Firefox", "Navigateur libre de Mozilla"),
        ("Brave.Brave", "Brave", "Navigateur axé confidentialité"),
        ("Mozilla.Thunderbird", "Thunderbird", "Client de messagerie"),
    ],
    "Médias & création": [
        ("VideoLAN.VLC", "VLC", "Lecteur multimédia universel"),
        ("OBSProject.OBSStudio", "OBS Studio", "Enregistrement et streaming"),
        ("Audacity.Audacity", "Audacity", "Édition audio"),
        ("HandBrake.HandBrake", "HandBrake", "Conversion vidéo"),
        ("GIMP.GIMP", "GIMP", "Retouche d'images"),
        ("ShareX.ShareX", "ShareX", "Captures d'écran avancées"),
    ],
    "Développement": [
        ("Python.Python.3.12", "Python 3.12", "Interpréteur Python"),
        ("Microsoft.VisualStudioCode", "VS Code", "Éditeur de code"),
        ("Git.Git", "Git", "Gestion de versions"),
        ("Notepad++.Notepad++", "Notepad++", "Éditeur de texte"),
        ("GitHub.GitHubDesktop", "GitHub Desktop", "Client Git graphique"),
    ],
    "Utilitaires": [
        ("7zip.7zip", "7-Zip", "Archives ZIP/7z/RAR"),
        ("voidtools.Everything", "Everything", "Recherche de fichiers instantanée"),
        ("Microsoft.PowerToys", "PowerToys", "Outils avancés Windows"),
        ("AntibodySoftware.WizTree", "WizTree", "Analyse de l'espace disque"),
        ("REALiX.HWiNFO", "HWiNFO", "Informations matérielles et capteurs"),
        ("CrystalDewWorld.CrystalDiskInfo", "CrystalDiskInfo", "Santé des disques (SMART)"),
        ("Rufus.Rufus", "Rufus", "Clés USB bootables"),
        ("Ventoy.Ventoy", "Ventoy", "USB multi-ISO"),
    ],
    "Admin & réseau": [
        ("PuTTY.PuTTY", "PuTTY", "Client SSH/Telnet"),
        ("WinSCP.WinSCP", "WinSCP", "Transfert SFTP/SCP"),
        ("WiresharkFoundation.Wireshark", "Wireshark", "Analyse de paquets"),
        ("Insecure.Nmap", "Nmap", "Scanner réseau"),
        ("Famatech.AdvancedIPScanner", "Advanced IP Scanner", "Scan du réseau local"),
        ("Mobatek.MobaXterm", "MobaXterm", "Terminal et outils distants"),
        ("Microsoft.Sysinternals.ProcessExplorer", "Process Explorer", "Gestionnaire de tâches avancé"),
        ("Microsoft.Sysinternals.Autoruns", "Autoruns", "Tout ce qui démarre avec Windows"),
    ],
    "Sécurité": [
        ("KeePassXCTeam.KeePassXC", "KeePassXC", "Gestionnaire de mots de passe local"),
        ("Bitwarden.Bitwarden", "Bitwarden", "Gestionnaire de mots de passe"),
        ("Malwarebytes.Malwarebytes", "Malwarebytes", "Analyse anti-malware"),
    ],
    "Communication": [
        ("Discord.Discord", "Discord", "Discussion vocale/texte"),
        ("Telegram.TelegramDesktop", "Telegram", "Messagerie"),
        ("Zoom.Zoom", "Zoom", "Visioconférence"),
        ("AnyDesk.AnyDesk", "AnyDesk", "Prise en main à distance"),
    ],
}
WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{1,100}$")


# ════════════════════════════════════════════════════════════
# v1.3 — PAGES SUPPLÉMENTAIRES (mixin de App)
# ════════════════════════════════════════════════════════════
def ps_run(script, env=None, timeout=60):
    """PowerShell sans shell ; renvoie (code, texte)."""
    return run_capture(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script],
        timeout=timeout, env={**os.environ, **(env or {})}, enc="utf-8")


_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")
_SVC_RE = re.compile(r"^[A-Za-z0-9_.$\-]{1,256}$")
HOSTS_PATH = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")
HOSTS_BACKUPS = os.path.join(APP_DIR, "hosts_backups")
CRITICAL_SERVICES = {
    "rpcss", "rpceptmapper", "dcomlaunch", "lsm", "samss", "eventlog", "plugplay", "winmgmt",
    "bfe", "mpssvc", "cryptsvc", "dhcp", "dnscache", "gpsvc", "profsvc", "schedule",
    "usermanager", "staterepository", "power", "systemeventsbroker", "timebrokersvc",
    "lanmanworkstation", "nsi", "brokerinfrastructure", "coremessagingregistrar", "trustedinstaller",
    "windefend", "wuauserv", "sens", "themes", "audiosrv", "audioendpointbuilder",
}
HIST_STATUS = {"ok": "✔ Réussi", "warn": "⚠ Avertissement", "error": "✖ Erreur", "info": "• Info"}


class ExtraMixin:
    # ════════════════════════════════════════════════════════
    # AIDES D'INTERFACE
    # ════════════════════════════════════════════════════════
    def _x_ui(self, fn):
        try:
            self.after(0, fn)
        except Exception:
            log_ignored()

    def _tip(self, widget, text):
        """Attache une bulle d'aide au survol du widget."""
        try:
            Tooltip(widget, text, app=self)
        except Exception:
            log_ignored()

    def _x_page(self, key, title, subtitle=""):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages[key] = page
        self._mk_section_title(page, title, subtitle)
        if not is_admin():
            self._x_admin_banner(page)
        return page

    def _x_admin_banner(self, parent):
        b = ctk.CTkFrame(parent, fg_color=self.CARD, corner_radius=10,
                         border_width=1, border_color=ORANGE)
        b.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(b, text="🛡  Mode utilisateur : certaines actions (services, hosts, disques…) "
                             "demandent de lancer PC Tool en administrateur.",
                     font=FONT_SMALL, text_color=ORANGE, wraplength=820, justify="left"
                     ).pack(anchor="w", padx=14, pady=8)

    def _x_card(self, parent, title, subtitle="", accent=None, expand=False):
        card = ctk.CTkFrame(parent, fg_color=self.CARD, corner_radius=12,
                            border_width=1, border_color=accent or self.BORDER)
        card.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=(0, 10))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(head, text=title, font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(head, text=subtitle, font=FONT_SMALL, text_color=self.MUTED,
                         wraplength=820, justify="left").pack(anchor="w", pady=(2, 0))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="both" if expand else "x", expand=expand, padx=16, pady=(10, 14))
        return body

    def _x_btn(self, parent, text, cmd, kind="primary", width=None, height=34):
        colors = {
            "primary": (BLUE, BLUE2, "#ffffff", 0),
            "success": (GREEN2, GREEN, "#ffffff", 0),
            "danger":  (RED2, RED, "#ffffff", 0),
            "warn":    (ORANGE, "#e65100", "#000000", 0),
            "ghost":   (self.RAISED, self.BORDER, self.TEXT, 1),
        }
        fg, hov, tc, bw = colors[kind]
        kw = dict(text=text, command=cmd, fg_color=fg, hover_color=hov, text_color=tc,
                  font=FONT_SMALL, corner_radius=8, height=height,
                  border_width=bw, border_color=self.BORDER)
        if width:
            kw["width"] = width
        return ctk.CTkButton(parent, **kw)

    def _x_tile(self, parent, label, value="—", color=None):
        t = ctk.CTkFrame(parent, fg_color=self.CARD, corner_radius=12,
                         border_width=1, border_color=self.BORDER)
        v = ctk.CTkLabel(t, text=value, font=FONT_MED, text_color=color or self.TEXT)
        v.pack(padx=14, pady=(10, 0))
        ctk.CTkLabel(t, text=label, font=FONT_TINY, text_color=self.MUTED).pack(padx=14, pady=(0, 10))
        return t, v

    def _x_textbox(self, parent, height=150):
        tb = ctk.CTkTextbox(parent, height=height, fg_color=self.RAISED, text_color=self.TEXT,
                            font=FONT_MONO, border_color=self.BORDER, border_width=1, corner_radius=8)
        return tb

    def _x_set_text(self, tb, text):
        try:
            tb.configure(state="normal")
            tb.delete("0.0", "end")
            tb.insert("end", text)
        except Exception:
            log_ignored()

    def _stream(self, args, enc="cp850", timeout=1800):
        """Exécute `args` (liste, sans shell), envoie les lignes dans la console. -> (code, texte)."""
        try:
            p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 creationflags=NO_WINDOW)
        except FileNotFoundError:
            self._log(f"✖  Commande introuvable : {args[0]}")
            return -1, ""
        except OSError as e:
            self._log(f"✖  {e}")
            return -1, ""
        t0, buf = time.time(), []
        for raw in p.stdout:
            d = raw.decode(enc, errors="replace").rstrip()
            if time.time() - t0 > timeout:
                p.kill()
                self._log("✖  Délai dépassé")
                return -1, "\n".join(buf)
            if not d.strip() or re.fullmatch(r"[\s\-\\|/█▒▓░]*", d):
                continue
            buf.append(d)
            self._log("   " + d)
        p.wait()
        return p.returncode, "\n".join(buf)

    # ════════════════════════════════════════════════════════
    # HISTORIQUE : capture des actions
    # ════════════════════════════════════════════════════════
    def _hist_init(self):
        self.history = HistoryStore()
        self._hist_refresh_job = None
        install_history_thread_hook()
        self._install_button_hook()

    def _install_button_hook(self):
        ctk.CTkButton._pc_app = self
        if getattr(ctk.CTkButton, "_pc_hooked", False):
            return
        orig = ctk.CTkButton.__init__

        def init(btn, master, *a, **kw):
            app = getattr(ctk.CTkButton, "_pc_app", None)
            cmd = kw.get("command")
            if callable(cmd) and app is not None:
                kw["command"] = app._wrap_action(kw.get("text", ""), cmd)
            orig(btn, master, *a, **kw)
        ctk.CTkButton.__init__ = init
        ctk.CTkButton._pc_hooked = True

    def _wrap_action(self, label, fn):
        if getattr(fn, "_hist_wrapped", False):
            return fn
        name = clean_label(label)

        def run(*a, **kw):
            if getattr(_HCTX, "cur", None) is not None or not name:
                return fn(*a, **kw)
            ctx = HistCtx(self.history, name, self._current or "", self._hist_changed)
            _HCTX.cur = ctx
            try:
                return fn(*a, **kw)
            finally:
                _HCTX.cur = None
                ctx.invoker_returned()
                if not ctx.done:
                    try:
                        self.after(180000, ctx.force)
                    except Exception:
                        log_ignored()
        run._hist_wrapped = True
        return run

    def _hist_instant(self, msg):
        label = re.sub(r"^[▶\s]+", "", msg).rstrip("… .").strip()
        if not label:
            return
        self.history.add({"id": uuid.uuid4().hex[:8],
                          "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                          "cat": self._current or "", "action": label[:120],
                          "status": "info", "dur": None, "lines": []})
        self._hist_changed()

    def _hist_changed(self):
        try:
            self.after(0, self._hist_refresh_soon)
        except Exception:
            pass

    def _hist_refresh_soon(self):
        if self._current != "Historique" or self._hist_refresh_job:
            return
        self._hist_refresh_job = self.after(400, self._hist_do_refresh)

    # ════════════════════════════════════════════════════════
    # HISTORIQUE : page
    # ════════════════════════════════════════════════════════
    def _build_page_historique(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Historique"] = page
        self._mk_section_title(page, "📋  Historique", "Chaque action est enregistrée avec son résultat et sa durée.")

        stats = ctk.CTkFrame(page, fg_color="transparent")
        stats.pack(fill="x", padx=14, pady=(0, 8))
        stats.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="hs")
        self._hist_tiles = {}
        for i, (key, label, color) in enumerate([("total", "Actions", BLUE), ("okrate", "Réussite", GREEN),
                                                 ("errors", "Erreurs", RED), ("avg", "Durée moyenne", ORANGE)]):
            tile, val = self._x_tile(stats, label, "—", color)
            tile.grid(row=0, column=i, padx=4, sticky="ew")
            self._hist_tiles[key] = val

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 8))
        self._hist_search = ctk.CTkEntry(bar, placeholder_text="🔍  Filtrer…", width=210, height=32,
                                         fg_color=self.RAISED, text_color=self.TEXT,
                                         border_color=self.BORDER, font=FONT_SMALL)
        self._hist_search.pack(side="left", padx=(0, 8))
        self._hist_search.bind("<KeyRelease>", lambda e: self._hist_refresh_soon_force())
        self._hist_cat = ctk.CTkOptionMenu(bar, values=["Toutes les pages"], width=160, height=32,
                                           fg_color=self.RAISED, button_color=self.BORDER,
                                           text_color=self.TEXT, font=FONT_SMALL,
                                           command=lambda _: self._hist_do_refresh())
        self._hist_cat.pack(side="left", padx=(0, 8))
        self._hist_status = ctk.CTkSegmentedButton(
            bar, values=["Tous", "Réussi", "Avert.", "Erreur"], height=32, font=FONT_SMALL,
            selected_color=BLUE, command=lambda _: self._hist_do_refresh())
        self._hist_status.set("Tous")
        self._hist_status.pack(side="left", padx=(0, 8))
        self._hist_period = ctk.CTkOptionMenu(bar, values=["Aujourd'hui", "7 jours", "30 jours", "Tout"],
                                              width=120, height=32, fg_color=self.RAISED,
                                              button_color=self.BORDER, text_color=self.TEXT,
                                              font=FONT_SMALL, command=lambda _: self._hist_do_refresh())
        self._hist_period.set("7 jours")
        self._hist_period.pack(side="left")
        self._x_btn(bar, "🗑  Vider", self._clear_historique, "danger", 90, 32).pack(side="right")
        self._x_btn(bar, "⬇  Exporter CSV", self._hist_export, "ghost", 130, 32).pack(side="right", padx=(0, 8))
        self._x_btn(bar, "🔄", self._hist_do_refresh, "ghost", 40, 32).pack(side="right", padx=(0, 8))

        tabs = ctk.CTkTabview(page, fg_color=self.SURFACE, segmented_button_selected_color=BLUE,
                              segmented_button_selected_hover_color=BLUE2, corner_radius=10)
        tabs.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        t_act, t_raw, t_err = tabs.add("Actions"), tabs.add("Journal brut"), tabs.add("Erreurs internes")

        self._hist_table = DataTable(
            t_act, self,
            [("st", "Statut", 130, "w"), ("ts", "Date & heure", 150, "w"), ("cat", "Page", 130, "w"),
             ("action", "Action", 380, "w"), ("dur", "Durée", 90, "e")],
            height=12, on_select=self._hist_select)
        self._hist_table.pack(fill="both", expand=True, pady=(0, 8))
        self._hist_detail = self._x_textbox(t_act, 130)
        self._hist_detail.pack(fill="x")
        self.histo_box = self._x_textbox(t_raw, 300)
        self.histo_box.pack(fill="both", expand=True)
        self._hist_err_box = self._x_textbox(t_err, 300)
        self._hist_err_box.pack(fill="both", expand=True)
        self._hist_do_refresh()

    def _hist_refresh_soon_force(self):
        if self._hist_refresh_job:
            try:
                self.after_cancel(self._hist_refresh_job)
            except Exception:
                pass
        self._hist_refresh_job = self.after(250, self._hist_do_refresh)

    def _hist_filtered(self):
        entries = self.history.snapshot()
        now = datetime.now()
        per = self._hist_period.get()
        if per == "Aujourd'hui":
            limit = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif per == "7 jours":
            limit = now - timedelta(days=7)
        elif per == "30 jours":
            limit = now - timedelta(days=30)
        else:
            limit = None
        st = {"Tous": None, "Réussi": "ok", "Avert.": "warn", "Erreur": "error"}[self._hist_status.get()]
        cat = self._hist_cat.get()
        q = self._hist_search.get().strip().lower()
        out = []
        for e in reversed(entries):
            if limit:
                try:
                    if datetime.strptime(e["ts"], "%Y-%m-%d %H:%M:%S") < limit:
                        break
                except ValueError:
                    continue
            if st and e.get("status") != st:
                continue
            if cat != "Toutes les pages" and (e.get("cat") or "—") != cat:
                continue
            if q and q not in (e.get("action", "") + " " + e.get("cat", "") + " " +
                               " ".join(e.get("lines", []))).lower():
                continue
            out.append(e)
        return out

    def _hist_do_refresh(self):
        self._hist_refresh_job = None
        try:
            cats = sorted({e.get("cat") or "—" for e in self.history.snapshot()})
            cur = self._hist_cat.get()
            self._hist_cat.configure(values=["Toutes les pages"] + cats)
            if cur not in cats:
                self._hist_cat.set("Toutes les pages")
            rows_e = self._hist_filtered()
            tag = {"ok": "ok", "warn": "warn", "error": "error", "info": "muted"}
            rows = [{"st": HIST_STATUS.get(e.get("status"), "•"), "ts": e.get("ts", ""),
                     "cat": e.get("cat") or "—", "action": e.get("action", ""),
                     "dur": human_duration(e.get("dur")), "_e": e, "_tag": tag.get(e.get("status"), "")}
                    for e in rows_e]
            self._hist_table.set_rows(rows, tag_fn=lambda r: r["_tag"])
            n = len(rows_e)
            errs = sum(1 for e in rows_e if e.get("status") == "error")
            okn = sum(1 for e in rows_e if e.get("status") == "ok")
            durs = [e["dur"] for e in rows_e if isinstance(e.get("dur"), (int, float))]
            self._hist_tiles["total"].configure(text=str(n))
            self._hist_tiles["errors"].configure(text=str(errs))
            self._hist_tiles["okrate"].configure(text=f"{round(100 * okn / n)} %" if n else "—")
            self._hist_tiles["avg"].configure(text=human_duration(sum(durs) / len(durs)) if durs else "—")
            self._x_set_text(self._hist_detail, "Sélectionnez une ligne pour voir le détail.")
            self._hist_load_raw()
        except Exception as e:
            self._log_exc("historique", e)

    def _hist_load_raw(self):
        def tail(path, maxbytes=300_000):
            try:
                with open(path, "rb") as f:
                    f.seek(0, os.SEEK_END)
                    size = f.tell()
                    f.seek(max(0, size - maxbytes))
                    return f.read().decode("utf-8", errors="replace")
            except OSError:
                return ""
        raw = tail(LOG_FILE) or "Aucun journal."
        self._x_set_text(self.histo_box, raw)
        try:
            self.histo_box.see("end")
        except Exception:
            pass
        self._x_set_text(self._hist_err_box, tail(ERR_LOG_FILE, 120_000) or "Aucune erreur interne enregistrée. ✔")

    def _hist_select(self, row):
        if not row:
            return
        e = row["_e"]
        head = (f"{e.get('action', '')}\n"
                f"Page : {e.get('cat') or '—'}   •   {e.get('ts', '')}   •   "
                f"Durée : {human_duration(e.get('dur'))}   •   {HIST_STATUS.get(e.get('status'), '')}\n"
                + "─" * 60 + "\n")
        body = "\n".join(e.get("lines", [])) or "(aucun détail enregistré)"
        self._x_set_text(self._hist_detail, head + body)

    def _hist_export(self):
        rows = self._hist_filtered()
        if not rows:
            messagebox.showinfo("Historique", "Rien à exporter avec ces filtres.", parent=self)
            return
        path = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", initialfile="historique_pctool.csv",
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Date", "Page", "Action", "Statut", "Durée (s)", "Détails"])
                for e in rows:
                    w.writerow([e.get("ts", ""), e.get("cat", ""), e.get("action", ""),
                                e.get("status", ""), e.get("dur", ""), " | ".join(e.get("lines", []))])
            self._log(f"✔  Historique exporté : {path}")
        except OSError as e:
            self._log(f"✖  Export impossible : {e}")

    def _clear_historique(self):
        if not self._confirm("Effacer tout l'historique des actions ?\nCette action est irréversible."):
            return
        self.history.clear()
        try:
            if os.path.exists(LOG_FILE):
                os.remove(LOG_FILE)
        except OSError:
            log_ignored()
        self._hist_do_refresh()

    # ════════════════════════════════════════════════════════
    # NAVIGATION GROUPÉE
    # ════════════════════════════════════════════════════════
    NAV_GROUPS = [
        ("GÉNÉRAL",      ["Accueil", "Dashboard", "Système"]),
        ("MAINTENANCE",  ["Nettoyage", "Performance", "Démarrage", "Désinstalleur", "Applications", "Disques"]),
        ("SÉCURITÉ",     ["Sécurité", "Confidentialité", "Services"]),
        ("RÉSEAU",       ["Réseau", "Outils réseau", "PC Distant"]),
        ("MAISON",       ["Maison"]),
        ("OUTILS",       ["Outils Windows", "Pilotes", "Téléchargeur", "Rapport"]),
        ("SUIVI",        ["Historique"]),
    ]

    def _nav_icon_ctk(self, key, active=False):
        """CTkImage de l'icône de nav, teintée accent (actif) ou gris (inactif)."""
        try:
            if active:
                rgb = hex_to_rgb(BLUE)
            else:
                rgb = hex_to_rgb("#aab2c5" if self.settings.get("theme", "dark") == "dark" else "#4b5160")
            pil = render_nav_icon(key, size=20, color=(rgb[0], rgb[1], rgb[2], 255))
            return ctk.CTkImage(light_image=pil, dark_image=pil, size=(20, 20))
        except Exception:
            return None

    # ════════════════════════════════════════════════════════
    # SYSTÈME DE PLUGINS
    # ════════════════════════════════════════════════════════
    def _plugin_dirs(self):
        """Dossiers scannés pour les plugins : embarqué + dossier utilisateur modifiable."""
        dirs = [_resource_path("plugins")]
        user = os.path.join(APP_DIR, "plugins")
        try:
            os.makedirs(user, exist_ok=True)
        except Exception:
            log_ignored()
        dirs.append(user)
        return dirs

    def _plugin_candidates(self):
        """Fichiers plugin disponibles, un par identifiant (nom du fichier sans .py).
        Si un plugin existe à la fois dans l'app et dans le dossier utilisateur (mise à
        jour venue du magasin), c'est la version la plus récente qui gagne."""
        bundled_dir = _resource_path("plugins")
        found = {}
        for d in self._plugin_dirs():
            if not os.path.isdir(d):
                continue
            source = "bundled" if os.path.normcase(os.path.abspath(d)) == \
                os.path.normcase(os.path.abspath(bundled_dir)) else "user"
            for fn in sorted(os.listdir(d)):
                if not fn.endswith(".py") or fn.startswith("_"):
                    continue
                path = os.path.join(d, fn)
                ver = str(plugin_store.read_plugin_meta(path).get("version", "0"))
                pid = fn[:-3]
                prev = found.get(pid)
                if prev is None or not plugin_store.is_newer(prev["version"], ver):
                    found[pid] = {"id": pid, "file": path, "source": source, "version": ver,
                                  "bundled": (prev or {}).get("bundled", False) or source == "bundled"}
                else:
                    prev["bundled"] = prev["bundled"] or source == "bundled"
        return found

    def _load_plugins(self):
        """Découvre les plugins (.py) et les ajoute comme pages de navigation.
        Un plugin définit un dict PLUGIN {name, icon, version, …} et au moins une des
        fonctions build(app, page) (sa page) ou on_load(app) (service en arrière-plan)."""
        self._plugins = []
        disabled = set(self.settings.get("disabled_plugins", []))
        for pid, cand in sorted(self._plugin_candidates().items()):
            if pid in disabled:
                self._plugins.append(dict(cand, name=pid, key=None, enabled=False, module=None))
                continue
            if self._register_plugin(cand) is None:
                # Présent sur le PC mais en erreur : on le garde dans la liste pour que
                # le magasin ne propose pas de le « réinstaller » en boucle.
                self._plugins.append(dict(cand, name=pid, key=None, enabled=True, module=None, error=True))
        names = [p["key"] for p in self._plugins if p.get("key")]
        self._nav_groups = list(self.NAV_GROUPS) + [("PLUGINS", ["Magasin"] + names)]
        if names:
            try: self._log(f"🧩  {len(names)} plugin(s) chargé(s) : " + ", ".join(names))
            except Exception: log_ignored()

    def _register_plugin(self, cand):
        """Charge un fichier plugin, construit sa page et lance son service éventuel.
        Retourne l'entrée enregistrée (ou None si le plugin est invalide)."""
        import importlib.util
        pid, path = cand["id"], cand["file"]
        try:
            spec = importlib.util.spec_from_file_location(
                f"pctool_plugin_{pid}_{int(time.time()*1000)}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:
            self._log_exc(f"plugin load {pid}", e)
            return None
        build_fn = getattr(mod, "build", None)
        on_load = getattr(mod, "on_load", None)
        if not callable(build_fn) and not callable(on_load):
            return None
        meta = getattr(mod, "PLUGIN", {}) or {}
        name = str(meta.get("name") or pid)
        entry = dict(cand, name=name, key=None, enabled=True, module=mod,
                     version=str(meta.get("version", cand.get("version", "0"))))
        if callable(build_fn):
            key = name if name not in self._pages else f"{name} ·plugin"
            self._lang_pages[key] = (name, meta.get("icon", "_plugin"))
            page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
            self._pages[key] = page
            try:
                build_fn(self, page)
            except Exception as e:
                self._log_exc(f"plugin build {name}", e)
                ctk.CTkLabel(page, text=f"⚠ Erreur dans le plugin « {name} » :\n{e}",
                             font=FONT_SMALL, text_color=RED, justify="left").pack(padx=20, pady=20)
            entry["key"] = key
        if callable(on_load):
            try:
                on_load(self)
            except Exception as e:
                self._log_exc(f"plugin on_load {name}", e)
        self._plugins = [p for p in getattr(self, "_plugins", []) if p["id"] != pid] + [entry]
        return entry

    def _unregister_plugin(self, pid):
        """Retire un plugin de l'interface (page + menu) sans redémarrer.
        Retourne True si le plugin a pu s'arrêter proprement (on_unload)."""
        entry = next((p for p in getattr(self, "_plugins", []) if p["id"] == pid), None)
        if entry is None:
            return True
        clean = True
        mod = entry.get("module")
        if mod is not None:
            fn = getattr(mod, "on_unload", None)
            if callable(fn):
                try: fn(self)
                except Exception as e: self._log_exc(f"plugin on_unload {pid}", e)
            elif callable(getattr(mod, "on_load", None)):
                clean = False     # service en arrière-plan sans arrêt prévu
        key = entry.get("key")
        if key:
            if self._current == key:
                self._show("Magasin")
            self._nav_remove(key)
            page = self._pages.pop(key, None)
            if page is not None:
                try: page.destroy()
                except Exception: log_ignored()
            self._lang_pages.pop(key, None)
            if key in self._nav_order:
                self._nav_order.remove(key)
            rec = getattr(self, "_recent_pages", None)
            if rec is not None and key in rec:
                rec.remove(key)
                self._render_recent()
        self._plugins = [p for p in self._plugins if p["id"] != pid]
        return clean

    def _plugin_activate_live(self, cand):
        """Charge un plugin pendant que l'app tourne et l'ajoute au menu."""
        entry = self._register_plugin(cand)
        if entry and entry.get("key"):
            self._nav_order.append(entry["key"])
            self._nav_add(entry["key"], "PLUGINS")
            self._repack_nav(self._mode_visible())
        return entry

    def _build_nav(self, parent):
        self._nav_rows, self._nav_group_lbls = {}, []
        self._nav_icon_imgs = {}
        self._nav_parent = parent
        for group, names in getattr(self, "_nav_groups", self.NAV_GROUPS):
            lbl = ctk.CTkLabel(parent, text=group, font=(UI_FONT, 10, "bold"), text_color=self.MUTED, anchor="w")
            self._nav_group_lbls.append((lbl, [n for n in names if n in self._lang_pages]))
            for name in names:
                if name in self._lang_pages:
                    self._nav_make_row(name)
        self._repack_nav(set(self._nav_order))

    def _nav_make_row(self, name):
        label, icon = self._lang_pages[name]
        row = ctk.CTkFrame(self._nav_parent, fg_color="transparent", height=40)
        marker = ctk.CTkFrame(row, width=4, height=24, corner_radius=2, fg_color="transparent")
        marker.pack(side="left", padx=(6, 0))
        img = self._nav_icon_ctk(name, active=False)
        self._nav_icon_imgs[name] = img
        b = ctk.CTkButton(row, text=f"   {label}", image=img, compound="left",
                          command=lambda n=name: self._show(n),
                          fg_color="transparent", hover_color=self.RAISED, text_color=self.MUTED,
                          font=FONT_BODY, anchor="w", corner_radius=8, height=38, border_width=0)
        b.pack(side="left", fill="x", expand=True, padx=(4, 6))
        row._marker = marker
        self._nav_rows[name] = row
        self._nav_btns[name] = b

    def _nav_add(self, name, group):
        """Ajoute une entrée de menu à un groupe existant (plugin installé à chaud)."""
        self._nav_make_row(name)
        for _lbl, names in self._nav_group_lbls:
            if _lbl.cget("text") == group:
                names.append(name)
                return
        lbl = ctk.CTkLabel(self._nav_parent, text=group, font=(UI_FONT, 10, "bold"),
                           text_color=self.MUTED, anchor="w")
        self._nav_group_lbls.append((lbl, [name]))

    def _nav_remove(self, name):
        row = self._nav_rows.pop(name, None)
        self._nav_btns.pop(name, None)
        self._nav_icon_imgs.pop(name, None)
        if row is not None:
            try: row.destroy()
            except Exception: log_ignored()
        for _lbl, names in self._nav_group_lbls:
            if name in names:
                names.remove(name)

    def _repack_nav(self, visible):
        for lbl, _names in self._nav_group_lbls:
            lbl.pack_forget()
        for row in self._nav_rows.values():
            row.pack_forget()
        for lbl, names in self._nav_group_lbls:
            shown = [n for n in names if n in visible]
            if not shown:
                continue
            lbl.pack(fill="x", padx=16, pady=(12, 2))
            for n in shown:
                self._nav_rows[n].pack(fill="x", pady=1)

    def _nav_set_active(self, name, active):
        row = self._nav_rows.get(name)
        if row is not None:
            row._marker.configure(fg_color=BLUE if active else "transparent")
        btn = self._nav_btns.get(name)
        if btn is not None:
            img = self._nav_icon_ctk(name, active=active)
            if img is not None:
                self._nav_icon_imgs[name] = img
                try: btn.configure(image=img)
                except Exception: log_ignored()

    # ── Mode d'affichage Simple / Expert ─────────────────────
    # Pages gardées en mode "Simple" (l'essentiel pour un débutant).
    # Les pages ajoutées par des plugins sont toujours affichées.
    SIMPLE_PAGES = {
        "Accueil", "Dashboard", "Nettoyage", "Sécurité", "Démarrage",
        "Désinstalleur", "Applications", "PC Distant", "Maison", "Historique",
        "Magasin",
    }

    def _mode_visible(self):
        """Ensemble des pages à afficher selon le mode courant."""
        if self.settings.get("ui_mode", "simple") == "expert":
            return set(self._nav_order)
        keep = set(self.SIMPLE_PAGES)
        for p in getattr(self, "_plugins", []):
            if p.get("key"):
                keep.add(p["key"])
        return keep & set(self._nav_order)

    def _apply_ui_mode(self):
        """Replie la navigation sur le mode courant ; revient à l'Accueil si besoin."""
        vis = self._mode_visible()
        self._repack_nav(vis)
        if self._current and self._current not in vis:
            self._show("Accueil")

    def _on_mode_change(self, value):
        self.settings["ui_mode"] = "expert" if value == "Expert" else "simple"
        try: save_settings(self.settings)
        except Exception: log_ignored()
        self._apply_ui_mode()
        self._log("🧭  Mode d'affichage : " +
                  ("Expert — toutes les pages" if value == "Expert" else "Simple — l'essentiel"))

    # ════════════════════════════════════════════════════════
    # PAGE  APPLICATIONS (winget)
    # ════════════════════════════════════════════════════════
    def _build_page_applications(self):
        page = self._x_page("Applications", "📦  Applications",
                            "Installez vos logiciels courants d'un coup, via winget.")
        self._app_vars = {}
        body = self._x_card(page, "Installation groupée",
                            "Cochez les logiciels puis lancez l'installation. Certaines installations "
                            "peuvent afficher une fenêtre de confirmation Windows (UAC).", accent=BLUE)
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        self._apps_search = ctk.CTkEntry(row, placeholder_text="🔍  Filtrer la liste…", width=240, height=34,
                                         fg_color=self.RAISED, text_color=self.TEXT,
                                         border_color=self.BORDER, font=FONT_SMALL)
        self._apps_search.pack(side="left", padx=(0, 10))
        self._apps_search.bind("<KeyRelease>", lambda e: self._apps_render())
        self._x_btn(row, "⬇  Installer la sélection", self._apps_install, "success", 190).pack(side="left", padx=(0, 8))
        self._x_btn(row, "Tout décocher", self._apps_clear, "ghost", 120).pack(side="left", padx=(0, 8))
        self._x_btn(row, "🔄  Tout mettre à jour", self.do_winget, "ghost", 160).pack(side="left")
        pr = ctk.CTkFrame(body, fg_color="transparent")
        pr.pack(fill="x", pady=(10, 0))
        self._apps_bar = ctk.CTkProgressBar(pr, height=8, corner_radius=4, progress_color=GREEN, fg_color=self.BORDER)
        self._apps_bar.set(0)
        self._apps_bar.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self._apps_lbl = ctk.CTkLabel(pr, text="Prêt", font=FONT_SMALL, text_color=self.MUTED, width=230, anchor="w")
        self._apps_lbl.pack(side="left")

        self._apps_area = ctk.CTkFrame(page, fg_color="transparent")
        self._apps_area.pack(fill="x")
        self._apps_render()

        sb = self._x_card(page, "Rechercher dans winget", "Pour une appli absente de la liste.")
        r2 = ctk.CTkFrame(sb, fg_color="transparent")
        r2.pack(fill="x")
        self._apps_q = ctk.CTkEntry(r2, placeholder_text="ex : obsidian", width=260, height=34,
                                    fg_color=self.RAISED, text_color=self.TEXT,
                                    border_color=self.BORDER, font=FONT_SMALL)
        self._apps_q.pack(side="left", padx=(0, 10))
        self._apps_q.bind("<Return>", lambda e: self._apps_search_winget())
        self._x_btn(r2, "🔍  Chercher", self._apps_search_winget, "primary", 120).pack(side="left")
        self._apps_out = self._x_textbox(sb, 170)
        self._apps_out.pack(fill="x", pady=(10, 0))

    def _apps_render(self):
        for w in self._apps_area.winfo_children():
            w.destroy()
        q = self._apps_search.get().strip().lower() if hasattr(self, "_apps_search") else ""
        for cat, apps in APP_CATALOG.items():
            shown = [a for a in apps if not q or q in a[1].lower() or q in a[2].lower() or q in cat.lower()]
            if not shown:
                continue
            body = self._x_card(self._apps_area, cat)
            body.grid_columnconfigure((0, 1), weight=1, uniform="ap")
            for i, (wid, name, desc) in enumerate(shown):
                var = self._app_vars.setdefault(wid, ctk.BooleanVar(value=False))
                ctk.CTkCheckBox(body, text=f"{name}  —  {desc}", variable=var, font=FONT_SMALL,
                                text_color=self.TEXT, fg_color=BLUE, hover_color=BLUE2,
                                border_color=self.BORDER).grid(row=i // 2, column=i % 2, sticky="w", padx=4, pady=5)

    def _apps_clear(self):
        for v in self._app_vars.values():
            v.set(False)

    def _apps_install(self):
        names = {wid: n for apps in APP_CATALOG.values() for wid, n, _d in apps}
        chosen = [wid for wid, v in self._app_vars.items() if v.get() and WINGET_ID_RE.match(wid)]
        if not chosen:
            messagebox.showinfo("Applications", "Cochez au moins un logiciel.", parent=self)
            return
        if not shutil.which("winget"):
            self._log("✖  winget est introuvable (Windows 10/11 à jour requis, « Programme d'installation d'applications »).")
            return
        if not self._confirm(f"Installer {len(chosen)} logiciel(s) ?\n\n" +
                             "\n".join("  • " + names.get(c, c) for c in chosen[:12]) +
                             ("\n  …" if len(chosen) > 12 else "")):
            return

        def t():
            ok = fail = already = 0
            for i, wid in enumerate(chosen):
                nm = names.get(wid, wid)
                self._x_ui(lambda i=i, nm=nm: (self._apps_bar.set(i / len(chosen)),
                                               self._apps_lbl.configure(text=f"{i + 1}/{len(chosen)} · {nm}")))
                self._log(f"▶  Installation de {nm}…")
                rc, out = self._stream(["winget", "install", "--id", wid, "-e", "--silent",
                                        "--accept-package-agreements", "--accept-source-agreements"], enc="utf-8")
                low = out.lower()
                if rc == 0:
                    ok += 1
                    self._log(f"✔  {nm} installé")
                elif "déjà installé" in low or "already installed" in low or "no available upgrade" in low \
                        or "aucune mise à niveau" in low:
                    already += 1
                    self._log(f"   •  {nm} est déjà installé")
                else:
                    fail += 1
                    self._log(f"✖  {nm} : échec (code {rc})")
            self._x_ui(lambda: (self._apps_bar.set(1),
                                self._apps_lbl.configure(text=f"Terminé : {ok} ok · {already} déjà là · {fail} échec(s)")))
            self._log(f"✔  Installation terminée : {ok} installé(s), {already} déjà présent(s), {fail} échec(s).\n")
        self._run_bg("Installation d'applications", t)

    def _apps_search_winget(self):
        q = self._apps_q.get().strip()
        if not q or not re.fullmatch(r"[\w .+\-]{1,60}", q):
            self._x_set_text(self._apps_out, "Saisissez un nom (lettres, chiffres, espaces).")
            return
        if not shutil.which("winget"):
            self._x_set_text(self._apps_out, "winget est introuvable sur ce PC.")
            return
        self._x_set_text(self._apps_out, "Recherche en cours…")

        def t():
            rc, out = run_capture(["winget", "search", q, "--accept-source-agreements"], timeout=60, enc="utf-8")
            self._x_ui(lambda: self._x_set_text(self._apps_out, out.strip() or "Aucun résultat."))
        threading.Thread(target=t, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PAGE  CONFIDENTIALITÉ
    # ════════════════════════════════════════════════════════
    def _build_page_confidentialite(self):
        page = self._x_page("Confidentialité", "🕶  Confidentialité",
                            "Nettoyage des navigateurs, réglages de vie privée Windows, broyeur de fichiers, fichier hosts.")
        self._priv_browsers_card(page)
        self._priv_tweaks_card(page)
        self._priv_shred_card(page)
        self._priv_hosts_card(page)

    # ── Navigateurs ─────────────────────────────────────────
    def _priv_browsers_card(self, page):
        body = self._x_card(page, "🧽  Nettoyage des navigateurs",
                            "Cache, cookies et historique de Chrome, Edge, Brave, Opera et Firefox. "
                            "Fermez les navigateurs avant de nettoyer.", accent=BLUE)
        found = detect_browsers()
        self._br_vars = {n: ctk.BooleanVar(value=True) for n in found}
        r1 = ctk.CTkFrame(body, fg_color="transparent")
        r1.pack(fill="x")
        ctk.CTkLabel(r1, text="Navigateurs :", font=FONT_SMALL, text_color=self.MUTED, width=100, anchor="w").pack(side="left")
        if not found:
            ctk.CTkLabel(r1, text="aucun détecté", font=FONT_SMALL, text_color=self.MUTED).pack(side="left")
        for n, v in self._br_vars.items():
            ctk.CTkCheckBox(r1, text=n, variable=v, font=FONT_SMALL, text_color=self.TEXT,
                            fg_color=BLUE, hover_color=BLUE2, border_color=self.BORDER, width=80).pack(side="left", padx=(0, 10))
        r2 = ctk.CTkFrame(body, fg_color="transparent")
        r2.pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(r2, text="Éléments :", font=FONT_SMALL, text_color=self.MUTED, width=100, anchor="w").pack(side="left")
        self._br_kinds = {"cache": ctk.BooleanVar(value=True), "cookies": ctk.BooleanVar(value=False),
                          "history": ctk.BooleanVar(value=False)}
        for k, label in (("cache", "Cache"), ("cookies", "Cookies (déconnexions)"), ("history", "Historique de navigation")):
            ctk.CTkCheckBox(r2, text=label, variable=self._br_kinds[k], font=FONT_SMALL, text_color=self.TEXT,
                            fg_color=BLUE, hover_color=BLUE2, border_color=self.BORDER).pack(side="left", padx=(0, 14))
        ctk.CTkLabel(body, text="Firefox : cache et cookies uniquement (l'historique partage sa base avec les favoris).",
                     font=FONT_TINY, text_color=self.MUTED).pack(anchor="w", pady=(6, 0))
        r3 = ctk.CTkFrame(body, fg_color="transparent")
        r3.pack(fill="x", pady=(10, 0))
        self._x_btn(r3, "🔍  Analyser", lambda: self._br_run(False), "ghost", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r3, "🧹  Nettoyer", lambda: self._br_run(True), "primary", 130).pack(side="left", padx=(0, 14))
        self._br_lbl = ctk.CTkLabel(r3, text="", font=FONT_SMALL, text_color=self.MUTED, anchor="w")
        self._br_lbl.pack(side="left", fill="x", expand=True)

    def _br_run(self, clean):
        names = [n for n, v in self._br_vars.items() if v.get()]
        kinds = [k for k, v in self._br_kinds.items() if v.get()]
        if not names or not kinds:
            self._br_lbl.configure(text="Choisissez au moins un navigateur et un élément.", text_color=ORANGE)
            return
        running = []
        try:
            procs = {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])}
            running = [n for n in names if BROWSER_PROCS.get(n, "").lower() in procs]
        except Exception:
            log_ignored()
        if clean:
            msg = f"Nettoyer {', '.join(names)} ({', '.join(kinds)}) ?"
            if "cookies" in kinds:
                msg += "\n\n⚠ Les cookies supprimés vous déconnecteront des sites."
            if running:
                msg += f"\n\n⚠ Ouverts : {', '.join(running)}. Les fichiers verrouillés seront ignorés."
            if not self._confirm(msg):
                return

        def t():
            self._log(f"▶  {'Nettoyage' if clean else 'Analyse'} des navigateurs : {', '.join(names)}")
            total = errs = 0
            for n in names:
                size = 0
                for kind, p in browser_paths(n, kinds):
                    if clean:
                        freed, e = delete_contents(p)
                        size += freed
                        errs += e
                    else:
                        size += path_size(p)
                total += size
                self._log(f"   {n} : {human_size(size)}")
            if clean:
                note = f" ({errs} élément(s) verrouillé(s) ignoré(s))" if errs else ""
                self._log(f"✔  {human_size(total)} libérés{note}\n")
                text = f"✔ {human_size(total)} libérés{note}"
            else:
                self._log(f"✔  {human_size(total)} nettoyables\n")
                text = f"{human_size(total)} nettoyables"
            self._x_ui(lambda: self._br_lbl.configure(text=text, text_color=GREEN))
        self._run_bg("Nettoyage des navigateurs" if clean else "Analyse des navigateurs", t)

    # ── Tweaks vie privée ───────────────────────────────────
    def _priv_tweaks_card(self, page):
        body = self._x_card(page, "🛡  Vie privée Windows (télémétrie, publicités)",
                            "Réglages réversibles : l'ancienne valeur est sauvegardée et peut être restaurée.", accent=GREEN2)
        self._tw_vars, self._tw_chips = {}, {}
        for tw in PRIVACY_TWEAKS:
            row = ctk.CTkFrame(body, fg_color=self.RAISED, corner_radius=8)
            row.pack(fill="x", pady=3)
            var = ctk.BooleanVar(value=False)
            self._tw_vars[tw["id"]] = var
            ctk.CTkCheckBox(row, text="", variable=var, width=24, fg_color=GREEN2, hover_color=GREEN,
                            border_color=self.BORDER).pack(side="left", padx=(10, 4), pady=8)
            txt = ctk.CTkFrame(row, fg_color="transparent")
            txt.pack(side="left", fill="x", expand=True, pady=4)
            ctk.CTkLabel(txt, text=tw["title"] + ("  🛡" if tw.get("admin") else ""),
                         font=FONT_SMALL, text_color=self.TEXT, anchor="w").pack(anchor="w")
            ctk.CTkLabel(txt, text=tw["desc"], font=FONT_TINY, text_color=self.MUTED, anchor="w",
                         wraplength=560, justify="left").pack(anchor="w")
            chip = ctk.CTkLabel(row, text="…", font=FONT_TINY, text_color=self.MUTED, width=110)
            chip.pack(side="right", padx=10)
            self._tw_chips[tw["id"]] = chip
        ctk.CTkLabel(body, text="🛡 = nécessite les droits administrateur.", font=FONT_TINY,
                     text_color=self.MUTED).pack(anchor="w", pady=(4, 0))
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(8, 0))
        self._tw_restore_pt = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(r, text="Créer un point de restauration avant", variable=self._tw_restore_pt,
                        font=FONT_SMALL, text_color=self.TEXT, fg_color=BLUE, hover_color=BLUE2,
                        border_color=self.BORDER).pack(side="left", padx=(0, 14))
        self._x_btn(r, "✔  Appliquer", lambda: self._tw_run(True), "success", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r, "↩  Restaurer", lambda: self._tw_run(False), "ghost", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r, "🔄", self._tw_refresh, "ghost", 40).pack(side="left")
        self._tw_refresh()

    def _tw_refresh(self):
        for tw in PRIVACY_TWEAKS:
            chip = self._tw_chips.get(tw["id"])
            if chip is None:
                continue
            if tweak_applied(tw):
                chip.configure(text="✔ Appliqué", text_color=GREEN)
            else:
                chip.configure(text="— Non appliqué", text_color=self.MUTED)

    def _tw_run(self, apply):
        chosen = [tw for tw in PRIVACY_TWEAKS if self._tw_vars[tw["id"]].get()]
        if not chosen:
            messagebox.showinfo("Confidentialité", "Cochez au moins un réglage.", parent=self)
            return
        if winreg is None:
            self._log("✖  Registre indisponible : cette fonction nécessite Windows.")
            return
        verb = "Appliquer" if apply else "Restaurer"
        if not self._confirm(f"{verb} {len(chosen)} réglage(s) ?"):
            return

        def t():
            self._log(f"▶  {verb} des réglages de confidentialité…")
            if apply and self._tw_restore_pt.get():
                if is_admin():
                    rc, out = ps_run("Checkpoint-Computer -Description 'PCTool vie privee' "
                                     "-RestorePointType MODIFY_SETTINGS", timeout=90)
                    self._log("   ✔  Point de restauration créé" if rc == 0
                              else "   ⚠  Point de restauration non créé (limite de 24 h ou protection désactivée)")
                else:
                    self._log("   ⚠  Point de restauration ignoré (droits administrateur requis)")
            ok = fail = 0
            for tw in chosen:
                good, msg = (apply_tweak if apply else revert_tweak)(tw)
                if good:
                    ok += 1
                    self._log(f"   ✔  {tw['title']} — {msg}")
                else:
                    fail += 1
                    self._log(f"   ✖  {tw['title']} — {msg}")
            self._x_ui(self._tw_refresh)
            self._log(f"✔  Terminé : {ok} réussi(s), {fail} échec(s). Reconnectez-vous pour tout appliquer.\n")
        self._run_bg(f"{verb} les réglages de confidentialité", t)

    # ── Broyeur ─────────────────────────────────────────────
    def _priv_shred_card(self, page):
        body = self._x_card(page, "🔥  Broyeur de fichiers",
                            "Écrase le contenu avant suppression : le fichier devient irrécupérable. "
                            "Sur SSD, l'effacement n'est pas garanti (répartition de l'usure).", accent=RED2)
        self._shred_paths = []
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._x_btn(r, "📄  Fichiers…", self._shred_pick_files, "ghost", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r, "📁  Dossier…", self._shred_pick_dir, "ghost", 120).pack(side="left", padx=(0, 14))
        self._shred_passes = ctk.CTkSegmentedButton(r, values=["1 passe", "3 passes"], selected_color=BLUE, font=FONT_SMALL)
        self._shred_passes.set("1 passe")
        self._shred_passes.pack(side="left", padx=(0, 14))
        self._x_btn(r, "🔥  Détruire", self._shred_run, "danger", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r, "⏹", lambda: setattr(self, "_shred_cancel", True), "ghost", 40).pack(side="left")
        self._shred_lbl = ctk.CTkLabel(body, text="Aucune sélection.", font=FONT_SMALL, text_color=self.MUTED, anchor="w")
        self._shred_lbl.pack(fill="x", pady=(8, 0))
        self._shred_bar = ctk.CTkProgressBar(body, height=8, corner_radius=4, progress_color=RED, fg_color=self.BORDER)
        self._shred_bar.set(0)
        self._shred_bar.pack(fill="x", pady=(6, 0))
        self._shred_cancel = False

    def _shred_pick_files(self):
        p = filedialog.askopenfilenames(parent=self, title="Fichiers à détruire")
        if p:
            self._shred_paths = list(p)
            self._shred_lbl.configure(text=f"{len(p)} fichier(s) sélectionné(s).", text_color=self.TEXT)

    def _shred_pick_dir(self):
        p = filedialog.askdirectory(parent=self, title="Dossier à détruire")
        if p:
            self._shred_paths = [p]
            self._shred_lbl.configure(text=f"Dossier : {p}", text_color=self.TEXT)

    def _shred_run(self):
        if not self._shred_paths:
            messagebox.showinfo("Broyeur", "Choisissez d'abord des fichiers ou un dossier.", parent=self)
            return
        files, _dirs = collect_files(self._shred_paths)
        if not files:
            self._shred_lbl.configure(text="Aucun fichier à détruire.", text_color=ORANGE)
            return
        passes = 3 if self._shred_passes.get().startswith("3") else 1
        if not self._confirm(f"Détruire DÉFINITIVEMENT {len(files)} fichier(s) ({passes} passe(s)) ?\n"
                             "Cette action est irréversible."):
            return
        paths = list(self._shred_paths)
        self._shred_cancel = False

        def t():
            self._log(f"▶  Destruction de {len(files)} fichier(s)…")
            done, nbytes, errs = shred_paths(
                paths, passes,
                progress=lambda i, n: self._x_ui(lambda: self._shred_bar.set(i / max(n, 1))),
                cancel=lambda: self._shred_cancel)
            self._shred_paths = []
            msg = f"✔ {done} fichier(s) détruit(s) ({human_size(nbytes)})" + (f" · {errs} erreur(s)" if errs else "")
            self._x_ui(lambda: self._shred_lbl.configure(text=msg, text_color=GREEN if not errs else ORANGE))
            self._log(msg + "\n" if not errs else f"⚠  {msg}\n")
        self._run_bg("Broyeur de fichiers", t)

    # ── Hosts ───────────────────────────────────────────────
    def _priv_hosts_card(self, page):
        body = self._x_card(page, "📝  Fichier hosts",
                            "Bloquez des domaines (publicités, suivi) ou redirigez-les. Une sauvegarde est faite à chaque enregistrement.")
        self._hosts_box = self._x_textbox(body, 220)
        self._hosts_box.pack(fill="x")
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(10, 0))
        self._hosts_dom = ctk.CTkEntry(r, placeholder_text="domaine à bloquer (ex : tracker.exemple.com)", width=300, height=34,
                                       fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._hosts_dom.pack(side="left", padx=(0, 8))
        self._x_btn(r, "➕  Bloquer", self._hosts_block, "warn", 100).pack(side="left", padx=(0, 14))
        self._x_btn(r, "💾  Enregistrer", self._hosts_save, "success", 130).pack(side="left", padx=(0, 8))
        self._x_btn(r, "🔄  Recharger", self._hosts_load, "ghost", 110).pack(side="left", padx=(0, 8))
        self._x_btn(r, "↩  Dernière sauvegarde", self._hosts_restore, "ghost", 170).pack(side="left")
        self._hosts_load()

    def _hosts_load(self):
        try:
            with open(HOSTS_PATH, "rb") as f:
                text = f.read().decode("utf-8", errors="replace")
        except OSError as e:
            text = f"# Lecture impossible : {e}"
        self._x_set_text(self._hosts_box, text.replace("\r\n", "\n"))

    def _hosts_block(self):
        d = self._hosts_dom.get().strip().lower()
        if not _DOMAIN_RE.match(d):
            self._log("✖  Nom de domaine invalide.")
            return
        cur = self._hosts_box.get("0.0", "end")
        if re.search(r"^\s*0\.0\.0\.0\s+" + re.escape(d) + r"\s*$", cur, re.M):
            self._log(f"   •  {d} est déjà bloqué")
            return
        self._hosts_box.insert("end", ("" if cur.endswith("\n\n") or cur.strip() == "" else "\n") + f"0.0.0.0 {d}\n")
        self._hosts_dom.delete(0, "end")
        self._log(f"   ➕  {d} ajouté (pensez à Enregistrer)")

    def _hosts_backup(self):
        os.makedirs(HOSTS_BACKUPS, exist_ok=True)
        dst = os.path.join(HOSTS_BACKUPS, "hosts_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
        shutil.copy2(HOSTS_PATH, dst)
        return dst

    def _hosts_save(self):
        if not is_admin():
            self._log("✖  Droits administrateur requis pour modifier le fichier hosts.")
            return
        text = self._hosts_box.get("0.0", "end-1c").replace("\r\n", "\n").replace("\n", "\r\n")
        try:
            dst = self._hosts_backup()
            with open(HOSTS_PATH, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            run_capture(["ipconfig", "/flushdns"], timeout=15)
            self._log(f"✔  hosts enregistré (sauvegarde : {dst})")
        except OSError as e:
            self._log(f"✖  Enregistrement impossible : {e}")

    def _hosts_restore(self):
        try:
            files = sorted(os.listdir(HOSTS_BACKUPS))
        except OSError:
            files = []
        if not files:
            self._log("✖  Aucune sauvegarde du fichier hosts.")
            return
        last = os.path.join(HOSTS_BACKUPS, files[-1])
        try:
            with open(last, "rb") as f:
                self._x_set_text(self._hosts_box, f.read().decode("utf-8", errors="replace").replace("\r\n", "\n"))
            self._log(f"   ↩  Sauvegarde chargée : {files[-1]} (cliquez sur Enregistrer pour l'appliquer)")
        except OSError as e:
            self._log(f"✖  {e}")

    # ════════════════════════════════════════════════════════
    # PAGE  DISQUES & SANTÉ
    # ════════════════════════════════════════════════════════
    def _build_page_disques(self):
        page = self._x_page("Disques", "💽  Disques & santé",
                            "État des disques, batterie, optimisation, carte de l'espace et analyse des plantages.")
        self._disk_smart_card(page)
        self._disk_treemap_card(page)
        self._disk_battery_card(page)
        self._disk_optimize_card(page)
        self._disk_bsod_card(page)

    # ── SMART ───────────────────────────────────────────────
    def _disk_smart_card(self, page):
        body = self._x_card(page, "🩺  Santé des disques (SMART)",
                            "État, température, usure et heures de fonctionnement de chaque disque.", accent=GREEN2)
        self._smart_tbl = DataTable(
            body, self,
            [("name", "Disque", 230, "w"), ("media", "Type", 70, "w"), ("health", "Santé", 90, "w"),
             ("temp", "Temp.", 70, "e"), ("wear", "Usure", 70, "e"), ("hours", "Heures", 80, "e"),
             ("errs", "Erreurs", 70, "e"), ("size", "Taille", 80, "e")], height=4)
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(0, 8))
        self._x_btn(r, "🔍  Analyser les disques", self.do_smart, "success", 190).pack(side="left")
        self._smart_lbl = ctk.CTkLabel(r, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._smart_lbl.pack(side="left", padx=12)
        self._smart_tbl.pack(fill="x")

    def do_smart(self):
        def t():
            self._log("▶  Analyse de la santé des disques…")
            script = (
                "Get-PhysicalDisk | ForEach-Object { $d=$_; $r=$null; "
                "try { $r = $d | Get-StorageReliabilityCounter -ErrorAction Stop } catch {}; "
                "[pscustomobject]@{Name=$d.FriendlyName; Media=[string]$d.MediaType; "
                "Health=[string]$d.HealthStatus; Size=[math]::Round($d.Size/1GB,1); "
                "Temp=$r.Temperature; Wear=$r.Wear; Hours=$r.PowerOnHours; "
                "Err=([int]$r.ReadErrorsTotal + [int]$r.WriteErrorsTotal)} } | ConvertTo-Json -Compress")
            data, err = ps_json(script, timeout=60)
            if data is None:
                self._log(f"✖  Analyse impossible : {err}")
                return
            rows, bad = [], 0
            for d in data:
                health = d.get("Health") or "?"
                if health.lower() != "healthy":
                    bad += 1
                rows.append({"name": d.get("Name", "?"), "media": d.get("Media", ""),
                             "health": health,
                             "temp": f"{d['Temp']} °C" if d.get("Temp") else "—",
                             "wear": f"{d['Wear']} %" if d.get("Wear") is not None else "—",
                             "hours": d.get("Hours") if d.get("Hours") is not None else "—",
                             "errs": d.get("Err") if d.get("Err") is not None else "—",
                             "size": f"{d.get('Size', '?')} Go"})
                self._log(f"   {rows[-1]['name']} : {health}, {rows[-1]['temp']}, usure {rows[-1]['wear']}")
            self._x_ui(lambda: (self._smart_tbl.set_rows(
                rows, tag_fn=lambda r: "ok" if r["health"].lower() == "healthy" else "error"),
                self._smart_lbl.configure(
                    text="✔ Tous les disques sont sains" if not bad else f"⚠ {bad} disque(s) à surveiller",
                    text_color=GREEN if not bad else RED)))
            self._log("✔  Analyse terminée\n" if not bad else f"⚠  {bad} disque(s) à surveiller\n")
        self._run_bg("Analyse SMART des disques", t)

    # ── Treemap ─────────────────────────────────────────────
    def _disk_treemap_card(self, page):
        body = self._x_card(page, "🗺  Carte de l'espace disque",
                            "Visualisez ce qui occupe la place. Double-clic sur un dossier pour y entrer.", accent=BLUE)
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._x_btn(r, "📁  Choisir…", self._tm_pick, "ghost", 110).pack(side="left", padx=(0, 6))
        self._x_btn(r, "💽  C:", lambda: self._tm_scan(os.environ.get("SystemDrive", "C:") + "\\"), "ghost", 70).pack(side="left", padx=(0, 6))
        self._x_btn(r, "👤  Mon profil", lambda: self._tm_scan(os.path.expanduser("~")), "ghost", 120).pack(side="left", padx=(0, 6))
        self._x_btn(r, "⬆  Parent", self._tm_up, "ghost", 90).pack(side="left", padx=(0, 6))
        self._x_btn(r, "⏹", lambda: setattr(self, "_tm_cancel", True), "ghost", 40).pack(side="left", padx=(0, 12))
        self._tm_path_lbl = ctk.CTkLabel(r, text="", font=FONT_SMALL, text_color=self.MUTED, anchor="w")
        self._tm_path_lbl.pack(side="left", fill="x", expand=True)
        self._tm_canvas = tk.Canvas(body, height=360, bg=self.RAISED, highlightthickness=0, bd=0)
        self._tm_canvas.pack(fill="x", pady=(10, 0))
        self._tm_info = ctk.CTkLabel(body, text="Choisissez un dossier ou un disque à analyser.",
                                     font=FONT_SMALL, text_color=self.MUTED, anchor="w")
        self._tm_info.pack(fill="x", pady=(6, 0))
        self._tm_items, self._tm_rects, self._tm_path, self._tm_cancel = [], [], "", False
        self._tm_canvas.bind("<Configure>", lambda e: self._tm_draw())
        self._tm_canvas.bind("<Motion>", self._tm_hover)
        self._tm_canvas.bind("<Double-Button-1>", self._tm_dbl)

    def _tm_pick(self):
        p = filedialog.askdirectory(parent=self, title="Dossier à analyser")
        if p:
            self._tm_scan(os.path.normpath(p))

    def _tm_up(self):
        if self._tm_path:
            parent = os.path.dirname(self._tm_path.rstrip("\\/"))
            if parent and parent != self._tm_path:
                self._tm_scan(parent)

    def _tm_scan(self, path):
        if not os.path.isdir(path):
            self._tm_info.configure(text="Dossier introuvable.")
            return
        self._tm_cancel = False
        self._tm_path = path
        self._tm_path_lbl.configure(text=path)
        state = {"files": 0, "bytes": 0, "done": False}

        def poll():
            if state["done"]:
                return
            self._tm_info.configure(text=f"Analyse… {state['files']:,} fichiers · {human_size(state['bytes'])}".replace(",", " "))
            self.after(300, poll)
        poll()

        def t():
            self._log(f"▶  Analyse de l'espace : {path}")
            items = scan_children(path, cancel=lambda: self._tm_cancel, state=state)
            state["done"] = True
            items.sort(key=lambda x: x[1], reverse=True)

            def show():
                self._tm_items = items
                self._tm_draw()
                total = sum(i[1] for i in items)
                self._tm_info.configure(
                    text=f"{len(items)} éléments · {human_size(total)}"
                         + (" (analyse interrompue)" if self._tm_cancel else ""))
            self._x_ui(show)
            self._log(f"✔  {len(items)} éléments, {human_size(sum(i[1] for i in items))}\n")
        self._run_bg("Analyse de l'espace disque", t)

    def _tm_draw(self):
        c = self._tm_canvas
        c.delete("all")
        self._tm_rects = []
        w, h = c.winfo_width(), c.winfo_height()
        items = [i for i in self._tm_items if i[1] > 0]
        if not items or w < 40 or h < 40:
            return
        top = items[:60]
        rest = items[60:]
        if rest:
            top.append((f"Autres ({len(rest)})", sum(i[1] for i in rest), False))
        rects = squarify([i[1] for i in top], 2, 2, w - 4, h - 4)
        import colorsys
        for idx, ((name, size, is_dir), (x, y, rw, rh)) in enumerate(zip(top, rects)):
            hue = (idx * 0.137) % 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, 0.45 if is_dir else 0.25, 0.62 if is_dir else 0.50)
            color = "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
            c.create_rectangle(x, y, x + rw, y + rh, fill=color, outline=self.RAISED, width=2)
            if rw > 70 and rh > 34:
                c.create_text(x + 6, y + 6, anchor="nw", fill="#ffffff", font=(UI_FONT, 9, "bold"),
                              text=(name if len(name) < int(rw / 7) else name[:max(3, int(rw / 7) - 1)] + "…"))
                c.create_text(x + 6, y + 22, anchor="nw", fill="#e0e0e0", font=(UI_FONT, 9),
                              text=human_size(size))
            self._tm_rects.append((x, y, x + rw, y + rh, (name, size, is_dir)))

    def _tm_find(self, ex, ey):
        for x0, y0, x1, y1, item in self._tm_rects:
            if x0 <= ex <= x1 and y0 <= ey <= y1:
                return item
        return None

    def _tm_hover(self, e):
        it = self._tm_find(e.x, e.y)
        if it:
            total = sum(i[1] for i in self._tm_items) or 1
            self._tm_info.configure(
                text=f"{'📁' if it[2] else '📄'}  {it[0]}  ·  {human_size(it[1])}  ·  {100 * it[1] / total:.1f} %")

    def _tm_dbl(self, e):
        it = self._tm_find(e.x, e.y)
        if it and it[2] and not it[0].startswith("Autres ("):
            self._tm_scan(os.path.join(self._tm_path, it[0]))

    # ── Batterie ────────────────────────────────────────────
    def _disk_battery_card(self, page):
        body = self._x_card(page, "🔋  Batterie", "Niveau, état et usure de la batterie (PC portables).")
        tiles = ctk.CTkFrame(body, fg_color="transparent")
        tiles.pack(fill="x")
        tiles.grid_columnconfigure((0, 1, 2), weight=1, uniform="bt")
        self._bat_vals = {}
        for i, (k, lab, col) in enumerate([("lvl", "Charge", BLUE), ("state", "Alimentation", GREEN), ("health", "Santé estimée", ORANGE)]):
            t, v = self._x_tile(tiles, lab, "—", col)
            t.grid(row=0, column=i, padx=4, sticky="ew")
            self._bat_vals[k] = v
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(10, 0))
        self._x_btn(r, "🔍  Analyser", self.do_battery, "primary", 120).pack(side="left", padx=(0, 8))
        self._x_btn(r, "📄  Rapport détaillé (HTML)", self.do_battery_report, "ghost", 210).pack(side="left")

    def do_battery(self):
        def t():
            self._log("▶  Analyse de la batterie…")
            b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
            if b is None:
                self._x_ui(lambda: self._bat_vals["lvl"].configure(text="Aucune"))
                self._log("   •  Aucune batterie détectée (PC fixe)\n")
                return
            data, _err = ps_json(
                "$s=Get-CimInstance -Namespace root\\wmi -ClassName BatteryStaticData -ErrorAction SilentlyContinue|Select -First 1; "
                "$f=Get-CimInstance -Namespace root\\wmi -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue|Select -First 1; "
                "[pscustomobject]@{Design=$s.DesignedCapacity; Full=$f.FullChargedCapacity}|ConvertTo-Json -Compress", timeout=30)
            health = "—"
            if data and data[0].get("Design") and data[0].get("Full"):
                health = f"{round(100 * data[0]['Full'] / data[0]['Design'])} %"
            lvl = f"{round(b.percent)} %"
            st = "Secteur" if b.power_plugged else "Batterie"
            self._x_ui(lambda: (self._bat_vals["lvl"].configure(text=lvl),
                                self._bat_vals["state"].configure(text=st),
                                self._bat_vals["health"].configure(text=health)))
            self._log(f"✔  Charge {lvl} · {st} · santé {health}\n")
        self._run_bg("Analyse de la batterie", t)

    def do_battery_report(self):
        def t():
            out = os.path.join(APP_DIR, "battery-report.html")
            os.makedirs(APP_DIR, exist_ok=True)
            self._log("▶  Génération du rapport batterie…")
            rc, txt = run_capture(["powercfg", "/batteryreport", "/output", out], timeout=60)
            if rc == 0 and os.path.exists(out):
                self._log(f"✔  Rapport : {out}\n")
                try:
                    os.startfile(out)
                except (AttributeError, OSError):
                    log_ignored()
            else:
                self._log(f"✖  Rapport impossible : {txt.strip()[:200]}")
        self._run_bg("Rapport batterie", t)

    # ── Optimisation / BitLocker ────────────────────────────
    def _disk_optimize_card(self, page):
        body = self._x_card(page, "⚡  Optimisation & chiffrement",
                            "TRIM pour les SSD, défragmentation pour les disques durs (choix automatique) · état BitLocker.")
        drives = []
        try:
            for p in psutil.disk_partitions():
                if re.fullmatch(r"[A-Za-z]:\\?", p.mountpoint or "") and "cdrom" not in p.opts:
                    drives.append(p.mountpoint[:2].upper())
        except Exception:
            log_ignored()
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._opt_drive = ctk.CTkOptionMenu(r, values=drives or ["C:"], width=90, height=34, fg_color=self.RAISED,
                                            button_color=self.BORDER, text_color=self.TEXT, font=FONT_SMALL)
        self._opt_drive.pack(side="left", padx=(0, 8))
        self._x_btn(r, "⚡  Optimiser le lecteur", self.do_optimize, "primary", 180).pack(side="left", padx=(0, 14))
        self._x_btn(r, "🔐  État BitLocker", self.do_bitlocker, "ghost", 160).pack(side="left")

    def do_optimize(self):
        drive = self._opt_drive.get()
        if not re.fullmatch(r"[A-Z]:", drive):
            return
        if not is_admin():
            self._log("✖  Droits administrateur requis pour optimiser un lecteur.")
            return

        def t():
            self._log(f"▶  Optimisation de {drive}…")
            rc, _ = self._stream(["defrag", drive, "/O", "/U", "/V"])
            self._log(f"✔  Optimisation de {drive} terminée\n" if rc == 0 else f"✖  Échec de l'optimisation (code {rc})")
        self._run_bg(f"Optimisation du lecteur {drive}", t)

    def do_bitlocker(self):
        if not is_admin():
            self._log("✖  Droits administrateur requis pour lire l'état de BitLocker.")
            return

        def t():
            self._log("▶  État de BitLocker…")
            rc, _ = self._stream(["manage-bde", "-status"])
            self._log("✔  Terminé\n" if rc == 0 else f"✖  manage-bde a échoué (code {rc})")
        self._run_bg("État de BitLocker", t)

    # ── Écrans bleus ────────────────────────────────────────
    def _disk_bsod_card(self, page):
        body = self._x_card(page, "💥  Analyse des écrans bleus",
                            "Derniers arrêts anormaux, code d'erreur, cause probable et fichiers minidump.", accent=RED2)
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(0, 8))
        self._x_btn(r, "🔍  Analyser les plantages", self.do_bsod, "danger", 200).pack(side="left")
        self._bsod_lbl = ctk.CTkLabel(r, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._bsod_lbl.pack(side="left", padx=12)
        self._bsod_tbl = DataTable(
            body, self, [("ts", "Date", 140, "w"), ("code", "Code", 90, "w"),
                         ("name", "Nom", 250, "w"), ("tip", "Cause probable / conseil", 480, "w")], height=6)
        self._bsod_tbl.pack(fill="x")

    def do_bsod(self):
        def t():
            self._log("▶  Analyse des écrans bleus…")
            script = (
                "$b=@(Get-WinEvent -FilterHashtable @{LogName='System';Id=1001;ProviderName='Microsoft-Windows-WER-SystemErrorReporting'} "
                "-MaxEvents 20 -ErrorAction SilentlyContinue | ForEach-Object { [pscustomobject]@{Time=$_.TimeCreated.ToString('yyyy-MM-dd HH:mm'); Msg=$_.Message} }); "
                "$k=@(Get-WinEvent -FilterHashtable @{LogName='System';Id=41} -MaxEvents 20 -ErrorAction SilentlyContinue | "
                "ForEach-Object { $_.TimeCreated.ToString('yyyy-MM-dd HH:mm') }); "
                "[pscustomobject]@{Bugchecks=$b; KernelPower=$k} | ConvertTo-Json -Depth 4 -Compress")
            data, err = ps_json(script, timeout=60)
            if data is None:
                self._log(f"✖  Analyse impossible : {err}")
                return
            info = data[0] if data else {}
            bcs = info.get("Bugchecks") or []
            if isinstance(bcs, dict):
                bcs = [bcs]
            kp = info.get("KernelPower") or []
            rows = []
            for b in bcs:
                code, name, tip = parse_bugcheck(b.get("Msg", ""))
                rows.append({"ts": b.get("Time", ""), "code": f"0x{code:X}" if code is not None else "?",
                             "name": name, "tip": tip})
            dumps = []
            md = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Minidump")
            try:
                dumps = sorted(os.listdir(md))
            except OSError:
                pass
            n_kp = len(kp) if isinstance(kp, list) else 1
            msg = f"{len(rows)} écran(s) bleu(s) · {n_kp} arrêt(s) inattendu(s) · {len(dumps)} minidump(s)"
            self._x_ui(lambda: (self._bsod_tbl.set_rows(rows, tag_fn=lambda r: "error"),
                                self._bsod_lbl.configure(text=msg, text_color=GREEN if not rows else ORANGE)))
            for r in rows[:5]:
                self._log(f"   {r['ts']}  {r['code']}  {r['name']}")
            if dumps:
                self._log(f"   Minidumps : {md} ({len(dumps)} fichier(s)) — ouvrez-les avec WinDbg ou BlueScreenView")
            self._log(f"✔  {msg}\n" if rows or n_kp else "✔  Aucun plantage récent trouvé\n")
        self._run_bg("Analyse des écrans bleus", t)

    # ════════════════════════════════════════════════════════
    # PAGE  SERVICES & TÂCHES
    # ════════════════════════════════════════════════════════
    def _build_page_services(self):
        page = self._x_page("Services", "⏱  Services & tâches",
                            "Services Windows, tâches planifiées et extensions du menu contextuel.")
        tabs = ctk.CTkTabview(page, fg_color=self.SURFACE, segmented_button_selected_color=BLUE,
                              segmented_button_selected_hover_color=BLUE2, corner_radius=10, height=520)
        tabs.pack(fill="x", padx=14, pady=(0, 14))
        self._svc_tab(tabs.add("Services"))
        self._task_tab(tabs.add("Tâches planifiées"))
        self._cm_tab(tabs.add("Menu contextuel"))

    # ── Services ────────────────────────────────────────────
    def _svc_tab(self, tab):
        self._svc_all = []
        r = ctk.CTkFrame(tab, fg_color="transparent")
        r.pack(fill="x", pady=(0, 6))
        self._x_btn(r, "🔄  Charger", self._svc_load, "primary", 110, 32).pack(side="left", padx=(0, 8))
        self._svc_q = ctk.CTkEntry(r, placeholder_text="🔍  Filtrer…", width=200, height=32, fg_color=self.RAISED,
                                   text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._svc_q.pack(side="left", padx=(0, 8))
        self._svc_q.bind("<KeyRelease>", lambda e: self._svc_render())
        self._svc_filter = ctk.CTkOptionMenu(r, values=["Tous", "En cours", "Arrêtés", "Hors Windows"], width=130, height=32,
                                             fg_color=self.RAISED, button_color=self.BORDER, text_color=self.TEXT,
                                             font=FONT_SMALL, command=lambda _: self._svc_render())
        self._svc_filter.pack(side="left", padx=(0, 8))
        self._svc_lbl = ctk.CTkLabel(r, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._svc_lbl.pack(side="left", padx=8)
        self._svc_tbl = DataTable(
            tab, self, [("name", "Nom", 190, "w"), ("disp", "Nom affiché", 330, "w"),
                        ("state", "État", 90, "w"), ("mode", "Démarrage", 100, "w")], height=11)
        self._svc_tbl.pack(fill="both", expand=True)
        b = ctk.CTkFrame(tab, fg_color="transparent")
        b.pack(fill="x", pady=(8, 0))
        for txt, act, kind in [("▶ Démarrer", "start", "success"), ("⏹ Arrêter", "stop", "warn"),
                               ("⟳ Redémarrer", "restart", "ghost"), ("Auto", "auto", "ghost"),
                               ("Manuel", "demand", "ghost"), ("Désactivé", "disabled", "danger")]:
            self._x_btn(b, txt, lambda a=act: self._svc_action(a), kind, 105, 32).pack(side="left", padx=(0, 6))

    def _svc_load(self):
        def t():
            self._log("▶  Chargement des services…")
            data, err = ps_json("Get-CimInstance Win32_Service | Select-Object Name,DisplayName,State,StartMode,PathName | "
                                "ConvertTo-Json -Compress", timeout=60)
            if data is None:
                self._log(f"✖  Lecture des services impossible : {err}")
                return
            self._svc_all = [{"name": d.get("Name", ""), "disp": d.get("DisplayName") or "", "state": d.get("State") or "",
                              "mode": d.get("StartMode") or "", "path": d.get("PathName") or ""} for d in data]
            self._x_ui(self._svc_render)
            self._log(f"✔  {len(self._svc_all)} services chargés\n")
        self._run_bg("Chargement des services", t)

    def _svc_render(self):
        q = self._svc_q.get().strip().lower()
        flt = self._svc_filter.get()
        rows = []
        for s in self._svc_all:
            if q and q not in (s["name"] + " " + s["disp"]).lower():
                continue
            if flt == "En cours" and s["state"] != "Running":
                continue
            if flt == "Arrêtés" and s["state"] == "Running":
                continue
            if flt == "Hors Windows" and "\\windows\\" in s["path"].lower():
                continue
            rows.append(s)
        self._svc_tbl.set_rows(rows, tag_fn=lambda r: "ok" if r["state"] == "Running" else "muted")
        self._svc_lbl.configure(text=f"{len(rows)} / {len(self._svc_all)}")

    def _svc_action(self, act):
        row = self._svc_tbl.selected()
        if not row:
            messagebox.showinfo("Services", "Sélectionnez un service dans la liste.", parent=self)
            return
        name = row["name"]
        if not _SVC_RE.match(name):
            self._log("✖  Nom de service invalide.")
            return
        if not is_admin():
            self._log("✖  Droits administrateur requis pour gérer les services.")
            return
        if act in ("stop", "restart", "disabled") and name.lower() in CRITICAL_SERVICES:
            self._log(f"✖  « {name} » est un service critique : action refusée.")
            return
        if act in ("stop", "restart", "disabled", "auto", "demand") and not self._confirm(
                f"Appliquer « {act} » au service {name} ({row['disp']}) ?"):
            return

        def t():
            self._log(f"▶  Service {name} : {act}")
            cmds = {"start": [["sc", "start", name]], "stop": [["sc", "stop", name]],
                    "restart": [["sc", "stop", name], ["sc", "start", name]],
                    "auto": [["sc", "config", name, "start=", "auto"]],
                    "demand": [["sc", "config", name, "start=", "demand"]],
                    "disabled": [["sc", "config", name, "start=", "disabled"]]}[act]
            ok = True
            for i, c in enumerate(cmds):
                rc, out = run_capture(c, timeout=40)
                if rc != 0 and not (act == "restart" and i == 0 and "1062" in out):
                    ok = False
                    self._log(f"✖  {out.strip()[:200]}")
                    break
                if act == "restart" and i == 0:
                    time.sleep(2)
            if ok:
                self._log(f"✔  {name} : {act} effectué\n")
            self._x_ui(self._svc_load)
        self._run_bg(f"Service {name} : {act}", t)

    # ── Tâches planifiées ───────────────────────────────────
    def _task_tab(self, tab):
        self._task_all = []
        r = ctk.CTkFrame(tab, fg_color="transparent")
        r.pack(fill="x", pady=(0, 6))
        self._x_btn(r, "🔄  Charger", self._task_load, "primary", 110, 32).pack(side="left", padx=(0, 8))
        self._task_hide_ms = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(r, text="Masquer les tâches Microsoft", variable=self._task_hide_ms, font=FONT_SMALL,
                        text_color=self.TEXT, fg_color=BLUE, hover_color=BLUE2, border_color=self.BORDER,
                        command=self._task_render).pack(side="left", padx=(0, 12))
        self._task_lbl = ctk.CTkLabel(r, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._task_lbl.pack(side="left")
        self._task_tbl = DataTable(
            tab, self, [("name", "Tâche", 230, "w"), ("path", "Dossier", 190, "w"),
                        ("state", "État", 90, "w"), ("action", "Action", 400, "w")], height=11)
        self._task_tbl.pack(fill="both", expand=True)
        b = ctk.CTkFrame(tab, fg_color="transparent")
        b.pack(fill="x", pady=(8, 0))
        for txt, act, kind in [("✔ Activer", "enable", "success"), ("⏸ Désactiver", "disable", "warn"),
                               ("▶ Exécuter", "run", "ghost"), ("🗑 Supprimer", "delete", "danger")]:
            self._x_btn(b, txt, lambda a=act: self._task_action(a), kind, 120, 32).pack(side="left", padx=(0, 6))

    def _task_load(self):
        def t():
            self._log("▶  Chargement des tâches planifiées…")
            data, err = ps_json(
                "Get-ScheduledTask | ForEach-Object { [pscustomobject]@{Name=$_.TaskName; Path=$_.TaskPath; "
                "State=[string]$_.State; Action=(($_.Actions | ForEach-Object { ($_.Execute + ' ' + $_.Arguments).Trim() }) -join ' | ')} } "
                "| ConvertTo-Json -Compress", timeout=90)
            if data is None:
                self._log(f"✖  Lecture des tâches impossible : {err}")
                return
            self._task_all = [{"name": d.get("Name", ""), "path": d.get("Path", ""), "state": d.get("State", ""),
                               "action": d.get("Action", "")} for d in data]
            self._x_ui(self._task_render)
            self._log(f"✔  {len(self._task_all)} tâches chargées\n")
        self._run_bg("Chargement des tâches planifiées", t)

    def _task_render(self):
        rows = [r for r in self._task_all
                if not (self._task_hide_ms.get() and r["path"].lower().startswith("\\microsoft\\"))]
        self._task_tbl.set_rows(rows, tag_fn=lambda r: "muted" if r["state"] == "Disabled" else "")
        self._task_lbl.configure(text=f"{len(rows)} / {len(self._task_all)}")

    def _task_action(self, act):
        row = self._task_tbl.selected()
        if not row:
            messagebox.showinfo("Tâches", "Sélectionnez une tâche.", parent=self)
            return
        if act in ("enable", "disable", "delete") and not is_admin():
            self._log("✖  Droits administrateur requis pour modifier une tâche.")
            return
        if act in ("disable", "delete") and not self._confirm(f"{'Supprimer' if act == 'delete' else 'Désactiver'} la tâche « {row['name']} » ?"):
            return
        ps = {"enable": "Enable-ScheduledTask", "disable": "Disable-ScheduledTask",
              "run": "Start-ScheduledTask", "delete": "Unregister-ScheduledTask -Confirm:$false"}[act]
        env = {"T_NAME": row["name"], "T_PATH": row["path"]}

        def t():
            self._log(f"▶  Tâche {row['name']} : {act}")
            rc, out = ps_run(f"{ps} -TaskName $env:T_NAME -TaskPath $env:T_PATH -ErrorAction Stop", env=env, timeout=40)
            self._log(f"✔  Tâche {act} effectué\n" if rc == 0 else f"✖  {out.strip()[:200]}")
            if act != "run":
                self._x_ui(self._task_load)
        self._run_bg(f"Tâche {row['name']} : {act}", t)

    # ── Menu contextuel ─────────────────────────────────────
    def _cm_tab(self, tab):
        self._cm_rows = []
        ctk.CTkLabel(tab, text="Bloque les extensions ajoutées au clic droit par des logiciels (réversible). "
                               "Redémarrez l'explorateur pour voir le résultat.",
                     font=FONT_SMALL, text_color=self.MUTED, wraplength=820, justify="left").pack(anchor="w", pady=(0, 6))
        r = ctk.CTkFrame(tab, fg_color="transparent")
        r.pack(fill="x", pady=(0, 6))
        self._x_btn(r, "🔄  Charger", self._cm_load, "primary", 110, 32).pack(side="left", padx=(0, 6))
        self._x_btn(r, "⛔ Bloquer", lambda: self._cm_toggle(True), "warn", 100, 32).pack(side="left", padx=(0, 6))
        self._x_btn(r, "✔ Débloquer", lambda: self._cm_toggle(False), "success", 110, 32).pack(side="left", padx=(0, 6))
        self._x_btn(r, "⟳ Redémarrer l'explorateur", self._cm_restart_explorer, "ghost", 210, 32).pack(side="left")
        self._cm_tbl = DataTable(
            tab, self, [("friendly", "Extension", 280, "w"), ("loc", "Emplacement", 140, "w"),
                        ("state", "État", 80, "w"), ("clsid", "CLSID", 300, "w")], height=11)
        self._cm_tbl.pack(fill="both", expand=True)

    def _cm_load(self):
        if winreg is None:
            self._log("✖  Registre indisponible : cette fonction nécessite Windows.")
            return
        rows = list_context_handlers()
        self._cm_tbl.set_rows(rows, tag_fn=lambda r: "error" if r["state"] == "Bloqué" else "")
        self._log(f"✔  {len(rows)} extensions de menu contextuel trouvées")

    def _cm_toggle(self, block):
        row = self._cm_tbl.selected()
        if not row:
            messagebox.showinfo("Menu contextuel", "Sélectionnez une extension.", parent=self)
            return
        ok, msg = set_context_handler_blocked(row["clsid"], block)
        self._log(f"{'✔' if ok else '✖'}  {row['friendly']} : {'bloquée' if block else 'débloquée'}" if ok
                  else f"✖  {row['friendly']} : {msg}")
        if ok:
            self._cm_load()

    def _cm_restart_explorer(self):
        if not self._confirm("Redémarrer l'explorateur Windows ? La barre des tâches disparaît quelques secondes."):
            return
        run_capture(["taskkill", "/f", "/im", "explorer.exe"], timeout=15)
        try:
            subprocess.Popen(["explorer.exe"], creationflags=NO_WINDOW)
            self._log("✔  Explorateur redémarré")
        except OSError as e:
            self._log(f"✖  {e}")

    # ════════════════════════════════════════════════════════
    # PAGE  OUTILS RÉSEAU
    # ════════════════════════════════════════════════════════
    def _build_page_outils_reseau(self):
        page = self._x_page("Outils réseau", "🛰  Outils réseau",
                            "Test de débit, DNS, scanner de ports et Wake-on-LAN.")
        self._net_speed_card(page)
        self._net_dns_card(page)
        self._net_ports_card(page)
        self._net_wol_card(page)

    # ════════════════════════════════════════════════════════
    # PAGE  MAISON CONNECTÉE (domotique locale)
    # ════════════════════════════════════════════════════════
    def _build_page_maison(self):
        page = self._x_page("Maison", "🏠  Maison connectée",
                            "Pilote tes appareils domotiques sur le réseau local — sans cloud ni compte. "
                            "Prises Shelly/Tasmota, ampoules Philips Hue, Wake-on-LAN et URL personnalisée.")
        bar = ctk.CTkFrame(page, fg_color="transparent"); bar.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkButton(bar, text="➕  Ajouter un appareil", command=self._home_add_dialog,
                      fg_color=BLUE, hover_color=BLUE2, text_color="#ffffff", font=FONT_SMALL,
                      corner_radius=8, height=34, width=180).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bar, text="🔆  Détecter un pont Hue", command=self._home_hue_discover,
                      fg_color=PURPLE, hover_color=BLUE2, text_color="#ffffff", font=FONT_SMALL,
                      corner_radius=8, height=34, width=190).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bar, text="🔄  Actualiser les états", command=self._home_refresh_states,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=34, width=180, border_width=1, border_color=self.BORDER).pack(side="left")

        # Scènes rapides
        scenes = ctk.CTkFrame(page, fg_color="transparent"); scenes.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkLabel(scenes, text="🎬  Scènes :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(2, 8))
        ctk.CTkButton(scenes, text="💡  Tout allumer", command=lambda: self._home_all(True),
                      fg_color=GREEN2, hover_color=GREEN, text_color="#ffffff", font=FONT_SMALL,
                      corner_radius=8, height=30, width=140).pack(side="left", padx=(0, 6))
        ctk.CTkButton(scenes, text="🌙  Tout éteindre", command=lambda: self._home_all(False),
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=140, border_width=1, border_color=self.BORDER).pack(side="left")

        self._home_count_lbl = ctk.CTkLabel(page, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._home_count_lbl.pack(anchor="w", padx=16, pady=(0, 4))
        self._home_grid = ctk.CTkFrame(page, fg_color="transparent")
        self._home_grid.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self._render_home_devices()

    # ── Données ──────────────────────────────────────────────
    def _home_devices(self):
        devs = self.settings.get("home_devices")
        if not isinstance(devs, list):
            devs = []; self.settings["home_devices"] = devs
        return devs

    def _home_save(self):
        try: save_settings(self.settings)
        except Exception: log_ignored()

    def _home_http(self, url, timeout=4, data=None, method=None):
        try:
            req = urllib.request.Request(url, data=data, method=method)
            if data is not None:
                req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception:
            return None

    # ── Rendu de la grille d'appareils ───────────────────────
    def _render_home_devices(self):
        for w in self._home_grid.winfo_children():
            w.destroy()
        devs = self._home_devices()
        self._home_count_lbl.configure(text=f"{len(devs)} appareil(s) enregistré(s)")
        if not devs:
            empty = ctk.CTkFrame(self._home_grid, fg_color=self.CARD, corner_radius=12,
                                 border_width=1, border_color=self.BORDER)
            empty.pack(fill="x", pady=4)
            ctk.CTkLabel(empty, text="Aucun appareil pour l'instant.\n"
                         "Clique sur « Ajouter un appareil » pour commencer (une prise Shelly/Tasmota, "
                         "une ampoule Hue, ou n'importe quel appareil Wake-on-LAN).",
                         font=FONT_SMALL, text_color=self.MUTED, justify="left").pack(padx=20, pady=24)
            return
        grid = ctk.CTkFrame(self._home_grid, fg_color="transparent"); grid.pack(fill="x")
        grid.grid_columnconfigure((0, 1, 2), weight=1)
        self._home_cards = {}
        type_meta = {
            "shelly":  ("Prise Shelly", GREEN),
            "tasmota": ("Prise Tasmota", GREEN2),
            "hue":     ("Ampoule Hue", PURPLE),
            "custom":  ("URL perso", CYAN),
            "wol":     ("Wake-on-LAN", ORANGE),
        }
        for i, dev in enumerate(devs):
            label, col = type_meta.get(dev.get("type", "custom"), ("Appareil", BLUE))
            card = ctk.CTkFrame(grid, fg_color=self.CARD, corner_radius=12, border_width=1, border_color=self.BORDER)
            card.grid(row=i // 3, column=i % 3, padx=6, pady=6, sticky="nsew")
            ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(fill="x", padx=14, pady=12)
            top = ctk.CTkFrame(ci, fg_color="transparent"); top.pack(fill="x")
            dot = ctk.CTkLabel(top, text="●", font=("Arial", 14), text_color=self.MUTED, width=16)
            dot.pack(side="left")
            ctk.CTkLabel(top, text=dev.get("name", "?")[:22], font=FONT_HEAD,
                         text_color=self.TEXT).pack(side="left")
            ctk.CTkButton(top, text="🗑", width=28, height=24, command=lambda d=dev: self._home_delete(d),
                          fg_color="transparent", hover_color=RED2, text_color=self.MUTED,
                          font=FONT_SMALL, corner_radius=6).pack(side="right")
            ctk.CTkLabel(ci, text=label, font=FONT_TINY, text_color=col).pack(anchor="w", pady=(2, 0))
            ctk.CTkLabel(ci, text=dev.get("ip", dev.get("mac", "")), font=FONT_TINY,
                         text_color=self.MUTED).pack(anchor="w")
            if dev.get("type") == "wol":
                btn = ctk.CTkButton(ci, text="⏻  Réveiller", command=lambda d=dev: self._home_wake(d),
                                    fg_color=ORANGE, hover_color=RED2, text_color="#000000", font=FONT_SMALL,
                                    corner_radius=8, height=36)
            else:
                btn = ctk.CTkButton(ci, text="⏻  Marche / Arrêt", command=lambda d=dev: self._home_toggle(d),
                                    fg_color=self.RAISED, hover_color=BLUE, text_color=self.TEXT, font=FONT_SMALL,
                                    corner_radius=8, height=36, border_width=1, border_color=self.BORDER)
            btn.pack(fill="x", pady=(8, 0))
            self._home_cards[id(dev)] = {"dot": dot, "btn": btn}
        self.after(300, self._home_refresh_states)

    def _home_set_card_state(self, dev, on):
        card = getattr(self, "_home_cards", {}).get(id(dev))
        if not card: return
        if on is None:
            card["dot"].configure(text_color=self.MUTED)
            if dev.get("type") != "wol":
                card["btn"].configure(fg_color=self.RAISED, text="⏻  Injoignable", text_color=self.MUTED)
        elif on:
            card["dot"].configure(text_color=GREEN)
            card["btn"].configure(fg_color=GREEN2, text="⏻  Allumé — cliquer pour éteindre", text_color="#ffffff")
        else:
            card["dot"].configure(text_color=self.MUTED)
            card["btn"].configure(fg_color=self.RAISED, text="⏻  Éteint — cliquer pour allumer", text_color=self.TEXT)

    # ── États (polling) ──────────────────────────────────────
    def _home_refresh_states(self):
        for dev in self._home_devices():
            if dev.get("type") == "wol":
                continue
            threading.Thread(target=self._home_poll_one, args=(dev,), daemon=True).start()

    def _home_poll_one(self, dev):
        on = self._home_read_state(dev)
        self.after(0, lambda: self._home_set_card_state(dev, on))

    def _home_read_state(self, dev):
        t = dev.get("type"); ip = dev.get("ip", "")
        try:
            if t == "shelly":
                r = self._home_http(f"http://{ip}/relay/0", timeout=3)
                if r: return bool(json.loads(r).get("ison"))
            elif t == "tasmota":
                r = self._home_http(f"http://{ip}/cm?cmnd=Power", timeout=3)
                if r: return "ON" in json.loads(r).get("POWER", "").upper()
            elif t == "hue":
                r = self._home_http(f"http://{dev.get('bridge')}/api/{dev.get('user')}/lights/{dev.get('light')}", timeout=3)
                if r: return bool(json.loads(r).get("state", {}).get("on"))
            elif t == "custom":
                return None  # pas d'état connu pour une URL perso
        except Exception:
            return None
        return None

    # ── Actions ──────────────────────────────────────────────
    def _home_toggle(self, dev):
        def task():
            cur = self._home_read_state(dev)
            target = not cur if cur is not None else True
            ok = self._home_send(dev, target)
            self.after(0, lambda: (
                self._home_set_card_state(dev, target if ok else None),
                self._log(f"🏠  {dev.get('name')} → {'ON' if target else 'OFF'}"
                          if ok else f"🏠  {dev.get('name')} injoignable")))
        threading.Thread(target=task, daemon=True).start()

    def _home_send(self, dev, state):
        t = dev.get("type"); ip = dev.get("ip", "")
        try:
            if t == "shelly":
                return self._home_http(f"http://{ip}/relay/0?turn={'on' if state else 'off'}", timeout=4) is not None
            elif t == "tasmota":
                return self._home_http(f"http://{ip}/cm?cmnd=Power%20{'ON' if state else 'OFF'}", timeout=4) is not None
            elif t == "hue":
                body = json.dumps({"on": bool(state)}).encode()
                r = self._home_http(f"http://{dev.get('bridge')}/api/{dev.get('user')}/lights/{dev.get('light')}/state",
                                    timeout=4, data=body, method="PUT")
                return r is not None
            elif t == "custom":
                url = dev.get("on_url" if state else "off_url") or dev.get("toggle_url")
                return self._home_http(url, timeout=4) is not None if url else False
        except Exception:
            return False
        return False

    def _home_all(self, state):
        """Scène : allume ou éteint tous les appareils pilotables (hors Wake-on-LAN)."""
        devs = [d for d in self._home_devices() if d.get("type") != "wol"]
        if not devs:
            self._log("🏠  Aucun appareil pilotable."); return
        self._log(f"🎬  Scène : {'tout allumer' if state else 'tout éteindre'} ({len(devs)} appareil·s)…")
        def task():
            for d in devs:
                ok = self._home_send(d, state)
                self.after(0, lambda dd=d, o=ok: self._home_set_card_state(dd, state if o else None))
        threading.Thread(target=task, daemon=True).start()

    def _home_wake(self, dev):
        mac = dev.get("mac", "")
        try:
            send_wol(mac, dev.get("broadcast", "255.255.255.255"))
            self._notify_alert(f"Paquet Wake-on-LAN envoyé à {dev.get('name')}")
            self._log(f"🏠  Wake-on-LAN → {dev.get('name')} ({mac})")
        except Exception as e:
            self._log_exc("home_wake", e)

    def _home_delete(self, dev):
        if not self._confirm(f"Supprimer « {dev.get('name')} » de la maison connectée ?"):
            return
        try:
            self._home_devices().remove(dev)
            self._home_save(); self._render_home_devices()
        except Exception: log_ignored()

    # ── Ajout d'un appareil ──────────────────────────────────
    def _home_add_dialog(self):
        win = ctk.CTkToplevel(self); win.title("Ajouter un appareil"); win.geometry("460x440")
        win.configure(fg_color=self.BG)
        try: win.iconbitmap(_resource_path("icon.ico"))
        except Exception: log_ignored()
        ctk.CTkLabel(win, text="➕  Ajouter un appareil", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(16, 8))

        tvar = ctk.StringVar(value="Prise Shelly")
        ctk.CTkLabel(win, text="Type d'appareil", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", padx=24)
        ctk.CTkOptionMenu(win, values=["Prise Shelly", "Prise Tasmota", "URL personnalisée", "Wake-on-LAN"],
                          variable=tvar, fg_color=self.RAISED, button_color=self.CARD,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT, font=FONT_SMALL,
                          width=220).pack(anchor="w", padx=24, pady=(2, 10))

        name_e = ctk.CTkEntry(win, placeholder_text="Nom (ex. Lampe salon)", width=400, height=36,
                              fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER)
        name_e.pack(padx=24, pady=4)
        ip_e = ctk.CTkEntry(win, placeholder_text="Adresse IP (ex. 192.168.1.50)", width=400, height=36,
                            fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER)
        ip_e.pack(padx=24, pady=4)
        extra_e = ctk.CTkEntry(win, placeholder_text="MAC (WoL) ou URL ON perso", width=400, height=36,
                               fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER)
        extra_e.pack(padx=24, pady=4)
        extra2_e = ctk.CTkEntry(win, placeholder_text="URL OFF (seulement URL perso)", width=400, height=36,
                                fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER)
        extra2_e.pack(padx=24, pady=4)
        hint = ctk.CTkLabel(win, text="Shelly/Tasmota : renseigne l'IP de la prise.", font=FONT_TINY,
                            text_color=self.MUTED, wraplength=400, justify="left")
        hint.pack(padx=24, pady=(6, 0))

        def on_type(*_):
            t = tvar.get()
            hints = {"Prise Shelly": "Shelly : IP de la prise (http local). Toggle via /relay/0.",
                     "Prise Tasmota": "Tasmota : IP de la prise. Toggle via /cm?cmnd=Power.",
                     "URL personnalisée": "URL perso : mets l'URL ON dans le 3e champ, l'URL OFF dans le 4e.",
                     "Wake-on-LAN": "WoL : mets l'adresse MAC dans le 3e champ (IP optionnelle)."}
            hint.configure(text=hints.get(t, ""))
        tvar.trace_add("write", on_type); on_type()

        def add():
            t = tvar.get(); name = name_e.get().strip()
            if not name:
                hint.configure(text="⚠ Donne un nom à l'appareil.", text_color=ORANGE); return
            dev = {"name": name}
            if t == "Prise Shelly":
                dev.update(type="shelly", ip=ip_e.get().strip())
            elif t == "Prise Tasmota":
                dev.update(type="tasmota", ip=ip_e.get().strip())
            elif t == "URL personnalisée":
                dev.update(type="custom", ip=ip_e.get().strip(),
                           on_url=extra_e.get().strip(), off_url=extra2_e.get().strip())
            elif t == "Wake-on-LAN":
                dev.update(type="wol", mac=extra_e.get().strip(), ip=ip_e.get().strip())
            self._home_devices().append(dev)
            self._home_save(); self._render_home_devices()
            try: win.destroy()
            except Exception: log_ignored()

        ctk.CTkButton(win, text="✔  Ajouter", command=add, fg_color=BLUE, hover_color=BLUE2,
                      text_color="#ffffff", font=FONT_BODY, corner_radius=10, height=42).pack(padx=24, pady=16, fill="x")

    # ── Philips Hue : découverte + association ───────────────
    def _home_hue_discover(self):
        self._log("🔆  Recherche d'un pont Philips Hue…")
        def task():
            ip = None
            data = self._home_http("https://discovery.meethue.com/", timeout=6)
            try:
                arr = json.loads(data) if data else []
                if arr: ip = arr[0].get("internalipaddress")
            except Exception:
                ip = None
            self.after(0, lambda: self._home_hue_pair(ip))
        threading.Thread(target=task, daemon=True).start()

    def _home_hue_pair(self, ip):
        win = ctk.CTkToplevel(self); win.title("Philips Hue"); win.geometry("460x300")
        win.configure(fg_color=self.BG)
        ctk.CTkLabel(win, text="🔆  Pont Philips Hue", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(16, 6))
        ctk.CTkLabel(win, text="1. Appuie sur le gros bouton du pont Hue.\n2. Dans les 30 s, clique « Associer ».",
                     font=FONT_SMALL, text_color=self.MUTED, justify="left").pack(pady=(0, 8))
        ip_e = ctk.CTkEntry(win, placeholder_text="IP du pont (ex. 192.168.1.10)", width=380, height=36,
                            fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER)
        ip_e.pack(pady=6)
        if ip: ip_e.insert(0, ip)
        status = ctk.CTkLabel(win, text="", font=FONT_SMALL, text_color=self.MUTED); status.pack(pady=4)

        def associate():
            bip = ip_e.get().strip()
            if not bip:
                status.configure(text="⚠ Entre l'IP du pont.", text_color=ORANGE); return
            status.configure(text="Association en cours…", text_color=ORANGE)
            def task():
                body = json.dumps({"devicetype": "pctool#maison"}).encode()
                r = self._home_http(f"http://{bip}/api", timeout=6, data=body, method="POST")
                user = None; err = "pas de réponse"
                try:
                    arr = json.loads(r) if r else []
                    if arr and "success" in arr[0]:
                        user = arr[0]["success"]["username"]
                    elif arr and "error" in arr[0]:
                        err = arr[0]["error"].get("description", "erreur")
                except Exception:
                    pass
                if not user:
                    self.after(0, lambda: status.configure(
                        text=f"✖ {err} (appuie sur le bouton puis réessaie)", text_color=RED))
                    return
                # Récupère les lampes
                lr = self._home_http(f"http://{bip}/api/{user}/lights", timeout=6)
                added = 0
                try:
                    lights = json.loads(lr) if lr else {}
                    for lid, info in lights.items():
                        self._home_devices().append({
                            "name": info.get("name", f"Lampe {lid}"), "type": "hue",
                            "bridge": bip, "user": user, "light": lid, "ip": bip})
                        added += 1
                except Exception:
                    pass
                self._home_save()
                self.after(0, lambda: (self._render_home_devices(),
                                       status.configure(text=f"✔ {added} lampe(s) ajoutée(s) !", text_color=GREEN),
                                       self._log(f"🔆  Hue associé : {added} lampe(s)")))
            threading.Thread(target=task, daemon=True).start()

        ctk.CTkButton(win, text="🔗  Associer", command=associate, fg_color=PURPLE, hover_color=BLUE2,
                      text_color="#ffffff", font=FONT_BODY, corner_radius=10, height=42).pack(padx=24, pady=14, fill="x")

    # ── Débit ───────────────────────────────────────────────
    def _net_speed_card(self, page):
        body = self._x_card(page, "🚀  Test de débit",
                            "Mesure latence, téléchargement (≈ 25 Mo) et envoi (≈ 8 Mo) via Cloudflare.", accent=BLUE)
        tiles = ctk.CTkFrame(body, fg_color="transparent")
        tiles.pack(fill="x")
        tiles.grid_columnconfigure((0, 1, 2), weight=1, uniform="sp")
        self._sp_vals = {}
        for i, (k, lab, col) in enumerate([("ping", "Latence", GREEN), ("down", "Téléchargement", BLUE), ("up", "Envoi", ORANGE)]):
            t, v = self._x_tile(tiles, lab, "—", col)
            t.grid(row=0, column=i, padx=4, sticky="ew")
            self._sp_vals[k] = v
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x", pady=(10, 0))
        self._x_btn(r, "▶  Lancer le test", self.do_speedtest, "primary", 160).pack(side="left", padx=(0, 12))
        self._sp_bar = ctk.CTkProgressBar(r, height=8, corner_radius=4, progress_color=BLUE, fg_color=self.BORDER)
        self._sp_bar.set(0)
        self._sp_bar.pack(side="left", fill="x", expand=True)

    def do_speedtest(self):
        def t():
            self._log("▶  Test de débit…")
            set_v = lambda k, v: self._x_ui(lambda: self._sp_vals[k].configure(text=v))
            bar = lambda x: self._x_ui(lambda: self._sp_bar.set(x))
            for k in self._sp_vals:
                set_v(k, "…")
            down = up = None
            lat = speed_latency()
            set_v("ping", f"{lat:.0f} ms" if lat is not None else "n/a")
            self._log(f"   Latence : {lat:.0f} ms" if lat is not None else "   ⚠  Latence indisponible (hors ligne ?)")
            bar(0.1)
            try:
                down = speed_download("https://speed.cloudflare.com/__down?bytes=25000000",
                                      progress=lambda n, el: bar(0.1 + 0.55 * min(n / 25_000_000, 1)))
                set_v("down", f"{down:.1f} Mb/s")
                self._log(f"   Téléchargement : {down:.1f} Mb/s")
            except Exception as e:
                set_v("down", "n/a")
                self._log(f"✖  Téléchargement : {type(e).__name__}")
            bar(0.7)
            try:
                up = speed_upload("https://speed.cloudflare.com/__up")
                set_v("up", f"{up:.1f} Mb/s")
                self._log(f"   Envoi : {up:.1f} Mb/s")
            except Exception as e:
                set_v("up", "n/a")
                self._log(f"✖  Envoi : {type(e).__name__}")
            bar(1)
            rec = getattr(self, "_tendances_append_speed", None)   # historique (plugin Tendances)
            if rec and (down is not None or up is not None):
                try: rec(lat, down, up)
                except Exception: log_ignored()
            self._log("✔  Test de débit terminé\n")
        self._run_bg("Test de débit", t)

    # ── DNS ─────────────────────────────────────────────────
    def _net_dns_card(self, page):
        body = self._x_card(page, "🔎  Résolution DNS (nslookup)")
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._dns_host = ctk.CTkEntry(r, placeholder_text="nom d'hôte ou IP", width=250, height=34, fg_color=self.RAISED,
                                      text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._dns_host.pack(side="left", padx=(0, 8))
        self._dns_host.bind("<Return>", lambda e: self.do_dns())
        self._dns_type = ctk.CTkOptionMenu(r, values=["A", "AAAA", "MX", "TXT", "NS", "CNAME", "PTR", "ANY"], width=90, height=34,
                                           fg_color=self.RAISED, button_color=self.BORDER, text_color=self.TEXT, font=FONT_SMALL)
        self._dns_type.pack(side="left", padx=(0, 8))
        self._dns_srv = ctk.CTkEntry(r, placeholder_text="serveur (optionnel)", width=160, height=34, fg_color=self.RAISED,
                                     text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._dns_srv.pack(side="left", padx=(0, 8))
        self._x_btn(r, "🔍  Résoudre", self.do_dns, "primary", 110).pack(side="left")
        self._dns_out = self._x_textbox(body, 150)
        self._dns_out.pack(fill="x", pady=(10, 0))

    def do_dns(self):
        host, srv = self._dns_host.get().strip(), self._dns_srv.get().strip()
        if not valid_host(host) or (srv and not valid_host(srv)):
            self._x_set_text(self._dns_out, "Nom d'hôte ou serveur invalide.")
            return
        args = ["nslookup", f"-type={self._dns_type.get()}", host] + ([srv] if srv else [])
        self._x_set_text(self._dns_out, "Résolution…")

        def t():
            rc, out = run_capture(args, timeout=20)
            self._x_ui(lambda: self._x_set_text(self._dns_out, out.strip()))
            self._log(f"▶  nslookup {host} ({self._dns_type.get()}) — terminé")
        threading.Thread(target=t, daemon=True).start()

    # ── Scanner de ports ────────────────────────────────────
    def _net_ports_card(self, page):
        body = self._x_card(page, "🧭  Scanner de ports TCP",
                            "À utiliser uniquement sur vos propres machines ou avec autorisation.", accent=ORANGE)
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._ps_host = ctk.CTkEntry(r, placeholder_text="hôte ou IP", width=200, height=34, fg_color=self.RAISED,
                                     text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._ps_host.pack(side="left", padx=(0, 8))
        try:
            self._ps_host.insert(0, "127.0.0.1")
        except Exception:
            pass
        self._ps_preset = ctk.CTkOptionMenu(r, values=["Ports courants", "1-1024", "1-65535 (long)", "Personnalisé"],
                                            width=160, height=34, fg_color=self.RAISED, button_color=self.BORDER,
                                            text_color=self.TEXT, font=FONT_SMALL)
        self._ps_preset.pack(side="left", padx=(0, 8))
        self._ps_custom = ctk.CTkEntry(r, placeholder_text="ex : 22,80,8000-8100", width=170, height=34, fg_color=self.RAISED,
                                       text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._ps_custom.pack(side="left", padx=(0, 8))
        self._x_btn(r, "▶  Scanner", self.do_portscan, "warn", 100).pack(side="left", padx=(0, 6))
        self._x_btn(r, "⏹", lambda: setattr(self, "_ps_cancel", True), "ghost", 40).pack(side="left")
        self._ps_cancel = False
        self._ps_bar = ctk.CTkProgressBar(body, height=8, corner_radius=4, progress_color=ORANGE, fg_color=self.BORDER)
        self._ps_bar.set(0)
        self._ps_bar.pack(fill="x", pady=(10, 6))
        self._ps_tbl = DataTable(body, self, [("port", "Port", 90, "e"), ("svc", "Service", 200, "w"),
                                              ("state", "État", 120, "w")], height=5)
        self._ps_tbl.pack(fill="x")

    def do_portscan(self):
        host = self._ps_host.get().strip()
        if not valid_host(host):
            self._log("✖  Hôte invalide.")
            return
        preset = self._ps_preset.get()
        try:
            ports = (COMMON_PORTS if preset == "Ports courants" else
                     parse_ports("1-1024") if preset == "1-1024" else
                     parse_ports("1-65535") if preset.startswith("1-65535") else
                     parse_ports(self._ps_custom.get()))
        except ValueError as e:
            self._log(f"✖  {e}")
            return
        if len(ports) > 5000 and not self._confirm(f"Scanner {len(ports)} ports sur {host} ?\nCela peut durer plusieurs minutes."):
            return
        if not self._confirm(f"Scanner {host} ({len(ports)} ports) ?\n\nUtilisez cet outil uniquement sur vos propres appareils ou avec autorisation."):
            return
        self._ps_cancel = False

        def t():
            self._log(f"▶  Scan de {host} ({len(ports)} ports)…")
            found = scan_ports(host, ports, cancel=lambda: self._ps_cancel,
                               progress=lambda i, n: self._x_ui(lambda: self._ps_bar.set(i / n)))
            rows = [{"port": p, "svc": service_name(p), "state": "Ouvert"} for p in found]
            self._x_ui(lambda: self._ps_tbl.set_rows(rows, tag_fn=lambda r: "ok"))
            for r in rows:
                self._log(f"   {r['port']}/tcp  {r['svc']}")
            self._log(f"✔  {len(found)} port(s) ouvert(s)" + (" (scan interrompu)" if self._ps_cancel else "") + "\n")
        self._run_bg(f"Scan de ports {host}", t)

    # ── Wake-on-LAN ─────────────────────────────────────────
    def _net_wol_card(self, page):
        body = self._x_card(page, "⏻  Wake-on-LAN",
                            "Réveille un PC éteint du réseau local (WoL doit être activé dans son BIOS/carte réseau).")
        r = ctk.CTkFrame(body, fg_color="transparent")
        r.pack(fill="x")
        self._wol_name = ctk.CTkEntry(r, placeholder_text="nom", width=140, height=34, fg_color=self.RAISED,
                                      text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._wol_name.pack(side="left", padx=(0, 8))
        self._wol_mac = ctk.CTkEntry(r, placeholder_text="AA-BB-CC-DD-EE-FF", width=190, height=34, fg_color=self.RAISED,
                                     text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._wol_mac.pack(side="left", padx=(0, 8))
        self._wol_bc = ctk.CTkEntry(r, placeholder_text="broadcast", width=130, height=34, fg_color=self.RAISED,
                                    text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self._wol_bc.insert(0, "255.255.255.255")
        self._wol_bc.pack(side="left", padx=(0, 8))
        self._x_btn(r, "⏻  Réveiller", self.do_wol, "success", 110).pack(side="left", padx=(0, 6))
        self._x_btn(r, "💾  Enregistrer", self._wol_save, "ghost", 110).pack(side="left")
        self._wol_tbl = DataTable(body, self, [("name", "Nom / IP", 200, "w"), ("mac", "Adresse MAC", 190, "w"),
                                               ("src", "Source", 120, "w")], height=5, on_select=self._wol_pick)
        self._wol_tbl.pack(fill="x", pady=(10, 6))
        r2 = ctk.CTkFrame(body, fg_color="transparent")
        r2.pack(fill="x")
        self._x_btn(r2, "📡  Détecter les appareils (ARP)", self._wol_arp, "ghost", 230, 32).pack(side="left", padx=(0, 6))
        self._x_btn(r2, "🗑  Retirer le favori", self._wol_remove, "ghost", 160, 32).pack(side="left")
        self._wol_refresh()

    def _wol_refresh(self, extra=None):
        rows = [{"name": h.get("name", ""), "mac": h.get("mac", ""), "src": "Favori"}
                for h in self.settings.get("wol_hosts", [])]
        self._wol_tbl.set_rows(rows + (extra or []))

    def _wol_pick(self, row):
        if row:
            self._wol_mac.delete(0, "end")
            self._wol_mac.insert(0, row["mac"])
            if row["src"] == "Favori":
                self._wol_name.delete(0, "end")
                self._wol_name.insert(0, row["name"])

    def do_wol(self):
        try:
            mac = format_mac(self._wol_mac.get())
            send_wol(mac, self._wol_bc.get().strip() or "255.255.255.255")
            self._log(f"✔  Paquet Wake-on-LAN envoyé à {mac}")
        except (ValueError, OSError) as e:
            self._log(f"✖  Wake-on-LAN : {e}")

    def _wol_save(self):
        try:
            mac = format_mac(self._wol_mac.get())
        except ValueError as e:
            self._log(f"✖  {e}")
            return
        name = self._wol_name.get().strip() or mac
        hosts = [h for h in self.settings.get("wol_hosts", []) if h.get("mac") != mac]
        hosts.append({"name": name, "mac": mac})
        self.settings["wol_hosts"] = hosts
        save_settings(self.settings)
        self._wol_refresh()
        self._log(f"✔  Favori enregistré : {name}")

    def _wol_remove(self):
        row = self._wol_tbl.selected()
        if not row or row["src"] != "Favori":
            return
        self.settings["wol_hosts"] = [h for h in self.settings.get("wol_hosts", []) if h.get("mac") != row["mac"]]
        save_settings(self.settings)
        self._wol_refresh()

    def _wol_arp(self):
        def t():
            self._log("▶  Détection des appareils du réseau (ARP)…")
            rc, out = run_capture(["arp", "-a"], timeout=15)
            rows = [{"name": d["ip"], "mac": d["mac"], "src": "ARP"} for d in parse_arp(out)]
            self._x_ui(lambda: self._wol_refresh(rows))
            self._log(f"✔  {len(rows)} appareil(s) dans le cache ARP\n")
        self._run_bg("Détection des appareils (ARP)", t)


class StoreMixin:
    # ════════════════════════════════════════════════════════
    # PAGE  MAGASIN DE PLUGINS
    # ════════════════════════════════════════════════════════
    STORE_STATUS_TXT = {
        "install": "", "update": "Mise à jour disponible", "installed": "Installé",
        "incompatible": "", "disabled": "Désactivé", "local": "Installé à la main",
    }

    def _store_user_dir(self):
        return os.path.join(APP_DIR, "plugins")

    def _store_base_url(self):
        return self.settings.get("store_url") or plugin_store.DEFAULT_BASE_URL

    def _build_page_magasin(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Magasin"] = page
        self._mk_section_title(page, "🛍  Magasin de plugins",
                               "Ajoutez des fonctions à PC Tool en un clic. Elles apparaissent tout de suite dans le menu.")
        self._store_catalog = None
        self._store_busy = set()
        self._store_cat = "Tous"

        bar = ctk.CTkFrame(page, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(0, 8))
        self._store_search = ctk.CTkEntry(bar, placeholder_text="🔍  Rechercher un plugin…", width=260, height=34,
                                          fg_color=self.RAISED, border_color=self.BORDER, text_color=self.TEXT)
        self._store_search.pack(side="left")
        self._store_search.bind("<KeyRelease>", lambda e: self._store_render())
        self._x_btn(bar, "↻  Actualiser", self._store_refresh, kind="ghost", width=120).pack(side="left", padx=8)
        self._store_status = ctk.CTkLabel(bar, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._store_status.pack(side="left", padx=6)

        self._store_cats_row = ctk.CTkFrame(page, fg_color="transparent")
        self._store_cats_row.pack(fill="x", padx=14, pady=(0, 8))
        self._store_list = ctk.CTkFrame(page, fg_color="transparent")
        self._store_list.pack(fill="both", expand=True)

        foot = ctk.CTkLabel(page, text="🔒  Les plugins viennent uniquement du dépôt officiel PC Tool. "
                                       "Chaque fichier est vérifié avant d'être installé.",
                            font=FONT_TINY, text_color=self.MUTED)
        foot.pack(anchor="w", padx=16, pady=(4, 14))

    def _store_on_show(self):
        if self._store_catalog is None and "_fetch" not in self._store_busy:
            self._store_refresh()

    def _store_refresh(self):
        if "_fetch" in self._store_busy:
            return
        self._store_busy.add("_fetch")
        self._store_status.configure(text="Chargement du catalogue…", text_color=self.MUTED)
        cache = os.path.join(APP_DIR, "store_cache.json")

        def work():
            try:
                plugins, cached = plugin_store.fetch_catalog(self._store_base_url(), cache)
                err = None
            except Exception as e:
                plugins, cached, err = None, False, str(e)

            def done():
                self._store_busy.discard("_fetch")
                if plugins is not None:
                    self._store_catalog = plugins
                    self._store_status.configure(
                        text="⚠  Hors ligne : catalogue enregistré affiché." if cached else
                        f"{len(plugins)} plugin(s) disponible(s).",
                        text_color=ORANGE if cached else self.MUTED)
                else:
                    self._store_catalog = self._store_catalog or []
                    self._store_status.configure(text=f"✖  {err}", text_color=RED)
                self._store_render()
            self._x_ui(done)
        threading.Thread(target=work, daemon=True).start()

    def _store_installed(self):
        """id -> infos sur les plugins présents sur ce PC (chargés ou désactivés)."""
        return {p["id"]: p for p in getattr(self, "_plugins", [])}

    def _store_items(self):
        """Fusionne le catalogue et les plugins présents sur le PC."""
        installed = self._store_installed()
        items = []
        for e in self._store_catalog or []:
            st = plugin_store.plugin_status(e, installed, VERSION)
            cur = installed.get(e["id"])
            if cur and not cur.get("enabled", True) and st != "update":
                st = "disabled"
            items.append((e, st, cur))
        known = {e["id"] for e in self._store_catalog or []}
        for pid, cur in installed.items():
            if pid in known:
                continue
            meta = plugin_store.read_plugin_meta(cur["file"])
            e = {"id": pid, "name": cur.get("name") if cur.get("enabled", True) else meta.get("name", pid),
                 "description": meta.get("description", "Plugin ajouté directement dans le dossier plugins."),
                 "category": meta.get("category", "Outils"), "icon": meta.get("icon", "_plugin"),
                 "version": str(meta.get("version", cur.get("version", "?"))), "min_app": "0"}
            items.append((e, "local" if cur.get("enabled", True) else "disabled", cur))
        return items

    def _store_render(self):
        if not hasattr(self, "_store_list"):
            return
        for w in self._store_list.winfo_children():
            w.destroy()
        for w in self._store_cats_row.winfo_children():
            w.destroy()
        items = self._store_items()

        cats = ["Tous"] + sorted({e["category"] for e, _s, _c in items})
        if self._store_cat not in cats:
            self._store_cat = "Tous"
        for c in cats:
            active = c == self._store_cat
            ctk.CTkButton(self._store_cats_row, text=c, width=10, height=28, corner_radius=14,
                          fg_color=BLUE if active else self.RAISED, hover_color=BLUE2 if active else self.BORDER,
                          text_color="#ffffff" if active else self.TEXT, font=FONT_SMALL,
                          command=lambda c=c: (setattr(self, "_store_cat", c), self._store_render())
                          ).pack(side="left", padx=(0, 6))

        q = self._store_search.get().strip().lower()
        shown = 0
        order = {"update": 0, "install": 1, "installed": 2, "local": 2, "disabled": 3, "incompatible": 4}
        for e, st, cur in sorted(items, key=lambda t: (order.get(t[1], 9), t[0]["name"].lower())):
            if self._store_cat != "Tous" and e["category"] != self._store_cat:
                continue
            if q and q not in (e["name"] + " " + e["description"]).lower():
                continue
            self._store_card(e, st, cur)
            shown += 1
        if not shown:
            msg = ("Aucun plugin ne correspond à votre recherche." if items else
                   "Le catalogue est vide pour l'instant.")
            ctk.CTkLabel(self._store_list, text=msg, font=FONT_BODY, text_color=self.MUTED).pack(pady=30)

    def _store_card(self, e, st, cur):
        card = ctk.CTkFrame(self._store_list, fg_color=self.CARD, corner_radius=12,
                            border_width=1, border_color=GREEN if st == "update" else self.BORDER)
        card.pack(fill="x", padx=14, pady=(0, 8))
        try:
            pil = render_nav_icon(e.get("icon", "_plugin"), size=32, color=(*hex_to_rgb(BLUE), 255))
            img = ctk.CTkImage(light_image=pil, dark_image=pil, size=(32, 32))
            ctk.CTkLabel(card, text="", image=img, width=44).pack(side="left", padx=(14, 4), pady=12)
        except Exception:
            log_ignored()
        col = ctk.CTkFrame(card, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True, padx=6, pady=10)
        head = ctk.CTkFrame(col, fg_color="transparent")
        head.pack(anchor="w")
        ctk.CTkLabel(head, text=e["name"], font=FONT_HEAD, text_color=self.TEXT).pack(side="left")
        ctk.CTkLabel(head, text=f"  v{e['version']} · {e['category']}", font=FONT_TINY,
                     text_color=self.MUTED).pack(side="left", pady=(3, 0))
        badge = self.STORE_STATUS_TXT.get(st, "")
        if cur and cur.get("error") and st == "installed":
            badge, st = "Ne fonctionne pas sur ce PC", "error"
        if cur and cur.get("bundled") and st in ("installed", "update"):
            badge = "Inclus" if st == "installed" else badge
        if st == "incompatible":
            badge = f"Nécessite PC Tool {e['min_app']} ou plus récent"
        if badge:
            color = {"update": GREEN, "disabled": ORANGE, "incompatible": ORANGE, "error": RED}.get(st, self.MUTED)
            ctk.CTkLabel(head, text=f"   ● {badge}", font=FONT_TINY, text_color=color).pack(side="left", pady=(3, 0))
        if e.get("description"):
            ctk.CTkLabel(col, text=e["description"], font=FONT_SMALL, text_color=self.MUTED,
                         wraplength=560, justify="left").pack(anchor="w", pady=(2, 0))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(side="right", padx=14)
        pid = e["id"]
        if pid in self._store_busy:
            ctk.CTkLabel(btns, text="Patientez…", font=FONT_SMALL, text_color=self.MUTED).pack()
            return
        if st == "install":
            b = self._x_btn(btns, "⬇  Installer", lambda: self._store_install(e), width=130)
            b.pack()
        elif st == "update":
            self._x_btn(btns, f"⟳  Mettre à jour", lambda: self._store_install(e, update=True),
                        kind="success", width=150).pack(pady=(0, 4))
            ctk.CTkLabel(btns, text=f"v{cur.get('version', '?')} → v{e['version']}", font=FONT_TINY,
                         text_color=self.MUTED).pack()
        elif st == "disabled":
            self._x_btn(btns, "Activer", lambda: self._store_enable(pid), width=130).pack(pady=(0, 4))
            if cur and cur.get("source") == "user" and not cur.get("bundled"):
                self._x_btn(btns, "Désinstaller", lambda: self._store_uninstall(e), kind="ghost",
                            width=130).pack()
        elif st in ("installed", "local", "error"):
            row = ctk.CTkFrame(btns, fg_color="transparent")
            row.pack()
            if cur and cur.get("key"):
                self._x_btn(row, "Ouvrir", lambda k=cur["key"]: self._show(k), width=90).pack(side="left", padx=(0, 6))
            if cur and cur.get("source") == "user" and not cur.get("bundled"):
                self._x_btn(row, "Désinstaller", lambda: self._store_uninstall(e), kind="ghost",
                            width=110).pack(side="left")
            else:
                self._x_btn(row, "Désactiver", lambda: self._store_disable(pid), kind="ghost",
                            width=110).pack(side="left")

    # ── Actions ─────────────────────────────────────────────
    def _store_install(self, e, update=False):
        pid = e["id"]
        if pid in self._store_busy:
            return
        self._store_busy.add(pid)
        self._store_render()
        self._store_status.configure(text=f"{'Mise à jour' if update else 'Installation'} de « {e['name']} »…",
                                     text_color=self.MUTED)

        def work():
            try:
                path = plugin_store.download_plugin(e, self._store_user_dir(), self._store_base_url())
                err = None
            except Exception as ex:
                path, err = None, str(ex)

            def done():
                self._store_busy.discard(pid)
                if err:
                    self._store_status.configure(text=f"✖  {err}", text_color=RED)
                    self._log(f"✖  Magasin : échec pour « {e['name']} » — {err}")
                    self._store_render()
                    return
                clean = self._unregister_plugin(pid) if update else True
                disabled = [d for d in self.settings.get("disabled_plugins", []) if d != pid]
                if disabled != self.settings.get("disabled_plugins", []):
                    self.settings["disabled_plugins"] = disabled
                    try: save_settings(self.settings)
                    except Exception: log_ignored()
                cand = {"id": pid, "file": path, "source": "user", "version": e["version"],
                        "bundled": bool((self._store_installed().get(pid) or {}).get("bundled"))}
                cand["bundled"] = cand["bundled"] or self._plugin_candidates().get(pid, {}).get("bundled", False)
                entry = self._plugin_activate_live(cand)
                if entry is None:
                    self._store_status.configure(text=f"✖  « {e['name']} » n'a pas pu démarrer.", text_color=RED)
                else:
                    extra = "" if clean else " Redémarrez PC Tool pour arrêter l'ancienne version."
                    self._store_status.configure(
                        text=f"✔  « {e['name']} » {'mis à jour' if update else 'installé'}.{extra}",
                        text_color=GREEN)
                    self._log(f"🛍  Magasin : « {e['name']} » v{e['version']} "
                              f"{'mis à jour' if update else 'installé'}.")
                self._store_render()
            self._x_ui(done)
        threading.Thread(target=work, daemon=True).start()

    def _store_uninstall(self, e):
        pid = e["id"]
        if not self._confirm(f"Désinstaller « {e['name']} » ?\n\nVous pourrez le réinstaller "
                             "depuis le magasin à tout moment.", "Désinstaller un plugin"):
            return
        clean = self._unregister_plugin(pid)
        try:
            plugin_store.uninstall_plugin(pid, self._store_user_dir())
        except Exception as ex:
            self._store_status.configure(text=f"✖  Suppression impossible : {ex}", text_color=RED)
            self._store_render()
            return
        # Si une version d'origine (incluse dans l'app) existe, elle reprend sa place.
        cand = self._plugin_candidates().get(pid)
        if cand and pid not in self.settings.get("disabled_plugins", []):
            self._plugin_activate_live(cand)
        extra = "" if clean else " Redémarrez PC Tool pour l'arrêter complètement."
        self._store_status.configure(text=f"✔  « {e['name']} » désinstallé.{extra}", text_color=GREEN)
        self._log(f"🛍  Magasin : « {e['name']} » désinstallé.")
        self._store_render()

    def _store_disable(self, pid):
        d = list(self.settings.get("disabled_plugins", []))
        if pid not in d:
            d.append(pid)
        self.settings["disabled_plugins"] = d
        try: save_settings(self.settings)
        except Exception: log_ignored()
        entry = self._store_installed().get(pid, {})
        clean = self._unregister_plugin(pid)
        self._plugins.append(dict(entry, key=None, enabled=False, module=None))
        extra = "" if clean else " Il s'arrêtera complètement au prochain démarrage."
        self._store_status.configure(text=f"Plugin désactivé.{extra}", text_color=self.MUTED)
        self._store_render()

    def _store_enable(self, pid):
        self.settings["disabled_plugins"] = [d for d in self.settings.get("disabled_plugins", []) if d != pid]
        try: save_settings(self.settings)
        except Exception: log_ignored()
        cand = self._plugin_candidates().get(pid)
        self._plugins = [p for p in self._plugins if p["id"] != pid]
        if cand:
            self._plugin_activate_live(cand)
        self._store_status.configure(text="✔  Plugin activé.", text_color=GREEN)
        self._store_render()


class App(StoreMixin, ExtraMixin, ctk.CTk):

    def __init__(self):
        super().__init__()
        ensure_dir()

        self.settings = load_settings()
        self._apply_theme(self.settings["theme"], init=True)

        # Monitoring state
        self._net_prev       = psutil.net_io_counters()
        self._cpu_history    = deque([0]*60, maxlen=60)
        self._ram_history    = deque([0]*60, maxlen=60)
        self._net_history    = deque([0]*60, maxlen=60)
        self._alert_shown    = {}
        self._health_score   = 100
        self._proc_running   = False
        self._cancel_scan    = False
        self._about_open     = False
        self._action_index   = []
        self._current        = None
        self._hist_init()

        self._boot_time  = psutil.boot_time()
        self._tick_count = 0
        self._activity_n = 0
        try:
            self._disk_mounts = [p.mountpoint for p in psutil.disk_partitions()
                                 if "cdrom" not in p.opts and p.fstype]
        except Exception:
            self._disk_mounts = ["C:\\"]
        if not self._disk_mounts:
            self._disk_mounts = ["C:\\"]
        self._cached_disk = 0.0

        self._ping_proc       = None
        self._ping_stop_event = threading.Event()

        self._sched_thread = None
        self._sched_stop   = threading.Event()

        # Remote PC
        self._remote_server      = None
        self._remote_client      = RemoteClient()
        self._remote_poll_active = False
        self._screen_win         = None
        self._screen_live        = False
        self._files_win          = None
        self._remote_cwd         = ""
        self._remote_host        = ""
        self._remote_port        = REMOTE_DEFAULT_PORT
        self._remote_pwd         = ""
        self._screen_input_client = None
        self._input_q            = None
        self._input_move         = None
        self._input_worker_run   = False
        self._tray_icon          = None
        self._tray_stats_run     = False
        self._chat_log           = []
        self._chat_lock          = threading.Lock()
        self._host_chat_win      = None
        self._client_chat_win    = None
        self._chat_client_log    = []
        self._chat_client_seen   = 0
        self._chat_poll_active   = False

        # Performance / Mode Jeu
        self._game_mode_active   = False
        self._game_mode_prev_gpo = None
        self._game_mode_stopped  = []

        self.withdraw()
        self.title(f"{APP_NAME}  v{VERSION}")
        self.geometry("1420x960")
        self.resizable(True, True)
        try:
            ico = _resource_path("icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            log_ignored()

        splash = SplashScreen(self)
        self.update()

        for msg, delay in [
            ("Chargement de l'interface…",   0.3),
            ("Initialisation des modules…",  0.4),
            ("Lecture des paramètres…",      0.2),
            ("Prêt !",                       0.1),
        ]:
            splash.set_status(msg)
            self.update()
            time.sleep(delay)

        splash.set_done()
        self.update()
        time.sleep(0.3)
        splash.destroy()

        self._build()
        self.deiconify()
        self._tick()
        self._start_scheduler()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_theme(self, theme_name, init=False):
        self.settings["theme"] = theme_name
        ctk.set_appearance_mode("dark" if theme_name == "dark" else "light")
        self.BG, self.SURFACE, self.RAISED, self.CARD, self.BORDER, self.TEXT, self.MUTED = \
            get_theme_colors(theme_name)
        global BLUE, BLUE2
        accent = self.settings.get("accent", "Indigo")
        # Migration : ancien bleu Material / ancien nom → nouvel indigo
        if accent in ("#2196f3", "Bleu"):
            accent = "#6366f1"; self.settings["accent"] = accent
        if isinstance(accent, str) and accent.startswith("#"):
            BLUE = accent
        else:
            BLUE = ACCENT_COLORS.get(accent, "#6366f1")
        BLUE2 = darken_hex(BLUE, 0.7)
        if not init:
            self.configure(fg_color=self.BG)

    def _t(self, key):
        return T(key, self.settings)

    def _confirm(self, message, title=None):
        title = title or self._t("confirm_title")
        return messagebox.askyesno(title, message, icon="warning", parent=self)

    def _log_exc(self, context, exc):
        self._log(f"   ✖  [{context}] {type(exc).__name__}: {exc}")

    def _on_close(self):
        if self._remote_server:
            self._remote_server.stop()
        if self._remote_client.connected:
            self._remote_client.disconnect()

        if self.settings.get("tray_enabled", False) and TRAY_AVAILABLE:
            self.withdraw()
            self._start_tray_icon()
        else:
            self.quit()
            self.destroy()

    def _tray_image(self):
        try:
            ico = _resource_path("icon.ico")
            if os.path.exists(ico):
                return Image.open(ico)
        except Exception:
            log_ignored()
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([4, 4, 60, 60], radius=14, fill="#2196f3")
        draw.rectangle([16, 18, 48, 38], fill="white")
        draw.rectangle([28, 38, 36, 44], fill="white")
        draw.rectangle([22, 44, 42, 46], fill="white")
        return img

    def _start_tray_icon(self):
        def on_show(icon, item):
            self._tray_stats_run = False
            icon.stop()
            self._tray_icon = None
            self.after(0, self.deiconify)
            self.after(0, self.lift)
            self.after(0, self.focus_force)

        def on_quit(icon, item):
            self._tray_stats_run = False
            icon.stop()
            self._tray_icon = None
            self.after(0, self.quit)
            self.after(0, self.destroy)

        lang = self.settings.get("lang", "fr")
        lbl_show = "Ouvrir PC Tool" if lang == "fr" else "Open PC Tool"
        lbl_quit = "Quitter" if lang == "fr" else "Quit"

        menu = pystray.Menu(
            pystray.MenuItem(lbl_show, on_show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lbl_quit, on_quit),
        )
        icon = pystray.Icon("pctool", self._tray_image(), f"PC Tool v{VERSION}", menu)
        self._tray_icon = icon
        threading.Thread(target=icon.run, daemon=True).start()

        self._tray_stats_run = True
        def stats_loop():
            while self._tray_stats_run and self._tray_icon is not None:
                try:
                    cpu = psutil.cpu_percent()
                    ram = psutil.virtual_memory().percent
                    self._tray_icon.title = (f"PC Tool v{VERSION}\n"
                                             f"CPU {cpu:.0f}%   RAM {ram:.0f}%   Santé {self._health_score}/100")
                except Exception:
                    log_ignored()
                time.sleep(3)
        threading.Thread(target=stats_loop, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PLANIFICATEUR
    # ════════════════════════════════════════════════════════
    def _start_scheduler(self):
        self._sched_stop.set()
        if self._sched_thread and self._sched_thread.is_alive():
            self._sched_thread.join(timeout=1.0)

        if not self.settings.get("sched_enabled", False):
            self._sched_stop = threading.Event()
            return

        self._sched_stop = threading.Event()

        def sched_loop():
            DAYS = ["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"]
            while not self._sched_stop.wait(30):
                now         = datetime.now()
                target_day  = self.settings.get("sched_day", "Lundi")
                target_hour = self.settings.get("sched_hour", "08:00")
                if DAYS[now.weekday()] == target_day and now.strftime("%H:%M") == target_hour:
                    self._log(f"⏰  Nettoyage planifié ({target_day} {target_hour})")
                    self.do_quick_clean(scheduled=True)
                    self._sched_stop.wait(70)

        self._sched_thread = threading.Thread(target=sched_loop, daemon=True)
        self._sched_thread.start()

    def _toggle_theme(self):
        new = "light" if self.settings["theme"] == "dark" else "dark"
        self._apply_theme(new)
        save_settings(self.settings)
        self._rebuild_ui()

    def _rebuild_ui(self):
        self._apply_theme(self.settings["theme"])
        self._cancel_scan = True
        for widget in self.winfo_children():
            widget.destroy()
        self._pages = {}; self._nav_btns = {}; self._current = None
        self._action_index = []
        self._proc_running   = False
        self._cancel_scan    = False
        self._remote_poll_active = False
        self._build()

    def _log(self, msg):
        ts   = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}]  {msg}\n"
        ctx = getattr(_HCTX, "cur", None)
        if ctx is not None:
            ctx.add_line(msg)
        elif str(msg).lstrip().startswith("▶"):
            self._hist_instant(str(msg))
        try:
            ensure_dir()
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            log_ignored()
        self.output.insert("end", line)
        self.output.see("end")

    # ════════════════════════════════════════════════════════
    # INDICATEUR D'ACTIVITÉ
    # ════════════════════════════════════════════════════════
    def _activity_start(self, label):
        self._activity_n = getattr(self, "_activity_n", 0) + 1
        self._activity_label = str(label)[:46]
        if not getattr(self, "_activity_anim_on", False):
            self._activity_anim_on = True
            self._activity_spin(0)

    def _activity_spin(self, i):
        if getattr(self, "_activity_n", 0) <= 0:
            self._activity_anim_on = False
            try: self._activity_lbl.configure(text="✔  Terminé", text_color=GREEN)
            except Exception: log_ignored()
            self.after(2500, self._activity_idle)
            return
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        try:
            self._activity_lbl.configure(text=f"{frames[i % len(frames)]}  {self._activity_label}…",
                                         text_color=ORANGE)
        except Exception: log_ignored()
        self.after(110, lambda: self._activity_spin(i + 1))

    def _activity_idle(self):
        if getattr(self, "_activity_n", 0) <= 0:
            try: self._activity_lbl.configure(text="✔  Prêt", text_color=GREEN)
            except Exception: log_ignored()

    def _activity_end(self):
        self._activity_n = max(0, getattr(self, "_activity_n", 0) - 1)

    def _run_bg(self, label, fn):
        self._activity_start(label)
        own = None
        if getattr(_HCTX, "cur", None) is None:
            own = HistCtx(self.history, clean_label(label) or str(label), self._current or "", self._hist_changed)
            _HCTX.cur = own
        def wrapper():
            try:
                fn()
            except Exception as e:
                self._log_exc(str(label), e)
            finally:
                self.after(0, self._activity_end)
        try:
            threading.Thread(target=wrapper, daemon=True).start()
        finally:
            if own is not None:
                _HCTX.cur = None
                own.invoker_returned()

    def _toggle_console(self):
        if self.output.winfo_ismapped():
            self.output.pack_forget()
        else:
            self.output.pack(fill="x", padx=12, pady=(0, 10))

    def _clear(self):
        self.output.delete("0.0", "end")

    def _save_log(self):
        try:
            content = self.output.get("0.0", "end")
            desktop = os.path.join(os.environ.get("USERPROFILE",""), "Desktop")
            fname   = f"pctool_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            fpath   = os.path.join(desktop, fname)
            with open(fpath, "w", encoding="utf-8") as f:
                f.write(content)
            self._log(f"✔  Log sauvegardé : {fpath}")
        except Exception as e:
            self._log_exc("_save_log", e)

    def _run(self, cmd, label):
        def t():
            self._log(f"▶  {label}")
            try:
                proc = subprocess.Popen(cmd, shell=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                for line in proc.stdout:
                    d = line.decode("cp850", errors="replace").rstrip()
                    if d.strip(): self._log(f"   {d}")
                proc.wait()
                self._log(f"✔  {label}  —  terminé\n")
            except Exception as e:
                self._log_exc(label, e)
        threading.Thread(target=t, daemon=True).start()

    def _open(self, cmd, label):
        # Lancement NON bloquant et hors du thread UI : évite de figer l'interface
        # (ex. l'outil MRT qui mettait toute l'app en pause le temps de démarrer).
        self._log(f"▶  Ouverture : {label}")
        def t():
            try:
                subprocess.Popen(f'start "" {cmd}', shell=True)
            except Exception as e:
                self._log_exc(f"ouverture {label}", e)
        threading.Thread(target=t, daemon=True).start()

    def _run_sync(self, cmd, label):
        self._log(f"   ▷ {label}…")
        try:
            proc = subprocess.Popen(cmd, shell=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for line in proc.stdout:
                d = line.decode("cp850", errors="replace").rstrip()
                if d.strip(): self._log(f"      {d}")
            proc.wait()
        except Exception as e:
            self._log_exc(label, e)

    def _open_kofi(self):
        import webbrowser
        webbrowser.open("https://ko-fi.com/pctool")
        self._log("☕  Page de soutien ouverte — merci !")

    # ════════════════════════════════════════════════════════
    # BUILD UI
    # ════════════════════════════════════════════════════════
    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color=self.SURFACE,
                           border_width=1, border_color=self.BORDER, corner_radius=0)
        hdr.pack(fill="x")
        ih = ctk.CTkFrame(hdr, fg_color="transparent")
        ih.pack(fill="x", padx=12, pady=8)

        try:
            from PIL import Image as _PILImage
            self._logo_img = ctk.CTkImage(light_image=_PILImage.open(_resource_path("logo_mark.png")),
                                          dark_image=_PILImage.open(_resource_path("logo_mark.png")),
                                          size=(34, 34))
            ctk.CTkLabel(ih, text="", image=self._logo_img).pack(side="left", padx=(2, 10))
        except Exception:
            ctk.CTkLabel(ih, text="🖥", font=FONT_TITLE, text_color=BLUE).pack(side="left", padx=(2, 8))
        ctk.CTkLabel(ih, text="PC Tool", font=FONT_TITLE, text_color=self.TEXT).pack(side="left")
        ctk.CTkLabel(ih, text=f"v{VERSION}", font=FONT_SMALL, text_color=self.MUTED).pack(
            side="left", padx=(8, 0), pady=(10, 0))

        hdr_right = ctk.CTkFrame(ih, fg_color="transparent")
        hdr_right.pack(side="right")

        self.theme_btn = ctk.CTkButton(
            hdr_right,
            text=self._t("theme_light") if self.settings["theme"]=="dark" else self._t("theme_dark"),
            command=self._toggle_theme,
            fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
            font=FONT_SMALL, corner_radius=8, height=30, width=100,
            border_width=1, border_color=self.BORDER)
        self.theme_btn.pack(side="left", padx=(0,8))
        self._tip(self.theme_btn, "Basculer entre le thème sombre et le thème clair.")

        settings_btn = ctk.CTkButton(hdr_right, text=self._t("settings"),
                      command=self._open_settings,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=120,
                      border_width=1, border_color=self.BORDER)
        settings_btn.pack(side="left", padx=(0,8))
        self._tip(settings_btn, "Réglages de l'application : thème, couleur, langue, "
                                "page de démarrage, planification…")

        about_btn = ctk.CTkButton(hdr_right, text=self._t("about"),
                      command=self._open_about,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=110,
                      border_width=1, border_color=self.BORDER)
        about_btn.pack(side="left", padx=(0,8))
        self._tip(about_btn, "Version, informations et revoir l'écran de bienvenue.")

        self.update_btn = ctk.CTkButton(
            hdr_right, text="🔍  Mises à jour",
            command=self.do_check_update,
            fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
            font=FONT_SMALL, corner_radius=8, height=30, width=130,
            border_width=1, border_color=self.BORDER)
        self.update_btn.pack(side="left", padx=(0,16))
        self._tip(self.update_btn, "Vérifier si une nouvelle version de PC Tool est disponible.")

        stats_row = ctk.CTkFrame(hdr_right, fg_color="transparent")
        stats_row.pack(side="left")
        self.lbl_score = ctk.CTkLabel(stats_row, text="Santé ―/100",
                                       font=(UI_FONT,12,"bold"), text_color=GREEN, width=130,
                                       fg_color=self.RAISED, corner_radius=12, height=28)
        self.lbl_cpu   = ctk.CTkLabel(stats_row, text="CPU  0%",
                                       font=FONT_SMALL, text_color=self.MUTED, width=90,
                                       fg_color=self.RAISED, corner_radius=12, height=28)
        self.lbl_ram   = ctk.CTkLabel(stats_row, text="RAM  0%",
                                       font=FONT_SMALL, text_color=self.MUTED, width=90,
                                       fg_color=self.RAISED, corner_radius=12, height=28)
        self.lbl_net   = ctk.CTkLabel(stats_row, text="NET  0 KB/s",
                                       font=FONT_SMALL, text_color=self.MUTED, width=110,
                                       fg_color=self.RAISED, corner_radius=12, height=28)
        self.lbl_time  = ctk.CTkLabel(stats_row, text="00:00:00",
                                       font=FONT_SMALL, text_color=self.MUTED, width=76,
                                       fg_color=self.RAISED, corner_radius=12, height=28)
        for w in (self.lbl_score, self.lbl_cpu, self.lbl_ram, self.lbl_net, self.lbl_time):
            w.pack(side="left", padx=6)
        self._tip(self.lbl_score, "Score de santé global du PC (sur 100). "
                                  "Calculé depuis le Dashboard ou le Diagnostic complet.")
        self._tip(self.lbl_cpu, "Processeur : part de puissance de calcul utilisée en ce moment.")
        self._tip(self.lbl_ram, "Mémoire vive : part de la RAM occupée par les programmes ouverts.")
        self._tip(self.lbl_net, "Réseau : débit internet/local utilisé en ce moment.")

        ctk.CTkFrame(self, height=1, fg_color=self.BORDER, corner_radius=0).pack(fill="x")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)

        self.sidebar = ctk.CTkFrame(body, fg_color=self.SURFACE, width=215,
                                    corner_radius=0, border_width=0)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self._pages    = {}
        self._nav_btns = {}
        self._current  = None

        content_area = ctk.CTkFrame(body, fg_color="transparent")
        content_area.pack(side="left", fill="both", expand=True)

        out_frame = ctk.CTkFrame(content_area, fg_color=self.SURFACE,
                                 border_width=1, border_color=self.BORDER, corner_radius=0)
        out_frame.pack(side="bottom", fill="x")
        out_top = ctk.CTkFrame(out_frame, fg_color="transparent")
        out_top.pack(fill="x", padx=12, pady=(8,2))
        ctk.CTkLabel(out_top, text=f"📋  {self._t('result_console')}",
                     font=(UI_FONT,12,"bold"), text_color=self.MUTED).pack(side="left")
        self._activity_lbl = ctk.CTkLabel(out_top, text="✔  Prêt",
                                          font=(UI_FONT,12,"bold"), text_color=GREEN)
        self._activity_lbl.pack(side="left", padx=(16,0))
        br = ctk.CTkFrame(out_top, fg_color="transparent")
        br.pack(side="right")
        for txt, cmd in [("▾  Réduire / agrandir", self._toggle_console),
                         (f"💾  {self._t('save_log')}", self._save_log),
                         (f"🗑  {self._t('clear')}", self._clear)]:
            ctk.CTkButton(br, text=txt, command=cmd,
                          fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                          font=FONT_TINY, corner_radius=6, height=24,
                          border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,6))
        self.output = ctk.CTkTextbox(out_frame, height=130, fg_color=self.RAISED,
                                      text_color=self.TEXT, font=FONT_MONO,
                                      border_color=self.BORDER, border_width=1, corner_radius=8)
        self.output.pack(fill="x", padx=12, pady=(0,10))

        self.page_area = ctk.CTkFrame(content_area, fg_color="transparent")
        self.page_area.pack(fill="both", expand=True)

        # Build all pages
        self._build_page_accueil()
        self._build_page_dashboard()
        self._build_page_systeme()
        self._build_page_nettoyage()
        self._build_page_performance()
        self._build_page_pilotes()
        self._build_page_securite()
        self._build_page_reseau()
        self._build_page_outils()
        self._build_page_desinstalleur()
        self._build_page_rapport()
        self._build_page_distant()
        self._build_page_demarrage()
        self._build_page_youtube()
        self._build_page_historique()
        self._build_page_applications()
        self._build_page_confidentialite()
        self._build_page_disques()
        self._build_page_services()
        self._build_page_outils_reseau()
        self._build_page_maison()
        self._build_page_magasin()

        mode_wrap = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        mode_wrap.pack(fill="x", padx=8, pady=(12,0))
        ctk.CTkLabel(mode_wrap, text="MODE D'AFFICHAGE", font=FONT_TINY,
                     text_color=self.MUTED).pack(anchor="w", padx=2, pady=(0,2))
        self._mode_seg = ctk.CTkSegmentedButton(
            mode_wrap, values=["Simple", "Expert"], command=self._on_mode_change,
            font=FONT_SMALL, height=30, corner_radius=8,
            fg_color=self.RAISED, selected_color=BLUE, selected_hover_color=BLUE2,
            unselected_color=self.RAISED, unselected_hover_color=self.CARD,
            text_color=self.TEXT)
        self._mode_seg.set("Expert" if self.settings.get("ui_mode") == "expert" else "Simple")
        self._mode_seg.pack(fill="x")
        self._tip(self._mode_seg,
                  "Simple : n'affiche que l'essentiel pour entretenir votre PC.\n"
                  "Expert : débloque toutes les pages avancées (services, pilotes, réseau…).")

        search_wrap = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        search_wrap.pack(fill="x", padx=8, pady=(10,2))
        self._nav_search = ctk.CTkEntry(
            search_wrap, placeholder_text="🔍  Rechercher…",
            fg_color=self.RAISED, text_color=self.TEXT,
            border_color=self.BORDER, font=FONT_SMALL, height=32)
        self._nav_search.pack(fill="x")
        self._nav_search.bind("<KeyRelease>", self._filter_nav)

        launcher_row = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        launcher_row.pack(fill="x", padx=8, pady=(8,0))
        launcher_btn = ctk.CTkButton(
            launcher_row, text="⚙  Tout afficher", command=self._open_page_launcher,
            fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
            font=FONT_SMALL, corner_radius=8, height=32,
            border_width=1, border_color=self.BORDER)
        launcher_btn.pack(fill="x")
        self._tip(launcher_btn, "Ouvrir la liste complète de toutes les pages, "
                                "même celles masquées en mode Simple.")

        self._recent_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=1)
        self._recent_frame.pack(fill="x", padx=8, pady=(8,0))

        # Boutons fixes en bas (packés avant la zone scrollable pour réserver leur place)
        ctk.CTkFrame(self.sidebar, height=1, fg_color=self.BORDER).pack(side="bottom", fill="x", pady=(8,0))
        ctk.CTkButton(self.sidebar, text="☕  Soutenir le projet",
                      command=self._open_kofi,
                      fg_color="#FF5E5B", hover_color="#e04f4c", text_color="white",
                      font=(UI_FONT,11,"bold"), corner_radius=8, height=38).pack(
                          side="bottom", fill="x", padx=8, pady=(8,12))
        emergency_btn = ctk.CTkButton(self.sidebar, text=f"🚨  {self._t('emergency')}",
                      command=self.do_mode_urgence,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=(UI_FONT,12,"bold"), corner_radius=8, height=44)
        emergency_btn.pack(side="bottom", fill="x", padx=8, pady=(8,0))
        self._tip(emergency_btn, "PC lent ou qui rame ? Lance en un clic un nettoyage et "
                                 "des réparations rapides pour le relancer.")
        ctk.CTkFrame(self.sidebar, height=1, fg_color=self.BORDER).pack(side="bottom", fill="x", pady=(0,8))

        nav_scroll = ctk.CTkScrollableFrame(self.sidebar, fg_color="transparent")
        nav_scroll.pack(fill="both", expand=True, padx=0, pady=0)

        self._action_results_frame = ctk.CTkFrame(nav_scroll, fg_color="transparent", height=1)
        self._action_results_frame.pack(fill="x")

        self._nav_label = ctk.CTkLabel(nav_scroll, text="NAVIGATION",
                     font=FONT_TINY, text_color=self.MUTED)

        lang_pages = {
            "Accueil":        ("Accueil",               "🏠"),
            "Dashboard":      (self._t("dashboard"),   "📊"),
            "Système":        (self._t("system"),      "🖥"),
            "Nettoyage":      (self._t("clean"),       "🧹"),
            "Performance":    ("Performance",           "🚀"),
            "Pilotes":        (self._t("drivers"),     "🧩"),
            "Sécurité":       (self._t("security"),    "🔒"),
            "Réseau":         (self._t("network"),     "🌐"),
            "Outils Windows": (self._t("tools"),       "🔧"),
            "Désinstalleur":  (self._t("uninstaller"), "🗑"),
            "Rapport":        ("Rapport",              "📄"),
            "PC Distant":     (self._t("remote"),      "🖥"),
            "Démarrage":      ("Démarrage",            "🚀"),
            "Téléchargeur":   ("Téléchargeur",         "⬇"),
            "Historique":     (self._t("history"),     "📋"),
            "Applications":   ("Applications",         "📦"),
            "Confidentialité": ("Confidentialité",     "🕶"),
            "Disques":        ("Disques & santé",      "💽"),
            "Services":       ("Services & tâches",    "⏱"),
            "Outils réseau":  ("Outils réseau",        "🛰"),
            "Maison":         ("Maison connectée",     "🏠"),
            "Magasin":        ("Magasin",              "🛍"),
        }
        self._lang_pages = lang_pages
        self._nav_groups = list(self.NAV_GROUPS)
        self._load_plugins()                      # pages ajoutées par les plugins
        self._nav_order = list(self._lang_pages.keys())
        self._build_nav(nav_scroll)
        self._apply_ui_mode()

        self.bind("<Control-s>", lambda e: self._save_log())
        self.bind("<Control-l>", lambda e: self._clear())
        self.bind("<Control-c>", lambda e: self.do_stop_ping())
        self.bind("<Escape>",    lambda e: self._close_about_if_open())

        start_page = self.settings.get("startup_page", "Accueil")
        self._show(start_page if start_page in self._pages else "Accueil")

        if not self.settings.get("welcome_seen", False):
            self.after(600, self._show_welcome)

    def _show_welcome(self):
        """Écran de bienvenue au 1er lancement : présentation + choix du mode."""
        try:
            win = ctk.CTkToplevel(self)
        except Exception:
            return
        self._welcome_win = win
        win.title("Bienvenue sur PC Tool")
        win.geometry("560x640")
        win.configure(fg_color=self.BG)
        try:
            win.transient(self)
            win.after(120, win.grab_set)
        except Exception:
            pass
        win.update_idletasks()
        try:
            x = self.winfo_rootx() + max((self.winfo_width() - 560) // 2, 0)
            y = self.winfo_rooty() + max((self.winfo_height() - 640) // 2, 0)
            win.geometry(f"+{x}+{y}")
        except Exception:
            pass

        try:
            from PIL import Image as _PILImage
            logo = ctk.CTkImage(light_image=_PILImage.open(_resource_path("logo_mark.png")),
                                dark_image=_PILImage.open(_resource_path("logo_mark.png")), size=(60, 60))
            ctk.CTkLabel(win, text="", image=logo).pack(pady=(24, 4))
        except Exception:
            ctk.CTkLabel(win, text="🖥", font=FONT_TITLE, text_color=BLUE).pack(pady=(24, 4))

        ctk.CTkLabel(win, text="Bienvenue sur PC Tool  👋",
                     font=FONT_TITLE, text_color=self.TEXT).pack()
        ctk.CTkLabel(win, text="Votre boîte à outils pour entretenir, sécuriser et piloter votre PC.",
                     font=FONT_BODY, text_color=self.MUTED,
                     wraplength=440, justify="center").pack(pady=(6, 14))

        feats = [
            ("🩺", "Vérifier la santé de votre PC avec un score clair."),
            ("🧹", "Nettoyer et libérer de l'espace disque."),
            ("🔒", "Sécuriser : antivirus, pare-feu, menaces."),
            ("🚀", "Optimiser le démarrage et les performances."),
            ("🖥", "Contrôler un autre PC à distance."),
            ("🏠", "Piloter votre maison connectée."),
        ]
        fl = ctk.CTkFrame(win, fg_color=self.CARD, corner_radius=12,
                          border_width=1, border_color=self.BORDER)
        fl.pack(fill="x", padx=28, pady=(0, 14))
        for emo, txt in feats:
            r = ctk.CTkFrame(fl, fg_color="transparent")
            r.pack(fill="x", padx=16, pady=5)
            ctk.CTkLabel(r, text=emo, font=(UI_FONT, 15), width=30).pack(side="left")
            ctk.CTkLabel(r, text=txt, font=FONT_SMALL, text_color=self.TEXT,
                         anchor="w", justify="left", wraplength=400).pack(side="left")

        ctk.CTkLabel(win, text="Choisissez votre niveau :",
                     font=FONT_HEAD, text_color=self.TEXT).pack(pady=(2, 6))
        mode_var = ctk.StringVar(value="Simple")
        ctk.CTkSegmentedButton(
            win, values=["Simple", "Expert"], variable=mode_var,
            font=FONT_SMALL, height=34, corner_radius=8,
            fg_color=self.RAISED, selected_color=BLUE, selected_hover_color=BLUE2,
            unselected_color=self.RAISED, unselected_hover_color=self.CARD,
            text_color=self.TEXT).pack()
        ctk.CTkLabel(win, text="Simple : l'essentiel, sans se perdre (conseillé pour débuter).\n"
                              "Expert : toutes les options avancées. Modifiable à tout moment.",
                     font=FONT_TINY, text_color=self.MUTED, justify="center").pack(pady=(6, 12))

        def start():
            mode = "expert" if mode_var.get() == "Expert" else "simple"
            self.settings["ui_mode"] = mode
            self.settings["welcome_seen"] = True
            try: save_settings(self.settings)
            except Exception: log_ignored()
            try: self._mode_seg.set("Expert" if mode == "expert" else "Simple")
            except Exception: log_ignored()
            self._apply_ui_mode()
            self._show("Accueil")
            try: win.grab_release()
            except Exception: pass
            win.destroy()

        ctk.CTkButton(win, text="Commencer  →", command=start,
                      fg_color=BLUE, hover_color=BLUE2, text_color="#ffffff",
                      font=(UI_FONT, 13, "bold"), corner_radius=10, height=44, width=220).pack(pady=(2, 18))
        win.protocol("WM_DELETE_WINDOW", start)

    def _close_about_if_open(self):
        if self._about_open:
            self._about_open = False
            try:
                for widget in self.winfo_children():
                    if isinstance(widget, ctk.CTkFrame) and widget.winfo_width() < 500:
                        widget.destroy()
            except Exception:
                log_ignored()

    def _show(self, name):
        if self._current:
            self._pages[self._current].pack_forget()
            self._nav_btns[self._current].configure(fg_color="transparent", text_color=self.MUTED)
            self._nav_set_active(self._current, False)
        self._pages[name].pack(fill="both", expand=True)
        self._nav_btns[name].configure(fg_color=self.RAISED, text_color=self.TEXT)
        self._nav_set_active(name, True)
        self._current = name
        self._track_recent(name)
        if name == "Historique":
            self._hist_do_refresh()
        elif name == "Magasin":
            self._store_on_show()

    def _open_page_launcher(self):
        win = ctk.CTkToplevel(self)
        win.title("⚙  Accès rapide — toutes les pages")
        win.geometry("560x520")
        win.configure(fg_color=self.BG)
        win.grab_set()

        ctk.CTkLabel(win, text="⚙  Accès rapide", font=FONT_TITLE, text_color=self.TEXT).pack(pady=(20,4))
        ctk.CTkLabel(win, text="Cliquez sur une page pour y aller directement.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=(0,12))

        grid_wrap = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        grid_wrap.pack(fill="both", expand=True, padx=16, pady=(0,16))
        grid_wrap.grid_columnconfigure((0,1), weight=1)

        def go(name):
            win.destroy()
            self._show(name)

        for i, name in enumerate(self._nav_order):
            label, icon = self._lang_pages.get(name, (name, "•"))
            btn = ctk.CTkButton(
                grid_wrap, text=f"  {icon}  {label}",
                command=lambda n=name: go(n),
                fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                font=FONT_BODY, anchor="w", corner_radius=8, height=44,
                border_width=1, border_color=self.BORDER)
            btn.grid(row=i//2, column=i%2, padx=6, pady=6, sticky="ew")

        win.bind("<Escape>", lambda e: win.destroy())

    def _filter_nav(self, event=None):
        filt = self._nav_search.get().strip().lower()
        for w in self._action_results_frame.winfo_children():
            w.destroy()
        self._action_results_frame.configure(height=1)
        if not filt:
            self._repack_nav(self._mode_visible())
            return
        matched_pages = set()
        for name in self._nav_order:
            label = self._lang_pages[name][0].lower()
            if filt in label or filt in name.lower():
                matched_pages.add(name)
        matched_actions = [
            (label, desc, page, cmd) for (label, desc, page, cmd) in self._action_index
            if filt in label.lower() or filt in desc.lower()
        ][:30]
        for label, desc, page, cmd in matched_actions:
            matched_pages.add(page)
        if matched_actions:
            ctk.CTkLabel(self._action_results_frame, text=f"ACTIONS ({len(matched_actions)})",
                         font=(UI_FONT, 10, "bold"), text_color=self.MUTED).pack(anchor="w", padx=16, pady=(8, 2))
            for label, desc, page, cmd in matched_actions:
                page_label = self._lang_pages.get(page, (page, ""))[0]
                ctk.CTkButton(
                    self._action_results_frame, text=f"  ▶  {label}  ·  {page_label}",
                    command=lambda p=page, c=cmd: self._run_search_action(p, c),
                    fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                    font=FONT_TINY, anchor="w", corner_radius=6, height=32, border_width=0
                ).pack(fill="x", padx=8, pady=1)
        self._repack_nav(matched_pages)

    def _run_search_action(self, page, cmd):
        self._show(page)
        if cmd:
            try:
                cmd()
            except Exception as e:
                self._log_exc("recherche action", e)

    def _track_recent(self, name):
        if not hasattr(self, "_recent_pages"):
            self._recent_pages = deque(maxlen=4)
        if name in self._recent_pages:
            self._recent_pages.remove(name)
        self._recent_pages.appendleft(name)
        self._render_recent()

    def _render_recent(self):
        try:
            for w in self._recent_frame.winfo_children():
                w.destroy()
            self._recent_frame.configure(height=1)
            recents = [n for n in self._recent_pages if n != self._current]
            if not recents:
                return
            ctk.CTkLabel(self._recent_frame, text="RÉCENTS", font=FONT_TINY,
                         text_color=self.MUTED).pack(anchor="w", pady=(0,2))
            for name in recents[:4]:
                label, icon = self._lang_pages.get(name, (name, "•"))
                ctk.CTkButton(
                    self._recent_frame, text=f"  {icon}  {label}",
                    command=lambda n=name: self._show(n),
                    fg_color="transparent", hover_color=self.RAISED,
                    text_color=self.MUTED, font=FONT_TINY,
                    anchor="w", corner_radius=6, height=28, border_width=0
                ).pack(fill="x", pady=1)
        except Exception:
            log_ignored()

    # ════════════════════════════════════════════════════════
    # PAGE  DASHBOARD
    # ════════════════════════════════════════════════════════
    def _build_page_accueil(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Accueil"] = page

        # ── Bandeau d'accueil ────────────────────────────────
        hero = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=14,
                            border_width=1, border_color=self.BORDER)
        hero.pack(fill="x", padx=16, pady=(14, 8))
        hi = ctk.CTkFrame(hero, fg_color="transparent")
        hi.pack(fill="x", padx=22, pady=18)
        ctk.CTkLabel(hi, text="Bienvenue sur PC Tool  👋",
                     font=FONT_TITLE, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(hi, text="Que voulez-vous faire aujourd'hui ? Choisissez un objectif ci-dessous — "
                              "chaque action vous guide étape par étape.",
                     font=FONT_BODY, text_color=self.MUTED,
                     wraplength=820, justify="left").pack(anchor="w", pady=(6, 0))

        # ── Grille d'objectifs ───────────────────────────────
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=12, pady=(4, 10))
        grid.grid_columnconfigure((0, 1), weight=1, uniform="acc")

        def big_card(r, c, emoji, title, desc, cmd, color):
            card = ctk.CTkFrame(grid, fg_color=self.CARD, corner_radius=14,
                                border_width=1, border_color=self.BORDER)
            card.grid(row=r, column=c, padx=8, pady=8, sticky="nsew")
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=18, pady=16)
            badge = ctk.CTkFrame(inner, fg_color=color, corner_radius=12, width=54, height=54)
            badge.pack(anchor="w")
            badge.pack_propagate(False)
            ctk.CTkLabel(badge, text=emoji, font=(UI_FONT, 24), text_color="#ffffff").pack(expand=True)
            ctk.CTkLabel(inner, text=title, font=FONT_HEAD, text_color=self.TEXT,
                         anchor="w").pack(anchor="w", pady=(12, 2))
            ctk.CTkLabel(inner, text=desc, font=FONT_SMALL, text_color=self.MUTED,
                         anchor="w", justify="left", wraplength=340).pack(anchor="w")
            ctk.CTkLabel(inner, text="Ouvrir  →", font=(UI_FONT, 12, "bold"),
                         text_color=color).pack(anchor="w", pady=(12, 0))

            def enter(_=None): card.configure(border_color=color, fg_color=self.RAISED)
            def leave(_=None): card.configure(border_color=self.BORDER, fg_color=self.CARD)
            def click(_=None):
                try: cmd()
                except Exception as e: self._log_exc("accueil", e)

            def bind_all(wdg):
                wdg.bind("<Enter>", enter); wdg.bind("<Leave>", leave); wdg.bind("<Button-1>", click)
                try: wdg.configure(cursor="hand2")
                except Exception: pass
                for ch in wdg.winfo_children():
                    bind_all(ch)
            bind_all(card)

        cards = [
            ("🩺", "Vérifier la santé", "Analyse complète de votre PC avec un score de santé clair.",
             self.do_full_diagnostic, GREEN),
            ("🧹", "Nettoyer mon PC", "Libère de l'espace disque et supprime les fichiers inutiles.",
             lambda: self._show("Nettoyage"), BLUE),
            ("🔒", "Sécuriser", "Antivirus, pare-feu et recherche de menaces sur le PC.",
             lambda: self._show("Sécurité"), RED),
            ("🚀", "Optimiser", "Accélère le démarrage et les performances de Windows.",
             lambda: self._show("Optimisation" if "Optimisation" in self._pages else "Performance"), PURPLE),
            ("🖥", "Contrôler un autre PC", "Prenez la main à distance sur un PC du même réseau.",
             lambda: self._show("PC Distant"), CYAN),
            ("🏠", "Maison connectée", "Pilotez vos objets connectés et votre domotique.",
             lambda: self._show("Maison"), ORANGE),
        ]
        for i, (emoji, title, desc, cmd, color) in enumerate(cards):
            big_card(i // 2, i % 2, emoji, title, desc, cmd, color)

        # ── Astuce bas de page ───────────────────────────────
        tip = ctk.CTkFrame(page, fg_color="transparent")
        tip.pack(fill="x", padx=18, pady=(2, 14))
        if is_admin():
            txt, col = "✅  Lancé en administrateur — toutes les fonctions sont disponibles.", GREEN
        else:
            txt, col = ("💡  Astuce : lancez PC Tool en administrateur (clic droit → "
                        "« Exécuter en tant qu'administrateur ») pour débloquer toutes les fonctions."), ORANGE
        ctk.CTkLabel(tip, text=txt, font=FONT_SMALL, text_color=col,
                     wraplength=820, justify="left").pack(anchor="w")

    def _build_page_dashboard(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Dashboard"] = page

        title_row = ctk.CTkFrame(page, fg_color="transparent")
        title_row.pack(fill="x", padx=14, pady=(12,6))
        ctk.CTkLabel(title_row, text="📊  Tableau de bord",
                     font=FONT_HEAD, text_color=self.TEXT).pack(side="left")
        ctk.CTkButton(title_row, text="🧮  Calculer santé",
                      command=self._calc_health_score,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=150).pack(side="right")
        ctk.CTkButton(title_row, text="🩺  Diagnostic complet",
                      command=self.do_full_diagnostic,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=180).pack(side="right", padx=(0,8))

        score_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                                  border_width=1, border_color=self.BORDER)
        score_card.pack(fill="x", padx=14, pady=6)
        si = ctk.CTkFrame(score_card, fg_color="transparent")
        si.pack(fill="x", padx=16, pady=14)
        left = ctk.CTkFrame(si, fg_color="transparent")
        left.pack(side="left", fill="y")
        ctk.CTkLabel(left, text="Score de santé du PC",
                     font=FONT_HEAD, text_color=self.MUTED).pack(anchor="w")
        self.lbl_score_big = ctk.CTkLabel(left, text="―/100",
                                           font=FONT_BIG, text_color=GREEN)
        self.lbl_score_big.pack(anchor="w")
        self.lbl_score_detail = ctk.CTkLabel(left,
            text="Cliquez sur 'Calculer santé' pour analyser.",
            font=FONT_SMALL, text_color=self.MUTED)
        self.lbl_score_detail.pack(anchor="w", pady=(4,0))
        self.score_bar = ctk.CTkProgressBar(si, height=10, corner_radius=5,
                                             progress_color=GREEN, fg_color=self.BORDER, width=200)
        self.score_bar.set(0)
        self.score_bar.pack(side="right", padx=20)

        metrics_row = ctk.CTkFrame(page, fg_color="transparent")
        metrics_row.pack(fill="x", padx=14, pady=6)
        metrics_row.grid_columnconfigure((0,1,2,3), weight=1)
        self._metric_cards  = {}
        self._canvas_graphs = {}

        for i, (key, label, icon, color) in enumerate([
            ("cpu",  "CPU",    "⚡", BLUE),
            ("ram",  "RAM",    "🧠", PURPLE),
            ("disk", "Disque", "💾", ORANGE),
            ("net",  "Réseau", "🌐", CYAN),
        ]):
            card = ctk.CTkFrame(metrics_row, fg_color=self.RAISED, corner_radius=10,
                                border_width=1, border_color=self.BORDER)
            card.grid(row=0, column=i, padx=6, pady=6, sticky="ew")
            ci = ctk.CTkFrame(card, fg_color="transparent")
            ci.pack(padx=12, pady=10, fill="x")
            ctk.CTkLabel(ci, text=f"{icon}  {label}",
                         font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w")
            val_lbl = ctk.CTkLabel(ci, text="0%", font=FONT_MED, text_color=color)
            val_lbl.pack(anchor="w")
            bg_col = "#111111" if self.settings["theme"]=="dark" else "#e0e0e0"
            canvas = tk.Canvas(ci, height=40, bg=bg_col, highlightthickness=0, bd=0)
            canvas.pack(fill="x", pady=(4,0))
            self._canvas_graphs[key] = (canvas, color, bg_col)
            bar = ctk.CTkProgressBar(ci, height=5, corner_radius=2,
                                     progress_color=color, fg_color=self.BORDER)
            bar.set(0)
            bar.pack(fill="x", pady=(4,0))
            self._metric_cards[key] = (val_lbl, bar)

        ctk.CTkLabel(page, text="⚡  Actions rapides",
                     font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w", padx=14, pady=(10,4))
        act_grid = ctk.CTkFrame(page, fg_color="transparent")
        act_grid.pack(fill="x", padx=14, pady=4)
        act_grid.grid_columnconfigure((0,1,2,3), weight=1)
        for i, (txt, sub, fn, col) in enumerate([
            ("🧹  Nettoyage rapide",  "Temp + Corbeille + DNS",   self.do_quick_clean,  GREEN2),
            ("🔧  Réparer tout",      "SFC + DISM + nettoyage",   self.do_repair_all,   BLUE2),
            ("🔒  Scan virus",        "Windows Defender complet", self.do_scan_virus,   PURPLE),
            ("📊  Infos système",     "CPU + RAM + Disques",      self.do_infos_all,    ORANGE),
        ]):
            f = ctk.CTkFrame(act_grid, fg_color=self.RAISED, corner_radius=10,
                             border_width=1, border_color=self.BORDER)
            f.grid(row=0, column=i, padx=6, pady=6, sticky="ew")
            fi = ctk.CTkFrame(f, fg_color="transparent")
            fi.pack(padx=12, pady=12, fill="x")
            ctk.CTkLabel(fi, text=txt, font=FONT_BODY, text_color=self.TEXT).pack(anchor="w")
            ctk.CTkLabel(fi, text=sub, font=FONT_TINY, text_color=self.MUTED).pack(anchor="w", pady=(2,6))
            ctk.CTkButton(fi, text="▶", command=fn,
                          fg_color=col, hover_color=BLUE2, text_color=self.TEXT,
                          font=FONT_SMALL, corner_radius=6, height=28, width=40).pack(anchor="w")

        alert_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                                  border_width=1, border_color=self.BORDER)
        alert_card.pack(fill="x", padx=14, pady=6)
        ai = ctk.CTkFrame(alert_card, fg_color="transparent")
        ai.pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(ai, text="🔔  Alertes système",
                     font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w")
        self.alert_box = ctk.CTkTextbox(ai, height=80, fg_color=self.BG,
                                         text_color=GREEN, font=FONT_MONO,
                                         border_width=0, corner_radius=6)
        self.alert_box.pack(fill="x", pady=(6,0))
        self.alert_box.insert("end", "  ✅  Aucune alerte — PC en bonne santé\n")

        ctk.CTkLabel(page,
            text="  ⌨️  Raccourcis : Ctrl+S sauvegarder log  •  Ctrl+L effacer  •  Echap fermer panneau",
            font=FONT_TINY, text_color=self.MUTED).pack(anchor="w", padx=14, pady=(4,8))

    # ════════════════════════════════════════════════════════
    # PAGES RESTANTES
    # ════════════════════════════════════════════════════════
    def _build_page_systeme(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Système"] = page
        self._mk_section_title(page, "🖥  Informations système")
        grid = ctk.CTkFrame(page, fg_color="transparent")
        grid.pack(fill="x", padx=14)
        grid.grid_columnconfigure((0,1), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Infos CPU & mémoire",    "Processeur, RAM totale/utilisée, cœurs.",       self.do_infos_cpu),
            ("Infos GPU",              "Carte graphique, VRAM et pilote vidéo.",         self.do_infos_gpu),
            ("Processus actifs",       "Top 15 processus les plus gourmands.",           self.do_procs),
            ("Batterie / Laptop",      "Charge, statut et temps restant.",              self.do_battery),
            ("Températures",           "Température CPU et composants.",                 self.do_temps),
            ("Infos disque (SSD/HDD)", "Espace + type pour chaque partition.",           self.do_disque),
            ("Uptime du PC",           "Depuis combien de temps le PC est allumé.",      self.do_uptime),
            ("Pilotes installés",      "Liste des pilotes avec version et date.",        self.do_drivers),
            ("Démarrage Windows",      "Programmes lancés automatiquement.",             self.do_startup),
            ("Version Windows",        "Version exacte et numéro de build.",            self.do_winver),
        ]):
            self._mk_btn_run(grid, t, d, fn).grid(row=i//2, column=i%2, padx=8, pady=8, sticky="ew")

    def _build_page_nettoyage(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Nettoyage"] = page
        self._mk_section_title(page, "🧹  Nettoyage & maintenance")
        repair_card = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=12, border_width=1, border_color=BLUE)
        repair_card.pack(fill="x", padx=14, pady=(0,10))
        ri = ctk.CTkFrame(repair_card, fg_color="transparent"); ri.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(ri, text="🔧  Réparation & nettoyage automatique complet", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(ri, text="Temp → Corbeille → DNS → SFC → DISM  —  tout en un clic.", font=FONT_SMALL, text_color=self.MUTED, wraplength=700).pack(anchor="w", pady=(4,8))
        pr = ctk.CTkFrame(ri, fg_color="transparent"); pr.pack(fill="x")
        self.repair_progress = ctk.CTkProgressBar(pr, height=8, corner_radius=4, progress_color=BLUE, fg_color=self.BORDER)
        self.repair_progress.set(0); self.repair_progress.pack(side="left", fill="x", expand=True, padx=(0,12))
        self.repair_label = ctk.CTkLabel(pr, text="Prêt", font=FONT_SMALL, text_color=self.MUTED, width=160); self.repair_label.pack(side="left")
        ctk.CTkButton(ri, text="▶  Tout réparer maintenant", command=self.do_repair_all,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_BODY, corner_radius=10, height=40, width=240).pack(anchor="w", pady=(10,0))
        grid = ctk.CTkFrame(page, fg_color="transparent"); grid.pack(fill="x", padx=14); grid.grid_columnconfigure((0,1), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Vider les fichiers temporaires",        "Supprime les fichiers inutiles dans Temp.",         self.do_clean_temp),
            ("Analyser les gros fichiers (top 20)",   "Trouve les fichiers les plus volumineux sur C:",    self.do_big_files),
            ("Mettre à jour les applications",        "winget upgrade — tous les logiciels.",              self.do_winget),
            ("Vider le cache DNS",                    "Résout les problèmes de connexion internet.",       self.do_flush_dns),
            ("Vider la corbeille",                    "Supprime définitivement les fichiers en attente.",  self.do_recycle),
            ("Supprimer anciens points restauration", "Garde uniquement le dernier point.",                self.do_clean_restore),
            ("Créer un point de restauration",        "Sauvegarde l'état du système avant modifications.", self.do_create_restore_point),
            ("Vérifier le disque C:",                 "Détecte et corrige les erreurs sur le disque.",     self.do_chkdsk),
            ("Nettoyage disque Windows",              "Outil intégré de nettoyage Windows.",               self.do_cleanmgr),
            ("Détecteur de doublons",                 "Trouve les fichiers en double dans un dossier.",    self.do_find_duplicates),
        ]):
            self._mk_btn_run(grid, t, d, fn).grid(row=i//2, column=i%2, padx=8, pady=8, sticky="ew")

    # ════════════════════════════════════════════════════════
    # PAGE  PERFORMANCE  (NOUVEAU)
    # ════════════════════════════════════════════════════════
    def _build_page_performance(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Performance"] = page
        self._mk_section_title(page, "🚀  Performance & fluidité")

        # ── Nettoyeur RAM ──────────────────────────────────
        ram_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                                border_width=1, border_color=PURPLE)
        ram_card.pack(fill="x", padx=14, pady=(0,10))
        ri = ctk.CTkFrame(ram_card, fg_color="transparent"); ri.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(ri, text="🧠  Nettoyeur de RAM", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(ri, text="Libère la mémoire inutilisée par les processus (working set) sans rien fermer.",
                     font=FONT_SMALL, text_color=self.MUTED, wraplength=750).pack(anchor="w", pady=(4,8))
        row = ctk.CTkFrame(ri, fg_color="transparent"); row.pack(fill="x")
        self._ram_before_lbl = ctk.CTkLabel(row, text="RAM utilisée : —", font=FONT_SMALL, text_color=self.MUTED)
        self._ram_before_lbl.pack(side="left", padx=(0,16))
        ctk.CTkButton(row, text="🧹  Nettoyer la RAM maintenant", command=self.do_ram_clean,
                      fg_color=PURPLE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=40, width=260).pack(side="left")

        # ── Pagefile ────────────────────────────────────────
        pf_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                               border_width=1, border_color=self.BORDER)
        pf_card.pack(fill="x", padx=14, pady=(0,10))
        pi = ctk.CTkFrame(pf_card, fg_color="transparent"); pi.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(pi, text="💽  Fichier d'échange (pagefile)", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        self._pagefile_lbl = ctk.CTkLabel(pi, text="Chargement…", font=FONT_SMALL, text_color=self.MUTED)
        self._pagefile_lbl.pack(anchor="w", pady=(4,8))
        row2 = ctk.CTkFrame(pi, fg_color="transparent"); row2.pack(fill="x")
        ctk.CTkButton(row2, text="🔄  Actualiser", command=self._refresh_pagefile_info,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=32, width=120, border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,8))
        ctk.CTkButton(row2, text="⚙  Ouvrir les réglages avancés Windows", command=self.do_open_pagefile_settings,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=32, width=280).pack(side="left")
        self.after(200, self._refresh_pagefile_info)

        # ── Priorité de processus ───────────────────────────
        self._mk_section_title(page, "⚡  Priorité des processus")
        prio_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                                 border_width=1, border_color=self.BORDER)
        prio_card.pack(fill="x", padx=14, pady=(0,10))
        pri = ctk.CTkFrame(prio_card, fg_color="transparent"); pri.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(pri, text="Booste une appli ou un jeu en augmentant sa priorité CPU.",
                     font=FONT_SMALL, text_color=self.MUTED, wraplength=750).pack(anchor="w", pady=(0,8))
        row3 = ctk.CTkFrame(pri, fg_color="transparent"); row3.pack(fill="x")
        ctk.CTkLabel(row3, text="Processus :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,8))
        self._prio_entry = ctk.CTkEntry(row3, placeholder_text="ex: fortnite.exe ou chrome.exe",
                                        fg_color=self.SURFACE, text_color=self.TEXT,
                                        border_color=self.BORDER, font=FONT_SMALL, width=220)
        self._prio_entry.pack(side="left", padx=(0,6))
        ctk.CTkButton(row3, text="🎮  Chercher un jeu en cours", command=self._open_game_picker,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=32, width=200,
                      border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,10))
        ctk.CTkLabel(row3, text="Priorité :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,8))
        self._prio_menu = ctk.CTkOptionMenu(row3, values=list(PROCESS_PRIORITIES.keys()),
                                            fg_color=self.RAISED, button_color=self.CARD,
                                            dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                                            font=FONT_SMALL, width=170)
        self._prio_menu.set("Haute"); self._prio_menu.pack(side="left", padx=(0,10))
        ctk.CTkButton(row3, text="▶  Appliquer", command=self.do_set_process_priority,
                      fg_color=ORANGE, hover_color=RED2, text_color="#000000",
                      font=FONT_SMALL, corner_radius=8, height=32, width=110).pack(side="left")

        prio_hint = ctk.CTkFrame(page, fg_color="#1a2333", corner_radius=8)
        prio_hint.pack(fill="x", padx=14, pady=(0,10))
        ctk.CTkLabel(prio_hint,
            text="  ℹ️  Astuce : mets « Haute » sur ton jeu/appli lourde juste après son lancement. "
                 "Évite de toucher aux processus système.",
            font=FONT_TINY, text_color="#8aa6d6", wraplength=950).pack(padx=12, pady=8)

        # ── Mode Jeu ─────────────────────────────────────────
        self._mk_section_title(page, "🎮  Mode Jeu")
        gm_card = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=12,
                               border_width=1, border_color=GREEN2)
        gm_card.pack(fill="x", padx=14, pady=(0,14))
        gi = ctk.CTkFrame(gm_card, fg_color="transparent"); gi.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(gi, text="🎮  Mode Jeu — plus de fluidité pendant une session",
                     font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(gi, text="Passe en plan d'alimentation Performances élevées et met en pause "
                     "l'indexation Windows (SysMain, Recherche). Tout est restauré à la désactivation.",
                     font=FONT_SMALL, text_color=self.MUTED, wraplength=750).pack(anchor="w", pady=(4,10))
        self._game_mode_status = ctk.CTkLabel(gi, text="● Désactivé", font=(UI_FONT,13,"bold"), text_color=self.MUTED)
        self._game_mode_status.pack(anchor="w", pady=(0,8))
        self._game_mode_btn = ctk.CTkButton(gi, text="▶  Activer le Mode Jeu",
                                            command=self.do_toggle_game_mode,
                                            fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                                            font=FONT_BODY, corner_radius=10, height=42, width=240)
        self._game_mode_btn.pack(anchor="w")

    # ════════════════════════════════════════════════════════
    # PAGE  PILOTES  (NOUVEAU)
    # ════════════════════════════════════════════════════════
    def _build_page_pilotes(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Pilotes"] = page
        self._mk_section_title(page, "🧩  Gestion des pilotes")

        info = ctk.CTkFrame(page, fg_color="#1a2333", corner_radius=8)
        info.pack(fill="x", padx=14, pady=(0,10))
        ctk.CTkLabel(info,
            text="  ℹ️  Windows ne fournit pas d'API fiable pour détecter automatiquement les nouvelles "
                 "versions de pilotes disponibles. Ce module liste vos pilotes installés (avec leur date) "
                 "et vous redirige vers Windows Update ou le Gestionnaire de périphériques pour les mettre à jour.",
            font=FONT_SMALL, text_color="#8aa6d6", wraplength=950, justify="left").pack(padx=12, pady=8)

        card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                            border_width=1, border_color=BLUE)
        card.pack(fill="x", padx=14, pady=(0,10))
        ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(ci, text="🔎  Vérifier les pilotes", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(ci, text="Scanne les pilotes installés et repère ceux qui datent (potentiellement obsolètes).",
                     font=FONT_SMALL, text_color=self.MUTED, wraplength=750).pack(anchor="w", pady=(4,10))

        btn_row = ctk.CTkFrame(ci, fg_color="transparent"); btn_row.pack(fill="x")
        ctk.CTkButton(btn_row, text="🔄  Scanner les pilotes installés", command=self.do_scan_drivers,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=40, width=260).pack(side="left", padx=(0,10))
        ctk.CTkButton(btn_row, text="🪟  Windows Update (pilotes)", command=self.do_open_driver_updates,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=10, height=40, width=230).pack(side="left", padx=(0,10))
        ctk.CTkButton(btn_row, text="🖥  Gestionnaire de périphériques", command=lambda: self._open("devmgmt.msc","Périphériques"),
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=10, height=40, width=250,
                      border_width=1, border_color=self.BORDER).pack(side="left")

        filt_row = ctk.CTkFrame(page, fg_color="transparent"); filt_row.pack(fill="x", padx=14, pady=(0,4))
        self._drivers_status_lbl = ctk.CTkLabel(filt_row, text="Cliquez sur « Scanner » pour lister vos pilotes.",
                                                font=FONT_SMALL, text_color=self.MUTED)
        self._drivers_status_lbl.pack(side="left")
        ctk.CTkLabel(filt_row, text="Filtrer :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(20,8))
        self._drivers_filter = ctk.CTkEntry(filt_row, placeholder_text="Nom, fournisseur, classe…",
                                            fg_color=self.RAISED, text_color=self.TEXT,
                                            border_color=self.BORDER, font=FONT_SMALL, width=240)
        self._drivers_filter.pack(side="left")
        self._drivers_filter.bind("<KeyRelease>", lambda _: self._render_drivers())

        dh = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); dh.pack(fill="x", padx=14, pady=(6,0))
        dhi = ctk.CTkFrame(dh, fg_color="transparent"); dhi.pack(fill="x", padx=8, pady=6)
        for txt, w in [("Périphérique",280),("Fournisseur",160),("Version",110),("Date",100),("Classe",140)]:
            ctk.CTkLabel(dhi, text=txt, font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=w, anchor="w").pack(side="left", padx=4)

        self._drivers_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG, height=380)
        self._drivers_scroll.pack(fill="both", expand=True, padx=14, pady=(0,14))
        self._driver_list = []
        ctk.CTkLabel(self._drivers_scroll, text="Aucune donnée — lancez un scan.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)

    def do_open_driver_updates(self):
        try:
            subprocess.Popen("start ms-settings:windowsupdate-optionalupdates", shell=True)
            self._log("▶  Ouverture de Windows Update — section mises à jour de pilotes.\n")
        except Exception as e:
            self._log_exc("open_driver_updates", e)

    def do_scan_drivers(self):
        try:
            self._drivers_status_lbl.configure(text="⏳  Scan en cours…", text_color=ORANGE)
            for w in self._drivers_scroll.winfo_children(): w.destroy()
        except Exception: log_ignored()
        self._log("▶  Scan des pilotes installés…")

        def task():
            try:
                ps = ("Get-CimInstance Win32_PnPSignedDriver | "
                      "Where-Object { $_.DeviceName } | "
                      "Select-Object DeviceName,DriverVersion,DriverDate,Manufacturer,DeviceClass | "
                      "ConvertTo-Json -Compress")
                out = self._ps_run(ps, timeout=40).strip()
                drivers = []
                if out.startswith("[") or out.startswith("{"):
                    raw = json.loads(out)
                    if isinstance(raw, dict): raw = [raw]
                    for item in raw:
                        name = (item.get("DeviceName") or "").strip()
                        if not name: continue
                        ver  = (item.get("DriverVersion") or "?").strip()
                        date_raw = item.get("DriverDate") or ""
                        date_str = "?"
                        try:
                            if isinstance(date_raw, str) and "Date(" in date_raw:
                                ms = int(date_raw.split("(")[1].split(")")[0].split("+")[0].split("-")[0])
                                date_str = datetime.fromtimestamp(ms/1000).strftime("%d/%m/%Y")
                        except Exception:
                            log_ignored()
                        manuf = (item.get("Manufacturer") or "?").strip()
                        cls   = (item.get("DeviceClass") or "?").strip()
                        drivers.append((name, manuf, ver, date_str, cls))
                drivers.sort(key=lambda d: d[0].lower())
                self._driver_list = drivers
                self.after(0, self._render_drivers)
                self._log(f"   ✔  {len(drivers)} pilote(s) trouvé(s)\n")
            except Exception as e:
                self._log_exc("scan_drivers", e)
                self.after(0, lambda: self._drivers_status_lbl.configure(
                    text="✖  Erreur pendant le scan.", text_color=RED))
        threading.Thread(target=task, daemon=True).start()

    def _render_drivers(self):
        try:
            filt = self._drivers_filter.get().strip().lower()
        except Exception:
            filt = ""
        for w in self._drivers_scroll.winfo_children(): w.destroy()
        old_cutoff = datetime.now() - timedelta(days=730)
        shown = 0
        old_count = 0
        for name, manuf, ver, date_str, cls in self._driver_list:
            hay = f"{name} {manuf} {cls}".lower()
            if filt and filt not in hay:
                continue
            is_old = False
            try:
                d = datetime.strptime(date_str, "%d/%m/%Y")
                is_old = d < old_cutoff
            except Exception:
                log_ignored()
            if is_old: old_count += 1
            row = ctk.CTkFrame(self._drivers_scroll,
                               fg_color="#2d2310" if is_old else (self.RAISED if shown%2==0 else self.CARD),
                               corner_radius=4)
            row.pack(fill="x", pady=1)
            ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=8, pady=4)
            disp_name = ("⚠ " if is_old else "") + name[:40]
            ctk.CTkLabel(ri, text=disp_name, font=FONT_SMALL,
                         text_color=ORANGE if is_old else self.TEXT, width=280, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(ri, text=manuf[:22], font=FONT_TINY, text_color=self.MUTED, width=160, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(ri, text=ver[:16], font=FONT_TINY, text_color=self.MUTED, width=110, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(ri, text=date_str, font=FONT_TINY,
                         text_color=ORANGE if is_old else self.MUTED, width=100, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(ri, text=cls[:20], font=FONT_TINY, text_color=self.MUTED, width=140, anchor="w").pack(side="left", padx=4)
            shown += 1
        if not self._driver_list:
            ctk.CTkLabel(self._drivers_scroll, text="Aucune donnée — lancez un scan.",
                         font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
            return
        if shown == 0:
            ctk.CTkLabel(self._drivers_scroll, text="Aucun résultat pour ce filtre.",
                         font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
        self._drivers_status_lbl.configure(
            text=f"{shown} pilote(s) affiché(s)  •  ⚠ {old_count} potentiellement ancien(s) (>2 ans)",
            text_color=ORANGE if old_count else GREEN)

    def _build_page_securite(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Sécurité"] = page
        self._mk_section_title(page, "🔒  Sécurité")

        audit_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=1, border_color=GREEN2)
        audit_card.pack(fill="x", padx=14, pady=(0,10))
        ai = ctk.CTkFrame(audit_card, fg_color="transparent"); ai.pack(padx=16, pady=14, fill="x")
        top = ctk.CTkFrame(ai, fg_color="transparent"); top.pack(fill="x")
        left = ctk.CTkFrame(top, fg_color="transparent"); left.pack(side="left", fill="y")
        ctk.CTkLabel(left, text="🛡  Audit de sécurité", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(left, text="Analyse pare-feu, antivirus, comptes, ports, mises à jour…",
                     font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,0))
        self._audit_score_lbl = ctk.CTkLabel(top, text="—/100", font=FONT_BIG, text_color=self.MUTED)
        self._audit_score_lbl.pack(side="right", padx=10)
        self._audit_bar = ctk.CTkProgressBar(ai, height=8, corner_radius=4, progress_color=GREEN, fg_color=self.BORDER)
        self._audit_bar.set(0); self._audit_bar.pack(fill="x", pady=(10,8))
        ctk.CTkButton(ai, text="▶  Lancer l'audit de sécurité", command=self.do_security_audit,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=42, width=260).pack(anchor="w")
        self._audit_results = ctk.CTkFrame(ai, fg_color="transparent")
        self._audit_results.pack(fill="x", pady=(10,0))

        bloat_card = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=12, border_width=1, border_color=ORANGE)
        bloat_card.pack(fill="x", padx=14, pady=(0,10))
        bi = ctk.CTkFrame(bloat_card, fg_color="transparent"); bi.pack(padx=16, pady=14, fill="x")
        ctk.CTkLabel(bi, text="🕵️  Détection de logiciels suspects / bloatware", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(bi, text="Signale adwares, toolbars et optimiseurs douteux.", font=FONT_SMALL, text_color=self.MUTED, wraplength=700).pack(anchor="w", pady=(4,8))
        ctk.CTkButton(bi, text="🔍  Scanner maintenant", command=self.do_detect_bloatware,
                      fg_color=ORANGE, hover_color="#e65100", text_color=self.TEXT, font=FONT_BODY, corner_radius=10, height=40, width=200).pack(anchor="w")
        grid = ctk.CTkFrame(page, fg_color="transparent"); grid.pack(fill="x", padx=14); grid.grid_columnconfigure((0,1), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Scan antivirus complet",        "Analyse complète avec Windows Defender.",        self.do_scan_virus),
            ("Mise à jour des définitions",   "Met à jour la base de données virus.",           self.do_update_defender),
            ("Générer un mot de passe fort",  "20 caractères, copié dans le presse-papiers.",  self.do_gen_pwd),
            ("Ports ouverts inhabituels",     "Détecte les ports en écoute hors standards.",   self.do_ports_suspects),
            ("WiFi enregistrés",              "⚠ Affiche les réseaux et mots de passe.",       self.do_wifi_saved),
            ("Comptes administrateurs",       "Liste les comptes avec droits admin.",          self.do_admin_accounts),
            ("Connexions réseau actives",     "Tous les programmes connectés à internet.",     self.do_netstat),
            ("Pare-feu Windows",             "Ouvre les paramètres du pare-feu.",             self.do_firewall),
        ]):
            self._mk_btn_run(grid, t, d, fn).grid(row=i//2, column=i%2, padx=8, pady=8, sticky="ew")

    def _build_page_reseau(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Réseau"] = page
        self._mk_section_title(page, "🌐  Réseau & connexions")
        g1 = ctk.CTkFrame(page, fg_color="transparent"); g1.pack(fill="x", padx=14); g1.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("IP locale & publique",   "Votre IP box et IP internet.",               self.do_ip_info),
            ("Config réseau complète", "Détails toutes les cartes (ipconfig /all).", lambda: self._run("ipconfig /all","Config réseau")),
            ("DNS configurés",         "Serveurs DNS actifs sur toutes les cartes.", self.do_dns_info),
        ]):
            self._mk_btn_run(g1, t, d, fn).grid(row=0, column=i, padx=8, pady=8, sticky="ew")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        ping_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        ping_card.pack(fill="x", padx=14, pady=6)
        pi = ctk.CTkFrame(ping_card, fg_color="transparent"); pi.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(pi, text="Ping personnalisé", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        pr2 = ctk.CTkFrame(pi, fg_color="transparent"); pr2.pack(fill="x", pady=(6,0))
        self.ping_entry = ctk.CTkEntry(pr2, placeholder_text="ex: google.com ou 192.168.1.1",
                                       fg_color=self.SURFACE, text_color=self.TEXT,
                                       border_color=self.BORDER, font=FONT_SMALL, width=280)
        self.ping_entry.pack(side="left", padx=(0,10))
        ctk.CTkButton(pr2, text="▶  Lancer", command=self.do_ping_custom,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=120).pack(side="left", padx=(0,6))
        ctk.CTkButton(pr2, text="⏹  Stop  [Ctrl+C]", command=self.do_stop_ping,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=140).pack(side="left")
        g2 = ctk.CTkFrame(page, fg_color="transparent"); g2.pack(fill="x", padx=14); g2.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Ping Google",        "5 pings vers 8.8.8.8.",              lambda: self._run("ping -n 5 8.8.8.8","Ping Google")),
            ("Traceroute Google",  "Chemin des paquets jusqu'à Google.", lambda: self._run("tracert -d google.com","Traceroute")),
            ("Benchmark DNS",      "Temps de réponse de 4 serveurs DNS.", self.do_dns_benchmark),
        ]):
            self._mk_btn_run(g2, t, d, fn).grid(row=0, column=i, padx=8, pady=8, sticky="ew")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        g3 = ctk.CTkFrame(page, fg_color="transparent"); g3.pack(fill="x", padx=14); g3.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Appareils réseau local", "Scanne et liste tous les appareils.", self.do_scan_local),
            ("Partages réseau",        "Dossiers et imprimantes partagés.",   lambda: self._run("net view","Partages")),
            ("Table ARP",              "IP ↔ adresse MAC des appareils.",     lambda: self._run("arp -a","Table ARP")),
        ]):
            self._mk_btn_run(g3, t, d, fn).grid(row=0, column=i, padx=8, pady=8, sticky="ew")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        dns_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        dns_card.pack(fill="x", padx=14, pady=6)
        di = ctk.CTkFrame(dns_card, fg_color="transparent"); di.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(di, text="⚡  Changer le DNS rapidement", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        dr = ctk.CTkFrame(di, fg_color="transparent"); dr.pack(fill="x", pady=(8,0))
        for lbl, p, s in [("☁️  Cloudflare (1.1.1.1)","1.1.1.1","1.0.0.1"),("🔵  Google (8.8.8.8)","8.8.8.8","8.8.4.4"),("🛡  OpenDNS","208.67.222.222","208.67.220.220")]:
            ctk.CTkButton(dr, text=lbl, command=lambda p=p, s=s: self.do_set_dns(p,s),
                          fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                          font=FONT_SMALL, corner_radius=8, height=34, border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,10))

        self._mk_section_title(page, "📡  Surveillance en temps réel")
        live_row = ctk.CTkFrame(page, fg_color="transparent"); live_row.pack(fill="x", padx=14)
        live_row.grid_columnconfigure((0,1), weight=1)
        lc = ctk.CTkFrame(live_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=CYAN)
        lc.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        lci = ctk.CTkFrame(lc, fg_color="transparent"); lci.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(lci, text="📡  Connexions actives", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(lci, text="Liste toutes les connexions TCP établies.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ctk.CTkButton(lci, text="▶  Voir connexions", command=self.do_live_connections,
                      fg_color=CYAN, hover_color=BLUE, text_color="#000000",
                      font=FONT_SMALL, corner_radius=8, height=34, width=160).pack(anchor="w")

        bw = ctk.CTkFrame(live_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=PURPLE)
        bw.grid(row=0, column=1, padx=8, pady=8, sticky="ew")
        bwi = ctk.CTkFrame(bw, fg_color="transparent"); bwi.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(bwi, text="📶  Bande passante (10s)", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(bwi, text="Mesure upload/download toutes les secondes.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ctk.CTkButton(bwi, text="▶  Mesurer", command=self.do_bandwidth_monitor,
                      fg_color=PURPLE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=34, width=140).pack(anchor="w")

    def _build_page_outils(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Outils Windows"] = page
        self._mk_section_title(page, "🔧  Outils & raccourcis Windows")
        util_row = ctk.CTkFrame(page, fg_color="transparent"); util_row.pack(fill="x", padx=14); util_row.grid_columnconfigure((0,1), weight=1)
        cap = ctk.CTkFrame(util_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        cap.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        cap_i = ctk.CTkFrame(cap, fg_color="transparent"); cap_i.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(cap_i, text="📸  Capture d'écran", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(cap_i, text="Sauvegarde horodatée sur le Bureau.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,6))
        ctk.CTkButton(cap_i, text="▶  Capturer", command=self.do_screenshot, fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=30, width=120).pack(anchor="w")
        hash_c = ctk.CTkFrame(util_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        hash_c.grid(row=0, column=1, padx=8, pady=8, sticky="ew")
        hash_i = ctk.CTkFrame(hash_c, fg_color="transparent"); hash_i.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(hash_i, text="🔑  Hash SHA-256", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(hash_i, text="Vérifie l'intégrité d'un fichier téléchargé.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,6))
        hr2 = ctk.CTkFrame(hash_i, fg_color="transparent"); hr2.pack(fill="x")
        self.hash_entry = ctk.CTkEntry(hr2, placeholder_text="C:\\chemin\\fichier.exe", fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL)
        self.hash_entry.pack(side="left", fill="x", expand=True, padx=(0,8))
        ctk.CTkButton(hr2, text="▶", command=self.do_hash_from_entry, fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=30, width=40).pack(side="left")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        ctk.CTkLabel(page, text="  🩺  Diagnostic & réparation", font=FONT_BODY, text_color=self.MUTED).pack(anchor="w", padx=14)
        og1 = ctk.CTkFrame(page, fg_color="transparent"); og1.pack(fill="x", padx=14); og1.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Diagnostic RAM","Teste la RAM (redémarrage).",lambda: self._open("mdsched.exe","RAM")),
            ("Réparer SFC","Répare les fichiers corrompus.",lambda: self._run("sfc /scannow","SFC")),
            ("Réparation DISM","Répare l'image Windows en profondeur.",lambda: self._run("DISM /Online /Cleanup-Image /RestoreHealth","DISM")),
            ("Antivirus MRT","Outil anti-malware Microsoft.",lambda: self._open("MRT","MRT")),
            ("Infos système","Résumé complet matériel et logiciels.",lambda: self._open("msinfo32","msinfo32")),
            ("Moniteur fiabilité","Historique pannes et plantages.",lambda: self._open("perfmon /rel","Fiabilité")),
        ]):
            self._mk_btn_open(og1, t, d, fn).grid(row=i//3, column=i%3, padx=8, pady=8, sticky="ew")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        ctk.CTkLabel(page, text="  ⚙️  Configuration système", font=FONT_BODY, text_color=self.MUTED).pack(anchor="w", padx=14)
        og2 = ctk.CTkFrame(page, fg_color="transparent"); og2.pack(fill="x", padx=14); og2.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Propriétés système","Paramètres avancés, variables.",lambda: self._open("sysdm.cpl","Propriétés")),
            ("Config démarrage","Programmes au démarrage.",lambda: self._open("msconfig","msconfig")),
            ("Alimentation","Plans d'énergie Windows.",lambda: self._open("powercfg.cpl","Alimentation")),
            ("Options Internet","Proxy, sécurité, connexions.",lambda: self._open("inetcpl.cpl","Internet")),
            ("Éditeur registre","Paramètres internes (prudence !).",lambda: self._open("regedit","Regedit")),
            ("Variables d'env.","PATH, TEMP, USERPROFILE…",lambda: self._open("rundll32 sysdm.cpl,EditEnvironmentVariables","Env")),
        ]):
            self._mk_btn_open(og2, t, d, fn).grid(row=i//3, column=i%3, padx=8, pady=8, sticky="ew")
        ctk.CTkFrame(page, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=8)
        ctk.CTkLabel(page, text="  📂  Gestionnaires", font=FONT_BODY, text_color=self.MUTED).pack(anchor="w", padx=14)
        og3 = ctk.CTkFrame(page, fg_color="transparent"); og3.pack(fill="x", padx=14); og3.grid_columnconfigure((0,1,2), weight=1)
        for i, (t, d, fn) in enumerate([
            ("Périphériques","Pilotes et matériels.",lambda: self._open("devmgmt.msc","Périphériques")),
            ("Gestion disques","Partitions et formats.",lambda: self._open("diskmgmt.msc","Disques")),
            ("Services","Services en arrière-plan.",lambda: self._open("services.msc","Services")),
            ("Planificateur","Tâches automatiques.",lambda: self._open("taskschd.msc","Planificateur")),
            ("Applications","Toutes les apps installées.",lambda: self._open("shell:appsfolder","Apps")),
            ("Désinstaller","Supprimer des logiciels.",lambda: self._open("appwiz.cpl","Désinstaller")),
        ]):
            self._mk_btn_open(og3, t, d, fn).grid(row=i//3, column=i%3, padx=8, pady=8, sticky="ew")

        self._mk_section_title(page, "🏆  Benchmark")
        bench_row = ctk.CTkFrame(page, fg_color="transparent"); bench_row.pack(fill="x", padx=14)
        bench_row.grid_columnconfigure((0,1), weight=1)
        bc = ctk.CTkFrame(bench_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=BLUE2)
        bc.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        bci = ctk.CTkFrame(bc, fg_color="transparent"); bci.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(bci, text="🏆  Benchmark CPU / RAM / Disque", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(bci, text="Calcul de score de performance (60s max).", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ctk.CTkButton(bci, text="▶  Lancer le benchmark", command=self.do_benchmark,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=8, height=38, width=200).pack(anchor="w")

        ac = ctk.CTkFrame(bench_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=GREEN2)
        ac.grid(row=0, column=1, padx=8, pady=8, sticky="ew")
        aci = ctk.CTkFrame(ac, fg_color="transparent"); aci.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(aci, text="🚀  Démarrage automatique", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(aci, text="Lance PC Tool au démarrage de Windows.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ab = ctk.CTkFrame(aci, fg_color="transparent"); ab.pack(anchor="w")
        ctk.CTkButton(ab, text="✅  Activer", command=self.do_autostart_enable,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=32, width=120).pack(side="left", padx=(0,8))
        ctk.CTkButton(ab, text="✖  Désactiver", command=self.do_autostart_disable,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=32, width=120).pack(side="left", padx=(0,8))
        ctk.CTkButton(ab, text="?  Vérifier", command=self.do_autostart_check,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                      font=FONT_SMALL, corner_radius=8, height=32, width=100,
                      border_width=1, border_color=self.BORDER).pack(side="left")

    def _build_page_desinstalleur(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Désinstalleur"] = page
        self._mk_section_title(page, "🗑  Désinstalleur en masse")
        ctrl = ctk.CTkFrame(page, fg_color="transparent"); ctrl.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkButton(ctrl, text="🔄  Charger la liste", command=self._load_installed_apps,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=32, width=160).pack(side="left", padx=(0,8))
        ctk.CTkButton(ctrl, text="🗑  Désinstaller la sélection", command=self._uninstall_selected,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=32, width=210).pack(side="left", padx=(0,8))
        self.desinst_count_lbl = ctk.CTkLabel(ctrl, text="", font=FONT_SMALL, text_color=self.MUTED); self.desinst_count_lbl.pack(side="left", padx=8)
        filt_row = ctk.CTkFrame(page, fg_color="transparent"); filt_row.pack(fill="x", padx=14, pady=(0,6))
        ctk.CTkLabel(filt_row, text="Filtrer :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,8))
        self.desinst_filter = ctk.CTkEntry(filt_row, placeholder_text="Nom du logiciel…", fg_color=self.RAISED, text_color=self.TEXT, border_color=self.BORDER, font=FONT_SMALL, width=280)
        self.desinst_filter.pack(side="left")
        self.desinst_filter.bind("<KeyRelease>", lambda _: self._filter_apps())
        dh = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); dh.pack(fill="x", padx=14, pady=(4,0))
        dhi = ctk.CTkFrame(dh, fg_color="transparent"); dhi.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(dhi, text="☑", font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=30).pack(side="left")
        ctk.CTkLabel(dhi, text="Nom", font=(UI_FONT,11,"bold"), text_color=self.MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(dhi, text="Version", font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=110).pack(side="left")
        ctk.CTkLabel(dhi, text="Éditeur", font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=150).pack(side="left")
        self.desinst_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG)
        self.desinst_scroll.pack(fill="both", expand=True, padx=14, pady=(0,6))
        self._app_list = []; self._app_vars = []
        ctk.CTkLabel(self.desinst_scroll, text="Cliquez sur 'Charger la liste' pour afficher les logiciels installés.", font=FONT_SMALL, text_color=self.MUTED).pack(pady=40)

    def _load_installed_apps(self):
        def task():
            self._log("▶  Chargement des logiciels installés…")
            try:
                proc = subprocess.Popen(
                    "PowerShell -Command \"Get-ItemProperty "
                    "HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*,"
                    "HKLM:\\Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | "
                    "Where-Object {$_.DisplayName -ne $null} | "
                    "Select-Object DisplayName,DisplayVersion,Publisher,UninstallString | "
                    "Sort-Object DisplayName | ConvertTo-Json -Compress\"",
                    shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                try:
                    out, _ = proc.communicate(timeout=30)
                    out = out.decode("utf-8", errors="replace").strip()
                except subprocess.TimeoutExpired:
                    proc.kill(); self._log("   ✖  Timeout — réessayez en administrateur\n"); return
                if out.startswith("[") or out.startswith("{"):
                    raw = json.loads(out)
                    if isinstance(raw, dict): raw = [raw]
                    apps = []
                    for item in raw:
                        n = (item.get("DisplayName") or "").strip()
                        if n: apps.append((n, (item.get("DisplayVersion") or "").strip(), (item.get("Publisher") or "").strip(), (item.get("UninstallString") or "").strip()))
                    self._app_list = apps
                    self.after(0, self._render_app_list)
                    self._log(f"   ✔  {len(apps)} logiciels trouvés\n")
                else:
                    self._log("   ✖  Impossible de lire la liste (réessayez en admin)\n")
            except Exception as e:
                self._log_exc("_load_installed_apps", e)
        threading.Thread(target=task, daemon=True).start()

    def _render_app_list(self, filter_text=""):
        for w in self.desinst_scroll.winfo_children(): w.destroy()
        self._app_vars = []; shown = 0
        for name, ver, pub, uninst in self._app_list:
            if filter_text and filter_text.lower() not in name.lower(): continue
            var = ctk.BooleanVar(value=False)
            is_bloat = any(b in name.lower() for b in BLOATWARE)
            row = ctk.CTkFrame(self.desinst_scroll, fg_color="#2d1a1a" if is_bloat else (self.RAISED if shown%2==0 else self.CARD), corner_radius=4)
            row.pack(fill="x", pady=1)
            ri4 = ctk.CTkFrame(row, fg_color="transparent"); ri4.pack(fill="x", padx=8, pady=3)
            ctk.CTkCheckBox(ri4, text="", variable=var, width=30, fg_color=BLUE, hover_color=BLUE2, border_color=self.BORDER).pack(side="left")
            ctk.CTkLabel(ri4, text=("⚠ " if is_bloat else "") + name[:44], font=FONT_SMALL, text_color=RED if is_bloat else self.TEXT, anchor="w").pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(ri4, text=ver[:16], font=FONT_TINY, text_color=self.MUTED, width=110).pack(side="left")
            ctk.CTkLabel(ri4, text=pub[:20], font=FONT_TINY, text_color=self.MUTED, width=150).pack(side="left")
            self._app_vars.append((var, name, uninst)); shown += 1
        self.desinst_count_lbl.configure(text=f"{shown} logiciel(s)  •  ⚠ rouge = suspect")

    def _filter_apps(self):
        self._render_app_list(self.desinst_filter.get().strip())

    def _uninstall_selected(self):
        selected = [(name, uninst) for var, name, uninst in self._app_vars if var.get()]
        if not selected: self._log("✖  Aucun logiciel sélectionné.\n"); return
        names = "\n".join(f"  • {n}" for n, _ in selected[:8])
        if len(selected) > 8: names += f"\n  … et {len(selected)-8} autre(s)"
        if not self._confirm(f"Désinstaller {len(selected)} logiciel(s) ?\n\n{names}\n\nCette action est irréversible."): return
        def task():
            self._log(f"▶  Désinstallation de {len(selected)} logiciel(s)…")
            for name, uninst in selected:
                self._log(f"   ▷ {name}…")
                try:
                    if uninst: subprocess.run(uninst, shell=True, timeout=120); self._log(f"   ✔  {name} désinstallé")
                    else: self._log(f"   ✖  {name} — pas de désinstalleur trouvé")
                except Exception as e: self._log_exc(f"uninstall {name}", e)
            self._log("✔  Terminé\n"); self.after(1000, self._load_installed_apps)
        threading.Thread(target=task, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PAGE  RAPPORT
    # ════════════════════════════════════════════════════════
    def _build_page_rapport(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Rapport"] = page
        self._mk_section_title(page, "📄  Générateur de rapport système")
        card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=1, border_color=BLUE)
        card.pack(fill="x", padx=14, pady=(0,10))
        ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(padx=16, pady=16, fill="x")
        ctk.CTkLabel(ci, text="Choisissez les sections à inclure :", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w", pady=(0,10))
        self._rapport_opts = {}
        og = ctk.CTkFrame(ci, fg_color="transparent"); og.pack(fill="x"); og.grid_columnconfigure((0,1,2), weight=1)
        for i, (key, label) in enumerate([
            ("cpu","✅  CPU & mémoire"), ("disque","✅  Disques"), ("reseau","✅  Réseau"),
            ("proc","✅  Processus actifs"), ("securite","✅  Sécurité"), ("startup","✅  Démarrage"),
        ]):
            var = ctk.BooleanVar(value=True); self._rapport_opts[key] = var
            ctk.CTkCheckBox(og, text=label, variable=var, fg_color=BLUE, hover_color=BLUE2,
                            text_color=self.TEXT, font=FONT_SMALL, border_color=self.BORDER
                            ).grid(row=i//3, column=i%3, padx=8, pady=4, sticky="w")
        btn_row = ctk.CTkFrame(ci, fg_color="transparent"); btn_row.pack(anchor="w", pady=(12,0))
        ctk.CTkButton(btn_row, text="📄  Générer le rapport (.txt)", command=self._generate_rapport,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_BODY,
                      corner_radius=10, height=44, width=250).pack(side="left", padx=(0,12))
        pdf_color = GREEN2 if PDF_AVAILABLE else self.MUTED
        pdf_txt = "📑  Exporter en PDF" if PDF_AVAILABLE else "📑  PDF (pip install reportlab)"
        ctk.CTkButton(btn_row, text=pdf_txt, command=self._export_pdf_rapport,
                      fg_color=pdf_color, hover_color=GREEN, text_color=self.TEXT, font=FONT_BODY,
                      corner_radius=10, height=44, width=250).pack(side="left")
        self._mk_section_title(page, "👁  Aperçu")
        self.rapport_preview = ctk.CTkTextbox(page, height=340, fg_color=self.RAISED,
                                              text_color=self.TEXT, font=("Consolas",11),
                                              border_color=self.BORDER, border_width=1, corner_radius=8)
        self.rapport_preview.pack(fill="x", padx=14, pady=(0,14))
        self.rapport_preview.insert("end", "  Le rapport apparaîtra ici après génération.\n")

    def _collect_rapport_data(self):
        lines = []; sep = "=" * 58
        lines += [sep, f"  PC TOOL v{VERSION}  —  RAPPORT SYSTÈME",
                  f"  {datetime.now().strftime('%d/%m/%Y à %H:%M:%S')}", sep]
        if self._rapport_opts.get("cpu", ctk.BooleanVar(value=True)).get():
            lines += ["", "  CPU & MÉMOIRE", "-"*40]
            try:
                pct = psutil.cpu_percent(interval=1); ram = psutil.virtual_memory()
                lines += [f"  CPU         : {pct}%", f"  RAM totale  : {ram.total//1024**3} Go",
                          f"  RAM utilisée: {ram.used//1024**2} Mo ({ram.percent}%)",
                          f"  RAM libre   : {ram.available//1024**2} Mo"]
            except Exception as e: lines.append(f"  Erreur : {e}")
        if self._rapport_opts.get("disque", ctk.BooleanVar(value=True)).get():
            lines += ["", "  DISQUES", "-"*40]
            for p in psutil.disk_partitions():
                try:
                    u = psutil.disk_usage(p.mountpoint)
                    lines.append(f"  {p.mountpoint}  {u.used//1024**3}/{u.total//1024**3} Go ({u.percent}%)")
                except Exception: log_ignored()
        if self._rapport_opts.get("reseau", ctk.BooleanVar(value=True)).get():
            lines += ["", "  RÉSEAU", "-"*40]
            try:
                h = socket.gethostname()
                lines += [f"  Nom PC      : {h}", f"  IP locale   : {socket.gethostbyname(h)}"]
                try:
                    lines.append(f"  IP publique : {urllib.request.urlopen('https://api.ipify.org', timeout=4).read().decode()}")
                except Exception: lines.append("  IP publique : non disponible")
            except Exception as e: lines.append(f"  Erreur : {e}")
        if self._rapport_opts.get("proc", ctk.BooleanVar(value=True)).get():
            lines += ["", "  TOP 10 PROCESSUS (CPU)", "-"*40]
            try:
                procs = sorted(psutil.process_iter(["name","cpu_percent","memory_percent"]),
                               key=lambda p: p.info["cpu_percent"], reverse=True)[:10]
                for p in procs:
                    lines.append(f"  {p.info['name'][:28]:<28}  CPU {p.info['cpu_percent']:5.1f}%  RAM {p.info['memory_percent']:4.1f}%")
            except Exception as e: lines.append(f"  Erreur : {e}")
        if self._rapport_opts.get("securite", ctk.BooleanVar(value=True)).get():
            lines += ["", "  SÉCURITÉ", "-"*40]
            try:
                uptime_h = (datetime.now()-datetime.fromtimestamp(self._boot_time)).total_seconds()/3600
                suspects = [c for c in psutil.net_connections(kind="inet")
                            if c.laddr and c.laddr.port not in {80,443,8080,3389,22,53,135,445,139}
                            and c.status=="LISTEN"]
                lines += [f"  Uptime          : {uptime_h:.1f}h", f"  Ports suspects  : {len(suspects)}"]
            except Exception as e: lines.append(f"  Erreur : {e}")
        if self._rapport_opts.get("startup", ctk.BooleanVar(value=True)).get():
            lines += ["", "  DÉMARRAGE", "-"*40]
            try:
                proc = subprocess.Popen("reg query HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run",
                                        shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = proc.communicate(timeout=15)
                for line in out.decode("cp850",errors="replace").splitlines():
                    if line.strip() and "HKEY" not in line:
                        lines.append(f"  {line.strip()[:65]}")
            except Exception as e: lines.append(f"  Erreur : {e}")
        lines += ["", sep, f"  Score de santé : {self._health_score}/100", sep]
        return lines

    def _generate_rapport(self):
        def task():
            self._log("▶  Génération du rapport…")
            lines = self._collect_rapport_data(); report_text = "\n".join(lines)
            desktop = os.path.join(os.environ.get("USERPROFILE",""), "Desktop")
            fpath = os.path.join(desktop, f"rapport_pc_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
            try:
                with open(fpath, "w", encoding="utf-8") as f: f.write(report_text)
                self._log(f"   ✔  Rapport .txt sauvegardé : {fpath}\n")
            except Exception as e: self._log_exc("rapport txt", e)
            def upd():
                self.rapport_preview.delete("0.0","end"); self.rapport_preview.insert("end", report_text)
            self.after(0, upd)
        threading.Thread(target=task, daemon=True).start()

    def _export_pdf_rapport(self):
        if not PDF_AVAILABLE:
            self._log("✖  reportlab non installé. Exécutez : pip install reportlab\n"); return
        def task():
            self._log("▶  Export PDF en cours…")
            lines = self._collect_rapport_data()
            desktop = os.path.join(os.environ.get("USERPROFILE",""), "Desktop")
            fpath = os.path.join(desktop, f"rapport_pc_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf")
            try:
                doc = SimpleDocTemplate(fpath, pagesize=A4,
                                        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
                styles = getSampleStyleSheet(); story = []
                title_style = ParagraphStyle("title", parent=styles["Title"], fontSize=18,
                                             spaceAfter=6, textColor=rl_colors.HexColor("#2196f3"))
                head_style  = ParagraphStyle("head", parent=styles["Heading2"], fontSize=12,
                                             spaceBefore=12, textColor=rl_colors.HexColor("#4caf50"))
                body_style  = ParagraphStyle("body", parent=styles["Normal"], fontSize=9,
                                             fontName="Courier", leading=13)
                sep_style   = ParagraphStyle("sep", parent=styles["Normal"], fontSize=8, textColor=rl_colors.grey)
                story.append(Paragraph(f"PC Tool v{VERSION} — Rapport système", title_style))
                story.append(Paragraph(datetime.now().strftime("%d/%m/%Y à %H:%M:%S"), sep_style))
                story.append(HRFlowable(width="100%", thickness=1, color=rl_colors.HexColor("#2196f3")))
                story.append(Spacer(1, 0.3*cm))
                SECTION_HEADERS = {"CPU & MÉMOIRE","DISQUES","RÉSEAU","TOP 10 PROCESSUS (CPU)","SÉCURITÉ","DÉMARRAGE"}
                for line in lines:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("="): continue
                    if set(stripped) <= {"-","="}:
                        story.append(HRFlowable(width="100%", thickness=0.5, color=rl_colors.lightgrey))
                    elif any(h in stripped for h in SECTION_HEADERS):
                        story.append(Spacer(1, 0.2*cm)); story.append(Paragraph(stripped, head_style))
                    else:
                        safe = stripped.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
                        story.append(Paragraph(safe, body_style))
                story.append(Spacer(1, 0.5*cm))
                story.append(HRFlowable(width="100%", thickness=1, color=rl_colors.HexColor("#4caf50")))
                story.append(Paragraph(f"Score de santé : {self._health_score}/100",
                    ParagraphStyle("score", parent=styles["Normal"], fontSize=14,
                                   textColor=rl_colors.HexColor("#4caf50"), fontName="Helvetica-Bold")))
                doc.build(story)
                self._log(f"   ✔  PDF sauvegardé : {fpath}\n"); os.startfile(fpath)
            except Exception as e: self._log_exc("export PDF", e)
        threading.Thread(target=task, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PAGE  PC DISTANT
    # ════════════════════════════════════════════════════════
    def _build_page_distant(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["PC Distant"] = page
        self._mk_section_title(page, "🖥  PC à distance")

        info = ctk.CTkFrame(page, fg_color="#1a2a1a", corner_radius=8)
        info.pack(fill="x", padx=14, pady=(0,10))
        ctk.CTkLabel(info, text="  ℹ️  Les deux PC doivent avoir PC Tool ouvert. Un en mode Serveur, l'autre en Client. Fonctionne sur réseau local (LAN).",
                     font=FONT_SMALL, text_color="#88cc88", wraplength=900).pack(padx=12, pady=8)

        panels = ctk.CTkFrame(page, fg_color="transparent")
        panels.pack(fill="x", padx=14, pady=(0,10))
        panels.grid_columnconfigure((0,1), weight=1)

        srv = ctk.CTkFrame(panels, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=GREEN2)
        srv.grid(row=0, column=0, padx=(0,8), sticky="nsew")
        si = ctk.CTkFrame(srv, fg_color="transparent"); si.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(si, text="📡  Mode Serveur (Hôte)", font=FONT_HEAD, text_color=GREEN).pack(anchor="w")
        ctk.CTkLabel(si, text="Rend ce PC accessible à distance.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))

        r1 = ctk.CTkFrame(si, fg_color="transparent"); r1.pack(fill="x", pady=(0,4))
        ctk.CTkLabel(r1, text="Port :", font=FONT_SMALL, text_color=self.MUTED, width=55).pack(side="left")
        self._dist_srv_port = ctk.CTkEntry(r1, width=80, font=FONT_SMALL,
                                           fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER)
        self._dist_srv_port.insert(0, str(self.settings.get("remote_port", REMOTE_DEFAULT_PORT)))
        self._dist_srv_port.pack(side="left", padx=(0,10))
        ctk.CTkLabel(r1, text="MDP :", font=FONT_SMALL, text_color=self.MUTED, width=50).pack(side="left")
        self._dist_srv_pwd = ctk.CTkEntry(r1, width=120, show="●", font=FONT_SMALL,
                                          fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER)
        self._dist_srv_pwd.insert(0, self.settings.get("remote_password", ""))
        self._dist_srv_pwd.pack(side="left", padx=(0,6))
        self._dist_srv_show_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(r1, text="Voir", variable=self._dist_srv_show_var,
                        command=lambda: self._dist_srv_pwd.configure(show="" if self._dist_srv_show_var.get() else "●"),
                        font=FONT_TINY, fg_color=BLUE, hover_color=BLUE2,
                        text_color=self.MUTED, border_color=self.BORDER).pack(side="left")

        try: local_ip = get_local_ip()
        except Exception: local_ip = "?"
        ip_row = ctk.CTkFrame(si, fg_color="transparent"); ip_row.pack(fill="x", pady=(6,4))
        ctk.CTkLabel(ip_row, text="IP locale :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left")
        ctk.CTkLabel(ip_row, text=f"  {local_ip}", font=("Consolas",12,"bold"), text_color=CYAN).pack(side="left")

        self._dist_srv_status = ctk.CTkLabel(si, text="● Arrêté", font=(UI_FONT,12,"bold"), text_color=self.MUTED)
        self._dist_srv_status.pack(anchor="w", pady=(0,2))
        self._dist_srv_clients_lbl = ctk.CTkLabel(si, text="Clients connectés : 0", font=FONT_SMALL, text_color=self.MUTED)
        self._dist_srv_clients_lbl.pack(anchor="w", pady=(0,8))
        self._dist_srv_btn = ctk.CTkButton(si, text="▶  Démarrer le serveur",
                                           command=self._distant_toggle_server,
                                           fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                                           font=FONT_BODY, corner_radius=8, height=38, width=220)
        self._dist_srv_btn.pack(anchor="w")

        cli = ctk.CTkFrame(panels, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=BLUE2)
        cli.grid(row=0, column=1, padx=(8,0), sticky="nsew")
        ci2 = ctk.CTkFrame(cli, fg_color="transparent"); ci2.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(ci2, text="🔌  Mode Client (Connexion)", font=FONT_HEAD, text_color=BLUE).pack(anchor="w")
        ctk.CTkLabel(ci2, text="Contrôlez un PC distant depuis ici.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))

        r2 = ctk.CTkFrame(ci2, fg_color="transparent"); r2.pack(fill="x", pady=(0,4))
        ctk.CTkLabel(r2, text="IP :", font=FONT_SMALL, text_color=self.MUTED, width=35).pack(side="left")
        self._dist_cli_ip = ctk.CTkEntry(r2, width=150, placeholder_text="192.168.1.x",
                                         font=FONT_SMALL, fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER)
        self._dist_cli_ip.pack(side="left", padx=(0,8))
        ctk.CTkLabel(r2, text="Port :", font=FONT_SMALL, text_color=self.MUTED, width=45).pack(side="left")
        self._dist_cli_port = ctk.CTkEntry(r2, width=70, font=FONT_SMALL,
                                           fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER)
        self._dist_cli_port.insert(0, str(self.settings.get("remote_port", REMOTE_DEFAULT_PORT)))
        self._dist_cli_port.pack(side="left")

        r3 = ctk.CTkFrame(ci2, fg_color="transparent"); r3.pack(fill="x", pady=(4,8))
        ctk.CTkLabel(r3, text="MDP :", font=FONT_SMALL, text_color=self.MUTED, width=50).pack(side="left")
        self._dist_cli_pwd = ctk.CTkEntry(r3, width=160, show="●", font=FONT_SMALL,
                                          fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER)
        self._dist_cli_pwd.pack(side="left")

        fav = ctk.CTkFrame(ci2, fg_color="transparent"); fav.pack(fill="x", pady=(6,6))
        ctk.CTkLabel(fav, text="⭐  Favori :", font=FONT_SMALL, text_color=self.MUTED, width=70).pack(side="left")
        self._fav_menu = ctk.CTkOptionMenu(fav, values=["— aucun —"], command=self._apply_favorite,
                                           fg_color=self.SURFACE, button_color=self.CARD,
                                           dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                                           font=FONT_TINY, width=140)
        self._fav_menu.pack(side="left", padx=(0,6))
        ctk.CTkButton(fav, text="💾", width=32, command=self._save_favorite,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=6).pack(side="left", padx=2)
        ctk.CTkButton(fav, text="🗑", width=32, command=self._delete_favorite,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=6).pack(side="left", padx=2)

        self._dist_cli_status = ctk.CTkLabel(ci2, text="○ Déconnecté", font=(UI_FONT,12,"bold"), text_color=self.MUTED)
        self._dist_cli_status.pack(anchor="w", pady=(0,2))
        self._dist_hostname_lbl = ctk.CTkLabel(ci2, text="PC distant : —", font=FONT_SMALL, text_color=self.MUTED)
        self._dist_hostname_lbl.pack(anchor="w", pady=(0,8))
        self._dist_cli_btn = ctk.CTkButton(ci2, text="🔌  Connecter",
                                           command=self._distant_toggle_client,
                                           fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                                           font=FONT_BODY, corner_radius=8, height=38, width=180)
        self._dist_cli_btn.pack(anchor="w")

        self._mk_section_title(page, "📊  Stats du PC distant")
        stats_row = ctk.CTkFrame(page, fg_color="transparent"); stats_row.pack(fill="x", padx=14, pady=(0,8))
        stats_row.grid_columnconfigure((0,1,2), weight=1)
        self._dist_stat_cards = {}
        for i, (key, label, icon, color) in enumerate([
            ("cpu","CPU distant","⚡",BLUE), ("ram","RAM distante","🧠",PURPLE), ("disk","Disque distant","💾",ORANGE)
        ]):
            card = ctk.CTkFrame(stats_row, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
            card.grid(row=0, column=i, padx=6, pady=4, sticky="ew")
            cdi = ctk.CTkFrame(card, fg_color="transparent"); cdi.pack(padx=12, pady=10, fill="x")
            ctk.CTkLabel(cdi, text=f"{icon}  {label}", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w")
            val_lbl = ctk.CTkLabel(cdi, text="—", font=FONT_MED, text_color=color); val_lbl.pack(anchor="w")
            bar = ctk.CTkProgressBar(cdi, height=5, corner_radius=2, progress_color=color, fg_color=self.BORDER)
            bar.set(0); bar.pack(fill="x", pady=(4,0))
            self._dist_stat_cards[key] = (val_lbl, bar)

        self._mk_section_title(page, "🎮  Contrôle à distance")
        ctrl_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12,
                                 border_width=1, border_color=self.BORDER)
        ctrl_card.pack(fill="x", padx=14, pady=(0,8))
        cc = ctk.CTkFrame(ctrl_card, fg_color="transparent"); cc.pack(fill="x", padx=16, pady=14)

        def _ctrl_group(label):
            grp = ctk.CTkFrame(cc, fg_color="transparent"); grp.pack(fill="x", pady=4)
            ctk.CTkLabel(grp, text=label, font=FONT_TINY, text_color=self.MUTED,
                         width=110, anchor="w").pack(side="left", padx=(0,8))
            holder = ctk.CTkFrame(grp, fg_color="transparent"); holder.pack(side="left", fill="x", expand=True)
            return holder

        def _ctrl_btn(parent, text, cmd, primary=False, danger=False, warn=False):
            if primary:   fg, hov, txt = BLUE, BLUE2, self.TEXT
            elif danger:  fg, hov, txt = RED2, RED, self.TEXT
            elif warn:    fg, hov, txt = ORANGE, RED2, "#000000"
            else:         fg, hov, txt = self.SURFACE, self.CARD, self.TEXT
            border = 0 if (primary or danger or warn) else 1
            return ctk.CTkButton(parent, text=text, command=cmd,
                                 fg_color=fg, hover_color=hov, text_color=txt,
                                 font=FONT_SMALL, corner_radius=8, height=34, width=150,
                                 border_width=border, border_color=self.BORDER)

        g = _ctrl_group("Écran & fichiers")
        _ctrl_btn(g, "📸  Capture / contrôle", self._distant_screenshot, primary=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "📁  Fichiers", self._distant_files).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌐  Ouvrir URL/App", self._distant_open).pack(side="left")

        g = _ctrl_group("Interaction")
        _ctrl_btn(g, "💬  Chat", self._distant_chat, primary=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "📢  Message", self._distant_message).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "⌨  Commande", self._distant_command).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "ℹ  Infos système", self._distant_sysinfo).pack(side="left")

        g = _ctrl_group("Presse-papier")
        _ctrl_btn(g, "⬇  Récupérer", self._distant_clip_get).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "⬆  Envoyer", self._distant_clip_send).pack(side="left")

        g = _ctrl_group("Maintenance")
        _ctrl_btn(g, "🧹  Nettoyer Temp", self._distant_clean_temp).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌐  Vider DNS", self._distant_flush_dns).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔄  Actualiser", self._distant_refresh).pack(side="left")

        ctk.CTkFrame(cc, height=1, fg_color=self.BORDER).pack(fill="x", pady=(10,8))

        g = _ctrl_group("⚠  Alimentation")
        _ctrl_btn(g, "⏻  Éteindre", lambda: self._distant_power("shutdown"), danger=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔄  Redémarrer", lambda: self._distant_power("restart"), warn=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔒  Verrouiller", lambda: self._distant_power("lock")).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌙  Veille", lambda: self._distant_power("sleep")).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "✖  Annuler arrêt", lambda: self._distant_power("abort")).pack(side="left")

        self._mk_section_title(page, "🖥  Processus du PC distant")
        ph = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); ph.pack(fill="x", padx=14)
        phi = ctk.CTkFrame(ph, fg_color="transparent"); phi.pack(fill="x", padx=8, pady=6)
        for txt, w in [("PID",80),("Processus",300),("CPU %",80),("RAM %",80),("Action",60)]:
            ctk.CTkLabel(phi, text=txt, font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=w, anchor="w").pack(side="left", padx=4)
        self._dist_proc_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG, height=280)
        self._dist_proc_scroll.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkLabel(self._dist_proc_scroll, text="Connectez-vous à un PC distant pour voir les processus.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)

        self._mk_section_title(page, "📋  Console distante")
        self._dist_console = ctk.CTkTextbox(page, height=140, fg_color=self.RAISED, text_color=self.TEXT,
                                            font=FONT_MONO, border_color=self.BORDER, border_width=1, corner_radius=8)
        self._dist_console.pack(fill="x", padx=14, pady=(0,14))
        self._dist_log("  PC à distance — En attente de connexion…")
        self._refresh_fav_menu()

    def _dist_log(self, msg):
        try:
            ts = datetime.now().strftime("%H:%M:%S")
            self._dist_console.insert("end", f"[{ts}]  {msg}\n"); self._dist_console.see("end")
        except Exception: log_ignored()

    def _favorites(self):
        favs = self.settings.get("remote_favorites")
        if not isinstance(favs, list):
            favs = []; self.settings["remote_favorites"] = favs
        return favs

    @staticmethod
    def _obf(s):
        import base64
        try: return base64.b64encode(str(s).encode("utf-8")).decode("ascii")
        except Exception: return ""

    @staticmethod
    def _deobf(s):
        import base64
        try: return base64.b64decode(str(s).encode("ascii")).decode("utf-8")
        except Exception: return ""

    def _refresh_fav_menu(self):
        names = [f["name"] for f in self._favorites()] or ["— aucun —"]
        try:
            self._fav_menu.configure(values=names)
            self._fav_menu.set(names[0])
        except Exception: log_ignored()

    def _save_favorite(self):
        host = self._dist_cli_ip.get().strip()
        if not host:
            self._dist_log("✖  Entrez d'abord une IP à enregistrer."); return
        try: port = int(self._dist_cli_port.get().strip())
        except ValueError: port = REMOTE_DEFAULT_PORT
        pwd = self._dist_cli_pwd.get()
        try:
            dlg = ctk.CTkInputDialog(text="Nom de ce PC :", title="⭐ Enregistrer un favori")
            name = (dlg.get_input() or "").strip()
        except Exception:
            name = host
        if not name: return
        favs = [f for f in self._favorites() if f["name"] != name]
        favs.append({"name": name, "host": host, "port": port, "pwd": self._obf(pwd)})
        self.settings["remote_favorites"] = favs
        save_settings(self.settings)
        self._refresh_fav_menu()
        try: self._fav_menu.set(name)
        except Exception: log_ignored()
        self._dist_log(f"⭐  Favori « {name} » enregistré.")

    def _apply_favorite(self, name):
        fav = next((f for f in self._favorites() if f["name"] == name), None)
        if not fav: return
        self._dist_cli_ip.delete(0, "end");   self._dist_cli_ip.insert(0, fav.get("host", ""))
        self._dist_cli_port.delete(0, "end"); self._dist_cli_port.insert(0, str(fav.get("port", REMOTE_DEFAULT_PORT)))
        self._dist_cli_pwd.delete(0, "end");  self._dist_cli_pwd.insert(0, self._deobf(fav.get("pwd", "")))
        self._dist_log(f"⭐  Favori « {name} » chargé — cliquez sur Connecter.")

    def _delete_favorite(self):
        name = self._fav_menu.get()
        if name == "— aucun —": return
        self.settings["remote_favorites"] = [f for f in self._favorites() if f["name"] != name]
        save_settings(self.settings)
        self._refresh_fav_menu()
        self._dist_log(f"🗑  Favori « {name} » supprimé.")

    def _distant_toggle_server(self):
        if self._remote_server and self._remote_server._running: self._distant_stop_server()
        else: self._distant_start_server()

    def _distant_start_server(self):
        try: port = int(self._dist_srv_port.get().strip())
        except ValueError: self._dist_log("✖  Port invalide."); return
        pwd = self._dist_srv_pwd.get().strip()
        if len(pwd) < 8: self._dist_log("✖  Mot de passe trop court (8 caractères minimum)."); return
        self.settings["remote_port"] = port; self.settings["remote_password"] = pwd; save_settings(self.settings)
        try:
            self._remote_server = RemoteServer(self, port, pwd)
            self._remote_server.start()
            self._dist_srv_status.configure(text="● En écoute", text_color=GREEN)
            self._dist_srv_btn.configure(text="⏹  Arrêter le serveur", fg_color=RED2, hover_color=RED)
            try: lip = get_local_ip()
            except Exception: lip = "?"
            self._dist_log(f"✔  Serveur démarré sur {lip}:{port}")
            self._dist_log(f"   👉  Sur l'autre PC, entrez l'IP :  {lip}   et le port :  {port}")
            self._dist_log(f"   Partagez aussi le mot de passe.\n")
            self._distant_add_firewall_rule(port)
            self._update_server_clients()
        except Exception as e: self._dist_log(f"✖  Erreur démarrage : {e}")

    def _distant_add_firewall_rule(self, port):
        def task():
            rule = f"PC Tool Remote {port}"
            try:
                subprocess.run(f'netsh advfirewall firewall delete rule name="{rule}"',
                               shell=True, capture_output=True, timeout=10)
                r = subprocess.run(
                    f'netsh advfirewall firewall add rule name="{rule}" dir=in action=allow protocol=TCP localport={port}',
                    shell=True, capture_output=True, timeout=10)
                out = (r.stdout or b"").decode("cp850", errors="replace")
                if r.returncode == 0 and ("Ok" in out or "OK" in out or "correctement" in out):
                    self.after(0, lambda: self._dist_log(f"🛡  Pare-feu : port {port} autorisé automatiquement."))
                else:
                    self.after(0, lambda: self._dist_log(
                        f"⚠  Pare-feu : autorisation impossible (lancez PC Tool en admin).\n"
                        f"   Sinon, exécutez en admin :  netsh advfirewall firewall add rule "
                        f'name="{rule}" dir=in action=allow protocol=TCP localport={port}'))
            except Exception:
                self.after(0, lambda: self._dist_log(
                    f"⚠  Pare-feu non configuré — autorisez le port {port} manuellement si la connexion échoue."))
        threading.Thread(target=task, daemon=True).start()

    def _distant_stop_server(self):
        if self._remote_server: self._remote_server.stop(); self._remote_server = None
        self._dist_srv_status.configure(text="● Arrêté", text_color=self.MUTED)
        self._dist_srv_clients_lbl.configure(text="Clients connectés : 0")
        self._dist_srv_btn.configure(text="▶  Démarrer le serveur", fg_color=GREEN2, hover_color=GREEN)
        self._dist_log("⏹  Serveur arrêté.\n")

    def _update_server_clients(self):
        if self._remote_server and self._remote_server._running:
            self._dist_srv_clients_lbl.configure(text=f"Clients connectés : {self._remote_server.client_count}")
            self.after(2000, self._update_server_clients)

    def _distant_toggle_client(self):
        if self._remote_client.connected: self._distant_disconnect()
        else: self._distant_connect()

    def _distant_connect(self):
        host = self._dist_cli_ip.get().strip()
        if not host: self._dist_log("✖  Entrez l'IP du PC distant."); return
        try: port = int(self._dist_cli_port.get().strip())
        except ValueError: self._dist_log("✖  Port invalide."); return
        pwd = self._dist_cli_pwd.get().strip()
        self._remote_host, self._remote_port, self._remote_pwd = host, port, pwd
        self._dist_cli_btn.configure(text="⏳  Connexion…", state="disabled")
        self._dist_cli_status.configure(text="⏳ Connexion…", text_color=ORANGE)
        def task():
            ok, info = self._remote_client.connect(host, port, pwd)
            def upd():
                self._dist_cli_btn.configure(state="normal")
                if ok:
                    self._dist_cli_status.configure(text="● Connecté", text_color=GREEN)
                    self._dist_hostname_lbl.configure(text=f"PC distant : {info}")
                    self._dist_cli_btn.configure(text="🔌  Déconnecter", fg_color=RED2, hover_color=RED)
                    self._dist_log(f"✔  Connecté à {info} ({host}:{port})\n")
                    self._distant_refresh(); self._distant_start_poll()
                else:
                    self._dist_cli_status.configure(text="○ Déconnecté", text_color=self.MUTED)
                    self._dist_cli_btn.configure(text="🔌  Connecter", fg_color=BLUE, hover_color=BLUE2)
                    self._dist_log(f"✖  Échec : {info}\n")
            self.after(0, upd)
        threading.Thread(target=task, daemon=True).start()

    def _distant_disconnect(self):
        self._distant_stop_poll(); self._remote_client.disconnect()
        self._screen_live = False; self._screen_control = False
        self._stop_input_channel()
        self._chat_poll_active = False
        self._chat_client_log = []; self._chat_client_seen = 0
        if getattr(self, "_client_chat_win", None) is not None:
            try: self._client_chat_win.destroy()
            except Exception: log_ignored()
            self._client_chat_win = None
        if getattr(self, "_screen_win", None) is not None:
            try: self._screen_win.destroy()
            except Exception: log_ignored()
            self._screen_win = None
        if getattr(self, "_files_win", None) is not None:
            try: self._files_win.destroy()
            except Exception: log_ignored()
            self._files_win = None
        self._dist_cli_status.configure(text="○ Déconnecté", text_color=self.MUTED)
        self._dist_hostname_lbl.configure(text="PC distant : —")
        self._dist_cli_btn.configure(text="🔌  Connecter", fg_color=BLUE, hover_color=BLUE2)
        for key, (lbl, bar) in self._dist_stat_cards.items(): lbl.configure(text="—"); bar.set(0)
        for w in self._dist_proc_scroll.winfo_children(): w.destroy()
        ctk.CTkLabel(self._dist_proc_scroll, text="Déconnecté.", font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
        self._dist_log("⏹  Déconnecté du PC distant.\n")

    def _distant_start_poll(self):
        self._remote_poll_active = True; self._distant_poll_tick()

    def _distant_stop_poll(self):
        self._remote_poll_active = False

    def _distant_poll_tick(self):
        if not self._remote_poll_active or not self._remote_client.connected: return
        self._distant_refresh_stats()
        self.after(3000, self._distant_poll_tick)

    def _distant_refresh(self):
        self._distant_refresh_stats(); self._distant_refresh_procs()

    def _distant_refresh_stats(self):
        if not self._remote_client.connected: return
        def task():
            resp = self._remote_client.send({"type": "get_stats"})
            if resp is None: self.after(0, self._handle_remote_disconnect); return
            if resp.get("type") == "stats": self.after(0, lambda: self._update_dist_stats(resp))
        threading.Thread(target=task, daemon=True).start()

    def _update_dist_stats(self, data):
        for key in ("cpu","ram","disk"):
            val = data.get(key, 0)
            lbl, bar = self._dist_stat_cards[key]; lbl.configure(text=f"{val:.0f}%"); bar.set(val/100)

    def _distant_refresh_procs(self):
        if not self._remote_client.connected: return
        def task():
            resp = self._remote_client.send({"type": "get_processes"})
            if resp and resp.get("type") == "processes":
                self.after(0, lambda: self._render_dist_procs(resp["data"]))
        threading.Thread(target=task, daemon=True).start()

    def _render_dist_procs(self, procs):
        try:
            for w in self._dist_proc_scroll.winfo_children(): w.destroy()
            for i, p in enumerate(procs[:40]):
                cpu_col = RED if p["cpu"]>50 else (ORANGE if p["cpu"]>20 else self.TEXT)
                row = ctk.CTkFrame(self._dist_proc_scroll,
                                   fg_color=self.RAISED if i%2==0 else self.CARD, corner_radius=4)
                row.pack(fill="x", pady=1)
                ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=8, pady=4)
                ctk.CTkLabel(ri, text=str(p["pid"]), font=FONT_MONO, text_color=self.MUTED, width=80, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=("🔒 " if p.get("prot") else "") + p["name"][:30],
                             font=FONT_SMALL, text_color=self.MUTED if p.get("prot") else self.TEXT,
                             width=300, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=f"{p['cpu']:.1f}%", font=FONT_MONO, text_color=cpu_col, width=80, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=f"{p['ram']:.1f}%", font=FONT_MONO, text_color=self.MUTED, width=80, anchor="w").pack(side="left", padx=4)
                if not p.get("prot"):
                    ctk.CTkButton(ri, text="✖", width=32, height=24,
                                  command=lambda pid=p["pid"],name=p["name"]: self._distant_kill_proc(pid,name),
                                  fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                                  font=FONT_TINY, corner_radius=4).pack(side="left", padx=4)
        except Exception: log_ignored()

    def _distant_kill_proc(self, pid, name):
        if not self._confirm(f"Tuer le processus distant ?\n\n  {name} (PID {pid})"): return
        def task():
            resp = self._remote_client.send({"type": "kill_proc", "pid": pid, "name": name})
            if resp:
                ok = resp.get("ok", False); msg = resp.get("msg","")
                self.after(0, lambda: self._dist_log(f"{'✔' if ok else '✖'}  {msg}"))
                if ok: self.after(500, self._distant_refresh_procs)
        threading.Thread(target=task, daemon=True).start()

    def _distant_clean_temp(self):
        if not self._remote_client.connected: self._dist_log("✖  Non connecté."); return
        def task():
            self.after(0, lambda: self._dist_log("▶  Nettoyage Temp sur PC distant…"))
            resp = self._remote_client.send({"type": "clean_temp"})
            if resp: self.after(0, lambda: self._dist_log(f"{'✔' if resp.get('ok') else '✖'}  {resp.get('msg','')}\n"))
            else: self.after(0, self._handle_remote_disconnect)
        threading.Thread(target=task, daemon=True).start()

    def _distant_flush_dns(self):
        if not self._remote_client.connected: self._dist_log("✖  Non connecté."); return
        def task():
            self.after(0, lambda: self._dist_log("▶  Vider DNS sur PC distant…"))
            resp = self._remote_client.send({"type": "flush_dns"})
            if resp: self.after(0, lambda: self._dist_log(f"{'✔' if resp.get('ok') else '✖'}  {resp.get('msg','')}\n"))
            else: self.after(0, self._handle_remote_disconnect)
        threading.Thread(target=task, daemon=True).start()

    def _handle_remote_disconnect(self):
        if self._remote_client.connected:
            self._distant_disconnect(); self._dist_log("✖  Connexion perdue avec le PC distant.\n")

    # ════════════════════════════════════════════════════════
    # CONTRÔLE À DISTANCE — Capture d'écran, alimentation, etc.
    # ════════════════════════════════════════════════════════
    def _distant_screenshot(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        self._dist_log("📸  Demande de capture d'écran…")
        self._distant_open_screen_viewer()

    def _distant_open_screen_viewer(self):
        if getattr(self, "_screen_win", None) is not None:
            try:
                self._screen_win.deiconify(); self._screen_win.lift()
                self._distant_capture_once(); return
            except Exception:
                self._screen_win = None
        win = ctk.CTkToplevel(self)
        win.title(f"Écran distant — {self._remote_client.hostname}")
        win.geometry("1000x660"); win.configure(fg_color="#0a0a0a")
        self._screen_win = win
        self._screen_live = False
        self._screen_control = False
        self._screen_real = (1920, 1080)
        self._screen_offset = (0, 0)
        self._screen_disp_size = (0, 0)

        bar = ctk.CTkFrame(win, fg_color=self.SURFACE, corner_radius=0); bar.pack(fill="x")
        ctk.CTkButton(bar, text="🔄", command=self._distant_capture_once,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=44).pack(side="left", padx=8, pady=6)
        self._screen_live_btn = ctk.CTkButton(bar, text="▶  Live", command=self._distant_toggle_live,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=90)
        self._screen_live_btn.pack(side="left", padx=(0,8), pady=6)
        self._screen_ctrl_btn = ctk.CTkButton(bar, text="🎮  Prendre le contrôle", command=self._distant_toggle_control,
                      fg_color=ORANGE, hover_color=RED2, text_color="#000000", font=FONT_SMALL,
                      corner_radius=8, height=30, width=180)
        self._screen_ctrl_btn.pack(side="left", padx=(0,8), pady=6)
        ctk.CTkLabel(bar, text="Qualité :", font=FONT_TINY, text_color=self.MUTED).pack(side="left", padx=(8,4))
        self._screen_quality = ctk.CTkOptionMenu(bar, values=["Basse","Moyenne","Haute"],
                      fg_color=self.RAISED, button_color=self.CARD, dropdown_fg_color=self.RAISED,
                      text_color=self.TEXT, font=FONT_TINY, width=100)
        self._screen_quality.set("Moyenne"); self._screen_quality.pack(side="left", padx=(0,8))
        self._screen_info = ctk.CTkLabel(bar, text="", font=FONT_TINY, text_color=self.MUTED)
        self._screen_info.pack(side="left", padx=8)

        self._screen_canvas = tk.Canvas(win, bg="#0a0a0a", highlightthickness=0, bd=0)
        self._screen_canvas.pack(expand=True, fill="both")
        self._screen_canvas.create_text(500, 320, text="⏳  Chargement de l'écran distant…",
                                        fill="#888888", font=(UI_FONT, 14), tags="placeholder")

        c = self._screen_canvas
        c.bind("<Button-1>",        lambda e: self._on_screen_click(e, "left"))
        c.bind("<Double-Button-1>", lambda e: self._on_screen_click(e, "left", double=True))
        c.bind("<Button-3>",        lambda e: self._on_screen_click(e, "right"))
        c.bind("<MouseWheel>",      self._on_screen_scroll)
        c.bind("<Motion>",          self._on_screen_motion)
        c.bind("<Key>",             self._on_screen_key)

        def on_close():
            self._screen_live = False; self._screen_control = False
            self._stop_input_channel()
            try: win.destroy()
            except Exception: log_ignored()
            self._screen_win = None
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._distant_capture_once()

    def _distant_toggle_control(self):
        self._screen_control = not getattr(self, "_screen_control", False)
        if self._screen_control:
            self._screen_ctrl_btn.configure(text="🛑  Arrêter le contrôle", fg_color=RED2, hover_color=RED, text_color=self.TEXT)
            self._screen_canvas.focus_set()
            try: self._screen_canvas.configure(cursor="crosshair", highlightthickness=2, highlightbackground=GREEN)
            except Exception: log_ignored()
            self._dist_log("🎮  Contrôle ACTIVÉ — bougez/cliquez/tapez sur l'image.")
            self._start_input_channel()
            if not self._screen_live: self._distant_toggle_live()
        else:
            self._screen_ctrl_btn.configure(text="🎮  Prendre le contrôle", fg_color=ORANGE, hover_color=RED2, text_color="#000000")
            try: self._screen_canvas.configure(cursor="", highlightthickness=0)
            except Exception: log_ignored()
            self._dist_log("🎮  Contrôle désactivé.")
            self._stop_input_channel()

    def _start_input_channel(self):
        self._stop_input_channel()
        self._input_q = queue.Queue()
        self._input_move = None
        self._input_worker_run = True
        def connect_and_run():
            ic = RemoteClient()
            ok, _ = ic.connect(self._remote_host, self._remote_port, self._remote_pwd)
            if not ok:
                self.after(0, lambda: self._dist_log("⚠  Canal de contrôle indisponible — entrée via le canal principal."))
                self._screen_input_client = None
            else:
                self._screen_input_client = ic
            client = self._screen_input_client or self._remote_client
            while self._input_worker_run:
                try:
                    item = self._input_q.get(timeout=0.04)
                except queue.Empty:
                    item = None
                if item is not None:
                    client.send(item, timeout=5)
                else:
                    mv = self._input_move
                    if mv is not None:
                        self._input_move = None
                        client.send({"type": "remote_input", "action": "move", "x": mv[0], "y": mv[1]}, timeout=5)
            try:
                if self._screen_input_client: self._screen_input_client.disconnect()
            except Exception: log_ignored()
            self._screen_input_client = None
        threading.Thread(target=connect_and_run, daemon=True).start()

    def _stop_input_channel(self):
        self._input_worker_run = False
        ic = self._screen_input_client
        if ic is not None:
            try: ic.disconnect()
            except Exception: log_ignored()
        self._screen_input_client = None

    def _screen_to_remote(self, ex, ey):
        ox, oy = self._screen_offset
        dw, dh = self._screen_disp_size
        x = ex - ox; y = ey - oy
        if dw <= 0 or dh <= 0 or x < 0 or y < 0 or x > dw or y > dh:
            return None
        rw, rh = self._screen_real
        return int(x * rw / dw), int(y * rh / dh)

    def _on_screen_motion(self, event):
        if not getattr(self, "_screen_control", False): return
        coords = self._screen_to_remote(event.x, event.y)
        if coords is None: return
        self._input_move = coords

    def _on_screen_click(self, event, button, double=False):
        if not getattr(self, "_screen_control", False): return
        self._screen_canvas.focus_set()
        coords = self._screen_to_remote(event.x, event.y)
        if coords is None: return
        rx, ry = coords
        self._queue_input({"type": "remote_input", "action": "click", "x": rx, "y": ry, "button": button, "double": double})

    def _on_screen_scroll(self, event):
        if not getattr(self, "_screen_control", False): return
        dy = 120 if event.delta > 0 else -120
        self._queue_input({"type": "remote_input", "action": "scroll", "dy": dy})

    def _on_screen_key(self, event):
        if not getattr(self, "_screen_control", False): return
        VK = {
            "Return": 0x0D, "BackSpace": 0x08, "Tab": 0x09, "Escape": 0x1B,
            "Delete": 0x2E, "Up": 0x26, "Down": 0x28, "Left": 0x25, "Right": 0x27,
            "Home": 0x24, "End": 0x23, "Prior": 0x21, "Next": 0x22, "Insert": 0x2D,
            "space": 0x20, "F1":0x70,"F2":0x71,"F3":0x72,"F4":0x73,"F5":0x74,"F6":0x75,
            "F7":0x76,"F8":0x77,"F9":0x78,"F10":0x79,"F11":0x7A,"F12":0x7B,
        }
        ks = event.keysym
        ctrl  = bool(event.state & 0x0004)
        shift = bool(event.state & 0x0001)
        alt   = bool(event.state & 0x20000) or bool(event.state & 0x0008)
        if ks in VK:
            self._queue_input({"type": "remote_input", "action": "key", "vk": VK[ks], "ctrl": ctrl, "shift": shift, "alt": alt})
        elif ctrl and len(event.keysym) == 1 and event.keysym.isalpha():
            vk = ord(event.keysym.upper())
            self._queue_input({"type": "remote_input", "action": "key", "vk": vk, "ctrl": True, "shift": shift, "alt": alt})
        elif event.char and event.char.isprintable():
            self._queue_input({"type": "remote_input", "action": "text", "text": event.char})

    def _queue_input(self, payload):
        if self._input_q is not None and self._input_worker_run:
            try: self._input_q.put_nowait(payload); return
            except Exception: log_ignored()
        if self._remote_client.connected:
            threading.Thread(target=lambda: self._remote_client.send(payload, timeout=8), daemon=True).start()

    def _distant_toggle_live(self):
        self._screen_live = not getattr(self, "_screen_live", False)
        if self._screen_live:
            self._screen_live_btn.configure(text="⏹  Stop", fg_color=RED2, hover_color=RED)
            self._dist_log("📸  Mode live activé (rafraîchissement auto)")
            self._distant_live_loop()
        else:
            self._screen_live_btn.configure(text="▶  Live", fg_color=GREEN2, hover_color=GREEN)

    def _distant_live_loop(self):
        if not getattr(self, "_screen_live", False): return
        if not self._remote_client.connected or self._screen_win is None:
            self._screen_live = False; return
        self._distant_capture_once(live=True)

    def _distant_capture_once(self, live=False):
        if not self._remote_client.connected or getattr(self, "_screen_win", None) is None:
            return
        if getattr(self, "_screen_control", False):
            qmap = {"Basse": (800, 30), "Moyenne": (1100, 40), "Haute": (1440, 55)}
        else:
            qmap = {"Basse": (960, 35), "Moyenne": (1280, 55), "Haute": (1920, 75)}
        try: qkey = self._screen_quality.get()
        except Exception: qkey = "Moyenne"
        maxw, quality = qmap.get(qkey, (1280, 55))
        def task():
            import time
            t0 = time.perf_counter()
            resp = self._remote_client.send({"type": "screenshot", "maxw": maxw, "quality": quality}, timeout=30)
            elapsed = (time.perf_counter() - t0) * 1000
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            if not resp.get("ok"):
                self.after(0, lambda: self._dist_log(f"✖  Capture: {resp.get('msg','erreur')}")); return
            self.after(0, lambda: self._render_screenshot(resp, elapsed, live))
        threading.Thread(target=task, daemon=True).start()

    def _render_screenshot(self, resp, elapsed, live):
        if getattr(self, "_screen_win", None) is None: return
        try:
            import base64, io
            from PIL import Image, ImageTk
            raw = base64.b64decode(resp["img"])
            img = Image.open(io.BytesIO(raw))
            self._screen_real = (resp.get("real_w", img.size[0]), resp.get("real_h", img.size[1]))
            cv = self._screen_canvas
            cw = max(200, cv.winfo_width()); ch = max(200, cv.winfo_height())
            iw, ih = img.size
            ratio = min(cw / iw, ch / ih)
            dw, dh = max(1, int(iw * ratio)), max(1, int(ih * ratio))
            resample = getattr(Image, "Resampling", Image).LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
            disp = img.resize((dw, dh), resample)
            self._screen_disp_size = (dw, dh)
            ox, oy = (cw - dw) // 2, (ch - dh) // 2
            self._screen_offset = (ox, oy)
            self._screen_tkimg = ImageTk.PhotoImage(disp)
            cv.delete("all")
            cv.create_image(ox, oy, anchor="nw", image=self._screen_tkimg)

            now = time.perf_counter()
            last = getattr(self, "_screen_last_t", None)
            if last:
                inst = 1.0 / max(0.001, now - last)
                self._screen_fps = 0.7 * getattr(self, "_screen_fps", inst) + 0.3 * inst
            self._screen_last_t = now
            fps = getattr(self, "_screen_fps", 0)

            kb = len(raw) / 1024
            mode = "   🎮 CONTRÔLE ACTIF" if getattr(self, "_screen_control", False) else ""
            self._screen_info.configure(
                text=f"{self._screen_real[0]}×{self._screen_real[1]}   •   {kb:.0f} Ko   •   "
                     f"{elapsed:.0f} ms   •   {fps:.0f} FPS{mode}")
        except Exception as e:
            self._dist_log(f"✖  Affichage capture: {e}")
        if live and getattr(self, "_screen_live", False):
            delay = 16 if getattr(self, "_screen_control", False) else 120
            self.after(delay, self._distant_live_loop)

    def _distant_power(self, action):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        labels = {"shutdown": "ÉTEINDRE", "restart": "REDÉMARRER", "lock": "verrouiller",
                  "sleep": "mettre en veille", "abort": "annuler l'arrêt"}
        lbl = labels.get(action, action)
        if action in ("shutdown", "restart"):
            if not self._confirm(f"⚠  {lbl} le PC distant ({self._remote_client.hostname}) ?\n\n"
                                 f"Un délai de 30s est appliqué — utilisez « Annuler arrêt » pour stopper."):
                return
        def task():
            resp = self._remote_client.send({"type": "power", "action": action})
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            ok = resp.get("ok"); msg = resp.get("msg", "")
            self.after(0, lambda: self._dist_log(f"{'✔' if ok else '✖'}  Alimentation: {msg}"))
        threading.Thread(target=task, daemon=True).start()

    def _distant_message(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        win = ctk.CTkToplevel(self); win.title("Envoyer un message"); win.geometry("440x260")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="💬  Message vers le PC distant", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(20,10))
        ctk.CTkLabel(win, text=f"Destinataire : {self._remote_client.hostname}", font=FONT_SMALL, text_color=self.MUTED).pack()
        box = ctk.CTkTextbox(win, height=90, fg_color=self.SURFACE, text_color=self.TEXT,
                             border_color=self.BORDER, border_width=1, corner_radius=8, font=FONT_BODY)
        box.pack(fill="x", padx=20, pady=12)
        box.insert("end", "Bonjour ! ")
        def send():
            text = box.get("0.0", "end").strip()
            if not text: return
            win.destroy()
            def task():
                resp = self._remote_client.send({"type": "message", "text": text,
                                                 "title": "PC Tool — Message distant"})
                if resp is None:
                    self.after(0, self._handle_remote_disconnect); return
                self.after(0, lambda: self._dist_log(f"{'✔' if resp.get('ok') else '✖'}  {resp.get('msg','')}"))
            threading.Thread(target=task, daemon=True).start()
        ctk.CTkButton(win, text="📤  Envoyer", command=send, fg_color=BLUE, hover_color=BLUE2,
                      text_color=self.TEXT, font=FONT_BODY, corner_radius=8, height=40).pack(pady=8, padx=20, fill="x")

    def _distant_command(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        win = ctk.CTkToplevel(self); win.title("Commande distante"); win.geometry("620x480")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="⌨  Exécuter une commande sur le PC distant", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(16,4))
        ctk.CTkLabel(win, text=f"⚠  Exécution shell sur {self._remote_client.hostname} — soyez prudent.",
                     font=FONT_SMALL, text_color=ORANGE).pack()
        row = ctk.CTkFrame(win, fg_color="transparent"); row.pack(fill="x", padx=16, pady=10)
        entry = ctk.CTkEntry(row, placeholder_text="ex: ipconfig /all", fg_color=self.SURFACE,
                             text_color=self.TEXT, border_color=self.BORDER, font=FONT_MONO)
        entry.pack(side="left", fill="x", expand=True, padx=(0,8))
        out = ctk.CTkTextbox(win, fg_color="#0a0a0a", text_color="#33ff33", font=FONT_MONO,
                             border_color=self.BORDER, border_width=1, corner_radius=8)
        out.pack(fill="both", expand=True, padx=16, pady=(0,16))
        def run():
            command = entry.get().strip()
            if not command: return
            out.insert("end", f"\n> {command}\n"); out.see("end")
            def task():
                resp = self._remote_client.send({"type": "run_cmd", "cmd": command, "timeout": 30}, timeout=35)
                if resp is None:
                    self.after(0, self._handle_remote_disconnect); return
                txt = resp.get("output", "(vide)")
                self.after(0, lambda: (out.insert("end", txt + "\n"), out.see("end")))
            threading.Thread(target=task, daemon=True).start()
        entry.bind("<Return>", lambda e: run())
        ctk.CTkButton(row, text="▶  Exécuter", command=run, fg_color=ORANGE, hover_color=RED2,
                      text_color="#000000", font=FONT_SMALL, corner_radius=8, height=32, width=120).pack(side="left")

    def _distant_sysinfo(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        def task():
            resp = self._remote_client.send({"type": "sysinfo"})
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            if resp.get("type") != "sysinfo": return
            d = resp["data"]
            lines = ["─" * 44, f"  INFOS SYSTÈME — {d.get('hostname','?')}", "─" * 44,
                     f"  OS        : {d.get('os','?')}",
                     f"  Machine   : {d.get('machine','?')}",
                     f"  CPU       : {d.get('cores','?')} cœurs / {d.get('threads','?')} threads @ {d.get('cpu_freq','?')} MHz",
                     f"  RAM       : {d.get('ram_go','?')} Go",
                     f"  Utilisateur: {d.get('user','?')}",
                     f"  IP locale : {d.get('ip','?')}"]
            if d.get("battery"): lines.append(f"  Batterie  : {d['battery']}")
            for dk in d.get("disks", []): lines.append(f"  Disque    : {dk}")
            lines.append("─" * 44)
            self.after(0, lambda: [self._dist_log(l) for l in lines])
        threading.Thread(target=task, daemon=True).start()

    def _distant_open(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        win = ctk.CTkToplevel(self); win.title("Ouvrir sur le PC distant"); win.geometry("460x180")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="🌐  Ouvrir une URL ou un programme", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(20,4))
        ctk.CTkLabel(win, text="ex: https://google.com  •  notepad  •  calc", font=FONT_SMALL, text_color=self.MUTED).pack()
        entry = ctk.CTkEntry(win, placeholder_text="https://… ou notepad", fg_color=self.SURFACE,
                             text_color=self.TEXT, border_color=self.BORDER, font=FONT_BODY)
        entry.pack(fill="x", padx=20, pady=12)
        def go():
            target = entry.get().strip()
            if not target: return
            win.destroy()
            def task():
                resp = self._remote_client.send({"type": "open", "target": target})
                if resp is None:
                    self.after(0, self._handle_remote_disconnect); return
                self.after(0, lambda: self._dist_log(f"{'✔' if resp.get('ok') else '✖'}  {resp.get('msg','')}"))
            threading.Thread(target=task, daemon=True).start()
        entry.bind("<Return>", lambda e: go())
        ctk.CTkButton(win, text="🚀  Ouvrir", command=go, fg_color=BLUE, hover_color=BLUE2,
                      text_color=self.TEXT, font=FONT_BODY, corner_radius=8, height=40).pack(pady=4, padx=20, fill="x")

    # ════════════════════════════════════════════════════════
    # SYNCHRO PRESSE-PAPIER
    # ════════════════════════════════════════════════════════
    def _distant_clip_get(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        def task():
            resp = self._remote_client.send({"type": "get_clipboard"})
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            if not resp.get("ok"):
                self.after(0, lambda: self._dist_log(f"✖  Presse-papier : {resp.get('msg','')}")); return
            text = resp.get("text", "")
            def apply():
                try:
                    self.clipboard_clear(); self.clipboard_append(text)
                    preview = text[:60].replace("\n", " ") + ("…" if len(text) > 60 else "")
                    self._dist_log(f"✔  Presse-papier récupéré ({len(text)} car.) : {preview}")
                except Exception as e:
                    self._dist_log(f"✖  {e}")
            self.after(0, apply)
        threading.Thread(target=task, daemon=True).start()

    def _distant_clip_send(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        try:
            text = self.clipboard_get()
        except Exception:
            self._dist_log("✖  Votre presse-papier est vide (ou non-texte)."); return
        def task():
            resp = self._remote_client.send({"type": "set_clipboard", "text": text})
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            ok = resp.get("ok"); msg = resp.get("msg", "")
            preview = text[:60].replace("\n", " ") + ("…" if len(text) > 60 else "")
            self.after(0, lambda: self._dist_log(
                f"{'✔' if ok else '✖'}  {msg}" + (f" : {preview}" if ok else "")))
        threading.Thread(target=task, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # CHAT TEXTE (entre les 2 PC)
    # ════════════════════════════════════════════════════════
    def _render_chat(self, scroll, log, my_name):
        for w in scroll.winfo_children():
            w.destroy()
        if not log:
            ctk.CTkLabel(scroll, text="Aucun message. Écrivez pour commencer 💬",
                         font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
        for m in log:
            mine = (m.get("sender") == my_name)
            row = ctk.CTkFrame(scroll, fg_color="transparent")
            row.pack(fill="x", pady=2, padx=4)
            bubble = ctk.CTkFrame(row, fg_color=GREEN2 if mine else self.RAISED, corner_radius=12)
            bubble.pack(side="right" if mine else "left", padx=4)
            if not mine:
                ctk.CTkLabel(bubble, text=m.get("sender", "?"), font=FONT_TINY,
                             text_color=CYAN).pack(anchor="w", padx=10, pady=(4, 0))
            ctk.CTkLabel(bubble, text=m.get("text", ""), font=FONT_SMALL, text_color=self.TEXT,
                         wraplength=320, justify="left").pack(anchor="w", padx=10, pady=(2, 0))
            ctk.CTkLabel(bubble, text=m.get("ts", ""), font=FONT_TINY,
                         text_color=self.TEXT if mine else self.MUTED).pack(anchor="e", padx=10, pady=(0, 4))
        try:
            scroll.after(60, lambda: scroll._parent_canvas.yview_moveto(1.0))
        except Exception:
            log_ignored()

    def _chat_window(self, title, on_send, get_log, my_name, on_close=None):
        win = ctk.CTkToplevel(self)
        win.title(title); win.geometry("440x560"); win.configure(fg_color=self.BG)
        ctk.CTkLabel(win, text=title, font=FONT_HEAD, text_color=self.TEXT).pack(pady=(12, 6))
        scroll = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        scroll.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        bottom = ctk.CTkFrame(win, fg_color="transparent"); bottom.pack(fill="x", padx=10, pady=(0, 12))
        entry = ctk.CTkEntry(bottom, placeholder_text="Votre message…", font=FONT_BODY,
                             fg_color=self.SURFACE, text_color=self.TEXT, border_color=self.BORDER, height=40)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        def send(*_):
            txt = entry.get().strip()
            if not txt: return
            entry.delete(0, "end")
            on_send(txt)
        entry.bind("<Return>", send)
        ctk.CTkButton(bottom, text="➤", width=46, height=40, command=send,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_HEAD, corner_radius=8).pack(side="left")
        def close():
            if on_close: on_close()
            try: win.destroy()
            except Exception: log_ignored()
        win.protocol("WM_DELETE_WINDOW", close)
        win.after(120, lambda: entry.focus_set())
        return win, scroll

    def _chat_push(self, sender, text):
        with self._chat_lock:
            self._chat_log.append({"sender": sender, "text": text,
                                   "ts": datetime.now().strftime("%H:%M")})

    def _host_chat_incoming(self, sender, text):
        self._chat_push(sender, text)
        self._host_chat_show()
        self._host_chat_render()
        try: self._notify_alert(f"💬 {sender} : {text[:40]}")
        except Exception: log_ignored()

    def _host_chat_show(self):
        if self._host_chat_win is not None:
            try:
                self._host_chat_win.deiconify(); self._host_chat_win.lift(); return
            except Exception:
                self._host_chat_win = None
        def on_send(txt):
            self._chat_push(socket.gethostname(), txt)
            self._host_chat_render()
        def on_close():
            self._host_chat_win = None
        win, scroll = self._chat_window("💬  Chat — PC contrôlé", on_send,
                                        lambda: self._chat_log, socket.gethostname(), on_close)
        self._host_chat_win = win
        self._host_chat_scroll = scroll
        self._host_chat_render()

    def _host_chat_render(self):
        if self._host_chat_win is None: return
        with self._chat_lock:
            log = list(self._chat_log)
        self._render_chat(self._host_chat_scroll, log, socket.gethostname())

    def _distant_chat(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Connectez-vous d'abord à un PC distant."); return
        if self._client_chat_win is not None:
            try:
                self._client_chat_win.deiconify(); self._client_chat_win.lift(); return
            except Exception:
                self._client_chat_win = None
        def on_send(txt):
            def task():
                resp = self._remote_client.send({"type": "chat_send", "from": socket.gethostname(), "text": txt})
                if resp is None:
                    self.after(0, self._handle_remote_disconnect); return
                self.after(0, self._client_chat_poll_once)
            threading.Thread(target=task, daemon=True).start()
        def on_close():
            self._chat_poll_active = False
            self._client_chat_win = None
        win, scroll = self._chat_window(f"💬  Chat — {self._remote_client.hostname}", on_send,
                                        lambda: self._chat_client_log, socket.gethostname(), on_close)
        self._client_chat_win = win
        self._client_chat_scroll = scroll
        self._client_chat_render()
        self._chat_poll_active = True
        self._client_chat_poll()

    def _client_chat_poll_once(self):
        if not self._remote_client.connected:
            return
        def task():
            resp = self._remote_client.send({"type": "chat_poll", "since": self._chat_client_seen})
            if resp and resp.get("type") == "chat":
                msgs = resp.get("messages", [])
                if msgs:
                    self._chat_client_seen = resp.get("total", self._chat_client_seen + len(msgs))
                    self._chat_client_log.extend(msgs)
                    self.after(0, self._client_chat_render)
        threading.Thread(target=task, daemon=True).start()

    def _client_chat_poll(self):
        if not self._chat_poll_active or not self._remote_client.connected:
            return
        self._client_chat_poll_once()
        self.after(1200, self._client_chat_poll)

    def _client_chat_render(self):
        if self._client_chat_win is None: return
        self._render_chat(self._client_chat_scroll, self._chat_client_log, socket.gethostname())

    # ════════════════════════════════════════════════════════
    # TRANSFERT DE FICHIERS À DISTANCE
    # ════════════════════════════════════════════════════════
    def _distant_files(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        if getattr(self, "_files_win", None) is not None:
            try: self._files_win.deiconify(); self._files_win.lift(); return
            except Exception: self._files_win = None
        win = ctk.CTkToplevel(self)
        win.title(f"Fichiers distants — {self._remote_client.hostname}")
        win.geometry("760x560"); win.configure(fg_color=self.BG)
        self._files_win = win
        self._remote_cwd = ""

        top = ctk.CTkFrame(win, fg_color=self.SURFACE, corner_radius=0); top.pack(fill="x")
        ti = ctk.CTkFrame(top, fg_color="transparent"); ti.pack(fill="x", padx=8, pady=6)
        ctk.CTkButton(ti, text="⬆  Parent", command=self._distant_files_parent,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=90, border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,6))
        ctk.CTkButton(ti, text="🔄", command=lambda: self._distant_browse(self._remote_cwd),
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=40, border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,6))
        ctk.CTkButton(ti, text="⬆  Envoyer un fichier", command=self._distant_upload,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=170).pack(side="left", padx=(0,6))
        ctk.CTkButton(ti, text="📂  Dossier reçu", command=self._open_download_dir,
                      fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=30, width=140).pack(side="left", padx=(0,6))
        self._files_drives = ctk.CTkFrame(ti, fg_color="transparent"); self._files_drives.pack(side="left")

        self._files_path_lbl = ctk.CTkLabel(win, text="📂  …", font=FONT_MONO, text_color=CYAN, anchor="w")
        self._files_path_lbl.pack(fill="x", padx=12, pady=(6,2))

        hint = ctk.CTkFrame(win, fg_color="#1a2a1a", corner_radius=6)
        hint.pack(fill="x", padx=12, pady=(0,4))
        ctk.CTkLabel(hint, text=f"  ⬇  Les fichiers téléchargés arrivent dans :  {self._distant_download_dir()}",
                     font=FONT_TINY, text_color="#88cc88", anchor="w").pack(fill="x", padx=8, pady=4)

        self._files_scroll = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        self._files_scroll.pack(fill="both", expand=True, padx=12, pady=(0,4))

        bottom = ctk.CTkFrame(win, fg_color="transparent"); bottom.pack(fill="x", padx=12, pady=(0,10))
        self._files_progress = ctk.CTkProgressBar(bottom, height=8, corner_radius=4,
                                                  progress_color=GREEN, fg_color=self.BORDER)
        self._files_progress.set(0); self._files_progress.pack(fill="x", pady=(0,4))
        self._files_status = ctk.CTkLabel(bottom, text="Prêt.", font=FONT_TINY, text_color=self.MUTED, anchor="w")
        self._files_status.pack(fill="x")

        def on_close():
            try: win.destroy()
            except Exception: log_ignored()
            self._files_win = None
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._distant_browse("")

    def _distant_files_parent(self):
        if not self._remote_cwd: return
        parent = os.path.dirname(self._remote_cwd.rstrip("\\/"))
        self._distant_browse(parent)

    def _distant_browse(self, path):
        if not self._remote_client.connected: return
        def task():
            resp = self._remote_client.send({"type": "list_dir", "path": path})
            if resp is None:
                self.after(0, self._handle_remote_disconnect); return
            self.after(0, lambda: self._render_dir(resp))
        threading.Thread(target=task, daemon=True).start()

    def _render_dir(self, resp):
        if getattr(self, "_files_win", None) is None: return
        if not resp.get("ok"):
            msg = resp.get("msg", "erreur")
            if resp.get("type") == "error" or "inconnue" in str(msg).lower():
                msg = "⚠ PC distant en version trop ancienne — mettez à jour PC Tool des 2 côtés."
            self._files_status.configure(text=f"✖  {msg}")
            for w in self._files_scroll.winfo_children(): w.destroy()
            ctk.CTkLabel(self._files_scroll, text=msg, font=FONT_SMALL,
                         text_color=ORANGE, wraplength=600).pack(pady=20)
            return
        self._remote_cwd = resp["path"]
        self._files_path_lbl.configure(text=f"📂  {self._remote_cwd}")
        for w in self._files_scroll.winfo_children(): w.destroy()
        for w in self._files_drives.winfo_children(): w.destroy()
        for drv in resp.get("drives", []):
            ctk.CTkButton(self._files_drives, text=drv, width=44, height=30,
                          command=lambda d=drv: self._distant_browse(d),
                          fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                          font=FONT_TINY, corner_radius=6, border_width=1, border_color=self.BORDER).pack(side="left", padx=2)
        entries = resp.get("entries", [])
        if not entries:
            ctk.CTkLabel(self._files_scroll, text="(dossier vide)", font=FONT_SMALL, text_color=self.MUTED).pack(pady=10)
        for e in entries:
            row = ctk.CTkFrame(self._files_scroll, fg_color=self.RAISED, corner_radius=6)
            row.pack(fill="x", pady=1)
            ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=8, pady=4)
            if e["dir"]:
                ctk.CTkButton(ri, text=f"📁  {e['name']}", anchor="w",
                              command=lambda n=e["name"]: self._distant_browse(os.path.join(self._remote_cwd, n)),
                              fg_color="transparent", hover_color=self.CARD, text_color=self.TEXT,
                              font=FONT_SMALL, corner_radius=6, height=28).pack(side="left", fill="x", expand=True)
            else:
                ctk.CTkLabel(ri, text=f"📄  {e['name']}", anchor="w", font=FONT_SMALL,
                             text_color=self.MUTED).pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(ri, text=self._fmt_size(e["size"]), font=FONT_TINY,
                             text_color=self.MUTED, width=90).pack(side="left", padx=4)
                ctk.CTkButton(ri, text="⬇", width=34, height=26,
                              command=lambda n=e["name"]: self._distant_download(os.path.join(self._remote_cwd, n), n),
                              fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                              font=FONT_SMALL, corner_radius=6).pack(side="left", padx=2)

    @staticmethod
    def _fmt_size(n):
        for unit in ("o","Ko","Mo","Go"):
            if n < 1024: return f"{n:.0f} {unit}"
            n /= 1024
        return f"{n:.1f} To"

    def _distant_download_dir(self):
        d = os.path.join(os.path.expanduser("~"), "PCTool_Recu")
        try: os.makedirs(d, exist_ok=True)
        except Exception: log_ignored()
        return d

    def _open_download_dir(self):
        try: os.startfile(self._distant_download_dir())
        except Exception as e: self._dist_log(f"✖  {e}")

    def _distant_download(self, remote_path, name):
        save_dir = self._distant_download_dir()
        local_path = os.path.join(save_dir, name)
        self._files_status.configure(text=f"⬇  Téléchargement de {name}…")
        self._dist_log(f"⬇  Téléchargement de « {name} » → {save_dir}")
        def task():
            import base64
            offset = 0; CHUNK = 1024 * 1024
            try:
                with open(local_path, "wb") as f:
                    while True:
                        resp = self._remote_client.send(
                            {"type": "download_chunk", "path": remote_path, "offset": offset, "size": CHUNK},
                            timeout=30)
                        if resp is None:
                            self.after(0, self._handle_remote_disconnect); return
                        if not resp.get("ok"):
                            self.after(0, lambda: (
                                self._files_status.configure(text=f"✖  {resp.get('msg','')}"),
                                self._dist_log(f"✖  Échec téléchargement : {resp.get('msg','')}"))); return
                        data = base64.b64decode(resp["data"])
                        f.write(data); offset += len(data)
                        total = resp.get("total", 1) or 1
                        frac = min(offset / total, 1.0)
                        self.after(0, lambda fr=frac, o=offset, t=total: (
                            self._files_progress.set(fr),
                            self._files_status.configure(text=f"⬇  {self._fmt_size(o)} / {self._fmt_size(t)}")))
                        if resp.get("eof"): break
                def done():
                    self._files_progress.set(1.0)
                    self._files_status.configure(text=f"✔  Reçu dans : {save_dir}")
                    self._dist_log(f"✔  Fichier reçu : {local_path}")
                    try: subprocess.Popen(f'explorer /select,"{local_path}"')
                    except Exception: log_ignored()
                self.after(0, done)
            except Exception as e:
                self.after(0, lambda e=e: (
                    self._files_status.configure(text=f"✖  {e}"),
                    self._dist_log(f"✖  Erreur téléchargement : {e}")))
        threading.Thread(target=task, daemon=True).start()

    def _distant_upload(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Non connecté."); return
        from tkinter import filedialog
        path = filedialog.askopenfilename(title="Choisir un fichier à envoyer")
        if not path: return
        name = os.path.basename(path)
        dest = os.path.join(self._remote_cwd, name) if self._remote_cwd else name
        self._files_status.configure(text=f"⬆  Envoi de {name}…")
        def task():
            import base64
            CHUNK = 1024 * 1024
            try:
                total = os.path.getsize(path); sent = 0; first = True
                with open(path, "rb") as f:
                    while True:
                        data = f.read(CHUNK)
                        if not data:
                            if first:
                                self._remote_client.send({"type": "upload_chunk", "dest": dest, "first": True, "data": ""}, timeout=30)
                            break
                        b64 = base64.b64encode(data).decode("ascii")
                        resp = self._remote_client.send({"type": "upload_chunk", "dest": dest, "first": first, "data": b64}, timeout=30)
                        first = False
                        if resp is None:
                            self.after(0, self._handle_remote_disconnect); return
                        if not resp.get("ok"):
                            self.after(0, lambda: self._files_status.configure(text=f"✖  {resp.get('msg','')}")); return
                        sent += len(data)
                        frac = min(sent / (total or 1), 1.0)
                        self.after(0, lambda fr=frac, s=sent, t=total: (
                            self._files_progress.set(fr),
                            self._files_status.configure(text=f"⬆  {self._fmt_size(s)} / {self._fmt_size(t)}")))
                self.after(0, lambda: (
                    self._files_progress.set(1.0),
                    self._files_status.configure(text=f"✔  Envoyé : {dest}"),
                    self._dist_log(f"✔  Fichier envoyé : {dest}"),
                    self._distant_browse(self._remote_cwd)))
            except Exception as e:
                self.after(0, lambda e=e: self._files_status.configure(text=f"✖  {e}"))
        threading.Thread(target=task, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PAGE  GESTIONNAIRE DE DÉMARRAGE
    # ════════════════════════════════════════════════════════
    def _build_page_demarrage(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Démarrage"] = page
        self._mk_section_title(page, "🚀  Gestionnaire de démarrage")

        info = ctk.CTkFrame(page, fg_color="#1a2333", corner_radius=8)
        info.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkLabel(info, text="  ℹ️  Active/désactive les programmes lancés au démarrage de Windows. "
                     "Désactiver les inutiles accélère le démarrage. (Même mécanisme que le Gestionnaire des tâches.)",
                     font=FONT_SMALL, text_color="#8aa6d6", wraplength=950).pack(padx=12, pady=8)

        hb = ctk.CTkFrame(page, fg_color="transparent"); hb.pack(fill="x", padx=14, pady=(0,6))
        self._startup_count_lbl = ctk.CTkLabel(hb, text="Chargement…", font=FONT_BODY, text_color=self.TEXT)
        self._startup_count_lbl.pack(side="left")
        ctk.CTkButton(hb, text="🔄  Actualiser", command=self._load_startup_entries,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED, font=FONT_SMALL,
                      corner_radius=8, height=30, width=120, border_width=1, border_color=self.BORDER).pack(side="right")

        ph = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); ph.pack(fill="x", padx=14)
        phi = ctk.CTkFrame(ph, fg_color="transparent"); phi.pack(fill="x", padx=10, pady=6)
        for txt, w in [("État",70),("Programme",240),("Origine",130),("Commande",360)]:
            ctk.CTkLabel(phi, text=txt, font=(UI_FONT,11,"bold"), text_color=self.MUTED, width=w, anchor="w").pack(side="left", padx=4)

        self._startup_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG)
        self._startup_scroll.pack(fill="both", expand=True, padx=14, pady=(0,14))
        ctk.CTkLabel(self._startup_scroll, text="Cliquez sur « Actualiser » pour charger.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
        self.after(150, self._load_startup_entries)

    def _startup_sources(self):
        import winreg
        RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
        APP = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
        APP32 = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run32"
        return [
            (winreg.HKEY_CURRENT_USER,  RUN, winreg.HKEY_CURRENT_USER,  APP,   "Utilisateur"),
            (winreg.HKEY_LOCAL_MACHINE, RUN, winreg.HKEY_LOCAL_MACHINE, APP,   "Système"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Wow6432Node\Microsoft\Windows\CurrentVersion\Run",
             winreg.HKEY_LOCAL_MACHINE, APP32, "Système (32-bit)"),
        ]

    def _load_startup_entries(self):
        self._startup_count_lbl.configure(text="Chargement…")
        def task():
            import winreg
            entries = []
            for hive, run_path, app_hive, app_path, scope in self._startup_sources():
                try:
                    key = winreg.OpenKey(hive, run_path)
                except Exception:
                    continue
                i = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, i); i += 1
                    except OSError:
                        break
                    enabled = self._startup_is_enabled(app_hive, app_path, name)
                    entries.append({"kind": "reg", "name": name, "cmd": str(value), "scope": scope,
                                    "hive": hive, "run_path": run_path,
                                    "app_hive": app_hive, "app_path": app_path, "enabled": enabled})
                try: winreg.CloseKey(key)
                except Exception: log_ignored()
            folders = [
                (os.path.join(os.environ.get("APPDATA",""), r"Microsoft\Windows\Start Menu\Programs\Startup"),
                 winreg.HKEY_CURRENT_USER, "Dossier (utilisateur)"),
                (os.path.join(os.environ.get("PROGRAMDATA",""), r"Microsoft\Windows\Start Menu\Programs\Startup"),
                 winreg.HKEY_LOCAL_MACHINE, "Dossier (commun)"),
            ]
            APPF = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\StartupFolder"
            for folder, app_hive, scope in folders:
                if not folder or not os.path.isdir(folder): continue
                for fn in os.listdir(folder):
                    if fn.lower().endswith((".ini",)): continue
                    enabled = self._startup_is_enabled(app_hive, APPF, fn)
                    entries.append({"kind": "folder", "name": os.path.splitext(fn)[0], "cmd": os.path.join(folder, fn),
                                    "scope": scope, "app_hive": app_hive, "app_path": APPF,
                                    "fname": fn, "enabled": enabled})
            entries.sort(key=lambda e: (not e["enabled"], e["name"].lower()))
            self.after(0, lambda: self._render_startup_entries(entries))
        threading.Thread(target=task, daemon=True).start()

    def _startup_is_enabled(self, app_hive, app_path, name):
        import winreg
        try:
            key = winreg.OpenKey(app_hive, app_path)
            val, _ = winreg.QueryValueEx(key, name)
            winreg.CloseKey(key)
            return not (len(val) >= 1 and val[0] == 0x03)
        except FileNotFoundError:
            return True
        except Exception:
            return True

    def _render_startup_entries(self, entries):
        for w in self._startup_scroll.winfo_children(): w.destroy()
        n_on = sum(1 for e in entries if e["enabled"])
        n_off = len(entries) - n_on
        self._startup_count_lbl.configure(
            text=f"{len(entries)} programme(s)   •   {n_on} activé(s)   •   {n_off} désactivé(s)")
        if not entries:
            ctk.CTkLabel(self._startup_scroll, text="Aucun programme au démarrage trouvé.",
                         font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
            return
        for i, e in enumerate(entries):
            row = ctk.CTkFrame(self._startup_scroll, fg_color=self.RAISED if i%2==0 else self.CARD, corner_radius=4)
            row.pack(fill="x", pady=1)
            ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=10, pady=5)
            var = ctk.BooleanVar(value=e["enabled"])
            sw = ctk.CTkSwitch(ri, text="", variable=var, width=50,
                               fg_color=self.BORDER, progress_color=GREEN, button_color=self.TEXT,
                               command=lambda en=e, v=var: self._toggle_startup(en, v))
            sw.pack(side="left", padx=(0,8))
            ctk.CTkLabel(ri, text=e["name"][:34], font=FONT_SMALL,
                         text_color=self.TEXT if e["enabled"] else self.MUTED, width=240, anchor="w").pack(side="left", padx=4)
            badge = {"Utilisateur":BLUE, "Système":PURPLE, "Système (32-bit)":PURPLE,
                     "Dossier (utilisateur)":CYAN, "Dossier (commun)":CYAN}.get(e["scope"], self.MUTED)
            ctk.CTkLabel(ri, text=e["scope"], font=FONT_TINY, text_color=badge, width=130, anchor="w").pack(side="left", padx=4)
            ctk.CTkLabel(ri, text=e["cmd"][:60], font=FONT_TINY, text_color=self.MUTED, width=360, anchor="w").pack(side="left", padx=4)

    def _toggle_startup(self, entry, var):
        import winreg
        enable = var.get()
        data = bytes([0x02 if enable else 0x03, 0,0,0]) + b"\x00"*8
        name = entry["name"] if entry["kind"] == "reg" else entry.get("fname", entry["name"])
        try:
            key = winreg.CreateKey(entry["app_hive"], entry["app_path"])
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, data)
            winreg.CloseKey(key)
            entry["enabled"] = enable
            self._log(f"🚀  Démarrage : « {entry['name']} » {'activé' if enable else 'désactivé'}.")
            self.after(50, self._load_startup_entries)
        except PermissionError:
            var.set(entry["enabled"])
            self._log("✖  Accès refusé — lancez PC Tool en administrateur pour modifier ce programme.\n")
        except Exception as e:
            var.set(entry["enabled"])
            self._log_exc("toggle_startup", e)

    # ════════════════════════════════════════════════════════
    # PAGE  TÉLÉCHARGEUR YOUTUBE
    # ════════════════════════════════════════════════════════
    def _build_page_youtube(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Téléchargeur"] = page
        self._mk_section_title(page, "⬇  Téléchargeur YouTube")

        if not YT_AVAILABLE:
            warn = ctk.CTkFrame(page, fg_color="#2a1a1a", corner_radius=8)
            warn.pack(fill="x", padx=14, pady=(0,10))
            ctk.CTkLabel(warn, text="  ⚠️  Module pytubefix non installé. Exécutez :  pip install pytubefix",
                         font=FONT_SMALL, text_color="#ffaa88").pack(padx=12, pady=10)

        card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=1, border_color=RED2)
        card.pack(fill="x", padx=14, pady=(0,10))
        ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(padx=16, pady=16, fill="x")

        ctk.CTkLabel(ci, text="🎬  Télécharger une vidéo ou un son YouTube",
                     font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w", pady=(0,10))

        ctk.CTkLabel(ci, text="Lien YouTube :", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w")
        self._yt_url = ctk.CTkEntry(ci, placeholder_text="https://www.youtube.com/watch?v=…",
                                    fg_color=self.SURFACE, text_color=self.TEXT,
                                    border_color=self.BORDER, font=FONT_BODY, height=40)
        self._yt_url.pack(fill="x", pady=(2,10))

        opt = ctk.CTkFrame(ci, fg_color="transparent"); opt.pack(fill="x", pady=(0,10))
        ctk.CTkLabel(opt, text="Format :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,8))
        self._yt_format = ctk.CTkOptionMenu(opt, values=["MP4 (Vidéo)", "MP3 (Audio)"],
                                            fg_color=BLUE, button_color=BLUE2,
                                            dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                                            font=FONT_SMALL, width=160)
        self._yt_format.set("MP4 (Vidéo)"); self._yt_format.pack(side="left", padx=(0,16))

        ctk.CTkLabel(opt, text="Dossier :", font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,8))
        self._yt_folder = ctk.CTkOptionMenu(opt, values=["Auto (Vidéos/Musique)", "Bureau", "Téléchargements"],
                                            fg_color=self.RAISED, button_color=self.CARD,
                                            dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                                            font=FONT_SMALL, width=180)
        self._yt_folder.set("Auto (Vidéos/Musique)"); self._yt_folder.pack(side="left")

        self._yt_title_lbl = ctk.CTkLabel(ci, text="", font=FONT_SMALL, text_color=CYAN, anchor="w", wraplength=700)
        self._yt_title_lbl.pack(anchor="w", pady=(0,6))

        self._yt_progress = ctk.CTkProgressBar(ci, height=12, corner_radius=6,
                                               progress_color=RED2, fg_color=self.BORDER)
        self._yt_progress.set(0); self._yt_progress.pack(fill="x", pady=(0,4))
        self._yt_status = ctk.CTkLabel(ci, text="En attente…", font=FONT_SMALL, text_color=self.MUTED, anchor="w")
        self._yt_status.pack(anchor="w", pady=(0,10))

        btn_row = ctk.CTkFrame(ci, fg_color="transparent"); btn_row.pack(anchor="w")
        self._yt_btn = ctk.CTkButton(btn_row, text="⬇  Lancer le téléchargement",
                                     command=self._yt_start,
                                     fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                                     font=FONT_BODY, corner_radius=10, height=44, width=240)
        self._yt_btn.pack(side="left", padx=(0,10))
        ctk.CTkButton(btn_row, text="📂  Ouvrir le dossier", command=self._yt_open_folder,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=10, height=44, width=170,
                      border_width=1, border_color=self.BORDER).pack(side="left")

        ctk.CTkLabel(page, text="  ℹ️  MP4 télécharge la meilleure résolution disponible. MP3 extrait l'audio uniquement.",
                     font=FONT_TINY, text_color=self.MUTED).pack(anchor="w", padx=14, pady=(4,8))

        self._yt_last_dir = self.save_path_default = os.path.join(os.path.expanduser("~"), "Videos")

    def _yt_resolve_dir(self, is_audio):
        choice = self._yt_folder.get()
        home = os.path.expanduser("~")
        if choice == "Bureau":
            path = os.path.join(home, "Desktop")
        elif choice == "Téléchargements":
            path = os.path.join(home, "Downloads")
        else:
            path = os.path.join(home, "Music" if is_audio else "Videos")
        try: os.makedirs(path, exist_ok=True)
        except Exception: log_ignored()
        return path

    def _yt_open_folder(self):
        try:
            d = getattr(self, "_yt_last_dir", os.path.join(os.path.expanduser("~"), "Videos"))
            if os.path.isdir(d): os.startfile(d)
        except Exception as e:
            self._log_exc("yt_open_folder", e)

    def _yt_start(self):
        if not YT_AVAILABLE:
            self._yt_status.configure(text="✖  pytubefix non installé.", text_color=RED); return
        url = self._yt_url.get().strip()
        if not url:
            self._yt_status.configure(text="✖  Lien vide !", text_color=RED); return
        self._yt_btn.configure(state="disabled")
        self._yt_progress.set(0)
        self._yt_title_lbl.configure(text="")
        self._yt_status.configure(text="🔎  Recherche de la vidéo…", text_color=self.TEXT)
        threading.Thread(target=self._yt_download, args=(url,), daemon=True).start()

    def _yt_on_progress(self, stream, chunk, bytes_remaining):
        try:
            total = stream.filesize or 1
            done = total - bytes_remaining
            frac = done / total
            self.after(0, lambda: (
                self._yt_progress.set(frac),
                self._yt_status.configure(text=f"⬇  Téléchargement : {int(frac*100)}%  "
                                               f"({done//1024**2}/{total//1024**2} Mo)", text_color=self.TEXT)))
        except Exception:
            log_ignored()

    def _yt_download(self, url):
        is_audio = self._yt_format.get() == "MP3 (Audio)"
        save_dir = self._yt_resolve_dir(is_audio)
        self._yt_last_dir = save_dir
        try:
            yt = YouTube(url, on_progress_callback=self._yt_on_progress)
            title = yt.title
            self.after(0, lambda: self._yt_title_lbl.configure(text=f"🎬  {title}"))

            if is_audio:
                self.after(0, lambda: self._yt_status.configure(text="🎵  Téléchargement audio…", text_color=self.TEXT))
                stream = yt.streams.get_audio_only()
            else:
                self.after(0, lambda: self._yt_status.configure(text="🎬  Téléchargement vidéo…", text_color=self.TEXT))
                stream = yt.streams.get_highest_resolution()

            out_file = stream.download(output_path=save_dir)

            if is_audio:
                base, _ = os.path.splitext(out_file)
                new_file = base + ".mp3"
                try:
                    if os.path.exists(new_file): os.remove(new_file)
                    os.rename(out_file, new_file)
                    out_file = new_file
                except Exception:
                    log_ignored()

            self.after(0, lambda: (
                self._yt_progress.set(1.0),
                self._yt_status.configure(text=f"✔  Terminé : {os.path.basename(out_file)}", text_color=GREEN)))
            self._log(f"✔  YouTube téléchargé : {out_file}\n")
        except Exception as e:
            self.after(0, lambda e=e: self._yt_status.configure(text=f"✖  Erreur : {e}", text_color=RED))
            self._log_exc("yt_download", e)
        finally:
            self.after(0, lambda: self._yt_btn.configure(state="normal"))

    # ════════════════════════════════════════════════════════
    # PAGE  HISTORIQUE
    # ════════════════════════════════════════════════════════
    def _legacy_build_page_historique(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Historique"] = page
        self._mk_section_title(page, "📋  Historique des actions")
        btn_row = ctk.CTkFrame(page, fg_color="transparent"); btn_row.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkButton(btn_row, text="🔄  Actualiser", command=self._legacy_refresh_historique,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                      font=FONT_SMALL, corner_radius=8, height=30, width=120,
                      border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,8))
        ctk.CTkButton(btn_row, text="🗑  Vider l'historique", command=self._legacy_clear_historique,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=160).pack(side="left")
        self.histo_box = ctk.CTkTextbox(page, fg_color=self.RAISED, text_color=self.TEXT,
                                        font=FONT_MONO, border_color=self.BORDER, border_width=1, corner_radius=8)
        self.histo_box.pack(fill="both", expand=True, padx=14, pady=(0,14))
        self._legacy_refresh_historique()

    def _legacy_refresh_historique(self):
        try:
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, "r", encoding="utf-8") as f: content = f.read()
                self.histo_box.delete("0.0","end"); self.histo_box.insert("end", content); self.histo_box.see("end")
            else:
                self.histo_box.delete("0.0","end"); self.histo_box.insert("end","Aucun historique enregistré.\n")
        except Exception as e: self._log_exc("refresh_historique", e)

    def _legacy_clear_historique(self):
        if not self._confirm("Effacer tout l'historique des actions ?\nCette action est irréversible."): return
        try:
            if os.path.exists(LOG_FILE): os.remove(LOG_FILE)
            self.histo_box.delete("0.0","end"); self.histo_box.insert("end","Historique effacé.\n")
        except Exception as e: self._log_exc("clear_historique", e)

    # ════════════════════════════════════════════════════════
    # HELPERS UI
    # ════════════════════════════════════════════════════════
    def _mk_section_title(self, parent, text, subtitle=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(16, 10))
        ctk.CTkFrame(row, width=5, height=38, corner_radius=3, fg_color=BLUE).pack(side="left", fill="y", padx=(0, 12))
        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left")
        ctk.CTkLabel(col, text=text, font=(UI_FONT, 20, "bold"), text_color=self.TEXT).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(col, text=subtitle, font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(1, 0))

    def _find_owner_page(self, widget):
        w = widget
        while w is not None:
            for name, page in self._pages.items():
                if page is w:
                    return name
            try:
                w = w.master
            except Exception:
                return None
        return None

    def _mk_btn_run(self, parent, text, desc, cmd, color=BLUE):
        return self._mk_action_card(parent, text, desc, cmd, "▶  Lancer", color, False)

    def _mk_btn_open(self, parent, text, desc, cmd):
        return self._mk_action_card(parent, text, desc, cmd, "↗  Ouvrir", None, True)

    def _mk_action_card(self, parent, text, desc, cmd, btn_text, color, ghost):
        wrapped = self._wrap_action(text, cmd)
        accent = color or BLUE
        frame = ctk.CTkFrame(parent, fg_color=self.CARD, corner_radius=12, border_width=1, border_color=self.BORDER)
        inner = ctk.CTkFrame(frame, fg_color="transparent")
        inner.pack(padx=14, pady=12, fill="both", expand=True)
        ctk.CTkLabel(inner, text=text, font=FONT_HEAD, text_color=self.TEXT, anchor="w",
                     wraplength=440, justify="left").pack(anchor="w")
        ctk.CTkLabel(inner, text=desc, font=FONT_SMALL, text_color=self.MUTED, anchor="w",
                     wraplength=440, justify="left").pack(anchor="w", pady=(3, 8))
        ctk.CTkButton(inner, text=btn_text, command=wrapped,
                      fg_color=self.RAISED if ghost else color, hover_color=self.BORDER if ghost else BLUE2,
                      text_color=self.TEXT if ghost else "#ffffff", font=FONT_SMALL, corner_radius=8,
                      height=32, width=130, border_width=1 if ghost else 0, border_color=self.BORDER).pack(anchor="w")

        def enter(_e=None):
            frame.configure(border_color=accent)
        def leave(_e=None):
            try:
                w = frame.winfo_containing(*frame.winfo_pointerxy())
                while w is not None:
                    if w is frame:
                        return
                    w = w.master
            except Exception:
                pass
            frame.configure(border_color=self.BORDER)
        frame.bind("<Enter>", enter)
        frame.bind("<Leave>", leave)
        page_name = self._find_owner_page(parent)
        if page_name:
            self._action_index.append((text, desc, page_name, wrapped))
        return frame

    # ════════════════════════════════════════════════════════
    # SANTÉ & CANVAS
    # ════════════════════════════════════════════════════════
    def _calc_health_score(self, cpu=None, ram=None):
        score = 100
        try:
            if cpu is None: cpu = psutil.cpu_percent()
            if ram is None: ram = psutil.virtual_memory().percent
            if cpu > 90: score -= 20
            elif cpu > 70: score -= 10
            if ram > 90: score -= 20
            elif ram > 75: score -= 10
            for mp in self._disk_mounts:
                try:
                    d = psutil.disk_usage(mp)
                    if d.percent > 95: score -= 15
                    elif d.percent > 85: score -= 5
                except Exception: log_ignored()
        except Exception: log_ignored()
        self._health_score = max(0, min(100, score))

    def _draw_canvas_graph(self):
        mapping = {
            "cpu":  (self._cpu_history, 100),
            "ram":  (self._ram_history, 100),
            "net":  (self._net_history, 10),
            "disk": (None,              100),
        }
        try:
            for key, (canvas, color, bg_col) in self._canvas_graphs.items():
                hist_data, max_val = mapping.get(key, (None, 100))
                if hist_data is None: continue
                hist = list(hist_data)
                canvas.delete("all")
                w = canvas.winfo_width(); h = canvas.winfo_height()
                if w < 4 or h < 4 or len(hist) < 2: continue
                step = w / (len(hist) - 1)
                ys = [h - (v / max_val) * (h - 4) - 2 for v in hist]
                xs = [i * step for i in range(len(hist))]
                poly = [xs[0], h]
                for x, y in zip(xs, ys): poly += [x, y]
                poly += [xs[-1], h]
                canvas.create_polygon(poly, fill=color, outline="", stipple="gray25")
                for i in range(len(hist) - 1):
                    canvas.create_line(xs[i], ys[i], xs[i+1], ys[i+1],
                                       fill=color, width=2, smooth=True)
        except Exception: log_ignored()

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Système
    # ════════════════════════════════════════════════════════
    def _ps_run(self, inner, timeout=25):
        cmd = ('powershell -NoProfile -ExecutionPolicy Bypass -Command '
               f'"[Console]::OutputEncoding=[Text.Encoding]::UTF8; {inner}"')
        try:
            p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            out, _ = p.communicate(timeout=timeout)
            return out.decode("utf-8", errors="replace")
        except Exception as e:
            return f"   (PowerShell erreur : {e})"

    def do_infos_all(self):
        def t():
            self._log("▶  Infos système complètes…")
            try:
                p = subprocess.Popen("systeminfo", shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=40)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("systeminfo", e)
            self._log(self._ps_run("Get-CimInstance Win32_Processor | "
                "Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | Format-List"))
            self._log(self._ps_run("Get-CimInstance Win32_PhysicalMemory | "
                "Select-Object @{N='Capacite_Go';E={[math]::Round($_.Capacity/1GB,1)}},Speed,Manufacturer | Format-List"))
        threading.Thread(target=t, daemon=True).start()

    def do_infos_cpu(self):
        def t():
            self._log("▶  Infos CPU…")
            try:
                self._log(self._ps_run("Get-CimInstance Win32_Processor | "
                    "Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | Format-List"))
                self._log(f"   Fréquence actuelle : {psutil.cpu_freq().current:.0f} MHz\n"
                          f"   Charge CPU         : {psutil.cpu_percent(interval=1)}%\n")
            except Exception as e: self._log_exc("infos_cpu", e)
        threading.Thread(target=t, daemon=True).start()

    def do_infos_gpu(self):
        def t():
            self._log("▶  Infos GPU…")
            try:
                self._log(self._ps_run("Get-CimInstance Win32_VideoController | "
                    "Select-Object Name,@{N='VRAM_Mo';E={[math]::Round($_.AdapterRAM/1MB)}},DriverVersion,VideoProcessor | Format-List"))
            except Exception as e: self._log_exc("infos_gpu", e)
        threading.Thread(target=t, daemon=True).start()

    def do_battery(self):
        def t():
            self._log("▶  Batterie…")
            try:
                bat = psutil.sensors_battery()
                if bat:
                    self._log(f"   Niveau   : {bat.percent:.0f}%\n"
                              f"   Branché  : {'Oui' if bat.power_plugged else 'Non'}\n"
                              f"   Temps    : {bat.secsleft//3600}h {(bat.secsleft%3600)//60}min\n")
                else:
                    self._log("   Aucune batterie détectée (PC de bureau ?)\n")
            except Exception as e: self._log_exc("battery", e)
        threading.Thread(target=t, daemon=True).start()

    def do_procs(self):
        def t():
            self._log("▶  Top 20 processus (CPU)…")
            try:
                procs = sorted(psutil.process_iter(["pid","name","cpu_percent","memory_percent"]),
                               key=lambda p: p.info["cpu_percent"], reverse=True)[:20]
                self._log(f"   {'PID':<8}{'NOM':<30}{'CPU%':>6}  {'RAM%':>6}")
                self._log("   " + "-"*55)
                for p in procs:
                    self._log(f"   {p.info['pid']:<8}{p.info['name'][:28]:<30}{p.info['cpu_percent']:>6.1f}  {p.info['memory_percent']:>6.1f}")
                self._log("")
            except Exception as e: self._log_exc("do_procs", e)
        threading.Thread(target=t, daemon=True).start()

    def do_uptime(self):
        try:
            delta = datetime.now() - datetime.fromtimestamp(self._boot_time)
            j, r = divmod(int(delta.total_seconds()), 86400)
            h, r = divmod(r, 3600); m, s = divmod(r, 60)
            self._log(f"   Uptime : {j}j {h}h {m}min {s}s\n   Démarré le : {datetime.fromtimestamp(self._boot_time).strftime('%d/%m/%Y à %H:%M:%S')}\n")
        except Exception as e: self._log_exc("uptime", e)

    def do_temps(self):
        def t():
            self._log("▶  Températures…")
            if hasattr(psutil, "sensors_temperatures"):
                try:
                    temps = psutil.sensors_temperatures()
                    if temps:
                        for name, entries in temps.items():
                            for e in entries:
                                self._log(f"   {name} — {e.label or 'core'} : {e.current:.1f}°C")
                        self._log(""); return
                except Exception:
                    log_ignored()
            try:
                out = self._ps_run(
                    "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
                    "-ErrorAction SilentlyContinue | ForEach-Object "
                    "{ [math]::Round(($_.CurrentTemperature/10)-273.15,1) }", timeout=15).strip()
                vals = [v for v in out.split() if v.replace('.', '').replace('-', '').isdigit()]
                if vals:
                    for i, v in enumerate(vals):
                        self._log(f"   Zone thermique {i+1} : {v}°C")
                    self._log("")
                else:
                    self._log("   ⚠  Capteurs non accessibles via Windows.")
                    self._log("   Astuce : utilisez HWiNFO ou Core Temp pour lire les températures CPU/GPU.\n")
            except Exception as e:
                self._log_exc("temperatures", e)
        threading.Thread(target=t, daemon=True).start()

    def do_disque(self):
        def t():
            self._log("▶  Informations disques…")
            try:
                for part in psutil.disk_partitions():
                    try:
                        u = psutil.disk_usage(part.mountpoint)
                        self._log(f"   {part.mountpoint}  fs={part.fstype}  "
                                  f"{u.used//1024**3}/{u.total//1024**3} Go  ({u.percent}%)")
                    except Exception: log_ignored()
                io = psutil.disk_io_counters()
                if io:
                    self._log(f"\n   Lecture : {io.read_bytes//1024**2} Mo   Écriture : {io.write_bytes//1024**2} Mo\n")
            except Exception as e: self._log_exc("disque", e)
        threading.Thread(target=t, daemon=True).start()

    def do_drivers(self):
        def t():
            self._log("▶  Drivers signés / non signés (peut prendre du temps)…")
            try:
                p = subprocess.Popen("driverquery /FO CSV /SI", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=60)
                self._log(out.decode("cp850", errors="replace")[:4000])
            except Exception as e: self._log_exc("drivers", e)
        self._run_bg("Liste des drivers", t)

    def do_startup(self):
        def t():
            self._log("▶  Programmes au démarrage…")
            try:
                p = subprocess.Popen("reg query HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run",
                                     shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=15)
                self._log(out.decode("cp850", errors="replace"))
                p2 = subprocess.Popen("reg query HKCU\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run",
                                      shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out2, _ = p2.communicate(timeout=15)
                self._log(out2.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("startup", e)
        threading.Thread(target=t, daemon=True).start()

    def do_winver(self):
        def t():
            self._log("▶  Version Windows…")
            try:
                p = subprocess.Popen("ver", shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=5)
                self._log(out.decode("cp850", errors="replace"))
                import platform
                self._log(f"   {platform.system()} {platform.release()} build {platform.version()}\n")
            except Exception as e: self._log_exc("winver", e)
        threading.Thread(target=t, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Nettoyage
    # ════════════════════════════════════════════════════════
    def do_quick_clean(self):
        self._do_clean_temp_silent()
        self._do_recycle_silent()
        self.do_flush_dns()

    def do_repair_all(self):
        def t():
            self._log("▶  Réparation système (SFC + DISM)…")
            cmds = [("sfc /scannow", 120), ("DISM /Online /Cleanup-Image /RestoreHealth", 300)]
            for cmd, timeout in cmds:
                self._log(f"   ▷ {cmd}")
                try:
                    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    out, _ = p.communicate(timeout=timeout)
                    self._log(out.decode("cp850", errors="replace")[:2000])
                except subprocess.TimeoutExpired:
                    p.kill(); self._log(f"   ⏱  Timeout {cmd[:20]}\n")
                except Exception as e: self._log_exc(cmd[:20], e)
            self._log("✔  Réparation terminée.\n")
        self._run_bg("Réparation système (SFC + DISM)", t)

    def do_clean_temp(self):
        def t():
            self._log("▶  Nettoyage des fichiers temporaires…")
            count, freed = self._do_clean_temp_silent(logged=True)
            self._log(f"✔  {count} fichier(s) supprimé(s) — {freed//1024**2} Mo libérés.\n")
        threading.Thread(target=t, daemon=True).start()

    def _do_clean_temp_silent(self, logged=False):
        dirs = [os.environ.get("TEMP",""), os.environ.get("TMP",""),
                os.path.join(os.environ.get("WINDIR","C:\\Windows"), "Temp")]
        protected = ""
        if getattr(sys, "frozen", False):
            protected = os.path.normcase(getattr(sys, "_MEIPASS", ""))
        count, freed = 0, 0
        for d in dirs:
            if not d or not os.path.isdir(d): continue
            for root, dirs_s, files in os.walk(d):
                if protected and os.path.normcase(root).startswith(protected):
                    dirs_s[:] = []
                    continue
                dirs_s[:] = [sd for sd in dirs_s if not sd.upper().startswith("_MEI")]
                for f in files:
                    fp = os.path.join(root, f)
                    try:
                        freed += os.path.getsize(fp); os.remove(fp); count += 1
                    except Exception: log_ignored()
        return count, freed

    def do_big_files(self):
        def t():
            self._log("▶  Recherche des gros fichiers (>100 Mo) dans C:\\Users…")
            found = []
            base = os.path.join(os.environ.get("USERPROFILE","C:\\Users"), "")
            try:
                for root, dirs_s, files in os.walk(base):
                    dirs_s[:] = [d for d in dirs_s if d not in {"AppData","$RECYCLE.BIN"}]
                    for f in files:
                        fp = os.path.join(root, f)
                        try:
                            sz = os.path.getsize(fp)
                            if sz > 100 * 1024**2: found.append((sz, fp))
                        except Exception: log_ignored()
            except Exception: log_ignored()
            found.sort(reverse=True)
            for sz, fp in found[:20]: self._log(f"   {sz//1024**2:>5} Mo  {fp[:80]}")
            self._log(f"\n✔  {len(found)} fichier(s) >100Mo trouvé(s).\n")
        self._run_bg("Recherche des gros fichiers", t)

    def do_clean_restore(self):
        if not self._confirm("Supprimer tous les points de restauration système (sauf le dernier) ?"): return
        def t():
            self._log("▶  Suppression des anciens points de restauration…")
            try:
                p = subprocess.Popen("vssadmin delete shadows /for=C: /oldest /quiet",
                                     shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=60)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("clean_restore", e)
        threading.Thread(target=t, daemon=True).start()

    def do_create_restore_point(self):
        def t():
            self._log("▶  Création d'un point de restauration…")
            if not is_admin():
                self._log("✖  Droits administrateur requis : relancez PC Tool en tant qu'administrateur.\n")
                return
            try:
                cmd = ('powershell -Command "Checkpoint-Computer -Description \'PCTool\' -RestorePointType \'MODIFY_SETTINGS\'"')
                p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=60)
                self._log(out.decode("cp850", errors="replace"))
                self._log("✔  Point de restauration créé.\n")
            except Exception as e: self._log_exc("restore_point", e)
        self._run_bg("Création point de restauration", t)

    def do_winget(self):
        def t():
            self._log("▶  Mise à jour des applications (winget)…")
            try:
                p = subprocess.Popen("winget upgrade --all --silent --accept-package-agreements --accept-source-agreements",
                                     shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=300)
                self._log(out.decode("cp850", errors="replace"))
                self._log("✔  Terminé.\n")
            except Exception as e: self._log_exc("winget", e)
        self._run_bg("Mise à jour des applications (winget)", t)

    def do_chkdsk(self):
        def t():
            self._log("▶  Vérification du disque (chkdsk C:)…")
            try:
                p = subprocess.Popen("chkdsk C: /scan", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=120)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("chkdsk", e)
        self._run_bg("Vérification du disque (chkdsk)", t)

    def do_recycle(self):
        def t():
            self._log("▶  Vidage de la corbeille…")
            n, freed = self._do_recycle_silent()
            self._log(f"✔  {n} élément(s) supprimé(s) — {freed//1024**2} Mo libérés.\n")
        threading.Thread(target=t, daemon=True).start()

    def _do_recycle_silent(self):
        n, freed = 0, 0
        try:
            rb = os.path.expandvars(r"C:\$RECYCLE.BIN")
            for root, dirs_s, files in os.walk(rb):
                for f in files:
                    fp = os.path.join(root, f)
                    try: freed += os.path.getsize(fp); os.remove(fp); n += 1
                    except Exception: log_ignored()
        except Exception: log_ignored()
        return n, freed

    def do_cleanmgr(self):
        try: subprocess.Popen("cleanmgr /sageset:1", shell=True)
        except Exception as e: self._log_exc("cleanmgr", e)

    # ════════════════════════════════════════════════════════
    # DÉTECTEUR DE DOUBLONS
    # ════════════════════════════════════════════════════════
    def do_find_duplicates(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory(title="Choisir un dossier à analyser pour les doublons")
        if not folder: return

        win = ctk.CTkToplevel(self)
        win.title("Détecteur de doublons"); win.geometry("820x600")
        win.configure(fg_color=self.BG)
        self._dup_win = win
        self._dup_vars = []

        head = ctk.CTkFrame(win, fg_color=self.SURFACE, corner_radius=0); head.pack(fill="x")
        hi = ctk.CTkFrame(head, fg_color="transparent"); hi.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(hi, text="🔍  Doublons", font=FONT_HEAD, text_color=self.TEXT).pack(side="left")
        self._dup_status = ctk.CTkLabel(hi, text="Analyse en cours…", font=FONT_SMALL, text_color=ORANGE)
        self._dup_status.pack(side="left", padx=12)
        self._dup_del_btn = ctk.CTkButton(hi, text="🗑  Supprimer la sélection",
                                          command=self._dup_delete_selected, state="disabled",
                                          fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                                          font=FONT_SMALL, corner_radius=8, height=32, width=200)
        self._dup_del_btn.pack(side="right")

        ctk.CTkLabel(win, text=f"📂  {folder}", font=FONT_MONO, text_color=CYAN, anchor="w").pack(fill="x", padx=12, pady=(6,2))
        self._dup_bar = ctk.CTkProgressBar(win, height=6, corner_radius=3, progress_color=BLUE, fg_color=self.BORDER)
        self._dup_bar.set(0); self._dup_bar.pack(fill="x", padx=12, pady=(0,6))
        self._dup_scroll = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        self._dup_scroll.pack(fill="both", expand=True, padx=12, pady=(0,12))

        def on_close():
            self._dup_cancel = True
            try: win.destroy()
            except Exception: log_ignored()
            self._dup_win = None
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._dup_cancel = False

        def task():
            import hashlib
            from collections import defaultdict
            size_map = defaultdict(list)
            count = 0
            for root, dirs, files in os.walk(folder):
                if self._dup_cancel: return
                for fn in files:
                    fp = os.path.join(root, fn)
                    try:
                        sz = os.path.getsize(fp)
                        if sz > 0: size_map[sz].append(fp)
                        count += 1
                    except Exception: log_ignored()
            candidates = {sz: ps for sz, ps in size_map.items() if len(ps) > 1}
            hash_map = defaultdict(list)
            done = 0; total_groups = max(1, len(candidates))
            for sz, paths in candidates.items():
                if self._dup_cancel: return
                for fp in paths:
                    try:
                        h = hashlib.md5()
                        with open(fp, "rb") as f:
                            while True:
                                chunk = f.read(131072)
                                if not chunk: break
                                h.update(chunk)
                        hash_map[(sz, h.hexdigest())].append(fp)
                    except Exception: log_ignored()
                done += 1
                self.after(0, lambda fr=done/total_groups: self._dup_bar.set(fr))
            dupes = {k: v for k, v in hash_map.items() if len(v) > 1}
            self.after(0, lambda: self._render_duplicates(dupes, count))
        threading.Thread(target=task, daemon=True).start()

    def _render_duplicates(self, dupes, scanned):
        if getattr(self, "_dup_win", None) is None: return
        self._dup_bar.set(1.0)
        for w in self._dup_scroll.winfo_children(): w.destroy()
        self._dup_vars = []
        if not dupes:
            self._dup_status.configure(text=f"✔  Aucun doublon — {scanned} fichiers analysés", text_color=GREEN)
            return
        wasted = 0
        for (sz, h), paths in sorted(dupes.items(), key=lambda kv: kv[0][0], reverse=True):
            wasted += sz * (len(paths) - 1)
            grp = ctk.CTkFrame(self._dup_scroll, fg_color=self.RAISED, corner_radius=8)
            grp.pack(fill="x", pady=4)
            gi = ctk.CTkFrame(grp, fg_color="transparent"); gi.pack(fill="x", padx=10, pady=8)
            ctk.CTkLabel(gi, text=f"⚠  {len(paths)} copies  •  {self._fmt_size(sz)} chacune",
                         font=FONT_SMALL, text_color=ORANGE).pack(anchor="w", pady=(0,4))
            for idx, fp in enumerate(paths):
                row = ctk.CTkFrame(gi, fg_color="transparent"); row.pack(fill="x")
                var = ctk.BooleanVar(value=(idx != 0))
                self._dup_vars.append((var, fp))
                ctk.CTkCheckBox(row, text="", variable=var, width=24,
                                fg_color=RED2, hover_color=RED, border_color=self.BORDER).pack(side="left")
                tag = "  (conserver)" if idx == 0 else ""
                ctk.CTkLabel(row, text=fp + tag, font=FONT_TINY,
                             text_color=GREEN if idx == 0 else self.MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        self._dup_status.configure(
            text=f"{len(dupes)} groupe(s)  •  {self._fmt_size(wasted)} récupérables", text_color=ORANGE)
        self._dup_del_btn.configure(state="normal")

    def _dup_delete_selected(self):
        selected = [fp for var, fp in self._dup_vars if var.get()]
        if not selected:
            self._dup_status.configure(text="Aucun fichier sélectionné."); return
        if not self._confirm(f"Supprimer définitivement {len(selected)} fichier(s) ?\nCette action est irréversible."):
            return
        deleted = 0; freed = 0
        for fp in selected:
            try:
                freed += os.path.getsize(fp); os.remove(fp); deleted += 1
            except Exception: log_ignored()
        self._dup_status.configure(text=f"✔  {deleted} supprimé(s) — {self._fmt_size(freed)} libérés", text_color=GREEN)
        self._log(f"✔  Doublons : {deleted} fichier(s) supprimé(s), {self._fmt_size(freed)} libérés.\n")
        for var, fp in list(self._dup_vars):
            if fp in selected: self._dup_vars.remove((var, fp))

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Sécurité
    # ════════════════════════════════════════════════════════
    def do_detect_bloatware(self):
        def t():
            self._log("▶  Détection de bloatware…")
            try:
                ps = ("Get-ItemProperty "
                      "'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
                      "'HKLM:\\Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' "
                      "-ErrorAction SilentlyContinue | "
                      "Where-Object DisplayName | "
                      "Select-Object -ExpandProperty DisplayName")
                installed_names = self._ps_run(ps, timeout=30).lower()
                installed_names += self._ps_run(
                    "Get-AppxPackage | Select-Object -ExpandProperty Name", timeout=30).lower()
                found = [b for b in BLOATWARE if b.lower() in installed_names]
                if found:
                    self._log(f"   ⚠  {len(found)} bloatware(s) détecté(s) :")
                    for b in found: self._log(f"      • {b}")
                else:
                    self._log("   ✔  Aucun bloatware connu détecté.")
                self._log("")
            except Exception as e: self._log_exc("detect_bloatware", e)
        self._run_bg("Détection de bloatware", t)

    # ════════════════════════════════════════════════════════
    # AUDIT DE SÉCURITÉ
    # ════════════════════════════════════════════════════════
    def do_security_audit(self):
        try:
            self._audit_score_lbl.configure(text="…", text_color=ORANGE)
            for w in self._audit_results.winfo_children(): w.destroy()
        except Exception: log_ignored()
        self._log("🛡  Audit de sécurité en cours…")

        def t():
            results = []

            try:
                out = self._ps_run("(Get-NetFirewallProfile | Where-Object Enabled).Count", timeout=15)
                n = int("".join(c for c in out if c.isdigit()) or "0")
                results.append((n >= 3, "Pare-feu Windows", f"{n}/3 profils actifs",
                                "Activez le pare-feu sur tous les profils.", 20))
            except Exception:
                results.append((False, "Pare-feu Windows", "indéterminé", "Vérifiez le pare-feu.", 20))

            try:
                out = self._ps_run("(Get-MpComputerStatus).RealTimeProtectionEnabled", timeout=20).lower()
                ok = "true" in out
                results.append((ok, "Protection antivirus temps réel",
                                "active" if ok else "désactivée",
                                "Activez la protection en temps réel de Windows Defender.", 20))
            except Exception:
                results.append((False, "Protection antivirus temps réel", "indéterminée",
                                "Vérifiez Windows Defender.", 20))

            try:
                out = self._ps_run("(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System').EnableLUA", timeout=10)
                ok = out.strip().startswith("1")
                results.append((ok, "Contrôle de compte (UAC)", "activé" if ok else "désactivé",
                                "Réactivez l'UAC (sécurité importante).", 15))
            except Exception:
                results.append((False, "Contrôle de compte (UAC)", "indéterminé", "Vérifiez l'UAC.", 15))

            try:
                out = self._ps_run("(Get-LocalGroupMember -Group (Get-LocalGroup -SID 'S-1-5-32-544').Name).Count", timeout=15)
                n = int("".join(c for c in out if c.isdigit()) or "0")
                ok = 0 < n <= 2
                results.append((ok, "Comptes administrateurs", f"{n} compte(s)",
                                "Trop de comptes admin — limitez les privilèges.", 10))
            except Exception:
                results.append((True, "Comptes administrateurs", "non vérifié", "", 10))

            try:
                out = self._ps_run("(Get-LocalUser | Where-Object { $_.SID.Value.EndsWith('-501') }).Enabled", timeout=10).lower()
                ok = "true" not in out
                results.append((ok, "Compte invité", "désactivé" if ok else "ACTIVÉ",
                                "Désactivez le compte invité.", 10))
            except Exception:
                results.append((True, "Compte invité", "non vérifié", "", 10))

            try:
                trusted = {80,443,8080,53,135,139,445,3389,22,123,5353,1900,
                           self.settings.get("remote_port", REMOTE_DEFAULT_PORT)}
                susp = set()
                for c in psutil.net_connections(kind="inet"):
                    if c.status == "LISTEN" and c.laddr and c.laddr.port not in trusted:
                        susp.add(c.laddr.port)
                ok = len(susp) == 0
                results.append((ok, "Ports en écoute", f"{len(susp)} port(s) inhabituel(s)",
                                "Vérifiez les programmes ouvrant ces ports.", 15))
            except Exception:
                results.append((True, "Ports en écoute", "non vérifié", "", 15))

            try:
                out = self._ps_run("[math]::Round(((Get-Date) - (Get-HotFix | Sort-Object InstalledOn "
                                   "-Descending | Select-Object -First 1).InstalledOn).TotalDays)", timeout=20).strip()
                digits = "".join(c for c in out if c.isdigit())
                if digits:
                    days = int(digits)
                    ok = days <= 45
                    results.append((ok, "Mises à jour Windows", f"dernière il y a {days} j",
                                    "Lancez Windows Update.", 10))
                else:
                    results.append((True, "Mises à jour Windows", "non vérifié", "", 10))
            except Exception:
                results.append((True, "Mises à jour Windows", "non vérifié", "", 10))

            self.after(0, lambda: self._render_audit(results))
        self._run_bg("Audit de sécurité", t)

    def _render_audit(self, results):
        try:
            total = sum(w for *_, w in results) or 1
            got = sum(w for ok, *_, w in results if ok)
            score = round(got / total * 100)
            color = GREEN if score >= 80 else (ORANGE if score >= 50 else RED)
            self._audit_score_lbl.configure(text=f"{score}/100", text_color=color)
            self._audit_bar.set(score / 100); self._audit_bar.configure(progress_color=color)
            for w in self._audit_results.winfo_children(): w.destroy()
            for ok, label, detail, reco, _w in results:
                row = ctk.CTkFrame(self._audit_results, fg_color=self.CARD, corner_radius=6)
                row.pack(fill="x", pady=2)
                ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=10, pady=6)
                ctk.CTkLabel(ri, text="✔" if ok else "✖", font=(UI_FONT,14,"bold"),
                             text_color=GREEN if ok else RED, width=24).pack(side="left")
                box = ctk.CTkFrame(ri, fg_color="transparent"); box.pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(box, text=f"{label} — {detail}", font=FONT_SMALL,
                             text_color=self.TEXT, anchor="w").pack(anchor="w")
                if not ok and reco:
                    ctk.CTkLabel(box, text=f"→ {reco}", font=FONT_TINY, text_color=ORANGE, anchor="w").pack(anchor="w")
            self._log(f"🛡  Audit terminé : {score}/100\n")
        except Exception as e:
            self._log_exc("render_audit", e)

    # ════════════════════════════════════════════════════════
    # DIAGNOSTIC COMPLET EN 1 CLIC
    # ════════════════════════════════════════════════════════
    def do_full_diagnostic(self):
        if getattr(self, "_diag_win", None) is not None:
            try:
                self._diag_win.deiconify(); self._diag_win.lift(); return
            except Exception:
                self._diag_win = None
        win = ctk.CTkToplevel(self)
        win.title("Diagnostic complet du PC"); win.geometry("680x760")
        win.configure(fg_color=self.BG)
        self._diag_win = win
        try: win.iconbitmap(_resource_path("icon.ico"))
        except Exception: log_ignored()

        # En-tête : grosse note + score + barre de progression
        hdr = ctk.CTkFrame(win, fg_color=self.RAISED, corner_radius=14, border_width=2, border_color=BLUE)
        hdr.pack(fill="x", padx=16, pady=(16, 8))
        hi = ctk.CTkFrame(hdr, fg_color="transparent"); hi.pack(fill="x", padx=18, pady=16)
        ctk.CTkLabel(hi, text="🩺  Diagnostic complet du PC", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        grade_row = ctk.CTkFrame(hi, fg_color="transparent"); grade_row.pack(fill="x", pady=(6, 0))
        self._diag_grade = ctk.CTkLabel(grade_row, text="…", font=("Arial", 54, "bold"), text_color=self.MUTED)
        self._diag_grade.pack(side="left")
        gtxt = ctk.CTkFrame(grade_row, fg_color="transparent"); gtxt.pack(side="left", padx=16)
        self._diag_score = ctk.CTkLabel(gtxt, text="Analyse en cours…", font=FONT_MED, text_color=self.TEXT)
        self._diag_score.pack(anchor="w", pady=(8, 0))
        self._diag_sub = ctk.CTkLabel(gtxt, text="", font=FONT_SMALL, text_color=self.MUTED)
        self._diag_sub.pack(anchor="w")
        self._diag_bar = ctk.CTkProgressBar(hi, height=10, corner_radius=5, progress_color=BLUE, fg_color=self.BORDER)
        self._diag_bar.set(0); self._diag_bar.pack(fill="x", pady=(12, 0))

        # Catégories
        self._diag_cats = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        self._diag_cats.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self._diag_cat_rows = {}
        for key, label, icon in [("sys","Système","🖥"), ("disk","Disques","💾"),
                                  ("sec","Sécurité","🔒"), ("net","Réseau","🌐"), ("boot","Démarrage","🚀")]:
            card = ctk.CTkFrame(self._diag_cats, fg_color=self.RAISED, corner_radius=10,
                                border_width=1, border_color=self.BORDER)
            card.pack(fill="x", pady=5)
            ci = ctk.CTkFrame(card, fg_color="transparent"); ci.pack(fill="x", padx=14, pady=10)
            top = ctk.CTkFrame(ci, fg_color="transparent"); top.pack(fill="x")
            ctk.CTkLabel(top, text=f"{icon}  {label}", font=FONT_HEAD, text_color=self.TEXT).pack(side="left")
            sc = ctk.CTkLabel(top, text="⏳", font=FONT_HEAD, text_color=self.MUTED); sc.pack(side="right")
            bar = ctk.CTkProgressBar(ci, height=6, corner_radius=3, progress_color=self.MUTED, fg_color=self.BORDER)
            bar.set(0); bar.pack(fill="x", pady=(6, 4))
            details = ctk.CTkFrame(ci, fg_color="transparent"); details.pack(fill="x")
            self._diag_cat_rows[key] = {"score": sc, "bar": bar, "details": details}

        # Pied : export
        foot = ctk.CTkFrame(win, fg_color="transparent"); foot.pack(fill="x", padx=16, pady=(0, 14))
        self._diag_export_btn = ctk.CTkButton(foot, text="💾  Exporter le rapport", command=self._diag_export,
                                              fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                                              font=FONT_BODY, corner_radius=10, height=42, state="disabled")
        self._diag_export_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(foot, text="🔄  Relancer", command=lambda: self._diag_start(),
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=42, width=130,
                      border_width=1, border_color=self.BORDER).pack(side="left")

        def on_close():
            self._diag_win = None
            try: win.destroy()
            except Exception: log_ignored()
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._diag_start()

    def _diag_start(self):
        self._diag_results = {}
        try:
            self._diag_grade.configure(text="…", text_color=self.MUTED)
            self._diag_score.configure(text="Analyse en cours…")
            self._diag_sub.configure(text="")
            self._diag_bar.set(0)
            self._diag_export_btn.configure(state="disabled")
            for key, w in self._diag_cat_rows.items():
                w["score"].configure(text="⏳", text_color=self.MUTED)
                w["bar"].set(0); w["bar"].configure(progress_color=self.MUTED)
                for c in w["details"].winfo_children(): c.destroy()
        except Exception: log_ignored()
        self._run_bg("Diagnostic complet", self._diag_run)

    def _diag_run(self):
        checks = [
            ("sys",  self._diag_check_system,   20),
            ("disk", self._diag_check_disks,    25),
            ("sec",  self._diag_check_security, 25),
            ("net",  self._diag_check_network,  15),
            ("boot", self._diag_check_startup,  15),
        ]
        results = {}; done = 0; n = len(checks)
        for key, fn, weight in checks:
            try:
                sub, items, summary = fn()
            except Exception as e:
                sub, items, summary = 0, [(False, "Erreur", str(e)[:40], "")], "erreur"
            results[key] = (sub, items, summary, weight)
            done += 1
            self.after(0, lambda k=key, s=sub, it=items, sm=summary, p=done / n:
                       self._diag_update_cat(k, s, it, sm, p))
        total_w = sum(w for *_, w in results.values()) or 1
        overall = round(sum(s * w for s, _, _, w in results.values()) / total_w)
        self._diag_results = results
        self.after(0, lambda: self._diag_finish(overall))

    # ── Vérifications par catégorie ──────────────────────────
    def _diag_check_system(self):
        items = []; score = 100
        cpu = psutil.cpu_percent(interval=0.5)
        ram = psutil.virtual_memory().percent
        if cpu > 90:   score -= 30; items.append((False, "Charge CPU", f"{cpu:.0f}% (surchargé)", "Fermez des applications gourmandes."))
        elif cpu > 70: score -= 10; items.append((False, "Charge CPU", f"{cpu:.0f}% (élevée)", "Vérifiez les processus actifs."))
        else:          items.append((True, "Charge CPU", f"{cpu:.0f}%", ""))
        if ram > 90:   score -= 30; items.append((False, "Mémoire RAM", f"{ram:.0f}% (saturée)", "Fermez des apps ou ajoutez de la RAM."))
        elif ram > 75: score -= 10; items.append((False, "Mémoire RAM", f"{ram:.0f}% (élevée)", "Libérez de la mémoire."))
        else:          items.append((True, "Mémoire RAM", f"{ram:.0f}%", ""))
        try:
            up_days = (time.time() - self._boot_time) / 86400
            if up_days > 7: score -= 5; items.append((False, "Uptime", f"{up_days:.0f} j sans redémarrage", "Redémarrez de temps en temps."))
            else:           items.append((True, "Uptime", f"{up_days:.1f} jours", ""))
        except Exception: log_ignored()
        return max(0, score), items, f"CPU {cpu:.0f}% · RAM {ram:.0f}%"

    def _diag_check_disks(self):
        items = []; worst = 100
        for mp in self._disk_mounts:
            try:
                d = psutil.disk_usage(mp); p = d.percent; free = d.free / 1024**3
                if p > 95:   s = 25; items.append((False, mp, f"{p:.0f}% plein — {free:.0f} Go libres", "Libérez de l'espace (Nettoyage)."))
                elif p > 85: s = 65; items.append((False, mp, f"{p:.0f}% plein — {free:.0f} Go libres", "Pensez à nettoyer bientôt."))
                else:        s = 100; items.append((True, mp, f"{p:.0f}% — {free:.0f} Go libres", ""))
                worst = min(worst, s)
            except Exception: log_ignored()
        if not items:
            return 100, [(True, "Disques", "aucun disque analysable", "")], "—"
        return worst, items, f"{len(items)} disque(s)"

    def _diag_check_security(self):
        items = []; got = 0; tot = 0
        try:
            n = int("".join(c for c in self._ps_run("(Get-NetFirewallProfile | Where-Object Enabled).Count", timeout=15) if c.isdigit()) or "0")
            ok = n >= 3; tot += 40; got += 40 if ok else 0
            items.append((ok, "Pare-feu", f"{n}/3 profils actifs", "" if ok else "Activez le pare-feu."))
        except Exception: tot += 40; items.append((False, "Pare-feu", "indéterminé", "Vérifiez le pare-feu."))
        try:
            ok = "true" in self._ps_run("(Get-MpComputerStatus).RealTimeProtectionEnabled", timeout=20).lower()
            tot += 40; got += 40 if ok else 0
            items.append((ok, "Antivirus", "actif" if ok else "inactif", "" if ok else "Activez Windows Defender."))
        except Exception: tot += 40; items.append((False, "Antivirus", "indéterminé", "Vérifiez Defender."))
        try:
            ok = self._ps_run("(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System').EnableLUA", timeout=10).strip().startswith("1")
            tot += 20; got += 20 if ok else 0
            items.append((ok, "UAC", "activé" if ok else "désactivé", "" if ok else "Réactivez l'UAC."))
        except Exception: tot += 20; items.append((False, "UAC", "indéterminé", "Vérifiez l'UAC."))
        score = round(got / tot * 100) if tot else 100
        nb_ok = sum(1 for i in items if i[0])
        return score, items, f"{nb_ok}/{len(items)} contrôles OK"

    def _diag_check_network(self):
        items = []; score = 100
        ip = get_local_ip()
        if ip and not ip.startswith("127."):
            items.append((True, "IP locale", ip, ""))
        else:
            score -= 25; items.append((False, "IP locale", "non détectée", "Vérifiez votre carte réseau."))
        oknet = False
        try:
            r = subprocess.run("ping -n 1 -w 1500 1.1.1.1", shell=True, capture_output=True, timeout=5)
            txt = (r.stdout or b"").decode("cp850", errors="replace").lower()
            oknet = "ttl=" in txt
        except Exception: log_ignored()
        if oknet: items.append((True, "Internet", "connecté", ""))
        else:     score -= 50; items.append((False, "Internet", "injoignable", "Vérifiez votre connexion."))
        try:
            import socket as _s; _s.setdefaulttimeout(3); _s.gethostbyname("www.google.com"); okdns = True
        except Exception: okdns = False
        if okdns: items.append((True, "DNS", "résolution OK", ""))
        else:     score -= 25; items.append((False, "DNS", "ne résout pas", "Changez de DNS (1.1.1.1 / 8.8.8.8)."))
        return max(0, score), items, "connecté" if oknet else "hors ligne"

    def _diag_check_startup(self):
        items = []; import winreg
        enabled = 0; total = 0
        try:
            for hive, run_path, app_hive, app_path, scope in self._startup_sources():
                try: key = winreg.OpenKey(hive, run_path)
                except Exception: continue
                i = 0
                while True:
                    try: name, val, _ = winreg.EnumValue(key, i); i += 1
                    except OSError: break
                    total += 1
                    if self._startup_is_enabled(app_hive, app_path, name): enabled += 1
                try: winreg.CloseKey(key)
                except Exception: log_ignored()
        except Exception: log_ignored()
        if enabled <= 4:
            score = 100; items.append((True, "Programmes au démarrage", f"{enabled} actif(s)", ""))
        elif enabled <= 8:
            score = 70; items.append((False, "Programmes au démarrage", f"{enabled} actifs", "Désactivez-en quelques-uns (onglet Démarrage)."))
        else:
            score = 40; items.append((False, "Programmes au démarrage", f"{enabled} actifs (beaucoup)", "Désactivez les inutiles pour accélérer le boot."))
        items.append((True, "Total détecté", f"{total} programme(s)", ""))
        return score, items, f"{enabled} actif(s)"

    # ── Mise à jour de l'UI ──────────────────────────────────
    @staticmethod
    def _diag_color(score):
        return GREEN if score >= 80 else (ORANGE if score >= 50 else RED)

    def _diag_update_cat(self, key, score, items, summary, progress):
        if getattr(self, "_diag_win", None) is None: return
        row = self._diag_cat_rows.get(key)
        if not row: return
        col = self._diag_color(score)
        row["score"].configure(text=f"{score}/100", text_color=col)
        row["bar"].set(score / 100); row["bar"].configure(progress_color=col)
        for c in row["details"].winfo_children(): c.destroy()
        for ok, label, detail, reco in items:
            line = ctk.CTkFrame(row["details"], fg_color="transparent"); line.pack(fill="x", pady=1)
            ctk.CTkLabel(line, text="✔" if ok else "✖", font=FONT_SMALL,
                         text_color=GREEN if ok else RED, width=20).pack(side="left")
            ctk.CTkLabel(line, text=f"{label} : {detail}", font=FONT_SMALL,
                         text_color=self.TEXT if ok else self.MUTED, anchor="w").pack(side="left", fill="x", expand=True)
            if not ok and reco:
                ctk.CTkLabel(row["details"], text=f"      → {reco}", font=FONT_TINY,
                             text_color=ORANGE, anchor="w").pack(fill="x")
        try: self._diag_bar.set(progress)
        except Exception: log_ignored()

    def _diag_finish(self, overall):
        if getattr(self, "_diag_win", None) is None: return
        grade = ("A" if overall >= 90 else "B" if overall >= 75 else
                 "C" if overall >= 60 else "D" if overall >= 40 else "E")
        verdict = {"A": "Excellent état", "B": "Bon état", "C": "État correct",
                   "D": "À améliorer", "E": "Problèmes détectés"}[grade]
        col = self._diag_color(overall)
        try:
            self._diag_grade.configure(text=grade, text_color=col)
            self._diag_score.configure(text=f"{overall}/100 — {verdict}", text_color=col)
            # compte les recommandations
            recos = sum(1 for _, (_, items, _, _) in self._diag_results.items()
                        for ok, *_ in items if not ok)
            self._diag_sub.configure(
                text="Aucune action requise 🎉" if recos == 0 else f"{recos} point(s) à améliorer — voir ci-dessous")
            self._diag_bar.set(1.0); self._diag_bar.configure(progress_color=col)
            self._diag_export_btn.configure(state="normal")
            self._log(f"🩺  Diagnostic complet : {grade} ({overall}/100) — {verdict}\n")
        except Exception as e:
            self._log_exc("diag_finish", e)

    def _diag_export(self):
        if not getattr(self, "_diag_results", None):
            return
        lines = []
        sep = "═" * 56
        total_w = sum(w for *_, w in self._diag_results.values()) or 1
        overall = round(sum(s * w for s, _, _, w in self._diag_results.values()) / total_w)
        grade = ("A" if overall >= 90 else "B" if overall >= 75 else
                 "C" if overall >= 60 else "D" if overall >= 40 else "E")
        lines += [sep, f"  DIAGNOSTIC COMPLET — PC Tool", f"  {datetime.now().strftime('%d/%m/%Y à %H:%M:%S')}",
                  f"  Note globale : {grade}  ({overall}/100)", sep, ""]
        labels = {"sys": "SYSTÈME", "disk": "DISQUES", "sec": "SÉCURITÉ", "net": "RÉSEAU", "boot": "DÉMARRAGE"}
        for key in ["sys", "disk", "sec", "net", "boot"]:
            if key not in self._diag_results: continue
            sub, items, summary, _ = self._diag_results[key]
            lines += [f"  {labels[key]}  —  {sub}/100", "  " + "-" * 40]
            for ok, label, detail, reco in items:
                lines.append(f"   [{'OK' if ok else 'XX'}] {label} : {detail}")
                if not ok and reco:
                    lines.append(f"        → {reco}")
            lines.append("")
        report = "\n".join(lines)
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        if not os.path.isdir(desktop):
            desktop = os.path.expanduser("~")
        fpath = os.path.join(desktop, f"diagnostic_pc_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
        try:
            with open(fpath, "w", encoding="utf-8") as f: f.write(report)
            self._log(f"✔  Diagnostic exporté : {fpath}\n")
            try: os.startfile(fpath)
            except Exception: log_ignored()
        except Exception as e:
            self._log_exc("diag_export", e)

    def do_scan_virus(self):
        def t():
            self._log("▶  Scan antivirus (Windows Defender)…")
            try:
                p = subprocess.Popen(r'"%ProgramFiles%\Windows Defender\MpCmdRun.exe" -Scan -ScanType 1',
                                     shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=300)
                self._log(out.decode("cp850", errors="replace")); self._log("✔  Scan terminé.\n")
            except Exception as e: self._log_exc("scan_virus", e)
        self._run_bg("Scan antivirus (Defender)", t)

    def do_update_defender(self):
        def t():
            self._log("▶  Mise à jour des définitions Defender…")
            try:
                p = subprocess.Popen(r'"%ProgramFiles%\Windows Defender\MpCmdRun.exe" -SignatureUpdate',
                                     shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=120)
                self._log(out.decode("cp850", errors="replace")); self._log("✔  Terminé.\n")
            except Exception as e: self._log_exc("update_defender", e)
        self._run_bg("Mise à jour Defender", t)

    def do_gen_pwd(self):
        import random, string
        chars = string.ascii_letters + string.digits + "!@#$%^&*()-_"
        pwd = "".join(random.SystemRandom().choice(chars) for _ in range(20))
        self._log(f"🔑  Mot de passe généré : {pwd}\n")
        try: self.clipboard_clear(); self.clipboard_append(pwd)
        except Exception: log_ignored()

    def do_hash_from_entry(self):
        try: val = self.hash_entry.get().strip()
        except Exception: val = ""
        if not val: self._log("✖  Entrez un fichier ou texte dans le champ.\n"); return
        def t():
            self._log(f"▶  Hash de : {val[:60]}")
            import hashlib
            if os.path.isfile(val):
                try:
                    h = hashlib.sha256(); f = open(val,"rb")
                    while chunk := f.read(65536): h.update(chunk)
                    f.close(); self._log(f"   SHA-256 : {h.hexdigest()}\n")
                except Exception as e: self._log_exc("hash_file", e)
            else:
                for algo in ("md5","sha1","sha256"):
                    h = hashlib.new(algo, val.encode("utf-8", errors="replace"))
                    self._log(f"   {algo.upper():>6} : {h.hexdigest()}")
                self._log("")
        threading.Thread(target=t, daemon=True).start()

    def do_admin_accounts(self):
        def t():
            self._log("▶  Comptes administrateurs…")
            try:
                p = subprocess.Popen('net localgroup administrators', shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("admin_accounts", e)
        threading.Thread(target=t, daemon=True).start()

    def do_firewall(self):
        def t():
            self._log("▶  État du pare-feu…")
            try:
                p = subprocess.Popen('netsh advfirewall show allprofiles state', shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("firewall", e)
        threading.Thread(target=t, daemon=True).start()

    def do_wifi_saved(self):
        def t():
            self._log("▶  Réseaux Wi-Fi sauvegardés…")
            rc, out = run_capture(["netsh", "wlan", "show", "profiles"], timeout=15)
            names = [n.strip() for n in re.findall(
                r"(?:Tous les utilisateurs|All User Profile|Profil utilisateur|User Profile)\s*:\s*(.+)", out) if n.strip()]
            if not names:
                self._log("   Aucun profil Wi-Fi trouvé.\n")
                return
            if not is_admin():
                self._log("   ⚠  Sans droits administrateur, certains mots de passe peuvent être masqués.")
            for n in names:
                rc, o = run_capture(["netsh", "wlan", "show", "profile", "name=" + n, "key=clear"], timeout=15)
                m = re.search(r"(?:Contenu de la clé|Key Content)\s*:\s*(.+)", o)
                self._log(f"   {n}  →  {m.group(1).strip() if m else '(aucun mot de passe / masqué)'}")
            self._log(f"✔  {len(names)} profil(s) Wi-Fi\n")
        self._run_bg("Wi-Fi enregistrés", t)

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Réseau
    # ════════════════════════════════════════════════════════
    def do_ip_info(self):
        def t():
            self._log("▶  Informations réseau…")
            try:
                p = subprocess.Popen("ipconfig /all", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("ip_info", e)
        threading.Thread(target=t, daemon=True).start()

    def do_dns_info(self):
        def t():
            self._log("▶  Configuration DNS…")
            try:
                p = subprocess.Popen("ipconfig /displaydns", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace")[:4000])
            except Exception as e: self._log_exc("dns_info", e)
        threading.Thread(target=t, daemon=True).start()

    def do_flush_dns(self):
        def t():
            self._log("▶  Vidage du cache DNS…")
            try:
                p = subprocess.Popen("ipconfig /flushdns", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("flush_dns", e)
        threading.Thread(target=t, daemon=True).start()

    def do_netstat(self):
        def t():
            self._log("▶  Connexions réseau actives (netstat)…")
            try:
                p = subprocess.Popen("netstat -ano", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=15)
                self._log(out.decode("cp850", errors="replace")[:6000])
            except Exception as e: self._log_exc("netstat", e)
        threading.Thread(target=t, daemon=True).start()

    def do_ports_suspects(self):
        def t():
            self._log("▶  Analyse des ports suspects…")
            try:
                conns = psutil.net_connections(kind="inet")
                trusted = {80, 443, 8080, 53, 135, 139, 445, 3389, 22, 123}
                suspects = [c for c in conns if c.laddr and c.laddr.port not in trusted and c.status == "LISTEN"]
                if suspects:
                    self._log(f"   ⚠  {len(suspects)} port(s) suspect(s) en écoute :")
                    for c in suspects:
                        try: pname = psutil.Process(c.pid).name() if c.pid else "?"
                        except Exception: pname = "?"
                        self._log(f"      Port {c.laddr.port}  PID {c.pid}  ({pname})")
                else: self._log("   ✔  Aucun port suspect détecté.")
                self._log("")
            except Exception as e: self._log_exc("ports_suspects", e)
        threading.Thread(target=t, daemon=True).start()

    def do_ping_custom(self):
        try:
            host = self.ping_entry.get().strip()
        except Exception: host = ""
        if not host: self._log("✖  Entrez un hôte à pinger.\n"); return
        if not valid_host(host): self._log("✖  Hôte invalide.\n"); return
        self._ping_stop_event.clear()
        def t():
            self._log(f"▶  Ping continu vers {host}  (cliquez Arrêter pour stopper)…")
            count = 0
            while not self._ping_stop_event.is_set():
                count += 1
                try:
                    p = subprocess.Popen(["ping", "-n", "1", host],
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW)
                    out, _ = p.communicate(timeout=5)
                    line = [l for l in out.decode("cp850",errors="replace").splitlines() if "ms" in l or "délai" in l.lower() or "time" in l.lower()]
                    msg = line[0].strip() if line else out.decode("cp850",errors="replace").strip().splitlines()[-1]
                    self._log(f"   [{count}] {msg}")
                except Exception as e: self._log(f"   [{count}] Erreur : {e}")
                self._ping_stop_event.wait(1)
            self._log(f"⏹  Ping arrêté. ({count} requête(s))\n")
        threading.Thread(target=t, daemon=True).start()

    def do_stop_ping(self):
        self._ping_stop_event.set(); self._log("⏹  Arrêt du ping en cours…")

    def do_dns_benchmark(self):
        def t():
            self._log("▶  Benchmark DNS…")
            import time
            servers = [("Google","8.8.8.8"),("Cloudflare","1.1.1.1"),("OpenDNS","208.67.222.222"),("Quad9","9.9.9.9")]
            test_host = "www.google.com"
            import socket as _socket
            for name, ip in servers:
                old = _socket.setdefaulttimeout(3)
                try:
                    t0 = time.perf_counter()
                    _socket.getaddrinfo(test_host, 80)
                    ms = (time.perf_counter()-t0)*1000
                    self._log(f"   {name} ({ip})  :  {ms:.1f} ms")
                except Exception: self._log(f"   {name} ({ip})  :  timeout")
                finally: _socket.setdefaulttimeout(old)
            self._log("")
        threading.Thread(target=t, daemon=True).start()

    def do_scan_local(self):
        def t():
            self._log("▶  Scan des hôtes actifs sur le réseau local (ping sweep)…")
            try:
                local_ip = get_local_ip()
                base = ".".join(local_ip.split(".")[:3])
            except Exception: base = "192.168.1"; self._log("   IP locale non détectée, scan 192.168.1.x")
            alive = []
            import concurrent.futures
            def ping_host(i):
                ip = f"{base}.{i}"
                try:
                    p = subprocess.Popen(["ping", "-n", "1", "-w", "200", ip],
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         creationflags=NO_WINDOW)
                    out, _ = p.communicate(timeout=3)
                    if "TTL=" in out.decode("cp850","replace") or "ttl=" in out.decode("cp850","replace").lower():
                        return ip
                except Exception: log_ignored()
                return None
            with concurrent.futures.ThreadPoolExecutor(max_workers=50) as ex:
                results = list(ex.map(ping_host, range(1, 255)))
            alive = [r for r in results if r]
            self._log(f"   {len(alive)} hôte(s) trouvé(s) :")
            for ip in alive:
                try: host = socket.gethostbyaddr(ip)[0]
                except Exception: host = "?"
                self._log(f"      {ip}  ({host})")
            self._log("")
        threading.Thread(target=t, daemon=True).start()

    def do_set_dns(self, primary="8.8.8.8", secondary="8.8.4.4"):
        def t():
            self._log(f"▶  Configuration DNS → {primary} / {secondary}…")
            try:
                iface_p = subprocess.Popen('netsh interface show interface', shell=True,
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = iface_p.communicate(timeout=10)
                lines = [l for l in out.decode("cp850","replace").splitlines() if "Connected" in l or "Connecté" in l]
                if not lines: self._log("   Aucune interface active trouvée.\n"); return
                iface = lines[0].split()[-1]
                cmds = [f'netsh interface ip set dns "{iface}" static {primary}',
                        f'netsh interface ip add dns "{iface}" {secondary} index=2']
                for cmd in cmds:
                    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    p.communicate(timeout=10)
                self._log(f"✔  DNS défini sur {primary} / {secondary} pour {iface}\n")
            except Exception as e: self._log_exc("set_dns", e)
        threading.Thread(target=t, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Outils
    # ════════════════════════════════════════════════════════
    def do_mode_urgence(self):
        def t():
            self._log("▶  Mode urgence — libération mémoire…")
            killed = 0
            SAFE = {"explorer.exe","svchost.exe","system","winlogon.exe","csrss.exe","smss.exe",
                    "lsass.exe","services.exe","pc_tool.py","python.exe","pythonw.exe"}
            for proc in psutil.process_iter(["pid","name","memory_percent"]):
                try:
                    if proc.info["name"].lower() not in SAFE and proc.info["memory_percent"] > 2.0:
                        proc.terminate(); killed += 1
                except Exception: log_ignored()
            self._log(f"✔  {killed} processus non essentiels terminés.\n")
        threading.Thread(target=t, daemon=True).start()

    def do_screenshot(self):
        def t():
            try:
                from PIL import ImageGrab
                img = ImageGrab.grab()
                desktop = os.path.join(os.environ.get("USERPROFILE",""), "Desktop")
                fname = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                fpath = os.path.join(desktop, fname)
                img.save(fpath); self._log(f"✔  Capture sauvegardée : {fpath}\n"); os.startfile(fpath)
            except ImportError: self._log("✖  Pillow non installé. Exécutez : pip install Pillow\n")
            except Exception as e: self._log_exc("screenshot", e)
        threading.Thread(target=t, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — PERFORMANCE  (NOUVEAU)
    # ════════════════════════════════════════════════════════
    def do_ram_clean(self):
        def t():
            before = psutil.virtual_memory().percent
            before_used = psutil.virtual_memory().used
            self._log("▶  Nettoyage de la RAM en cours…")
            freed_procs = 0
            try:
                import ctypes
                psapi = ctypes.WinDLL("psapi", use_last_error=True)
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                PROCESS_SET_QUOTA = 0x0100
                for proc in psutil.process_iter(["pid", "name"]):
                    if proc.info["name"] in PROTECTED_PROCESSES:
                        continue
                    try:
                        handle = kernel32.OpenProcess(
                            PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA,
                            False, proc.info["pid"])
                        if handle:
                            if psapi.EmptyWorkingSet(handle):
                                freed_procs += 1
                            kernel32.CloseHandle(handle)
                    except Exception:
                        log_ignored()
            except Exception as e:
                self._log_exc("ram_clean", e)
            time.sleep(0.5)
            after = psutil.virtual_memory().percent
            after_used = psutil.virtual_memory().used
            delta_mo = max(0, (before_used - after_used) // 1024**2)
            self._log(f"✔  RAM nettoyée : {freed_procs} processus traités  •  "
                      f"{before:.0f}% → {after:.0f}%  (~{delta_mo} Mo libérés)\n")
            self.after(0, lambda: self._ram_before_lbl.configure(
                text=f"RAM utilisée : {after:.0f}%  (avant : {before:.0f}%)"))
        self._run_bg("Nettoyage de la RAM", t)

    def _refresh_pagefile_info(self):
        def t():
            try:
                sw = psutil.swap_memory()
                out = self._ps_run(
                    "Get-CimInstance Win32_PageFileUsage | "
                    "Select-Object -ExpandProperty AllocatedBaseSize", timeout=10).strip()
                sizes = [s for s in out.splitlines() if s.strip().isdigit()]
                total_mo = sum(int(s) for s in sizes) if sizes else (sw.total // 1024**2)
                txt = (f"Utilisé : {sw.used // 1024**2} Mo / {total_mo} Mo alloués  "
                       f"({sw.percent:.0f}%)")
            except Exception:
                txt = "Impossible de lire les infos du pagefile."
            self.after(0, lambda: self._pagefile_lbl.configure(text=txt))
        threading.Thread(target=t, daemon=True).start()

    def do_open_pagefile_settings(self):
        try:
            subprocess.Popen("SystemPropertiesPerformance.exe /pagefile", shell=True)
            self._log("▶  Ouverture des réglages avancés (onglet Avancé → Mémoire virtuelle).\n")
        except Exception as e:
            self._log_exc("open_pagefile_settings", e)

    def _open_game_picker(self):
        win = ctk.CTkToplevel(self)
        win.title("🎮  Chercher un jeu / processus en cours")
        win.geometry("520x560")
        win.configure(fg_color=self.BG)
        win.grab_set()

        ctk.CTkLabel(win, text="🎮  Processus en cours", font=FONT_HEAD, text_color=self.TEXT).pack(pady=(16,2))
        ctk.CTkLabel(win, text="Triés par utilisation mémoire — les jeux sont souvent en haut de liste.",
                     font=FONT_TINY, text_color=self.MUTED).pack(pady=(0,10))

        search_row = ctk.CTkFrame(win, fg_color="transparent"); search_row.pack(fill="x", padx=16, pady=(0,8))
        search_entry = ctk.CTkEntry(search_row, placeholder_text="🔍  Rechercher un nom (ex: fortnite, valorant…)",
                                    fg_color=self.SURFACE, text_color=self.TEXT,
                                    border_color=self.BORDER, font=FONT_SMALL, height=32)
        search_entry.pack(fill="x")

        list_frame = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        list_frame.pack(fill="both", expand=True, padx=16, pady=(0,16))

        status_lbl = ctk.CTkLabel(win, text="⏳  Chargement…", font=FONT_TINY, text_color=self.MUTED)
        status_lbl.pack(pady=(0,10))

        state = {"procs": []}

        def select(name):
            self._prio_entry.delete(0, "end")
            self._prio_entry.insert(0, name)
            win.destroy()

        def render(filt=""):
            for w in list_frame.winfo_children(): w.destroy()
            filt = filt.strip().lower()
            shown = 0
            for name, mem_mb in state["procs"]:
                if filt and filt not in name.lower():
                    continue
                row = ctk.CTkFrame(list_frame, fg_color=self.RAISED if shown % 2 == 0 else self.CARD, corner_radius=6)
                row.pack(fill="x", pady=2)
                ri = ctk.CTkFrame(row, fg_color="transparent"); ri.pack(fill="x", padx=10, pady=6)
                ctk.CTkButton(ri, text=f"🎮  {name}", anchor="w", command=lambda n=name: select(n),
                              fg_color="transparent", hover_color=self.CARD, text_color=self.TEXT,
                              font=FONT_SMALL, corner_radius=6, height=28).pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(ri, text=f"{mem_mb:.0f} Mo", font=FONT_TINY,
                             text_color=self.MUTED, width=70, anchor="e").pack(side="left")
                shown += 1
            if shown == 0:
                ctk.CTkLabel(list_frame, text="Aucun résultat.", font=FONT_SMALL,
                             text_color=self.MUTED).pack(pady=20)
            status_lbl.configure(text=f"{shown} processus affiché(s) sur {len(state['procs'])}")

        search_entry.bind("<KeyRelease>", lambda e: render(search_entry.get()))
        win.bind("<Escape>", lambda e: win.destroy())

        def fetch():
            seen = set()
            procs = []
            for p in psutil.process_iter(["name", "memory_info"]):
                try:
                    name = p.info["name"]
                    if not name or name in PROTECTED_PROCESSES or name.lower() in seen:
                        continue
                    seen.add(name.lower())
                    mem_mb = (p.info["memory_info"].rss / 1024**2) if p.info["memory_info"] else 0
                    if mem_mb < 30:
                        continue
                    procs.append((name, mem_mb))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            procs.sort(key=lambda x: x[1], reverse=True)
            state["procs"] = procs
            self.after(0, lambda: render(""))
        threading.Thread(target=fetch, daemon=True).start()

    def do_set_process_priority(self):
        name = self._prio_entry.get().strip()
        if not name:
            self._log("✖  Entrez un nom de processus (ex: chrome.exe).\n"); return
        prio_label = self._prio_menu.get()
        prio_name, prio_flag = PROCESS_PRIORITIES.get(prio_label, ("NORMAL_PRIORITY_CLASS", 0x20))
        if name in PROTECTED_PROCESSES:
            self._log(f"✖  {name} est un processus système protégé.\n"); return

        def t():
            found = 0
            for proc in psutil.process_iter(["pid", "name"]):
                if (proc.info["name"] or "").lower() != name.lower():
                    continue
                try:
                    p = psutil.Process(proc.info["pid"])
                    p.nice(prio_flag)
                    found += 1
                except Exception as e:
                    self._log_exc(f"priority {name}", e)
            if found:
                self._log(f"✔  Priorité « {prio_label} » appliquée à {found} processus « {name} ».\n")
            else:
                self._log(f"✖  Aucun processus « {name} » trouvé en cours d'exécution.\n")
        threading.Thread(target=t, daemon=True).start()

    def do_toggle_game_mode(self):
        if self._game_mode_active:
            self._disable_game_mode()
        else:
            self._enable_game_mode()

    def _enable_game_mode(self):
        def t():
            self._log("▶  Activation du Mode Jeu…")
            try:
                out = subprocess.run(["powercfg", "/getactivescheme"],
                                     capture_output=True, timeout=10, creationflags=NO_WINDOW)
                txt = out.stdout.decode("cp850", errors="replace")
                import re
                m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F-]{27})", txt)
                self._game_mode_prev_gpo = m.group(1) if m else None
                subprocess.run(["powercfg", "/setactive", POWER_PLAN_HIGH_PERF],
                               capture_output=True, timeout=10, creationflags=NO_WINDOW)
                self._log("   ⚡  Plan d'alimentation : Performances élevées")
            except Exception as e:
                self._log_exc("game_mode power", e)

            self._game_mode_stopped = []
            for svc in GAME_MODE_SERVICES:
                try:
                    r = subprocess.run(["sc", "query", svc], capture_output=True, timeout=8,
                                       creationflags=NO_WINDOW)
                    if b"RUNNING" in r.stdout:
                        subprocess.run(["net", "stop", svc], capture_output=True, timeout=15,
                                       creationflags=NO_WINDOW)
                        self._game_mode_stopped.append(svc)
                        self._log(f"   ⏸  Service en pause : {svc}")
                except Exception:
                    log_ignored()

            self._game_mode_active = True
            self._log("✔  Mode Jeu activé.\n")
            self.after(0, lambda: (
                self._game_mode_status.configure(text="● Activé", text_color=GREEN),
                self._game_mode_btn.configure(text="⏹  Désactiver le Mode Jeu",
                                              fg_color=RED2, hover_color=RED)))
        self._run_bg("Activation du Mode Jeu", t)

    def _disable_game_mode(self):
        def t():
            self._log("▶  Désactivation du Mode Jeu…")
            try:
                target = self._game_mode_prev_gpo or POWER_PLAN_BALANCED
                if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(target)):
                    target = POWER_PLAN_BALANCED
                subprocess.run(["powercfg", "/setactive", target],
                               capture_output=True, timeout=10, creationflags=NO_WINDOW)
                self._log("   ⚡  Plan d'alimentation restauré")
            except Exception as e:
                self._log_exc("game_mode restore power", e)

            for svc in self._game_mode_stopped:
                try:
                    subprocess.run(["net", "start", svc], capture_output=True, timeout=15,
                                   creationflags=NO_WINDOW)
                    self._log(f"   ▶  Service redémarré : {svc}")
                except Exception:
                    log_ignored()
            self._game_mode_stopped = []

            self._game_mode_active = False
            self._log("✔  Mode Jeu désactivé — réglages restaurés.\n")
            self.after(0, lambda: (
                self._game_mode_status.configure(text="● Désactivé", text_color=self.MUTED),
                self._game_mode_btn.configure(text="▶  Activer le Mode Jeu",
                                              fg_color=GREEN2, hover_color=GREEN)))
        self._run_bg("Désactivation du Mode Jeu", t)

    # ════════════════════════════════════════════════════════
    # PARAMÈTRES / À PROPOS / MAJ
    # ════════════════════════════════════════════════════════
    def _open_settings(self):
        win = ctk.CTkToplevel(self)
        win.title("Paramètres"); win.geometry("560x620")
        win.configure(fg_color=self.BG)

        def close_settings(*_):
            try: win.grab_release()
            except Exception: log_ignored()
            try: win.destroy()
            except Exception: log_ignored()
        win.protocol("WM_DELETE_WINDOW", close_settings)
        win.bind("<Escape>", close_settings)

        ctk.CTkLabel(win, text="⚙  Paramètres", font=FONT_TITLE, text_color=self.TEXT).pack(pady=(20,10))
        sf = ctk.CTkScrollableFrame(win, fg_color=self.BG)
        sf.pack(fill="both", expand=True, padx=20, pady=(0,10))

        def make_row(label):
            fr = ctk.CTkFrame(sf, fg_color=self.RAISED, corner_radius=8)
            fr.pack(fill="x", pady=5)
            fi = ctk.CTkFrame(fr, fg_color="transparent")
            fi.pack(fill="x", padx=16, pady=12)
            ctk.CTkLabel(fi, text=label, font=FONT_SMALL, text_color=self.TEXT,
                         width=210, anchor="w").pack(side="left")
            return fi

        theme_var = ctk.StringVar(value=self.settings.get("theme", "dark"))
        fi = make_row("🎨  Thème de l'interface")
        ctk.CTkOptionMenu(fi, values=list(THEMES.keys()), variable=theme_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        accent_var = ctk.StringVar(value=self.settings.get("accent", "Bleu"))
        fi = make_row("🔵  Couleur d'accent")
        ctk.CTkOptionMenu(fi, values=list(ACCENT_COLORS.keys()), variable=accent_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        lang_var = ctk.StringVar(value=self.settings.get("lang", "fr"))
        fi = make_row("🌐  Langue")
        ctk.CTkOptionMenu(fi, values=list(LANGS.keys()), variable=lang_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        tick_var = ctk.StringVar(value=str(self.settings.get("tick_interval", TICK_INTERVAL)))
        fi = make_row("⏱  Rafraîchissement (ms)")
        ctk.CTkOptionMenu(fi, values=["500","1000","1500","2000","3000"], variable=tick_var,
                          fg_color=self.RAISED, button_color=self.CARD,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=120).pack(side="left")

        cpu_thr_var = ctk.StringVar(value=str(self.settings.get("cpu_alert", CPU_ALERT_THRESHOLD)))
        fi = make_row("⚡  Alerte CPU (%)")
        ctk.CTkEntry(fi, textvariable=cpu_thr_var, width=80,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        ram_thr_var = ctk.StringVar(value=str(self.settings.get("ram_alert", RAM_ALERT_THRESHOLD)))
        fi = make_row("🧠  Alerte RAM (%)")
        ctk.CTkEntry(fi, textvariable=ram_thr_var, width=80,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        port_var = ctk.StringVar(value=str(self.settings.get("remote_port", REMOTE_DEFAULT_PORT)))
        fi = make_row("📡  Port PC distant")
        ctk.CTkEntry(fi, textvariable=port_var, width=100,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        pwd_var = ctk.StringVar(value=self.settings.get("remote_password", ""))
        fi = make_row("🔑  Mot de passe distant")
        pwd_entry = ctk.CTkEntry(fi, textvariable=pwd_var, show="●", width=160,
                                 fg_color=self.SURFACE, text_color=self.TEXT,
                                 border_color=self.BORDER, font=FONT_SMALL)
        pwd_entry.pack(side="left", padx=(0,8))
        show_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(fi, text="Voir", variable=show_var,
                        command=lambda: pwd_entry.configure(show="" if show_var.get() else "●"),
                        font=FONT_TINY, fg_color=BLUE, hover_color=BLUE2,
                        text_color=self.MUTED, border_color=self.BORDER,
                        width=60).pack(side="left")

        cmd_var = ctk.BooleanVar(value=self.settings.get("remote_allow_cmd", False))
        fi = make_row("⚠️  Autoriser les commandes distantes")
        ctk.CTkSwitch(fi, variable=cmd_var, text="",
                      fg_color=self.BORDER, progress_color=RED,
                      button_color=self.TEXT, width=50).pack(side="left")

        sched_var = ctk.BooleanVar(value=self.settings.get("sched_enabled", False))
        fi = make_row("🧹  Nettoyage auto (30s)")
        ctk.CTkSwitch(fi, variable=sched_var, text="",
                      fg_color=self.BORDER, progress_color=GREEN,
                      button_color=self.TEXT, width=50).pack(side="left")

        eco_var = ctk.BooleanVar(value=self.settings.get("eco_mode", False))
        fi = make_row("🔋  Mode économie (petite machine)")
        ctk.CTkSwitch(fi, variable=eco_var, text="",
                      fg_color=self.BORDER, progress_color=GREEN,
                      button_color=self.TEXT, width=50).pack(side="left")

        def save():
            old_theme  = self.settings.get("theme")
            old_accent = self.settings.get("accent")
            try:
                self.settings["theme"]           = theme_var.get()
                self.settings["accent"]          = accent_var.get()
                self.settings["lang"]            = lang_var.get()
                self.settings["sched_enabled"]   = sched_var.get()
                self.settings["eco_mode"]        = eco_var.get()
                if len(pwd_var.get()) >= 8:
                    self.settings["remote_password"] = pwd_var.get()
                else:
                    self._log("⚠  Mot de passe distant inchangé (8 caractères minimum).")
                self.settings["remote_allow_cmd"] = cmd_var.get()
                try: self.settings["remote_port"]   = int(port_var.get())
                except ValueError: pass
                try: self.settings["tick_interval"] = int(tick_var.get())
                except ValueError: pass
                try: self.settings["cpu_alert"]     = int(cpu_thr_var.get())
                except ValueError: pass
                try: self.settings["ram_alert"]     = int(ram_thr_var.get())
                except ValueError: pass
                save_settings(self.settings)
                self._start_scheduler()
                self._log("✔  Paramètres sauvegardés.\n")
            except Exception as e:
                try: self._log_exc("save_settings", e)
                except Exception: log_ignored()
            finally:
                try: win.destroy()
                except Exception: log_ignored()
            if theme_var.get() != old_theme or accent_var.get() != old_accent:
                try: self.after(60, self._rebuild_ui)
                except Exception: log_ignored()

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(pady=12, padx=20, fill="x")
        ctk.CTkButton(btn_row, text="✔  Sauvegarder", command=save,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=44).pack(side="left", fill="x", expand=True, padx=(0,6))
        ctk.CTkButton(btn_row, text="✖  Fermer", command=close_settings,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=44, width=120,
                      border_width=1, border_color=self.BORDER).pack(side="left")

        win.after(120, lambda: (win.grab_set() if win.winfo_exists() else None))

    def _open_about(self):
        win = ctk.CTkToplevel(self); win.title("À propos"); win.geometry("420x390")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="🛠  PC Tool", font=FONT_TITLE, text_color=self.TEXT).pack(pady=(30,4))
        ctk.CTkLabel(win, text=f"Version {VERSION}", font=FONT_HEAD, text_color=BLUE).pack()
        ctk.CTkLabel(win, text="Utilitaire de maintenance système Windows\nInterfaçage local et distant via TCP",
                     font=FONT_SMALL, text_color=self.MUTED, justify="center").pack(pady=12)
        ctk.CTkLabel(win, text="© 2026 Capitain6 — Tous droits réservés", font=FONT_TINY, text_color=self.MUTED).pack()
        ctk.CTkButton(win, text="✔  Vérifier les mises à jour", command=lambda: [win.destroy(), self.do_check_update()],
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=36).pack(pady=(20,6), padx=30, fill="x")
        ctk.CTkButton(win, text="👋  Revoir l'écran de bienvenue",
                      command=lambda: [win.destroy(), self._show_welcome()],
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=34, border_width=1, border_color=self.BORDER).pack(pady=(0,16), padx=30, fill="x")

    def do_check_update(self):
        def t():
            self._log("▶  Vérification des mises à jour…")
            try:
                url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
                req = urllib.request.Request(url, headers={"User-Agent":"PCTool"})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    data = json.loads(resp.read())
                latest = data.get("tag_name","").lstrip("v")
                vt = lambda v: tuple(int(x) for x in re.findall(r"\d+", v))
                if latest and vt(latest) > vt(VERSION):
                    self.after(0, lambda: self._show_update_popup(latest, data.get("html_url","")))
                else:
                    self._log(f"✔  Vous avez la dernière version ({VERSION}).\n")
            except urllib.error.HTTPError as e:
                self._log(f"⚠  Vérification impossible (HTTP {e.code}). Version actuelle : {VERSION}\n")
            except Exception as e:
                self._log(f"⚠  Vérification impossible ({type(e).__name__}). Version actuelle : {VERSION}\n")
        threading.Thread(target=t, daemon=True).start()

    def _show_update_popup(self, new_ver, url):
        win = ctk.CTkToplevel(self); win.title("Mise à jour disponible"); win.geometry("380x200")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="🔔  Mise à jour disponible !", font=FONT_HEAD, text_color=ORANGE).pack(pady=(30,8))
        ctk.CTkLabel(win, text=f"Version {new_ver} disponible (actuelle : {VERSION})", font=FONT_SMALL, text_color=self.TEXT).pack()
        def open_dl():
            if url:
                import webbrowser; webbrowser.open(url)
            win.destroy()
        ctk.CTkButton(win, text="⬇  Télécharger", command=open_dl, fg_color=BLUE, hover_color=BLUE2,
                      text_color=self.TEXT, font=FONT_BODY, corner_radius=8, height=36).pack(pady=20, padx=30, fill="x")

    # ════════════════════════════════════════════════════════
    # TICK — mise à jour périodique du tableau de bord
    # ════════════════════════════════════════════════════════
    def _is_foreground(self):
        """True si la fenêtre de l'app est au premier plan (sinon on ralentit la boucle)."""
        try:
            import ctypes
            if not getattr(self, "_hwnd", 0):
                self._hwnd = ctypes.windll.user32.GetAncestor(self.winfo_id(), 2)  # GA_ROOT
            return self._hwnd == ctypes.windll.user32.GetForegroundWindow()
        except Exception:
            return True

    def _tick(self):
        next_delay = self.settings.get("tick_interval", TICK_INTERVAL)
        eco = self.settings.get("eco_mode", False)
        if eco:
            next_delay = max(next_delay, 2500)
        try:
            try:
                if self.state() == "iconic":
                    next_delay = max(next_delay, 3000)
                    return
            except Exception:
                log_ignored()
            # Hors premier plan (tu bosses sur une autre fenêtre) → on ralentit beaucoup
            # la boucle : grosse économie CPU/batterie, les stats restent à jour au retour.
            if not self._is_foreground():
                next_delay = max(next_delay, 4000)

            self._tick_count += 1
            cpu     = psutil.cpu_percent()
            ram_pct = psutil.virtual_memory().percent
            self._cpu_history.append(cpu)
            self._ram_history.append(ram_pct)

            on_dash = (getattr(self, "_current", None) == "Dashboard")

            secs = int(datetime.now().timestamp() - self._boot_time)
            up_h, up_m, up_s = secs // 3600, (secs % 3600) // 60, secs % 60
            up_j, up_hh = secs // 86400, (secs % 86400) // 3600

            try:
                self.lbl_cpu.configure(text=f"CPU  {cpu:.0f}%")
                self.lbl_ram.configure(text=f"RAM  {ram_pct:.0f}%")
                self.lbl_time.configure(text=f"{up_h:02d}:{up_m:02d}:{up_s:02d}")
            except Exception: log_ignored()

            if self._tick_count % 5 == 1:
                try: self._cached_disk = psutil.disk_usage("C:\\").percent
                except Exception: log_ignored()
            disk = self._cached_disk

            net_str = "0 KB/s"
            try:
                cur = psutil.net_io_counters()
                sent = max(0, cur.bytes_sent - self._net_prev.bytes_sent)
                recv = max(0, cur.bytes_recv - self._net_prev.bytes_recv)
                self._net_prev = cur
                net_mb = (sent + recv) / 1024 / 1024
                self._net_history.append(net_mb)
                net_str = f"{(sent+recv)/1024:.0f} KB/s" if net_mb < 1 else f"{net_mb:.2f} Mo/s"
                self.lbl_net.configure(text=f"NET  {net_str}")
            except Exception:
                net_mb = 0

            if self._tick_count % 7 == 1:
                self._calc_health_score(cpu, ram_pct)
            score = self._health_score
            color = GREEN if score >= 80 else (ORANGE if score >= 50 else RED)
            try:
                self.lbl_score.configure(text=f"Santé  {score}/100", text_color=color)
            except Exception: log_ignored()

            if on_dash:
                try:
                    for key, val in [("cpu", cpu), ("ram", ram_pct), ("disk", disk)]:
                        vl, bar = self._metric_cards[key]
                        vl.configure(text=f"{val:.0f}%"); bar.set(val / 100)
                    vl, bar = self._metric_cards["net"]
                    vl.configure(text=net_str); bar.set(min(net_mb / 10, 1.0))
                except Exception: log_ignored()
                try:
                    self.lbl_score_big.configure(text=f"{score}/100", text_color=color)
                    self.score_bar.set(score / 100); self.score_bar.configure(progress_color=color)
                    self.lbl_score_detail.configure(
                        text=f"CPU {cpu:.0f}%  •  RAM {ram_pct:.0f}%  •  Uptime {up_j}j {up_hh}h {up_m}min")
                except Exception: log_ignored()
                if self._tick_count % (6 if eco else 3) == 0:
                    self._draw_canvas_graph()

            try:
                cpu_thr = self.settings.get("cpu_alert", CPU_ALERT_THRESHOLD)
                ram_thr = self.settings.get("ram_alert", RAM_ALERT_THRESHOLD)
                if getattr(self, "_surveillance_active", False):
                    pass   # le plugin Surveillance gère les alertes (plus complètes)
                elif cpu > cpu_thr and not self._alert_shown.get("cpu"):
                    self._alert_shown["cpu"] = True
                    self._notify_alert(f"⚠  CPU à {cpu:.0f}% — processus actifs élevés")
                elif cpu <= cpu_thr - 10:
                    self._alert_shown["cpu"] = False
                if getattr(self, "_surveillance_active", False):
                    pass
                elif ram_pct > ram_thr and not self._alert_shown.get("ram"):
                    self._alert_shown["ram"] = True
                    self._notify_alert(f"⚠  RAM à {ram_pct:.0f}% utilisée")
                elif ram_pct <= ram_thr - 10:
                    self._alert_shown["ram"] = False
            except Exception: log_ignored()

        except Exception: log_ignored()
        finally:
            self.after(next_delay, self._tick)

    # ════════════════════════════════════════════════════════
    # NOTIFICATIONS DISCRÈTES (non-bloquantes)
    # ════════════════════════════════════════════════════════
    def _notify_alert(self, msg):
        try:
            ts = datetime.now().strftime("%H:%M:%S")
            self.alert_box.configure(text_color=ORANGE)
            self.alert_box.delete("0.0", "end")
            self.alert_box.insert("end", f"[{ts}]  {msg}\n")
        except Exception: log_ignored()
        try:
            toast = ctk.CTkToplevel(self)
            toast.overrideredirect(True)
            toast.attributes("-topmost", True)
            sw = toast.winfo_screenwidth(); sh = toast.winfo_screenheight()
            tw, th = 340, 60
            toast.geometry(f"{tw}x{th}+{sw-tw-20}+{sh-th-60}")
            toast.configure(fg_color="#1e1e1e")
            ctk.CTkFrame(toast, fg_color=ORANGE, height=3, corner_radius=0).pack(fill="x")
            ctk.CTkLabel(toast, text=msg, font=FONT_SMALL, text_color="#ffffff",
                         wraplength=320).pack(expand=True)
            toast.after(4000, toast.destroy)
        except Exception: log_ignored()

    # ════════════════════════════════════════════════════════
    # BENCHMARK
    # ════════════════════════════════════════════════════════
    def do_benchmark(self):
        def t():
            self._log("▶  Benchmark PC en cours…")
            import time, math

            self._log("   ⚡  Test CPU…")
            t0 = time.perf_counter()
            x = 0
            for i in range(1, 500001):
                x += math.sqrt(i) * math.log(i)
            cpu_ms = (time.perf_counter() - t0) * 1000

            self._log("   🧠  Test RAM…")
            t0 = time.perf_counter()
            data = bytearray(64 * 1024 * 1024)
            for i in range(0, len(data), 4096): data[i] = i % 256
            ram_ms = (time.perf_counter() - t0) * 1000

            self._log("   💾  Test disque…")
            import os
            _fd, tmp = tempfile.mkstemp(suffix=".bench"); os.close(_fd)
            chunk = b"x" * 65536
            t0 = time.perf_counter()
            try:
                with open(tmp, "wb") as f:
                    for _ in range(512): f.write(chunk)
                disk_write_ms = (time.perf_counter() - t0) * 1000
                t0 = time.perf_counter()
                with open(tmp, "rb") as f: f.read()
                disk_read_ms = (time.perf_counter() - t0) * 1000
            except Exception as e:
                disk_write_ms = disk_read_ms = -1
                self._log(f"   ✖  Disque : {e}")
            finally:
                try: os.remove(tmp)
                except Exception: log_ignored()

            cpu_score  = max(0, 100 - int(cpu_ms / 30))
            ram_score  = max(0, 100 - int(ram_ms / 5))
            disk_score = max(0, 100 - int(disk_write_ms / 100)) if disk_write_ms > 0 else 0
            total = (cpu_score + ram_score + disk_score) // 3

            self._log("─" * 48)
            self._log(f"   ⚡  CPU    : {cpu_ms:>7.0f} ms   score {cpu_score}/100")
            self._log(f"   🧠  RAM    : {ram_ms:>7.0f} ms   score {ram_score}/100")
            if disk_write_ms > 0:
                self._log(f"   💾  Disque : écriture {disk_write_ms:.0f}ms  lecture {disk_read_ms:.0f}ms   score {disk_score}/100")
            self._log(f"   🏆  SCORE TOTAL : {total}/100")
            self._log("─" * 48 + "\n")
        self._run_bg("Benchmark CPU / RAM / Disque", t)

    # ════════════════════════════════════════════════════════
    # DÉMARRAGE AUTOMATIQUE WINDOWS
    # ════════════════════════════════════════════════════════
    def do_autostart_enable(self):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE)
            exe = sys.executable
            script = os.path.abspath("pc_tool.py")
            val = f'"{exe}" "{script}"'
            winreg.SetValueEx(key, "PCTool", 0, winreg.REG_SZ, val)
            winreg.CloseKey(key)
            self._log("✔  PC Tool ajouté au démarrage Windows.\n")
        except Exception as e:
            self._log_exc("autostart_enable", e)

    def do_autostart_disable(self):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE)
            try: winreg.DeleteValue(key, "PCTool")
            except FileNotFoundError: pass
            winreg.CloseKey(key)
            self._log("✔  PC Tool retiré du démarrage Windows.\n")
        except Exception as e:
            self._log_exc("autostart_disable", e)

    def do_autostart_check(self):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run")
            try:
                val, _ = winreg.QueryValueEx(key, "PCTool")
                winreg.CloseKey(key)
                self._log(f"✔  Démarrage auto ACTIF : {val}\n")
                return True
            except FileNotFoundError:
                winreg.CloseKey(key)
                self._log("○  Démarrage auto INACTIF.\n")
                return False
        except Exception as e:
            self._log_exc("autostart_check", e); return False

    # ════════════════════════════════════════════════════════
    # CONNEXIONS RÉSEAU EN TEMPS RÉEL
    # ════════════════════════════════════════════════════════
    def do_live_connections(self):
        def t():
            self._log("▶  Connexions réseau actives…")
            try:
                conns = psutil.net_connections(kind="inet")
                ESTABLISHED = [c for c in conns if c.status == "ESTABLISHED"]
                LISTENING   = [c for c in conns if c.status == "LISTEN"]
                self._log(f"   {len(ESTABLISHED)} établie(s)  •  {len(LISTENING)} en écoute")
                self._log(f"   {'PROTO':<6} {'IP LOCALE':<22} {'IP DISTANTE':<22} {'PID':<7} {'PROCESS'}")
                self._log("   " + "─"*70)
                for c in sorted(ESTABLISHED, key=lambda x: x.pid or 0):
                    try: pname = psutil.Process(c.pid).name()[:18] if c.pid else "?"
                    except Exception: pname = "?"
                    laddr = f"{c.laddr.ip}:{c.laddr.port}" if c.laddr else "—"
                    raddr = f"{c.raddr.ip}:{c.raddr.port}" if c.raddr else "—"
                    proto = "TCP" if c.type == 1 else "UDP"
                    self._log(f"   {proto:<6} {laddr:<22} {raddr:<22} {c.pid or '?':<7} {pname}")
                self._log("")
            except Exception as e: self._log_exc("live_connections", e)
        threading.Thread(target=t, daemon=True).start()

    def do_bandwidth_monitor(self):
        def t():
            self._log("▶  Mesure bande passante (10s)…")
            try:
                prev = psutil.net_io_counters()
                for i in range(10):
                    time.sleep(1)
                    cur = psutil.net_io_counters()
                    sent = (cur.bytes_sent - prev.bytes_sent) / 1024
                    recv = (cur.bytes_recv - prev.bytes_recv) / 1024
                    self._log(f"   [{i+1:>2}s]  ↑ {sent:>8.1f} KB/s   ↓ {recv:>8.1f} KB/s")
                    prev = cur
                self._log("✔  Mesure terminée.\n")
            except Exception as e: self._log_exc("bandwidth", e)
        threading.Thread(target=t, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PLANIFICATEUR HORAIRE AMÉLIORÉ
    # ════════════════════════════════════════════════════════
    def do_sched_once_at(self, hour: int, minute: int, action_fn):
        def t():
            self._log(f"⏰  Tâche planifiée à {hour:02d}:{minute:02d}…")
            while True:
                now = datetime.now()
                if now.hour == hour and now.minute == minute:
                    self._log(f"⏰  Exécution de la tâche planifiée ({hour:02d}:{minute:02d})")
                    try: action_fn()
                    except Exception as e: self._log_exc("sched_once", e)
                    break
                time.sleep(30)
        threading.Thread(target=t, daemon=True).start()


# ════════════════════════════════════════════════════════════
# ENTRY POINT
# ════════════════════════════════════════════════════════════
def _maint_human(n):
    n = float(n)
    for u in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024 or u == "To":
            return (f"{n:.0f} {u}" if u == "o" else f"{n:.1f} {u}")
        n /= 1024
    return f"{n:.1f} To"


def _maint_log(msg):
    try:
        ensure_dir()
        with open(os.path.join(APP_DIR, "maintenance.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
    except Exception:
        pass


def _maint_clean_dir(path):
    """Supprime le contenu d'un dossier temporaire ; renvoie (octets_libérés, nb_fichiers)."""
    freed = 0
    nfiles = 0
    if not path or not os.path.isdir(path):
        return freed, nfiles
    for root, dirs, files in os.walk(path, topdown=False, onerror=lambda e: None):
        for name in files:
            fp = os.path.join(root, name)
            try:
                sz = os.path.getsize(fp)
                os.remove(fp)
                freed += sz
                nfiles += 1
            except Exception:
                pass
        for name in dirs:
            try:
                os.rmdir(os.path.join(root, name))
            except Exception:
                pass
    return freed, nfiles


def _maint_empty_recycle_bin():
    try:
        import ctypes
        # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        return True
    except Exception:
        return False


def run_maintenance_task():
    """Maintenance « headless » lancée par le Planificateur de tâches Windows
    (sans interface) : nettoie les fichiers temporaires et vide la corbeille."""
    ensure_dir()
    _maint_log("=== Maintenance automatique — début ===")
    total_freed = 0
    total_files = 0
    targets = [os.environ.get("TEMP"), os.environ.get("TMP"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp")]
    seen = set()
    for t in targets:
        if not t:
            continue
        tn = os.path.normcase(os.path.abspath(t))
        if tn in seen:
            continue
        seen.add(tn)
        fr, nf = _maint_clean_dir(t)
        total_freed += fr
        total_files += nf
        _maint_log(f"Nettoyé {t} : {nf} fichier(s), {_maint_human(fr)} libérés")
    if _maint_empty_recycle_bin():
        _maint_log("Corbeille vidée")
    _maint_log(f"=== Terminé : {total_files} fichier(s), {_maint_human(total_freed)} libérés au total ===")
    return total_freed, total_files


if __name__ == "__main__":
    if "--maintenance" in sys.argv:
        run_maintenance_task()
        sys.exit(0)
    app = App()
    app.mainloop()