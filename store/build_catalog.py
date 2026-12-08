"""Régénère store/catalog.json à partir des plugins du dépôt.

À lancer après avoir ajouté ou modifié un plugin :

    python store/build_catalog.py

Plugins publiés : ceux de plugins/ (déjà inclus dans l'app, le magasin peut les
mettre à jour) et ceux de store/plugins/ (disponibles uniquement via le magasin).
Les infos (nom, version, description…) sont lues dans le dict PLUGIN de chaque fichier.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import plugin_store as ps  # noqa: E402

SOURCES = ["plugins", "store/plugins"]


def main():
    entries = []
    for folder in SOURCES:
        d = os.path.join(ROOT, folder)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".py") or fn.startswith("_"):
                continue
            path = os.path.join(d, fn)
            with open(path, "rb") as f:
                data = f.read()
            meta = ps.read_plugin_meta(data)
            pid = fn[:-3]
            if not meta or not ps.ID_RE.match(pid):
                print(f"  ignoré : {folder}/{fn} (pas de dict PLUGIN ou nom invalide)")
                continue
            entries.append({
                "id": pid,
                "name": meta.get("name", pid),
                "description": meta.get("description", ""),
                "category": meta.get("category", "Outils"),
                "icon": meta.get("icon", "_plugin"),
                "version": str(meta.get("version", "1.0")),
                "author": meta.get("author", "Capitain6"),
                "min_app": str(meta.get("min_app", "1.4")),
                "background": bool(meta.get("background", False)),
                "file": f"{folder}/{fn}",
                "sha256": ps.sha256_of(data),
            })
            print(f"  ✔ {pid:16} v{entries[-1]['version']:6} {folder}/{fn}")
    out = {"version": 1, "plugins": entries}
    with open(os.path.join(ROOT, "store", "catalog.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"catalog.json écrit : {len(entries)} plugin(s).")


if __name__ == "__main__":
    main()
