"""Plugin du magasin : Radar réseau — liste les appareils connectés à votre box (WiFi et
câble), vous laisse les nommer, et vous prévient quand un appareil inconnu se connecte.
Affiche aussi les réseaux WiFi autour de vous."""
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import customtkinter as ctk

try:
    import psutil
except Exception:
    psutil = None

PLUGIN = {
    "name": "Radar réseau",
    "icon": "Réseau",
    "group": "PLUGINS",
    "version": "1.0",
    "category": "Sécurité",
    "description": "Voit tous les appareils connectés à votre box et vous prévient si un inconnu "
                   "se connecte. Montre aussi les réseaux WiFi autour.",
    "background": True,
}

APP_DIR = os.path.join(os.environ.get("APPDATA", ""), "PCTool")
DEVICES_FILE = os.path.join(APP_DIR, "radar_appareils.json")
SCAN_EVERY_MS = 10 * 60 * 1000          # scan auto toutes les 10 minutes
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GREEN, ORANGE, RED, ACCENT, ACCENT2 = "#22c55e", "#f59e0b", "#ef4444", "#6366f1", "#4f46e5"
MAC_RE = re.compile(r"([0-9a-f]{2}[-:]){5}[0-9a-f]{2}", re.I)
IP_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")

_st = {"busy": False, "job": None, "ui": None, "last_scan": None, "online": set(), "error": None}


# ── Données ────────────────────────────────────────────────────────────
def _load():
    try:
        with open(DEVICES_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(devs):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        tmp = DEVICES_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(devs, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DEVICES_FILE)
    except Exception:
        pass


def _cfg(app):
    c = {"alerts": True}
    c.update(app.settings.get("radar_reseau", {}) or {})
    return c


def _save_cfg(app, **kw):
    c = _cfg(app); c.update(kw)
    app.settings["radar_reseau"] = c
    try:
        sys.modules[type(app).__module__].save_settings(app.settings)
    except Exception:
        pass


def norm_mac(m):
    return m.lower().replace("-", ":")


def is_random_mac(mac):
    """Adresse « privée » (aléatoire) : typique des téléphones récents."""
    try:
        return bool(int(mac.split(":")[0], 16) & 0x02)
    except Exception:
        return False


# ── Réseau ─────────────────────────────────────────────────────────────
def local_network():
    """(mon_ip, réseau) du réseau local principal, limité à 254 adresses."""
    best = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))          # aucun paquet envoyé : sert à trouver l'interface
        my_ip = s.getsockname()[0]
        s.close()
    except Exception:
        my_ip = None
    if psutil is not None:
        for _name, addrs in psutil.net_if_addrs().items():
            for a in addrs:
                if a.family == socket.AF_INET and a.netmask and (my_ip is None or a.address == my_ip):
                    ip = ipaddress.ip_address(a.address)
                    if ip.is_private and not ip.is_loopback:
                        best = (a.address, a.netmask)
                        break
            if best:
                break
    if not best and my_ip:
        best = (my_ip, "255.255.255.0")
    if not best:
        return None, None
    net = ipaddress.ip_network(f"{best[0]}/{best[1]}", strict=False)
    if net.prefixlen < 24:                   # grand réseau : on scanne le /24 autour de nous
        net = ipaddress.ip_network(f"{best[0]}/24", strict=False)
    return best[0], net


def _ping(ip):
    if os.name == "nt":
        cmd = ["ping", "-n", "1", "-w", "500", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=3, creationflags=NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def arp_table():
    """ip -> mac depuis la table ARP du système."""
    out = {}
    try:
        r = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=10,
                           creationflags=NO_WINDOW, errors="replace")
        for line in r.stdout.splitlines():
            ip, mac = IP_RE.search(line), MAC_RE.search(line)
            if ip and mac:
                m = norm_mac(mac.group())
                if m not in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00") and not m.startswith("01:00:5e"):
                    out[ip.group(1)] = m
    except Exception:
        pass
    return out


def _hostname(ip):
    try:
        return socket.gethostbyaddr(ip)[0].split(".")[0]
    except Exception:
        return ""


