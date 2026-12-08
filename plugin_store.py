"""Magasin de plugins — logique (sans interface).

Le catalogue est un fichier JSON publié dans le dépôt GitHub (store/catalog.json).
Chaque entrée décrit un plugin : id, nom, description, version, fichier et empreinte
SHA-256. L'application télécharge le fichier, vérifie l'empreinte, puis l'enregistre
dans le dossier plugins de l'utilisateur (%APPDATA%\\PCTool\\plugins).

Ce module ne dépend ni de tkinter ni de timop.py : il peut être testé seul.
"""
import hashlib
import json
import os
import re
import time
import urllib.request

DEFAULT_BASE_URL = "https://raw.githubusercontent.com/Capitain6/pc-tool/main/"
CATALOG_PATH = "store/catalog.json"
USER_AGENT = "PCTool-Store/1.0"
MAX_PLUGIN_BYTES = 2 * 1024 * 1024        # un plugin ne dépasse jamais 2 Mo
ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")
FILE_RE = re.compile(r"^[A-Za-z0-9_\-/]+\.py$")


class StoreError(Exception):
    """Erreur lisible par un humain (affichée telle quelle dans l'app)."""


# ── Versions ───────────────────────────────────────────────────────────
def parse_version(v):
    """'1.10.2' -> (1, 10, 2). Tout ce qui n'est pas un nombre compte pour 0."""
    out = []
    for part in str(v or "0").strip().split("."):
        m = re.match(r"\d+", part)
        out.append(int(m.group()) if m else 0)
    while len(out) > 1 and out[-1] == 0:
        out.pop()
    return tuple(out)


def is_newer(candidate, current):
    return parse_version(candidate) > parse_version(current)


# ── Empreinte ──────────────────────────────────────────────────────────
def normalize(data):
    """Fins de ligne uniformisées (\\n) pour que l'empreinte soit la même sous
    Windows (CRLF) et sur GitHub (LF)."""
    return data.replace(b"\r\n", b"\n")


def sha256_of(data):
    return hashlib.sha256(normalize(data)).hexdigest()


# ── Lecture des métadonnées d'un plugin sans l'exécuter ────────────────
def read_plugin_meta(path_or_bytes):
    """Lit le dict PLUGIN d'un fichier plugin sans exécuter son code (via ast)."""
    import ast
    try:
        if isinstance(path_or_bytes, (bytes, bytearray)):
            src = bytes(path_or_bytes).decode("utf-8")
        else:
            with open(path_or_bytes, "r", encoding="utf-8") as f:
                src = f.read()
        tree = ast.parse(src)
    except Exception:
        return {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PLUGIN" for t in node.targets):
            try:
                val = ast.literal_eval(node.value)
                return val if isinstance(val, dict) else {}
            except Exception:
                return {}
    return {}


# ── Réseau ─────────────────────────────────────────────────────────────
def _http_get(url, limit, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise StoreError("Fichier trop gros, téléchargement refusé.")
    return data


def validate_catalog(cat):
    """Garde uniquement les entrées bien formées. Retourne la liste des plugins."""
    if not isinstance(cat, dict) or not isinstance(cat.get("plugins"), list):
        raise StoreError("Catalogue illisible.")
    out = []
    for p in cat["plugins"]:
        if not isinstance(p, dict):
            continue
        pid, f, h = p.get("id"), p.get("file"), p.get("sha256")
        if not (isinstance(pid, str) and ID_RE.match(pid)):
            continue
        if not (isinstance(f, str) and FILE_RE.match(f) and ".." not in f):
            continue
        if not (isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h)):
            continue
        out.append({
            "id": pid,
            "name": str(p.get("name") or pid),
            "description": str(p.get("description") or ""),
            "category": str(p.get("category") or "Outils"),
            "icon": str(p.get("icon") or "_plugin"),
            "version": str(p.get("version") or "1.0"),
            "author": str(p.get("author") or ""),
            "min_app": str(p.get("min_app") or "0"),
            "background": bool(p.get("background", False)),
            "file": f,
            "sha256": h,
        })
    return out


def fetch_catalog(base_url=DEFAULT_BASE_URL, cache_file=None):
    """Télécharge le catalogue. En cas d'échec réseau, retombe sur la dernière copie
    en cache. Retourne (plugins, depuis_le_cache: bool)."""
    url = base_url.rstrip("/") + "/" + CATALOG_PATH + f"?t={int(time.time())}"
    try:
        raw = _http_get(url, 512 * 1024)
        cat = json.loads(raw.decode("utf-8"))
        plugins = validate_catalog(cat)
        if cache_file:
            try:
                os.makedirs(os.path.dirname(cache_file), exist_ok=True)
                with open(cache_file, "w", encoding="utf-8") as fh:
                    json.dump(cat, fh, ensure_ascii=False, indent=1)
            except Exception:
                pass
        return plugins, False
    except Exception as e:
        if cache_file and os.path.exists(cache_file):
            try:
                with open(cache_file, "r", encoding="utf-8") as fh:
                    return validate_catalog(json.load(fh)), True
            except Exception:
                pass
        if isinstance(e, StoreError):
            raise
        raise StoreError("Impossible de joindre le magasin. Vérifiez votre connexion Internet.")


def download_plugin(entry, dest_dir, base_url=DEFAULT_BASE_URL):
    """Télécharge, vérifie et installe un plugin. Retourne le chemin du fichier."""
    url = base_url.rstrip("/") + "/" + entry["file"] + f"?t={int(time.time())}"
    try:
        data = _http_get(url, MAX_PLUGIN_BYTES)
    except StoreError:
        raise
    except Exception:
        raise StoreError("Téléchargement impossible. Vérifiez votre connexion Internet.")
    return install_bytes(entry, data, dest_dir)


def install_bytes(entry, data, dest_dir):
    """Vérifie l'empreinte + la syntaxe puis écrit le fichier de façon atomique."""
    if sha256_of(data) != entry["sha256"]:
        raise StoreError("Le fichier reçu ne correspond pas au catalogue "
                         "(empreinte différente). Installation annulée par sécurité.")
    data = normalize(data)
    try:
        compile(data.decode("utf-8"), entry["id"] + ".py", "exec")
    except Exception:
        raise StoreError("Le plugin contient une erreur et ne peut pas être installé.")
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, entry["id"] + ".py")
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return path


def uninstall_plugin(plugin_id, dest_dir):
    """Supprime un plugin du dossier utilisateur. Retourne True s'il existait."""
    if not ID_RE.match(plugin_id or ""):
        return False
    path = os.path.join(dest_dir, plugin_id + ".py")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def plugin_status(entry, installed, app_version):
    """État d'un plugin du catalogue par rapport à ce qui est installé.
    installed : dict id -> {"version", "source": "bundled"|"user", "enabled"}.
    Retourne l'un de : "incompatible", "install", "update", "installed"."""
    if is_newer(entry["min_app"], app_version):
        return "incompatible"
    cur = installed.get(entry["id"])
    if not cur:
        return "install"
    if is_newer(entry["version"], cur.get("version")):
        return "update"
    return "installed"
