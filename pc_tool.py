import os
import sys
import subprocess
import threading
import string
import random
import socket
import hashlib
import urllib.request
import json
import time
import queue
import psutil
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from collections import deque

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
    # NE PAS chdir vers sys._MEIPASS : ce dossier temporaire (_MEIxxxx) peut être
    # supprimé par le nettoyage de Temp, ce qui casserait l'app. On se place dans
    # le profil utilisateur (stable) et on accède aux ressources via _resource_path().
    try:
        os.chdir(os.path.expanduser("~"))
    except Exception:
        pass

# DPI-aware : aligne ImageGrab, GetCursorPos et SetCursorPos sur les mêmes
# coordonnées physiques (sinon le contrôle souris distant est décalé si l'écran
# est mis à l'échelle, ex. 125% / 150%).
try:
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-Monitor v2
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass

# ============================================================
#  PC TOOL  v1.1
# ============================================================

VERSION     = "1.1"
APP_NAME    = "PC Tool"
GITHUB_REPO = "Capitain6/pc-tool"
APP_DIR     = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
LOG_FILE    = os.path.join(APP_DIR, "historique.log")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
REMOTE_DEFAULT_PORT  = 9876
TICK_INTERVAL        = 1500   # ms entre chaque rafraîchissement tableau de bord
CPU_ALERT_THRESHOLD  = 90     # % CPU pour déclencher une alerte
RAM_ALERT_THRESHOLD  = 90     # % RAM pour déclencher une alerte

PROTECTED_PROCESSES = {
    "System", "System Idle Process", "Registry",
    "svchost.exe", "explorer.exe", "dwm.exe", "csrss.exe",
    "winlogon.exe", "lsass.exe", "services.exe", "smss.exe",
    "wininit.exe", "fontdrvhost.exe", "sihost.exe", "taskhostw.exe",
    "spoolsv.exe", "SearchIndexer.exe", "MsMpEng.exe", "NisSrv.exe",
    "SecurityHealthService.exe", "SgrmBroker.exe", "WmiPrvSE.exe",
    "python.exe", "pythonw.exe", "pc_tool.exe",
}

DEFAULT_SETTINGS = {
    "theme":            "dark",
    "lang":             "fr",
    "accent":           "#2196f3",
    "tick_interval":    1500,
    "eco_mode":         False,
    "cpu_alert":        90,
    "ram_alert":        90,
    "dns_primary":      "1.1.1.1",
    "dns_secondary":    "1.0.0.1",
    "tray_enabled":     True,
    "sched_enabled":    False,
    "sched_day":        "Lundi",
    "sched_hour":       "08:00",
    "startup_page":     "Dashboard",
    "remote_port":      REMOTE_DEFAULT_PORT,
    "remote_password":  "pctool",
}

THEMES = {
    "dark": {
        "BG": "#0a0a0a", "SURFACE": "#141414", "RAISED": "#1e1e1e",
        "CARD": "#242424", "BORDER": "#2a2a2a", "TEXT": "#f0f0f0", "MUTED": "#888888",
    },
    "light": {
        "BG": "#f5f5f5", "SURFACE": "#ffffff", "RAISED": "#eeeeee",
        "CARD": "#e8e8e8", "BORDER": "#cccccc", "TEXT": "#111111", "MUTED": "#555555",
    },
}

GREEN  = "#4caf50"; GREEN2 = "#2e7d32"
ORANGE = "#ff9800"; RED    = "#f44336"; RED2 = "#b71c1c"
BLUE   = "#2196f3"; BLUE2  = "#1565c0"
PURPLE = "#9c27b0"; CYAN   = "#00bcd4"

FONT_TITLE = ("Arial", 26, "bold")
FONT_HEAD  = ("Arial", 15, "bold")
FONT_BODY  = ("Arial", 13)
FONT_SMALL = ("Arial", 12)
FONT_TINY  = ("Arial", 10)
FONT_MONO  = ("Courier New", 12)
FONT_BIG   = ("Arial", 34, "bold")
FONT_MED   = ("Arial", 20, "bold")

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
        "uninstaller": "Désinstalleur", "remote": "PC Distant",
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
        "uninstaller": "Uninstaller", "remote": "Remote PC",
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
    "Bleu":   "#2196f3",
    "Vert":   "#4caf50",
    "Violet": "#9c27b0",
    "Orange": "#ff9800",
    "Cyan":   "#00bcd4",
    "Rouge":  "#f44336",
    "Rose":   "#e91e63",
    "Jaune":  "#ffc107",
}

# ════════════════════════════════════════════════════════════
# HELPERS
# ════════════════════════════════════════════════════════════
def ensure_dir():
    os.makedirs(APP_DIR, exist_ok=True)

def _resource_path(name):
    """Chemin d'une ressource (icon.ico…) — fonctionne en dev ET en .exe PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)

def get_local_ip():
    """Détecte la vraie IP du réseau local (ignore les cartes virtuelles WSL/Hyper-V/VirtualBox)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Ne transmet aucune donnée — détermine juste l'interface vers Internet
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "127.0.0.1"
    finally:
        try: s.close()
        except Exception: pass
    return ip

def T(key, settings):
    lang = settings.get("lang", "fr")
    return LANGS.get(lang, LANGS["fr"]).get(key, LANGS["fr"].get(key, key))