def _my_mac(my_ip):
    if psutil is None:
        return None
    for _n, addrs in psutil.net_if_addrs().items():
        if any(a.family == socket.AF_INET and a.address == my_ip for a in addrs):
            for a in addrs:
                if MAC_RE.fullmatch(a.address or ""):
                    return norm_mac(a.address)
    return None


def scan():
    """Retourne (liste d'appareils [(ip, mac, nom)], message d'erreur ou None)."""
    my_ip, net = local_network()
    if not net:
        return [], "Pas de réseau local détecté. Êtes-vous connecté au WiFi ou par câble ?"
    hosts = [str(h) for h in net.hosts()]
    with ThreadPoolExecutor(max_workers=64) as ex:
        list(ex.map(_ping, hosts))
    table = {ip: mac for ip, mac in arp_table().items() if ipaddress.ip_address(ip) in net}
    me = _my_mac(my_ip)
    if me:
        table[my_ip] = me
    with ThreadPoolExecutor(max_workers=32) as ex:
        names = dict(zip(table, ex.map(_hostname, table)))
    gw = None
    try:
        gw = str(next(net.hosts()))
    except Exception:
        pass
    found = []
    for ip, mac in table.items():
        label = names.get(ip, "")
        if ip == my_ip:
            label = "Ce PC"
        elif ip == gw and not label:
            label = "Box / routeur"
        found.append((ip, mac, label))
    return sorted(found, key=lambda t: ipaddress.ip_address(t[0])), None


def wifi_networks():
    """Réseaux WiFi visibles (Windows) : liste de dicts {ssid, signal, secu, canal}."""
    if os.name != "nt":
        return []
    try:
        r = subprocess.run(["netsh", "wlan", "show", "networks", "mode=bssid"], capture_output=True,
                           timeout=15, creationflags=NO_WINDOW)
        txt = r.stdout.decode("cp850", errors="replace")
    except Exception:
        return []
    nets, cur = [], None
    for line in txt.splitlines():
        line = line.strip()
        m = re.match(r"^SSID \d+\s*:\s*(.*)$", line)
        if m:
            cur = {"ssid": m.group(1) or "(réseau masqué)", "signal": 0, "secu": "", "canal": ""}
            nets.append(cur)
            continue
        if cur is None or ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        kl = k.lower()
        if kl.startswith("signal"):
            try: cur["signal"] = max(cur["signal"], int(re.sub(r"\D", "", v)))
            except ValueError: pass
        elif kl.startswith("authentification") or kl.startswith("authentication"):
            cur["secu"] = v
        elif (kl.startswith("canal") or kl.startswith("channel")) and not cur["canal"]:
            cur["canal"] = v
    return sorted(nets, key=lambda n: -n["signal"])


# ── Scan + alertes ─────────────────────────────────────────────────────
def run_scan(app, manual=False):
    if _st["busy"]:
        return
    _st["busy"] = True
    _refresh_ui()

    def work():
        found, err = scan()

        def done():
            _st.update(busy=False, error=err, last_scan=time.time())
            if err:
                _refresh_ui()
                return
            devs = _load()
            first_time = not devs
            now = time.time()
            new_unknown = []
            _st["online"] = set()
            for ip, mac, label in found:
                _st["online"].add(mac)
                d = devs.get(mac)
                if d is None:
                    d = {"name": "", "known": first_time, "first": now}
                    devs[mac] = d
                    if not first_time:
                        new_unknown.append((ip, label))
                d.update(ip=ip, last=now)
                if label and not d.get("host"):
                    d["host"] = label
            _save(devs)
            if first_time and found:
                try: app._log(f"📡  Radar réseau : {len(found)} appareil(s) enregistré(s) comme connus.")
                except Exception: pass
            if new_unknown and _cfg(app)["alerts"]:
                for ip, label in new_unknown[:3]:
                    try: app._notify_alert(f"📡  Nouvel appareil inconnu sur le réseau : {label or ip} ({ip})")
                    except Exception: pass
                try: app._log(f"📡  Radar réseau : {len(new_unknown)} nouvel(s) appareil(s) inconnu(s).")
                except Exception: pass
            _refresh_ui()
        try: app.after(0, done)
        except Exception: _st["busy"] = False
    threading.Thread(target=work, daemon=True).start()


def on_load(app):
    def loop():
        run_scan(app)
        _st["job"] = app.after(SCAN_EVERY_MS, loop)
    _st["job"] = app.after(45_000, loop)