def load_settings():
    ensure_dir()
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            s = json.load(f)
        for k, v in DEFAULT_SETTINGS.items():
            s.setdefault(k, v)
        return s
    except Exception:
        return dict(DEFAULT_SETTINGS)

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
    try:
        script = (
            f"Add-Type -AssemblyName System.Windows.Forms; "
            f"$n = New-Object System.Windows.Forms.NotifyIcon; "
            f"$n.Icon = [System.Drawing.SystemIcons]::Information; "
            f"$n.Visible = $true; "
            f"$n.ShowBalloonTip(4000, '{title}', '{message}', "
            f"[System.Windows.Forms.ToolTipIcon]::Warning); "
            f"Start-Sleep 5; $n.Dispose()"
        )
        subprocess.Popen(
            f'PowerShell -WindowStyle Hidden -Command "{script}"',
            shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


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
        self.configure(bg="#0a0a0a")
        self.lift()
        self.attributes("-topmost", True)

        tk.Frame(self, bg=BLUE, bd=0).place(x=0, y=0, width=w, height=3)
        tk.Label(self, text="💻", font=("Arial", 48), bg="#0a0a0a", fg=BLUE).place(x=w//2-32, y=30)
        tk.Label(self, text="PC Tool", font=("Arial", 28, "bold"),
                 bg="#0a0a0a", fg="#f0f0f0").place(x=w//2-60, y=100)
        tk.Label(self, text=f"Version {VERSION}  —  Outil informatique complet",
                 font=("Arial", 11), bg="#0a0a0a", fg="#666666").place(x=w//2-155, y=142)
        self._status = tk.Label(self, text="Démarrage…",
                                font=("Arial", 10), bg="#0a0a0a", fg="#444444")
        self._status.place(x=w//2-40, y=200)
        tk.Frame(self, bg="#1e1e1e", height=4).place(x=40, y=228, width=w-80, height=4)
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
            pass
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
        conn.settimeout(120)
        authenticated = False
        buf = bytearray()
        try:
            while self._running:
                raw = self._recv_line(conn, buf)
                if raw is None:
                    break
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    self._send(conn, {"type": "error", "msg": "invalid JSON"})
                    continue

                if not authenticated:
                    if (msg.get("type") == "auth"
                            and msg.get("password") == self._password):
                        authenticated = True
                        self._send(conn, {
                            "type": "auth_ok",
                            "hostname": socket.gethostname(),
                            "version": VERSION,
                        })
                    else:
                        self._send(conn, {"type": "auth_fail"})
                        break
                    continue

                self._send(conn, self._dispatch(msg))
        except Exception:
            pass
        finally:
            with self._lock:
                self._client_count = max(0, self._client_count - 1)
            try:
                conn.close()
            except Exception:
                pass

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
            # Protège le dossier d'extraction de PC Tool (_MEIxxxx) si exe onefile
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
                        pass
            except Exception:
                pass
            return {"type": "result", "ok": True, "msg": f"{count} éléments supprimés"}

        if cmd == "flush_dns":
            try:
                subprocess.run("ipconfig /flushdns", shell=True,
                               capture_output=True, timeout=15)
            except Exception:
                pass
            return {"type": "result", "ok": True, "msg": "Cache DNS vidé"}

        if cmd == "get_uptime":
            try:
                up = datetime.now() - datetime.fromtimestamp(psutil.boot_time())
                h, r = divmod(int(up.total_seconds()), 3600)
                m, s = divmod(r, 60)
                return {"type": "uptime", "h": h, "m": m, "s": s}
            except Exception as e:
                return {"type": "error", "msg": str(e)}

        # ── Capture d'écran du PC distant
        if cmd == "screenshot":
            try:
                from PIL import ImageGrab, ImageDraw
                import io, base64
                img = ImageGrab.grab().convert("RGB")
                real_w, real_h = img.size
                # ImageGrab ne capture pas le curseur → on le dessine nous-mêmes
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
                    pass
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

        # ── Contrôle souris / clavier distant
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
                    u.mouse_event(0x0800, 0, 0, int(msg.get("dy", 0)), 0)  # WHEEL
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

        # ── Presse-papier distant (lecture)
        if cmd == "get_clipboard":
            try:
                r = subprocess.run(
                    'powershell -NoProfile -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard"',
                    shell=True, capture_output=True, timeout=8)
                text = (r.stdout or b"").decode("utf-8", errors="replace").rstrip("\r\n")
                return {"type": "clipboard", "ok": True, "text": text}
            except Exception as e:
                return {"type": "clipboard", "ok": False, "msg": str(e)}

        # ── Presse-papier distant (écriture)
        if cmd == "set_clipboard":
            text = msg.get("text", "")
            try:
                import tempfile
                tf = tempfile.mktemp(suffix=".pctxt")
                with open(tf, "w", encoding="utf-8") as f:
                    f.write(text)
                subprocess.run(
                    f'powershell -NoProfile -Command "Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 \'{tf}\')"',
                    shell=True, capture_output=True, timeout=8)
                try: os.remove(tf)
                except Exception: pass
                return {"type": "result", "ok": True, "msg": "Presse-papier distant mis à jour"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        # ── Contrôle de l'alimentation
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

        # ── Afficher un message sur le PC distant
        if cmd == "message":
            text  = msg.get("text", "")
            title = msg.get("title", "PC Tool — Message distant")
            try:
                import ctypes
                # MB_ICONINFORMATION | MB_SYSTEMMODAL — non-bloquant via thread
                threading.Thread(
                    target=lambda: ctypes.windll.user32.MessageBoxW(0, text, title, 0x40 | 0x1000),
                    daemon=True).start()
                return {"type": "result", "ok": True, "msg": "Message affiché sur le PC distant"}
            except Exception as e:
                return {"type": "result", "ok": False, "msg": str(e)}

        # ── Exécuter une commande shell sur le PC distant
        if cmd == "run_cmd":
            command = msg.get("cmd", "")
            if not command:
                return {"type": "cmd_result", "ok": False, "output": "Commande vide"}
            try:
                p = subprocess.Popen(command, shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=msg.get("timeout", 30))
                return {"type": "cmd_result", "ok": True,
                        "output": out.decode("cp850", errors="replace")[:8000]}
            except subprocess.TimeoutExpired:
                try: p.kill()
                except Exception: pass
                return {"type": "cmd_result", "ok": False, "output": "⏱ Timeout dépassé"}
            except Exception as e:
                return {"type": "cmd_result", "ok": False, "output": str(e)}

        # ── Infos système détaillées du PC distant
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
                        pass
                info["disks"] = disks
                bat = psutil.sensors_battery()
                if bat:
                    info["battery"] = f"{bat.percent:.0f}% {'(branché)' if bat.power_plugged else '(batterie)'}"
            except Exception as e:
                info["error"] = str(e)
            return {"type": "sysinfo", "data": info}

        # ── Ouvrir un fichier / URL / programme sur le PC distant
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

        # ── Lister un dossier du PC distant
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
                        pass
                entries.sort(key=lambda e: (not e["dir"], e["name"].lower()))
                # Lecteurs disponibles (racines)
                drives = []
                try:
                    import string as _s
                    for d in _s.ascii_uppercase:
                        dp = f"{d}:\\"
                        if os.path.exists(dp): drives.append(dp)
                except Exception:
                    pass
                return {"type": "dir_list", "ok": True, "path": os.path.abspath(path),
                        "entries": entries, "drives": drives}
            except Exception as e:
                return {"type": "dir_list", "ok": False, "msg": str(e)}

        # ── Télécharger un fichier (chunk par chunk)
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

        # ── Recevoir un fichier (upload chunk par chunk)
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

        # ── Contrôle du volume du PC distant
        if cmd == "volume":
            action = msg.get("action", "")  # up / down / mute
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

        # ── Chat texte : message reçu du client
        if cmd == "chat_send":
            sender = msg.get("from", "Client")
            text = msg.get("text", "")
            if text:
                self._app.after(0, lambda: self._app._host_chat_incoming(sender, text))
            return {"type": "result", "ok": True}

        # ── Chat texte : le client récupère les nouveaux messages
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
    def _recv_line(conn, buf):
        """Lecture bufferisée en chunks — supporte les gros payloads (captures d'écran)."""
        MAX = 64 * 1024 * 1024  # 64 Mo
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
            pass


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
                pass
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
        """Lecture bufferisée en chunks — supporte les gros payloads (captures d'écran)."""
        MAX = 64 * 1024 * 1024  # 64 Mo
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
class App(ctk.CTk):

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
        self._alert_shown    = {}  # dict: "cpu"/"ram" -> bool
        self._health_score   = 100
        self._proc_running   = False
        self._cancel_scan    = False
        self._about_open     = False

        # FIX: cache boot_time to avoid repeated syscalls in _tick
        self._boot_time  = psutil.boot_time()
        # FIX: throttle canvas redraws (every 3 ticks)
        self._tick_count = 0
        self._activity_n = 0   # compteur d'opérations en cours (indicateur)
        # OPTIM: caches pour réduire la conso sur petites machines
        try:
            self._disk_mounts = [p.mountpoint for p in psutil.disk_partitions()
                                 if "cdrom" not in p.opts and p.fstype]
        except Exception:
            self._disk_mounts = ["C:\\"]
        if not self._disk_mounts:
            self._disk_mounts = ["C:\\"]
        self._cached_disk = 0.0

        # FIX: threading.Event for ping — avoids race condition on stdout after terminate()
        self._ping_proc       = None
        self._ping_stop_event = threading.Event()

        # FIX: threading.Event for scheduler — allows clean restart on settings change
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
        # Chat texte distant
        self._chat_log           = []      # historique partagé (côté hôte)
        self._chat_lock          = threading.Lock()
        self._host_chat_win      = None
        self._client_chat_win    = None
        self._chat_client_log    = []      # copie locale (côté client)
        self._chat_client_seen   = 0
        self._chat_poll_active   = False

        self.withdraw()
        self.title(f"{APP_NAME}  v{VERSION}")
        self.geometry("1420x960")
        self.resizable(True, True)
        # Icône de la fenêtre (et de la barre des tâches)
        try:
            ico = _resource_path("icon.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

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
        accent = self.settings.get("accent", "Bleu")
        # accent peut être un nom ("Bleu", "Vert"…) ou déjà un code hex
        if isinstance(accent, str) and accent.startswith("#"):
            BLUE = accent
        else:
            BLUE = ACCENT_COLORS.get(accent, "#2196f3")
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
        # Stop remote services cleanly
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
        # Utilise l'icône .ico si dispo, sinon dessine une icône simple
        try:
            ico = _resource_path("icon.ico")
            if os.path.exists(ico):
                return Image.open(ico)
        except Exception:
            pass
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

        # Stats live dans l'infobulle du tray
        self._tray_stats_run = True
        def stats_loop():
            while self._tray_stats_run and self._tray_icon is not None:
                try:
                    cpu = psutil.cpu_percent()
                    ram = psutil.virtual_memory().percent
                    self._tray_icon.title = (f"PC Tool v{VERSION}\n"
                                             f"CPU {cpu:.0f}%   RAM {ram:.0f}%   Santé {self._health_score}/100")
                except Exception:
                    pass
                time.sleep(3)
        threading.Thread(target=stats_loop, daemon=True).start()

    # ════════════════════════════════════════════════════════
    # PLANIFICATEUR — FIX: uses Event so restart on settings change works
    # ════════════════════════════════════════════════════════
    def _start_scheduler(self):
        # Signal old thread to exit, then wait briefly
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
        self._proc_running   = False
        self._cancel_scan    = False
        self._remote_poll_active = False
        self._build()

    def _log(self, msg):
        ts   = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}]  {msg}\n"
        self.output.insert("end", line)
        self.output.see("end")
        try:
            ensure_dir()
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass
        if self._current == "Historique":
            self._refresh_historique()

    # ════════════════════════════════════════════════════════
    # INDICATEUR D'ACTIVITÉ (spinner « en cours / terminé »)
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
            except Exception: pass
            self.after(2500, self._activity_idle)
            return
        frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
        try:
            self._activity_lbl.configure(text=f"{frames[i % len(frames)]}  {self._activity_label}…",
                                         text_color=ORANGE)
        except Exception: pass
        self.after(110, lambda: self._activity_spin(i + 1))

    def _activity_idle(self):
        if getattr(self, "_activity_n", 0) <= 0:
            try: self._activity_lbl.configure(text="✔  Prêt", text_color=GREEN)
            except Exception: pass

    def _activity_end(self):
        self._activity_n = max(0, getattr(self, "_activity_n", 0) - 1)

    def _run_bg(self, label, fn):
        """Lance fn() dans un thread en affichant l'indicateur d'activité."""
        self._activity_start(label)
        def wrapper():
            try: fn()
            finally:
                self.after(0, self._activity_end)
        threading.Thread(target=wrapper, daemon=True).start()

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
        self._log(f"▶  Ouverture : {label}")
        os.system(f"start {cmd}")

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

        ctk.CTkLabel(ih, text="💻  PC Tool", font=FONT_TITLE, text_color=self.TEXT).pack(side="left")
        ctk.CTkLabel(ih, text=f"v{VERSION}", font=FONT_SMALL, text_color=BLUE).pack(
            side="left", padx=(6,0), pady=(8,0))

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

        ctk.CTkButton(hdr_right, text=self._t("settings"),
                      command=self._open_settings,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=120,
                      border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,8))

        ctk.CTkButton(hdr_right, text=self._t("about"),
                      command=self._open_about,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=110,
                      border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,8))

        self.update_btn = ctk.CTkButton(
            hdr_right, text="🔍  Mises à jour",
            command=self.do_check_update,
            fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
            font=FONT_SMALL, corner_radius=8, height=30, width=130,
            border_width=1, border_color=self.BORDER)
        self.update_btn.pack(side="left", padx=(0,16))

        stats_row = ctk.CTkFrame(hdr_right, fg_color="transparent")
        stats_row.pack(side="left")
        self.lbl_score = ctk.CTkLabel(stats_row, text="Santé ―/100",
                                       font=("Arial",12,"bold"), text_color=GREEN, width=130)
        self.lbl_cpu   = ctk.CTkLabel(stats_row, text="CPU  0%",
                                       font=FONT_SMALL, text_color=self.MUTED, width=90)
        self.lbl_ram   = ctk.CTkLabel(stats_row, text="RAM  0%",
                                       font=FONT_SMALL, text_color=self.MUTED, width=90)
        self.lbl_net   = ctk.CTkLabel(stats_row, text="NET  0 KB/s",
                                       font=FONT_SMALL, text_color=self.MUTED, width=110)
        self.lbl_time  = ctk.CTkLabel(stats_row, text="00:00:00",
                                       font=FONT_SMALL, text_color=self.MUTED, width=76)
        for w in (self.lbl_score, self.lbl_cpu, self.lbl_ram, self.lbl_net, self.lbl_time):
            w.pack(side="left", padx=6)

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
                     font=("Arial",12,"bold"), text_color=self.MUTED).pack(side="left")
        # Indicateur d'activité (spinner + nom de l'opération en cours)
        self._activity_lbl = ctk.CTkLabel(out_top, text="✔  Prêt",
                                          font=("Arial",12,"bold"), text_color=GREEN)
        self._activity_lbl.pack(side="left", padx=(16,0))
        br = ctk.CTkFrame(out_top, fg_color="transparent")
        br.pack(side="right")
        for txt, cmd in [(f"💾  {self._t('save_log')}", self._save_log),
                         (f"🗑  {self._t('clear')}", self._clear)]:
            ctk.CTkButton(br, text=txt, command=cmd,
                          fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                          font=FONT_TINY, corner_radius=6, height=24,
                          border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,6))
        self.output = ctk.CTkTextbox(out_frame, height=280, fg_color=self.RAISED,
                                      text_color=self.TEXT, font=FONT_MONO,
                                      border_color=self.BORDER, border_width=1, corner_radius=8)
        self.output.pack(fill="x", padx=12, pady=(0,10))

        self.page_area = ctk.CTkFrame(content_area, fg_color="transparent")
        self.page_area.pack(fill="both", expand=True)

        # Build all pages
        self._build_page_dashboard()
        self._build_page_moniteur()
        self._build_page_systeme()
        self._build_page_nettoyage()
        self._build_page_securite()
        self._build_page_reseau()
        self._build_page_outils()
        self._build_page_desinstalleur()
        self._build_page_rapport()
        self._build_page_distant()
        self._build_page_demarrage()
        self._build_page_youtube()
        self._build_page_historique()

        ctk.CTkLabel(self.sidebar, text="NAVIGATION",
                     font=FONT_TINY, text_color=self.MUTED).pack(pady=(18,6))

        lang_pages = {
            "Dashboard":      (self._t("dashboard"),   "📊"),
            "Moniteur":       (self._t("monitor"),     "📈"),
            "Système":        (self._t("system"),      "🖥"),
            "Nettoyage":      (self._t("clean"),       "🧹"),
            "Sécurité":       (self._t("security"),    "🔒"),
            "Réseau":         (self._t("network"),     "🌐"),
            "Outils Windows": (self._t("tools"),       "🔧"),
            "Désinstalleur":  (self._t("uninstaller"), "🗑"),
            "Rapport":        ("Rapport",              "📄"),
            "PC Distant":     (self._t("remote"),      "🖥"),
            "Démarrage":      ("Démarrage",            "🚀"),
            "Téléchargeur":   ("Téléchargeur",         "⬇"),
            "Historique":     (self._t("history"),     "📋"),
        }
        for name, (label, icon) in lang_pages.items():
            b = ctk.CTkButton(
                self.sidebar, text=f"  {icon}  {label}",
                command=lambda n=name: self._show(n),
                fg_color="transparent", hover_color=self.RAISED,
                text_color=self.MUTED, font=FONT_BODY,
                anchor="w", corner_radius=8, height=44, border_width=0)
            b.pack(fill="x", padx=8, pady=2)
            self._nav_btns[name] = b

        ctk.CTkFrame(self.sidebar, height=1, fg_color=self.BORDER).pack(fill="x", pady=8)
        ctk.CTkButton(self.sidebar, text=f"🚨  {self._t('emergency')}",
                      command=self.do_mode_urgence,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=("Arial",12,"bold"), corner_radius=8, height=44).pack(
                          fill="x", padx=8, pady=(0,8))

        ctk.CTkFrame(self.sidebar, height=1, fg_color=self.BORDER).pack(fill="x", pady=(0,8))
        ctk.CTkButton(self.sidebar, text="☕  Soutenir le projet",
                      command=self._open_kofi,
                      fg_color="#FF5E5B", hover_color="#e04f4c", text_color="white",
                      font=("Arial",11,"bold"), corner_radius=8, height=38).pack(
                          fill="x", padx=8, pady=(0,12))

        self.bind("<Control-s>", lambda e: self._save_log())
        self.bind("<Control-r>", lambda e: self._refresh_proc_table() if self._current == "Moniteur" else None)
        self.bind("<F5>",        lambda e: self._refresh_proc_table() if self._current == "Moniteur" else None)
        self.bind("<Control-l>", lambda e: self._clear())
        self.bind("<Control-c>", lambda e: self.do_stop_ping())
        self.bind("<Escape>",    lambda e: self._close_about_if_open())

        start_page = self.settings.get("startup_page", "Dashboard")
        self._show(start_page if start_page in self._pages else "Dashboard")

    def _close_about_if_open(self):
        if self._about_open:
            self._about_open = False
            try:
                for widget in self.winfo_children():
                    if isinstance(widget, ctk.CTkFrame) and widget.winfo_width() < 500:
                        widget.destroy()
            except Exception:
                pass

    def _show(self, name):
        if self._current:
            self._pages[self._current].pack_forget()
            self._nav_btns[self._current].configure(
                fg_color="transparent", text_color=self.MUTED)
        self._pages[name].pack(fill="both", expand=True)
        self._nav_btns[name].configure(fg_color=self.RAISED, text_color=self.TEXT)
        self._current = name
        if name == "Moniteur" and not self._proc_running:
            self._start_proc_monitor()

    # ════════════════════════════════════════════════════════
    # PAGE  DASHBOARD
    # ════════════════════════════════════════════════════════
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
            text="  ⌨️  Raccourcis : Ctrl+S sauvegarder log  •  Ctrl+L effacer  •  F5 actualiser moniteur  •  Echap fermer panneau",
            font=FONT_TINY, text_color=self.MUTED).pack(anchor="w", padx=14, pady=(4,8))

    # ════════════════════════════════════════════════════════
    # PAGE  MONITEUR  — FIX: psutil fetch threaded, render on main thread
    # ════════════════════════════════════════════════════════
    def _build_page_moniteur(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Moniteur"] = page

        hdr = ctk.CTkFrame(page, fg_color="transparent")
        hdr.pack(fill="x", padx=14, pady=(12,6))
        ctk.CTkLabel(hdr, text="📈  Moniteur de processus",
                     font=FONT_HEAD, text_color=self.TEXT).pack(side="left")
        ctrl = ctk.CTkFrame(hdr, fg_color="transparent")
        ctrl.pack(side="right")
        ctk.CTkLabel(ctrl, text="F5 ou bouton pour actualiser",
                     font=FONT_SMALL, text_color=self.MUTED).pack(side="left", padx=(0,12))
        ctk.CTkButton(ctrl, text="🔄  Actualiser [F5]", command=self._refresh_proc_table,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=32, width=150).pack(side="left", padx=(0,8))

        filt = ctk.CTkFrame(page, fg_color=self.SURFACE,
                            corner_radius=8, border_width=1, border_color=self.BORDER)
        filt.pack(fill="x", padx=14, pady=4)
        fi = ctk.CTkFrame(filt, fg_color="transparent")
        fi.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(fi, text="Trier par :", font=FONT_SMALL,
                     text_color=self.MUTED).pack(side="left", padx=(0,8))
        self.proc_sort_var = ctk.StringVar(value="CPU %")
        ctk.CTkOptionMenu(fi, values=["CPU %","RAM %","Nom","PID"],
                          variable=self.proc_sort_var,
                          fg_color=self.RAISED, button_color=BLUE,
                          font=FONT_SMALL, width=120,
                          command=lambda _: self._refresh_proc_table()).pack(side="left", padx=(0,12))
        ctk.CTkLabel(fi, text="Filtrer :", font=FONT_SMALL,
                     text_color=self.MUTED).pack(side="left", padx=(0,8))
        self.proc_filter_entry = ctk.CTkEntry(fi,
            placeholder_text="Nom du processus…",
            fg_color=self.RAISED, text_color=self.TEXT,
            border_color=self.BORDER, font=FONT_SMALL, width=200)
        self.proc_filter_entry.pack(side="left")
        self.proc_filter_entry.bind("<KeyRelease>", lambda _: self._refresh_proc_table())

        cols_frame = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0)
        cols_frame.pack(fill="x", padx=14, pady=(4,0))
        cols_inner = ctk.CTkFrame(cols_frame, fg_color="transparent")
        cols_inner.pack(fill="x", padx=8, pady=6)
        for txt, w in [("PID",8),("Processus",30),("CPU %",8),("RAM %",8),
                       ("RAM Mo",8),("Statut",10),("Action",8)]:
            ctk.CTkLabel(cols_inner, text=txt, font=("Arial",11,"bold"),
                         text_color=self.MUTED, width=w*10, anchor="w").pack(side="left", padx=4)

        self.proc_scroll  = ctk.CTkScrollableFrame(page, fg_color=self.BG)
        self.proc_scroll.pack(fill="both", expand=True, padx=14, pady=(0,6))
        self._proc_rows   = []
        self._proc_running = False

    def _start_proc_monitor(self):
        self._proc_running = True
        self.after(0, self._refresh_proc_table)

    def _refresh_proc_table(self):
        """Fetch processes in a background thread, then render on main thread."""
        filt = self.proc_filter_entry.get().lower().strip()
        sort = self.proc_sort_var.get()

        def fetch():
            try:
                procs = []
                for p in psutil.process_iter(["pid","name","cpu_percent","memory_percent",
                                               "memory_info","status"]):
                    try:
                        info = p.info
                        if filt and filt not in (info["name"] or "").lower():
                            continue
                        procs.append(info)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass

                if sort == "CPU %":   procs.sort(key=lambda x: x["cpu_percent"] or 0, reverse=True)
                elif sort == "RAM %": procs.sort(key=lambda x: x["memory_percent"] or 0, reverse=True)
                elif sort == "Nom":   procs.sort(key=lambda x: (x["name"] or "").lower())
                elif sort == "PID":   procs.sort(key=lambda x: x["pid"] or 0)

                self.after(0, lambda: self._render_proc_table(procs))
            except Exception as e:
                self.after(0, lambda: self._log_exc("Moniteur", e))

        threading.Thread(target=fetch, daemon=True).start()

    def _render_proc_table(self, procs):
        try:
            for widget in self.proc_scroll.winfo_children():
                widget.destroy()

            for i, info in enumerate(procs[:60]):
                cpu    = info["cpu_percent"] or 0
                ram    = info["memory_percent"] or 0
                mem_mb = (info["memory_info"].rss // 1024 // 1024) if info["memory_info"] else 0
                status = info.get("status","?")
                name   = info["name"] or "?"
                pid    = info["pid"] or 0
                is_prot = name in PROTECTED_PROCESSES

                bg_col  = self.RAISED if i%2==0 else self.CARD
                cpu_col = RED if cpu>50 else (ORANGE if cpu>20 else self.TEXT)
                ram_col = RED if ram>30 else (ORANGE if ram>15 else self.TEXT)

                row = ctk.CTkFrame(self.proc_scroll, fg_color=bg_col, corner_radius=4)
                row.pack(fill="x", pady=1)
                ri = ctk.CTkFrame(row, fg_color="transparent")
                ri.pack(fill="x", padx=8, pady=4)

                ctk.CTkLabel(ri, text=str(pid), font=FONT_MONO,
                             text_color=self.MUTED, width=80, anchor="w").pack(side="left", padx=4)
                name_display = ("🔒 " if is_prot else "") + name[:30]
                ctk.CTkLabel(ri, text=name_display, font=FONT_SMALL,
                             text_color=self.MUTED if is_prot else self.TEXT,
                             width=300, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=f"{cpu:.1f}%", font=FONT_MONO,
                             text_color=cpu_col, width=80, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=f"{ram:.1f}%", font=FONT_MONO,
                             text_color=ram_col, width=80, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=f"{mem_mb} Mo", font=FONT_MONO,
                             text_color=self.MUTED, width=80, anchor="w").pack(side="left", padx=4)
                ctk.CTkLabel(ri, text=status, font=FONT_TINY,
                             text_color=self.MUTED, width=100, anchor="w").pack(side="left", padx=4)

                if is_prot:
                    ctk.CTkLabel(ri, text="🔒", font=FONT_TINY,
                                 text_color=self.MUTED, width=36).pack(side="left", padx=4)
                else:
                    ctk.CTkButton(ri, text="✖", width=32, height=24,
                                  command=lambda p=pid, n=name: self._kill_proc(p, n),
                                  fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                                  font=FONT_TINY, corner_radius=4).pack(side="left", padx=4)
        except Exception as e:
            self._log_exc("Moniteur render", e)

    def _kill_proc(self, pid, name):
        if name in PROTECTED_PROCESSES:
            self._log(f"✖  Refusé : {name} est un processus système protégé.")
            return
        if not self._confirm(
            f"Terminer le processus ?\n\n  {name}  (PID {pid})\n\nCette action peut provoquer une perte de données non sauvegardées."
        ):
            return
        # FIX: run in thread; retry with kill() if terminate() times out
        def t():
            try:
                p = psutil.Process(pid)
                p.terminate()
                try:
                    p.wait(timeout=3)
                except psutil.TimeoutExpired:
                    p.kill()
                    self.after(0, lambda: self._log("   (kill forcé utilisé)"))
                self.after(0, lambda: self._log(f"✔  Processus terminé : {name} (PID {pid})\n"))
                self.after(0, self._refresh_proc_table)
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                self.after(0, lambda: self._log_exc(f"kill {name}", e))
        threading.Thread(target=t, daemon=True).start()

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
        repair_card = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=12, border_width=2, border_color=BLUE)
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

    def _build_page_securite(self):
        page = ctk.CTkScrollableFrame(self.page_area, fg_color=self.BG)
        self._pages["Sécurité"] = page
        self._mk_section_title(page, "🔒  Sécurité")

        # ── Audit de sécurité (score + recommandations)
        audit_card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=2, border_color=GREEN2)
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

        bloat_card = ctk.CTkFrame(page, fg_color=self.CARD, corner_radius=12, border_width=2, border_color=ORANGE)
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

        # ── Connexions live + bande passante
        self._mk_section_title(page, "📡  Surveillance en temps réel")
        live_row = ctk.CTkFrame(page, fg_color="transparent"); live_row.pack(fill="x", padx=14)
        live_row.grid_columnconfigure((0,1), weight=1)
        lc = ctk.CTkFrame(live_row, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=CYAN)
        lc.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        lci = ctk.CTkFrame(lc, fg_color="transparent"); lci.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(lci, text="📡  Connexions actives", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(lci, text="Liste toutes les connexions TCP établies.", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ctk.CTkButton(lci, text="▶  Voir connexions", command=self.do_live_connections,
                      fg_color=CYAN, hover_color=BLUE, text_color="#000000",
                      font=FONT_SMALL, corner_radius=8, height=34, width=160).pack(anchor="w")

        bw = ctk.CTkFrame(live_row, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=PURPLE)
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

        # ── Benchmark
        self._mk_section_title(page, "🏆  Benchmark")
        bench_row = ctk.CTkFrame(page, fg_color="transparent"); bench_row.pack(fill="x", padx=14)
        bench_row.grid_columnconfigure((0,1), weight=1)
        bc = ctk.CTkFrame(bench_row, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=BLUE2)
        bc.grid(row=0, column=0, padx=8, pady=8, sticky="ew")
        bci = ctk.CTkFrame(bc, fg_color="transparent"); bci.pack(padx=12, pady=12, fill="x")
        ctk.CTkLabel(bci, text="🏆  Benchmark CPU / RAM / Disque", font=FONT_HEAD, text_color=self.TEXT).pack(anchor="w")
        ctk.CTkLabel(bci, text="Calcul de score de performance (60s max).", font=FONT_SMALL, text_color=self.MUTED).pack(anchor="w", pady=(2,8))
        ctk.CTkButton(bci, text="▶  Lancer le benchmark", command=self.do_benchmark,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=8, height=38, width=200).pack(anchor="w")

        # ── Démarrage automatique
        ac = ctk.CTkFrame(bench_row, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=GREEN2)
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
        ctk.CTkLabel(dhi, text="☑", font=("Arial",11,"bold"), text_color=self.MUTED, width=30).pack(side="left")
        ctk.CTkLabel(dhi, text="Nom", font=("Arial",11,"bold"), text_color=self.MUTED, anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(dhi, text="Version", font=("Arial",11,"bold"), text_color=self.MUTED, width=110).pack(side="left")
        ctk.CTkLabel(dhi, text="Éditeur", font=("Arial",11,"bold"), text_color=self.MUTED, width=150).pack(side="left")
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
        card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=2, border_color=BLUE)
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
                                              text_color=self.TEXT, font=("Courier New",11),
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
                except Exception: pass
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

        # ── SERVEUR
        srv = ctk.CTkFrame(panels, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=GREEN2)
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
        self._dist_srv_pwd.insert(0, self.settings.get("remote_password","pctool"))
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
        ctk.CTkLabel(ip_row, text=f"  {local_ip}", font=("Courier New",12,"bold"), text_color=CYAN).pack(side="left")

        self._dist_srv_status = ctk.CTkLabel(si, text="● Arrêté", font=("Arial",12,"bold"), text_color=self.MUTED)
        self._dist_srv_status.pack(anchor="w", pady=(0,2))
        self._dist_srv_clients_lbl = ctk.CTkLabel(si, text="Clients connectés : 0", font=FONT_SMALL, text_color=self.MUTED)
        self._dist_srv_clients_lbl.pack(anchor="w", pady=(0,8))
        self._dist_srv_btn = ctk.CTkButton(si, text="▶  Démarrer le serveur",
                                           command=self._distant_toggle_server,
                                           fg_color=GREEN2, hover_color=GREEN, text_color=self.TEXT,
                                           font=FONT_BODY, corner_radius=8, height=38, width=220)
        self._dist_srv_btn.pack(anchor="w")

        # ── CLIENT
        cli = ctk.CTkFrame(panels, fg_color=self.RAISED, corner_radius=10, border_width=2, border_color=BLUE2)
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

        # ── Favoris de connexion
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

        self._dist_cli_status = ctk.CTkLabel(ci2, text="○ Déconnecté", font=("Arial",12,"bold"), text_color=self.MUTED)
        self._dist_cli_status.pack(anchor="w", pady=(0,2))
        self._dist_hostname_lbl = ctk.CTkLabel(ci2, text="PC distant : —", font=FONT_SMALL, text_color=self.MUTED)
        self._dist_hostname_lbl.pack(anchor="w", pady=(0,8))
        self._dist_cli_btn = ctk.CTkButton(ci2, text="🔌  Connecter",
                                           command=self._distant_toggle_client,
                                           fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                                           font=FONT_BODY, corner_radius=8, height=38, width=180)
        self._dist_cli_btn.pack(anchor="w")

        # ── Stats distantes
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

        # ── Contrôle à distance (carte unique organisée)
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

        # Groupe : Écran & fichiers
        g = _ctrl_group("Écran & fichiers")
        _ctrl_btn(g, "📸  Capture / contrôle", self._distant_screenshot, primary=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "📁  Fichiers", self._distant_files).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌐  Ouvrir URL/App", self._distant_open).pack(side="left")

        # Groupe : Interaction
        g = _ctrl_group("Interaction")
        _ctrl_btn(g, "💬  Chat", self._distant_chat, primary=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "📢  Message", self._distant_message).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "⌨  Commande", self._distant_command).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "ℹ  Infos système", self._distant_sysinfo).pack(side="left")

        # Groupe : Presse-papier
        g = _ctrl_group("Presse-papier")
        _ctrl_btn(g, "⬇  Récupérer", self._distant_clip_get).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "⬆  Envoyer", self._distant_clip_send).pack(side="left")

        # Groupe : Maintenance
        g = _ctrl_group("Maintenance")
        _ctrl_btn(g, "🧹  Nettoyer Temp", self._distant_clean_temp).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌐  Vider DNS", self._distant_flush_dns).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔄  Actualiser", self._distant_refresh).pack(side="left")

        # Séparateur avant la zone sensible
        ctk.CTkFrame(cc, height=1, fg_color=self.BORDER).pack(fill="x", pady=(10,8))

        # Groupe : Alimentation (zone sensible)
        g = _ctrl_group("⚠  Alimentation")
        _ctrl_btn(g, "⏻  Éteindre", lambda: self._distant_power("shutdown"), danger=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔄  Redémarrer", lambda: self._distant_power("restart"), warn=True).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🔒  Verrouiller", lambda: self._distant_power("lock")).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "🌙  Veille", lambda: self._distant_power("sleep")).pack(side="left", padx=(0,6))
        _ctrl_btn(g, "✖  Annuler arrêt", lambda: self._distant_power("abort")).pack(side="left")

        # ── Processus distants
        self._mk_section_title(page, "🖥  Processus du PC distant")
        ph = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); ph.pack(fill="x", padx=14)
        phi = ctk.CTkFrame(ph, fg_color="transparent"); phi.pack(fill="x", padx=8, pady=6)
        for txt, w in [("PID",80),("Processus",300),("CPU %",80),("RAM %",80),("Action",60)]:
            ctk.CTkLabel(phi, text=txt, font=("Arial",11,"bold"), text_color=self.MUTED, width=w, anchor="w").pack(side="left", padx=4)
        self._dist_proc_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG, height=280)
        self._dist_proc_scroll.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkLabel(self._dist_proc_scroll, text="Connectez-vous à un PC distant pour voir les processus.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)

        # ── Console distante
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
        except Exception: pass

    # ── Favoris de connexion ─────────────────────────────────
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
        except Exception: pass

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
        except Exception: pass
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
        if not pwd: self._dist_log("✖  Mot de passe requis."); return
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
        """Ouvre le port dans le pare-feu Windows (nécessite les droits admin)."""
        def task():
            rule = f"PC Tool Remote {port}"
            try:
                # Supprime une éventuelle ancienne règle puis recrée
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
        # Mémorise pour la connexion de contrôle dédiée (2ème socket)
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
        # Fermer le viewer d'écran s'il est ouvert
        self._screen_live = False; self._screen_control = False
        self._stop_input_channel()
        # Réinitialiser le chat
        self._chat_poll_active = False
        self._chat_client_log = []; self._chat_client_seen = 0
        if getattr(self, "_client_chat_win", None) is not None:
            try: self._client_chat_win.destroy()
            except Exception: pass
            self._client_chat_win = None
        if getattr(self, "_screen_win", None) is not None:
            try: self._screen_win.destroy()
            except Exception: pass
            self._screen_win = None
        if getattr(self, "_files_win", None) is not None:
            try: self._files_win.destroy()
            except Exception: pass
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
        except Exception: pass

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
        # Fenêtre de visualisation (créée une seule fois)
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

        # Canvas pour mapping précis des clics
        self._screen_canvas = tk.Canvas(win, bg="#0a0a0a", highlightthickness=0, bd=0)
        self._screen_canvas.pack(expand=True, fill="both")
        self._screen_canvas.create_text(500, 320, text="⏳  Chargement de l'écran distant…",
                                        fill="#888888", font=("Arial", 14), tags="placeholder")

        # Événements souris / clavier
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
            except Exception: pass
            self._screen_win = None
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._distant_capture_once()

    def _distant_toggle_control(self):
        self._screen_control = not getattr(self, "_screen_control", False)
        if self._screen_control:
            self._screen_ctrl_btn.configure(text="🛑  Arrêter le contrôle", fg_color=RED2, hover_color=RED, text_color=self.TEXT)
            self._screen_canvas.focus_set()
            # Curseur de visée local visible + le vrai curseur distant est dessiné dans l'image
            try: self._screen_canvas.configure(cursor="crosshair", highlightthickness=2, highlightbackground=GREEN)
            except Exception: pass
            self._dist_log("🎮  Contrôle ACTIVÉ — bougez/cliquez/tapez sur l'image.")
            self._start_input_channel()
            if not self._screen_live: self._distant_toggle_live()
        else:
            self._screen_ctrl_btn.configure(text="🎮  Prendre le contrôle", fg_color=ORANGE, hover_color=RED2, text_color="#000000")
            try: self._screen_canvas.configure(cursor="", highlightthickness=0)
            except Exception: pass
            self._dist_log("🎮  Contrôle désactivé.")
            self._stop_input_channel()

    # ── Canal d'entrée dédié (2ème socket) pour un contrôle fluide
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
            # Boucle d'envoi : événements discrets prioritaires, déplacement coalescé (dernier gagne)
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
            except Exception: pass
            self._screen_input_client = None
        threading.Thread(target=connect_and_run, daemon=True).start()

    def _stop_input_channel(self):
        self._input_worker_run = False
        ic = self._screen_input_client
        if ic is not None:
            try: ic.disconnect()
            except Exception: pass
        self._screen_input_client = None

    def _screen_to_remote(self, ex, ey):
        """Convertit un point canvas (ex,ey) en coordonnées écran réelles du PC distant."""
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
        # Coalescing : on ne garde que la dernière position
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
        """Met un événement discret en file. Si le canal n'est pas prêt, envoi direct de secours."""
        if self._input_q is not None and self._input_worker_run:
            try: self._input_q.put_nowait(payload); return
            except Exception: pass
        # Secours : envoi direct via le canal principal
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
        # Plus fluide en mode contrôle/live : qualité abaissée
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
            # Lissage de qualité (LANCZOS) pour un rendu net
            resample = getattr(Image, "Resampling", Image).LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
            disp = img.resize((dw, dh), resample)
            self._screen_disp_size = (dw, dh)
            ox, oy = (cw - dw) // 2, (ch - dh) // 2
            self._screen_offset = (ox, oy)
            self._screen_tkimg = ImageTk.PhotoImage(disp)  # garder une réf
            cv.delete("all")
            cv.create_image(ox, oy, anchor="nw", image=self._screen_tkimg)

            # Compteur FPS (lissé)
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
            # Enchaîne la frame suivante immédiatement (plus fluide en contrôle)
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
            pass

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
            except Exception: pass
        win.protocol("WM_DELETE_WINDOW", close)
        win.after(120, lambda: entry.focus_set())
        return win, scroll

    # ── Côté HÔTE (serveur) ──────────────────────────────────
    def _chat_push(self, sender, text):
        with self._chat_lock:
            self._chat_log.append({"sender": sender, "text": text,
                                   "ts": datetime.now().strftime("%H:%M")})

    def _host_chat_incoming(self, sender, text):
        """Appelé par le serveur quand un client envoie un message."""
        self._chat_push(sender, text)
        self._host_chat_show()
        self._host_chat_render()
        try: self._notify_alert(f"💬 {sender} : {text[:40]}")
        except Exception: pass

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

    # ── Côté CLIENT ──────────────────────────────────────────
    def _distant_chat(self):
        if not self._remote_client.connected:
            self._dist_log("✖  Connectez-vous d'abord à un PC distant."); return
        if self._client_chat_win is not None:
            try:
                self._client_chat_win.deiconify(); self._client_chat_win.lift(); return
            except Exception:
                self._client_chat_win = None
        def on_send(txt):
            # Pas d'ajout local : le serveur est la source unique → pas de doublon.
            # On envoie puis on déclenche un poll immédiat pour l'afficher tout de suite.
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
        # démarre le polling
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
            except Exception: pass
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
        # Lecteurs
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
        """Dossier de réception fiable, toujours dans le profil utilisateur (pas de souci OneDrive/Bureau)."""
        d = os.path.join(os.path.expanduser("~"), "PCTool_Recu")
        try: os.makedirs(d, exist_ok=True)
        except Exception: pass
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
                # Ouvre l'explorateur avec le fichier sélectionné
                def done():
                    self._files_progress.set(1.0)
                    self._files_status.configure(text=f"✔  Reçu dans : {save_dir}")
                    self._dist_log(f"✔  Fichier reçu : {local_path}")
                    try: subprocess.Popen(f'explorer /select,"{local_path}"')
                    except Exception: pass
                self.after(0, done)
            except Exception as e:
                self.after(0, lambda: (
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
                            if first:  # fichier vide → le créer quand même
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
                self.after(0, lambda: self._files_status.configure(text=f"✖  {e}"))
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

        # En-tête colonnes
        ph = ctk.CTkFrame(page, fg_color=self.SURFACE, corner_radius=0); ph.pack(fill="x", padx=14)
        phi = ctk.CTkFrame(ph, fg_color="transparent"); phi.pack(fill="x", padx=10, pady=6)
        for txt, w in [("État",70),("Programme",240),("Origine",130),("Commande",360)]:
            ctk.CTkLabel(phi, text=txt, font=("Arial",11,"bold"), text_color=self.MUTED, width=w, anchor="w").pack(side="left", padx=4)

        self._startup_scroll = ctk.CTkScrollableFrame(page, fg_color=self.BG)
        self._startup_scroll.pack(fill="both", expand=True, padx=14, pady=(0,14))
        ctk.CTkLabel(self._startup_scroll, text="Cliquez sur « Actualiser » pour charger.",
                     font=FONT_SMALL, text_color=self.MUTED).pack(pady=20)
        self.after(150, self._load_startup_entries)

    def _startup_sources(self):
        """Liste des sources de démarrage : (hive, run_path, approved_hive, approved_path, scope)."""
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
            # 1) Clés de registre Run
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
                except Exception: pass
            # 2) Dossiers de démarrage (raccourcis)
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
        """Lit l'état dans StartupApproved : 1er octet 0x03 = désactivé, sinon activé."""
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
            # Switch état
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
        # 12 octets : octet 0 = 0x02 (activé) / 0x03 (désactivé)
        data = bytes([0x02 if enable else 0x03, 0,0,0]) + b"\x00"*8
        name = entry["name"] if entry["kind"] == "reg" else entry.get("fname", entry["name"])
        try:
            key = winreg.CreateKey(entry["app_hive"], entry["app_path"])
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, data)
            winreg.CloseKey(key)
            entry["enabled"] = enable
            self._log(f"🚀  Démarrage : « {entry['name']} » {'activé' if enable else 'désactivé'}.")
            # met à jour le compteur
            self.after(50, self._load_startup_entries)
        except PermissionError:
            var.set(entry["enabled"])  # annule le switch visuellement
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

        card = ctk.CTkFrame(page, fg_color=self.RAISED, corner_radius=12, border_width=2, border_color=RED2)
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
        else:  # Auto
            path = os.path.join(home, "Music" if is_audio else "Videos")
        try: os.makedirs(path, exist_ok=True)
        except Exception: pass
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
            pass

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
                    pass

            self.after(0, lambda: (
                self._yt_progress.set(1.0),
                self._yt_status.configure(text=f"✔  Terminé : {os.path.basename(out_file)}", text_color=GREEN)))
            self._log(f"✔  YouTube téléchargé : {out_file}\n")
        except Exception as e:
            self.after(0, lambda: self._yt_status.configure(text=f"✖  Erreur : {e}", text_color=RED))
            self._log_exc("yt_download", e)
        finally:
            self.after(0, lambda: self._yt_btn.configure(state="normal"))

    # ════════════════════════════════════════════════════════
    # PAGE  HISTORIQUE
    # ════════════════════════════════════════════════════════
    def _build_page_historique(self):
        page = ctk.CTkFrame(self.page_area, fg_color=self.BG)
        self._pages["Historique"] = page
        self._mk_section_title(page, "📋  Historique des actions")
        btn_row = ctk.CTkFrame(page, fg_color="transparent"); btn_row.pack(fill="x", padx=14, pady=(0,8))
        ctk.CTkButton(btn_row, text="🔄  Actualiser", command=self._refresh_historique,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.MUTED,
                      font=FONT_SMALL, corner_radius=8, height=30, width=120,
                      border_width=1, border_color=self.BORDER).pack(side="left", padx=(0,8))
        ctk.CTkButton(btn_row, text="🗑  Vider l'historique", command=self._clear_historique,
                      fg_color=RED2, hover_color=RED, text_color=self.TEXT,
                      font=FONT_SMALL, corner_radius=8, height=30, width=160).pack(side="left")
        self.histo_box = ctk.CTkTextbox(page, fg_color=self.RAISED, text_color=self.TEXT,
                                        font=FONT_MONO, border_color=self.BORDER, border_width=1, corner_radius=8)
        self.histo_box.pack(fill="both", expand=True, padx=14, pady=(0,14))
        self._refresh_historique()

    def _refresh_historique(self):
        try:
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, "r", encoding="utf-8") as f: content = f.read()
                self.histo_box.delete("0.0","end"); self.histo_box.insert("end", content); self.histo_box.see("end")
            else:
                self.histo_box.delete("0.0","end"); self.histo_box.insert("end","Aucun historique enregistré.\n")
        except Exception as e: self._log_exc("refresh_historique", e)

    def _clear_historique(self):
        if not self._confirm("Effacer tout l'historique des actions ?\nCette action est irréversible."): return
        try:
            if os.path.exists(LOG_FILE): os.remove(LOG_FILE)
            self.histo_box.delete("0.0","end"); self.histo_box.insert("end","Historique effacé.\n")
        except Exception as e: self._log_exc("clear_historique", e)

    # ════════════════════════════════════════════════════════
    # HELPERS UI
    # ════════════════════════════════════════════════════════
    def _mk_section_title(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=FONT_HEAD, text_color=self.MUTED).pack(anchor="w", padx=14, pady=(14,4))
        ctk.CTkFrame(parent, height=1, fg_color=self.BORDER).pack(fill="x", padx=14, pady=(0,8))

    def _mk_btn_run(self, parent, text, desc, cmd, color=BLUE):
        frame = ctk.CTkFrame(parent, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        inner = ctk.CTkFrame(frame, fg_color="transparent"); inner.pack(padx=10, pady=10, fill="x")
        ctk.CTkLabel(inner, text=text, font=FONT_HEAD, text_color=self.TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(inner, text=desc, font=FONT_SMALL, text_color=self.MUTED, anchor="w", wraplength=290).pack(anchor="w", pady=(2,6))
        ctk.CTkButton(inner, text="▶  Lancer", command=cmd, fg_color=color, hover_color=BLUE2,
                      text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=30, width=120).pack(anchor="w")
        return frame

    def _mk_btn_open(self, parent, text, desc, cmd):
        frame = ctk.CTkFrame(parent, fg_color=self.RAISED, corner_radius=10, border_width=1, border_color=self.BORDER)
        inner = ctk.CTkFrame(frame, fg_color="transparent"); inner.pack(padx=10, pady=10, fill="x")
        ctk.CTkLabel(inner, text=text, font=FONT_HEAD, text_color=self.TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(inner, text=desc, font=FONT_SMALL, text_color=self.MUTED, anchor="w", wraplength=290).pack(anchor="w", pady=(2,6))
        ctk.CTkButton(inner, text="▶  Ouvrir", command=cmd, fg_color=self.RAISED, hover_color=self.CARD,
                      text_color=self.TEXT, font=FONT_SMALL, corner_radius=8, height=30, width=120,
                      border_width=1, border_color=self.BORDER).pack(anchor="w")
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
            # OPTIM: utilise la liste de disques mise en cache (au lieu de la recalculer)
            for mp in self._disk_mounts:
                try:
                    d = psutil.disk_usage(mp)
                    if d.percent > 95: score -= 15
                    elif d.percent > 85: score -= 5
                except Exception: pass
        except Exception: pass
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
                # Zone remplie sous la courbe
                poly = [xs[0], h]
                for x, y in zip(xs, ys): poly += [x, y]
                poly += [xs[-1], h]
                # Couleur de remplissage semi-transparente via stipple
                canvas.create_polygon(poly, fill=color, outline="", stipple="gray25")
                # Ligne principale
                for i in range(len(hist) - 1):
                    canvas.create_line(xs[i], ys[i], xs[i+1], ys[i+1],
                                       fill=color, width=2, smooth=True)
        except Exception: pass

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Système
    # ════════════════════════════════════════════════════════
    def _ps_run(self, inner, timeout=25):
        """Exécute une commande PowerShell et renvoie la sortie (UTF-8).
        Remplace wmic, supprimé des Windows 11 récents."""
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
            # psutil.sensors_temperatures() n'existe que sous Linux
            if hasattr(psutil, "sensors_temperatures"):
                try:
                    temps = psutil.sensors_temperatures()
                    if temps:
                        for name, entries in temps.items():
                            for e in entries:
                                self._log(f"   {name} — {e.label or 'core'} : {e.current:.1f}°C")
                        self._log(""); return
                except Exception:
                    pass
            # Windows : WMI MSAcpi_ThermalZoneTemperature (en dixièmes de Kelvin)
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
                    except Exception: pass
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
        # IMPORTANT : ne pas supprimer le dossier d'extraction de PC Tool lui-même
        # (_MEIxxxx en mode .exe onefile), sinon l'app se casse en pleine exécution.
        protected = ""
        if getattr(sys, "frozen", False):
            protected = os.path.normcase(getattr(sys, "_MEIPASS", ""))
        count, freed = 0, 0
        for d in dirs:
            if not d or not os.path.isdir(d): continue
            for root, dirs_s, files in os.walk(d):
                # Ignore le dossier protégé (et ses sous-dossiers)
                if protected and os.path.normcase(root).startswith(protected):
                    dirs_s[:] = []  # ne pas descendre dedans
                    continue
                # Ne pas descendre dans un éventuel _MEIxxxx (sécurité supplémentaire)
                dirs_s[:] = [sd for sd in dirs_s if not sd.upper().startswith("_MEI")]
                for f in files:
                    fp = os.path.join(root, f)
                    try:
                        freed += os.path.getsize(fp); os.remove(fp); count += 1
                    except Exception: pass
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
                        except Exception: pass
            except Exception: pass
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
                    except Exception: pass
        except Exception: pass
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
            except Exception: pass
            self._dup_win = None
        win.protocol("WM_DELETE_WINDOW", on_close)
        self._dup_cancel = False

        def task():
            import hashlib
            from collections import defaultdict
            # 1) Grouper par taille (rapide)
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
                    except Exception: pass
            # 2) Hasher uniquement les fichiers de même taille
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
                    except Exception: pass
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
                # Garde le 1er décoché (à conserver), coche les autres (à supprimer)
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
            except Exception: pass
        self._dup_status.configure(text=f"✔  {deleted} supprimé(s) — {self._fmt_size(freed)} libérés", text_color=GREEN)
        self._log(f"✔  Doublons : {deleted} fichier(s) supprimé(s), {self._fmt_size(freed)} libérés.\n")
        # Retirer les lignes supprimées
        for var, fp in list(self._dup_vars):
            if fp in selected: self._dup_vars.remove((var, fp))

    # ════════════════════════════════════════════════════════
    # DO_* ACTIONS — Sécurité
    # ════════════════════════════════════════════════════════
    def do_detect_bloatware(self):
        def t():
            self._log("▶  Détection de bloatware…")
            try:
                # Lecture du registre (rapide + fiable, contrairement à Win32_Product)
                ps = ("Get-ItemProperty "
                      "'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
                      "'HKLM:\\Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' "
                      "-ErrorAction SilentlyContinue | "
                      "Where-Object DisplayName | "
                      "Select-Object -ExpandProperty DisplayName")
                installed_names = self._ps_run(ps, timeout=30).lower()
                # Appx (apps du Microsoft Store) aussi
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
        except Exception: pass
        self._log("🛡  Audit de sécurité en cours…")

        def t():
            results = []  # (ok, label, detail, recommandation, poids)

            # 1) Pare-feu (3 profils)
            try:
                out = self._ps_run("(Get-NetFirewallProfile | Where-Object Enabled).Count", timeout=15)
                n = int("".join(c for c in out if c.isdigit()) or "0")
                results.append((n >= 3, "Pare-feu Windows", f"{n}/3 profils actifs",
                                "Activez le pare-feu sur tous les profils.", 20))
            except Exception:
                results.append((False, "Pare-feu Windows", "indéterminé", "Vérifiez le pare-feu.", 20))

            # 2) Antivirus temps réel
            try:
                out = self._ps_run("(Get-MpComputerStatus).RealTimeProtectionEnabled", timeout=20).lower()
                ok = "true" in out
                results.append((ok, "Protection antivirus temps réel",
                                "active" if ok else "désactivée",
                                "Activez la protection en temps réel de Windows Defender.", 20))
            except Exception:
                results.append((False, "Protection antivirus temps réel", "indéterminée",
                                "Vérifiez Windows Defender.", 20))

            # 3) UAC (contrôle de compte)
            try:
                out = self._ps_run("(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System').EnableLUA", timeout=10)
                ok = out.strip().startswith("1")
                results.append((ok, "Contrôle de compte (UAC)", "activé" if ok else "désactivé",
                                "Réactivez l'UAC (sécurité importante).", 15))
            except Exception:
                results.append((False, "Contrôle de compte (UAC)", "indéterminé", "Vérifiez l'UAC.", 15))

            # 4) Comptes administrateurs (par SID, indépendant de la langue)
            try:
                out = self._ps_run("(Get-LocalGroupMember -Group (Get-LocalGroup -SID 'S-1-5-32-544').Name).Count", timeout=15)
                n = int("".join(c for c in out if c.isdigit()) or "0")
                ok = 0 < n <= 2
                results.append((ok, "Comptes administrateurs", f"{n} compte(s)",
                                "Trop de comptes admin — limitez les privilèges.", 10))
            except Exception:
                results.append((True, "Comptes administrateurs", "non vérifié", "", 10))

            # 5) Compte invité désactivé (par SID -501)
            try:
                out = self._ps_run("(Get-LocalUser | Where-Object { $_.SID.Value.EndsWith('-501') }).Enabled", timeout=10).lower()
                ok = "true" not in out
                results.append((ok, "Compte invité", "désactivé" if ok else "ACTIVÉ",
                                "Désactivez le compte invité.", 10))
            except Exception:
                results.append((True, "Compte invité", "non vérifié", "", 10))

            # 6) Ports suspects en écoute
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

            # 7) Mises à jour récentes (jours calculés côté PowerShell = pas de souci de format)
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
                ctk.CTkLabel(ri, text="✔" if ok else "✖", font=("Arial",14,"bold"),
                             text_color=GREEN if ok else RED, width=24).pack(side="left")
                box = ctk.CTkFrame(ri, fg_color="transparent"); box.pack(side="left", fill="x", expand=True)
                ctk.CTkLabel(box, text=f"{label} — {detail}", font=FONT_SMALL,
                             text_color=self.TEXT, anchor="w").pack(anchor="w")
                if not ok and reco:
                    ctk.CTkLabel(box, text=f"→ {reco}", font=FONT_TINY, text_color=ORANGE, anchor="w").pack(anchor="w")
            self._log(f"🛡  Audit terminé : {score}/100\n")
        except Exception as e:
            self._log_exc("render_audit", e)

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
        except Exception: pass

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
            try:
                p = subprocess.Popen("netsh wlan show profiles", shell=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                out, _ = p.communicate(timeout=10)
                self._log(out.decode("cp850", errors="replace"))
            except Exception as e: self._log_exc("wifi_saved", e)
        threading.Thread(target=t, daemon=True).start()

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
        self._ping_stop_event.clear()
        def t():
            self._log(f"▶  Ping continu vers {host}  (cliquez Arrêter pour stopper)…")
            count = 0
            while not self._ping_stop_event.is_set():
                count += 1
                try:
                    p = subprocess.Popen(f"ping -n 1 {host}", shell=True,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
                    p = subprocess.Popen(f"ping -n 1 -w 200 {ip}", shell=True,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    out, _ = p.communicate(timeout=3)
                    if "TTL=" in out.decode("cp850","replace") or "ttl=" in out.decode("cp850","replace").lower():
                        return ip
                except Exception: pass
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
                except Exception: pass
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
    # PARAMÈTRES / À PROPOS / MAJ
    # ════════════════════════════════════════════════════════
    def _open_settings(self):
        win = ctk.CTkToplevel(self)
        win.title("Paramètres"); win.geometry("560x620")
        win.configure(fg_color=self.BG)

        # Fermeture robuste (croix, Échap, bouton) — fonctionne même en cas d'erreur
        def close_settings(*_):
            try: win.grab_release()
            except Exception: pass
            try: win.destroy()
            except Exception: pass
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

        # Thème
        theme_var = ctk.StringVar(value=self.settings.get("theme", "dark"))
        fi = make_row("🎨  Thème de l'interface")
        ctk.CTkOptionMenu(fi, values=list(THEMES.keys()), variable=theme_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        # Couleur d'accent
        accent_var = ctk.StringVar(value=self.settings.get("accent", "Bleu"))
        fi = make_row("🔵  Couleur d'accent")
        ctk.CTkOptionMenu(fi, values=list(ACCENT_COLORS.keys()), variable=accent_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        # Langue
        lang_var = ctk.StringVar(value=self.settings.get("lang", "fr"))
        fi = make_row("🌐  Langue")
        ctk.CTkOptionMenu(fi, values=list(LANGS.keys()), variable=lang_var,
                          fg_color=BLUE, button_color=BLUE2,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=180).pack(side="left")

        # Intervalle de rafraîchissement
        tick_var = ctk.StringVar(value=str(self.settings.get("tick_interval", TICK_INTERVAL)))
        fi = make_row("⏱  Rafraîchissement (ms)")
        ctk.CTkOptionMenu(fi, values=["500","1000","1500","2000","3000"], variable=tick_var,
                          fg_color=self.RAISED, button_color=self.CARD,
                          dropdown_fg_color=self.RAISED, text_color=self.TEXT,
                          font=FONT_SMALL, width=120).pack(side="left")

        # Seuil alerte CPU
        cpu_thr_var = ctk.StringVar(value=str(self.settings.get("cpu_alert", CPU_ALERT_THRESHOLD)))
        fi = make_row("⚡  Alerte CPU (%)")
        ctk.CTkEntry(fi, textvariable=cpu_thr_var, width=80,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        # Seuil alerte RAM
        ram_thr_var = ctk.StringVar(value=str(self.settings.get("ram_alert", RAM_ALERT_THRESHOLD)))
        fi = make_row("🧠  Alerte RAM (%)")
        ctk.CTkEntry(fi, textvariable=ram_thr_var, width=80,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        # Port PC distant
        port_var = ctk.StringVar(value=str(self.settings.get("remote_port", REMOTE_DEFAULT_PORT)))
        fi = make_row("📡  Port PC distant")
        ctk.CTkEntry(fi, textvariable=port_var, width=100,
                     fg_color=self.SURFACE, text_color=self.TEXT,
                     border_color=self.BORDER, font=FONT_SMALL).pack(side="left")

        # Mot de passe distant
        pwd_var = ctk.StringVar(value=self.settings.get("remote_password", "pctool"))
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

        # Nettoyage auto
        sched_var = ctk.BooleanVar(value=self.settings.get("sched_enabled", False))
        fi = make_row("🧹  Nettoyage auto (30s)")
        ctk.CTkSwitch(fi, variable=sched_var, text="",
                      fg_color=self.BORDER, progress_color=GREEN,
                      button_color=self.TEXT, width=50).pack(side="left")

        # Mode économie (petites machines)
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
                self.settings["remote_password"] = pwd_var.get()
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
                except Exception: pass
            finally:
                # Ferme TOUJOURS la fenêtre, même en cas d'erreur
                try: win.destroy()
                except Exception: pass
            # Applique le thème/accent en direct si changé (pas besoin de redémarrer)
            if theme_var.get() != old_theme or accent_var.get() != old_accent:
                try: self.after(60, self._rebuild_ui)
                except Exception: pass

        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(pady=12, padx=20, fill="x")
        ctk.CTkButton(btn_row, text="✔  Sauvegarder", command=save,
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=44).pack(side="left", fill="x", expand=True, padx=(0,6))
        ctk.CTkButton(btn_row, text="✖  Fermer", command=close_settings,
                      fg_color=self.RAISED, hover_color=self.CARD, text_color=self.TEXT,
                      font=FONT_BODY, corner_radius=10, height=44, width=120,
                      border_width=1, border_color=self.BORDER).pack(side="left")

        # Rend la fenêtre modale APRÈS construction (jamais bloquée si une erreur survient avant)
        win.after(120, lambda: (win.grab_set() if win.winfo_exists() else None))

    def _open_about(self):
        win = ctk.CTkToplevel(self); win.title("À propos"); win.geometry("420x320")
        win.configure(fg_color=self.BG); win.grab_set()
        ctk.CTkLabel(win, text="🛠  PC Tool", font=FONT_TITLE, text_color=self.TEXT).pack(pady=(30,4))
        ctk.CTkLabel(win, text=f"Version {VERSION}", font=FONT_HEAD, text_color=BLUE).pack()
        ctk.CTkLabel(win, text="Utilitaire de maintenance système Windows\nInterfaçage local et distant via TCP",
                     font=FONT_SMALL, text_color=self.MUTED, justify="center").pack(pady=12)
        ctk.CTkLabel(win, text="© 2026 Capitain6 — Tous droits réservés", font=FONT_TINY, text_color=self.MUTED).pack()
        ctk.CTkButton(win, text="✔  Vérifier les mises à jour", command=lambda: [win.destroy(), self.do_check_update()],
                      fg_color=BLUE, hover_color=BLUE2, text_color=self.TEXT, font=FONT_SMALL,
                      corner_radius=8, height=36).pack(pady=20, padx=30, fill="x")

    def do_check_update(self):
        def t():
            self._log("▶  Vérification des mises à jour…")
            try:
                url = "https://api.github.com/repos/YOUR_USER/pc-tool/releases/latest"
                req = urllib.request.Request(url, headers={"User-Agent":"PCTool"})
                with urllib.request.urlopen(req, timeout=6) as resp:
                    data = json.loads(resp.read())
                latest = data.get("tag_name","").lstrip("v")
                if latest and latest != VERSION:
                    self.after(0, lambda: self._show_update_popup(latest, data.get("html_url","")))
                else:
                    self._log(f"✔  Vous avez la dernière version ({VERSION}).\n")
            except Exception:
                self._log(f"✔  Vérification impossible (mode hors ligne). Version actuelle : {VERSION}\n")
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
    def _tick(self):
        # Intervalle réglable (Paramètres). Par défaut TICK_INTERVAL.
        next_delay = self.settings.get("tick_interval", TICK_INTERVAL)
        eco = self.settings.get("eco_mode", False)
        if eco:
            next_delay = max(next_delay, 2500)   # cadence ralentie
        try:
            # OPTIM: fenêtre minimisée → on saute tout le travail lourd (grosse économie en idle)
            try:
                if self.state() == "iconic":
                    next_delay = max(next_delay, 3000)
                    return
            except Exception:
                pass

            self._tick_count += 1
            cpu     = psutil.cpu_percent()
            ram_pct = psutil.virtual_memory().percent
            self._cpu_history.append(cpu)
            self._ram_history.append(ram_pct)

            on_dash = (getattr(self, "_current", None) == "Dashboard")

            # Uptime calculé une seule fois
            secs = int(datetime.now().timestamp() - self._boot_time)
            up_h, up_m, up_s = secs // 3600, (secs % 3600) // 60, secs % 60
            up_j, up_hh = secs // 86400, (secs % 86400) // 3600

            # ── Header (toujours visible, peu coûteux)
            try:
                self.lbl_cpu.configure(text=f"CPU  {cpu:.0f}%")
                self.lbl_ram.configure(text=f"RAM  {ram_pct:.0f}%")
                self.lbl_time.configure(text=f"{up_h:02d}:{up_m:02d}:{up_s:02d}")
            except Exception: pass

            # ── Disque : rafraîchi 1 fois sur 5 (change lentement, I/O coûteux)
            if self._tick_count % 5 == 1:
                try: self._cached_disk = psutil.disk_usage("C:\\").percent
                except Exception: pass
            disk = self._cached_disk

            # ── Réseau (header + historique)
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

            # ── Score de santé : recalcul complet 1 fois sur 7 (~10s), réutilise cpu/ram
            if self._tick_count % 7 == 1:
                self._calc_health_score(cpu, ram_pct)
            score = self._health_score
            color = GREEN if score >= 80 else (ORANGE if score >= 50 else RED)
            try:
                self.lbl_score.configure(text=f"Santé  {score}/100", text_color=color)
            except Exception: pass

            # ── Widgets du Dashboard : seulement si la page est visible
            if on_dash:
                try:
                    for key, val in [("cpu", cpu), ("ram", ram_pct), ("disk", disk)]:
                        vl, bar = self._metric_cards[key]
                        vl.configure(text=f"{val:.0f}%"); bar.set(val / 100)
                    vl, bar = self._metric_cards["net"]
                    vl.configure(text=net_str); bar.set(min(net_mb / 10, 1.0))
                except Exception: pass
                try:
                    self.lbl_score_big.configure(text=f"{score}/100", text_color=color)
                    self.score_bar.set(score / 100); self.score_bar.configure(progress_color=color)
                    self.lbl_score_detail.configure(
                        text=f"CPU {cpu:.0f}%  •  RAM {ram_pct:.0f}%  •  Uptime {up_j}j {up_hh}h {up_m}min")
                except Exception: pass
                # Canvas : 1 fois sur 3 (ou 1 sur 6 en mode éco), uniquement si Dashboard visible
                if self._tick_count % (6 if eco else 3) == 0:
                    self._draw_canvas_graph()

            # ── Alertes (seuils réglables dans les Paramètres)
            try:
                cpu_thr = self.settings.get("cpu_alert", CPU_ALERT_THRESHOLD)
                ram_thr = self.settings.get("ram_alert", RAM_ALERT_THRESHOLD)
                if cpu > cpu_thr and not self._alert_shown.get("cpu"):
                    self._alert_shown["cpu"] = True
                    self._notify_alert(f"⚠  CPU à {cpu:.0f}% — processus actifs élevés")
                elif cpu <= cpu_thr - 10:
                    self._alert_shown["cpu"] = False
                if ram_pct > ram_thr and not self._alert_shown.get("ram"):
                    self._alert_shown["ram"] = True
                    self._notify_alert(f"⚠  RAM à {ram_pct:.0f}% utilisée")
                elif ram_pct <= ram_thr - 10:
                    self._alert_shown["ram"] = False
            except Exception: pass

        except Exception: pass
        finally:
            self.after(next_delay, self._tick)

    # ════════════════════════════════════════════════════════
    # NOTIFICATIONS DISCRÈTES (non-bloquantes)
    # ════════════════════════════════════════════════════════
    def _notify_alert(self, msg):
        """Affiche l'alerte dans l'alert_box du dashboard + toast discret."""
        try:
            ts = datetime.now().strftime("%H:%M:%S")
            self.alert_box.configure(text_color=ORANGE)
            self.alert_box.delete("0.0", "end")
            self.alert_box.insert("end", f"[{ts}]  {msg}\n")
        except Exception: pass
        # Toast discret (fenêtre sans barre de titre, disparaît en 4s)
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
        except Exception: pass

    # ════════════════════════════════════════════════════════
    # BENCHMARK
    # ════════════════════════════════════════════════════════
    def do_benchmark(self):
        def t():
            self._log("▶  Benchmark PC en cours…")
            import time, math

            # CPU benchmark
            self._log("   ⚡  Test CPU…")
            t0 = time.perf_counter()
            x = 0
            for i in range(1, 500001):
                x += math.sqrt(i) * math.log(i)
            cpu_ms = (time.perf_counter() - t0) * 1000

            # RAM benchmark (écriture séquentielle)
            self._log("   🧠  Test RAM…")
            t0 = time.perf_counter()
            data = bytearray(64 * 1024 * 1024)  # 64 Mo
            for i in range(0, len(data), 4096): data[i] = i % 256
            ram_ms = (time.perf_counter() - t0) * 1000

            # Disque benchmark (écriture temporaire de 32 Mo)
            self._log("   💾  Test disque…")
            import tempfile, os
            tmp = tempfile.mktemp(suffix=".bench")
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
                except Exception: pass

            # Score (arbitraire, plus bas = plus rapide = mieux)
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
        """Affiche l'utilisation réseau sur 10 secondes."""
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
        """Lance action_fn une fois quand l'heure locale atteint hour:minute."""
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
if __name__ == "__main__":
    app = App()
    app.mainloop()