def on_unload(app):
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


# ── Page ───────────────────────────────────────────────────────────────
def build(app, page):
    ctk.CTkLabel(page, text="📡  Radar réseau", font=("Segoe UI", 18, "bold"),
                 text_color=app.TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(page, text="Tous les appareils connectés à votre box. Donnez-leur un nom : PC Tool vous "
                 "préviendra si un appareil inconnu se connecte (scan automatique toutes les 10 minutes).",
                 font=("Segoe UI", 12), text_color=app.MUTED, wraplength=860, justify="left").pack(anchor="w", padx=16)

    bar = ctk.CTkFrame(page, fg_color="transparent")
    bar.pack(fill="x", padx=16, pady=(10, 6))
    scan_btn = ctk.CTkButton(bar, text="🔍  Scanner maintenant", width=180, height=34, corner_radius=8,
                             fg_color=ACCENT, hover_color=ACCENT2, text_color="#ffffff",
                             command=lambda: run_scan(app, manual=True))
    scan_btn.pack(side="left")
    status = ctk.CTkLabel(bar, text="", font=("Segoe UI", 12), text_color=app.MUTED)
    status.pack(side="left", padx=10)
    alert_var = ctk.BooleanVar(value=_cfg(app)["alerts"])
    ctk.CTkSwitch(bar, text="M'alerter si un inconnu se connecte", variable=alert_var, progress_color=ACCENT,
                  text_color=app.TEXT, command=lambda: _save_cfg(app, alerts=alert_var.get())).pack(side="right")

    lst = ctk.CTkFrame(page, fg_color="transparent")
    lst.pack(fill="x", padx=16)

    wcard = ctk.CTkFrame(page, fg_color=app.CARD, corner_radius=12, border_width=1, border_color=app.BORDER)
    wcard.pack(fill="x", padx=16, pady=(12, 14))
    whead = ctk.CTkFrame(wcard, fg_color="transparent")
    whead.pack(fill="x", padx=16, pady=(12, 4))
    ctk.CTkLabel(whead, text="📶  Réseaux WiFi autour de vous", font=("Segoe UI", 14, "bold"),
                 text_color=app.TEXT).pack(side="left")
    wlist = ctk.CTkFrame(wcard, fg_color="transparent")
    wlist.pack(fill="x", padx=16, pady=(0, 12))

    def scan_wifi():
        for w in wlist.winfo_children():
            w.destroy()
        ctk.CTkLabel(wlist, text="Recherche…", font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w")

        def work():
            nets = wifi_networks()
            app.after(0, lambda: show_wifi(nets))
        threading.Thread(target=work, daemon=True).start()

    def show_wifi(nets):
        for w in wlist.winfo_children():
            w.destroy()
        if not nets:
            ctk.CTkLabel(wlist, text="Aucun réseau trouvé (WiFi désactivé, ou PC branché uniquement par câble).",
                         font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w")
            return
        for n in nets[:20]:
            r = ctk.CTkFrame(wlist, fg_color="transparent")
            r.pack(fill="x", pady=1)
            bars = "▂▄▆█"[:max(1, min(4, round(n["signal"] / 25)))]
            col = GREEN if n["signal"] >= 60 else (ORANGE if n["signal"] >= 30 else RED)
            ctk.CTkLabel(r, text=f"{bars:<4}", width=44, font=("Consolas", 13), text_color=col, anchor="w").pack(side="left")
            ctk.CTkLabel(r, text=n["ssid"], width=260, font=("Segoe UI", 12, "bold"), text_color=app.TEXT,
                         anchor="w").pack(side="left")
            open_net = n["secu"].lower() in ("ouvrir", "open", "ouvert", "")
            ctk.CTkLabel(r, text=f"{n['signal']}%   ·   canal {n['canal'] or '?'}   ·   "
                         + ("⚠ non protégé" if open_net else n["secu"]),
                         font=("Segoe UI", 12), text_color=ORANGE if open_net else app.MUTED).pack(side="left")

    ctk.CTkButton(whead, text="Actualiser", width=100, height=28, corner_radius=8, fg_color=app.RAISED,
                  hover_color=app.BORDER, text_color=app.TEXT, command=scan_wifi).pack(side="right")

    def set_known(mac, known):
        devs = _load()
        if mac in devs:
            devs[mac]["known"] = known
            _save(devs)
        render()

    def rename(mac, entry):
        devs = _load()
        if mac in devs:
            devs[mac]["name"] = entry.get().strip()[:40]
            devs[mac]["known"] = True
            _save(devs)
        render()

    def forget(mac):
        devs = _load()
        devs.pop(mac, None)
        _save(devs)
        render()

    def render():
        scan_btn.configure(state="disabled" if _st["busy"] else "normal",
                           text="Scan en cours…" if _st["busy"] else "🔍  Scanner maintenant")
        if _st["busy"]:
            status.configure(text="Recherche des appareils (≈ 15 s)…", text_color=app.MUTED)
        elif _st["error"]:
            status.configure(text="✖  " + _st["error"], text_color=RED)
        elif _st["last_scan"]:
            status.configure(text=f"{len(_st['online'])} appareil(s) en ligne · scan à "
                             + time.strftime("%H:%M", time.localtime(_st["last_scan"])), text_color=app.MUTED)
        for w in lst.winfo_children():
            w.destroy()
        devs = _load()
        if not devs:
            ctk.CTkLabel(lst, text="Aucun appareil pour l'instant. Cliquez sur « Scanner maintenant ».",
                         font=("Segoe UI", 12), text_color=app.MUTED).pack(anchor="w", pady=10)
            return
        online = _st["online"]
        order = sorted(devs.items(), key=lambda kv: (kv[1].get("known", False), kv[0] not in online,
                                                     -(kv[1].get("last") or 0)))
        for mac, d in order:
            unknown = not d.get("known")
            card = ctk.CTkFrame(lst, fg_color=app.CARD, corner_radius=10, border_width=1,
                                border_color=ORANGE if unknown else app.BORDER)
            card.pack(fill="x", pady=(0, 6))
            dot = GREEN if mac in online else app.MUTED
            ctk.CTkLabel(card, text="●", text_color=dot, font=("Segoe UI", 16), width=24).pack(side="left", padx=(12, 0))
            col = ctk.CTkFrame(card, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True, padx=8, pady=8)
            title = d.get("name") or d.get("host") or ("Appareil inconnu" if unknown else "Appareil")
            ctk.CTkLabel(col, text=title + ("   ⚠ inconnu" if unknown else ""), font=("Segoe UI", 13, "bold"),
                         text_color=ORANGE if unknown else app.TEXT, anchor="w").pack(anchor="w")
            details = f"{d.get('ip', '?')}   ·   {mac}"
            if is_random_mac(mac):
                details += "   ·   adresse privée (souvent un téléphone)"
            if d.get("last"):
                details += "   ·   vu " + time.strftime("%d/%m %H:%M", time.localtime(d["last"]))
            ctk.CTkLabel(col, text=details, font=("Segoe UI", 11), text_color=app.MUTED, anchor="w").pack(anchor="w")
            right = ctk.CTkFrame(card, fg_color="transparent")
            right.pack(side="right", padx=10)
            ent = ctk.CTkEntry(right, width=170, height=28, placeholder_text="Nommer (ex. : Tél. de Léa)")
            if d.get("name"):
                ent.insert(0, d["name"])
            ent.pack(side="left")
            ent.bind("<Return>", lambda e, m=mac, en=ent: rename(m, en))
            ctk.CTkButton(right, text="✔", width=32, height=28, corner_radius=8, fg_color=ACCENT,
                          hover_color=ACCENT2, text_color="#ffffff",
                          command=lambda m=mac, en=ent: rename(m, en)).pack(side="left", padx=4)
            if unknown:
                ctk.CTkButton(right, text="C'est à moi", width=90, height=28, corner_radius=8, fg_color=GREEN,
                              hover_color="#16a34a", text_color="#ffffff",
                              command=lambda m=mac: set_known(m, True)).pack(side="left")
            else:
                ctk.CTkButton(right, text="Oublier", width=70, height=28, corner_radius=8, fg_color=app.RAISED,
                              hover_color=app.BORDER, text_color=app.MUTED,
                              command=lambda m=mac: forget(m)).pack(side="left")

    _st["ui"] = render
    render()
    app.after(800, scan_wifi)
