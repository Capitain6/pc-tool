# Plugins PC Tool

Dépose un fichier `.py` dans ce dossier (ou dans `%APPDATA%\PCTool\plugins`) et il
devient **automatiquement une nouvelle page** de l'application, dans la section
« PLUGINS » de la barre latérale. Aucune recompilation nécessaire si tu utilises le
dossier `%APPDATA%\PCTool\plugins`.

## Contrat d'un plugin

Un plugin définit **deux choses** :

```python
# mon_plugin.py

# 1) Métadonnées (optionnelles mais recommandées)
PLUGIN = {
    "name": "Mon Plugin",     # libellé dans la navigation
    "icon": "Rapport",        # clé d'icône connue, sinon icône "plugin" par défaut
    "group": "PLUGINS",       # section (actuellement toujours regroupé sous PLUGINS)
    "version": "1.0",         # utilisée par le magasin pour proposer les mises à jour
    "category": "Outils",     # filtre du magasin (Outils, Maintenance, Surveillance…)
    "description": "Une phrase simple affichée dans le magasin.",
    "min_app": "1.4",         # version minimale de PC Tool (optionnel)
}

# 2) La fonction de construction de la page
def build(app, page):
    import customtkinter as ctk
    ctk.CTkLabel(page, text="Bonjour depuis un plugin !",
                 font=("Segoe UI", 16, "bold"), text_color=app.TEXT).pack(pady=20)
```

- `app` est l'instance principale (`App`). Tu peux utiliser ses couleurs de thème :
  `app.BG`, `app.SURFACE`, `app.RAISED`, `app.CARD`, `app.BORDER`, `app.TEXT`, `app.MUTED`.
- `app` expose aussi des aides : `app._log(msg)`, `app._confirm(msg)`, `app._run_bg(label, fn)`,
  `app._ps_run(cmd)` (PowerShell), `app._notify_alert(msg)`.
- `page` est un `CTkScrollableFrame` déjà prêt — ajoute tes widgets dedans.

### Plugins en arrière-plan (optionnel)
Un plugin peut aussi (ou seulement) tourner en fond, sans page — utile pour la
surveillance, les alertes, la mise à jour auto… :

```python
def on_load(app):      # appelé au chargement (démarrage ou installation depuis le magasin)
    ...                # ex. lancer une boucle avec app.after(60_000, verifier)

def on_unload(app):    # appelé quand on désactive / désinstalle / met à jour le plugin
    ...                # arrêter proprement ce qu'on a lancé
```

Sans `build`, aucune page n'est ajoutée au menu. Sans `on_unload`, le service
s'arrête au prochain redémarrage de l'app.

## Magasin de plugins
La page **Magasin** de l'app liste les plugins du catalogue `store/catalog.json`
(téléchargé depuis GitHub). Installer, mettre à jour, désactiver ou désinstaller se fait
en un clic, sans redémarrer.

**Publier un plugin dans le magasin :**
1. Dépose le fichier dans `store/plugins/` (ou modifie un plugin de `plugins/` et
   augmente son `"version"` pour proposer une mise à jour).
2. Lance `python store/build_catalog.py` — il recalcule le catalogue et les empreintes.
3. Commit + push sur `main`. Les utilisateurs le voient en cliquant sur « Actualiser ».

L'app vérifie l'empreinte SHA-256 de chaque fichier téléchargé : un fichier modifié
en route est refusé. Les plugins installés vont dans `%APPDATA%\PCTool\plugins` ; si une
version plus récente d'un plugin inclus s'y trouve, c'est elle qui est chargée.

## Clés d'icônes disponibles
`Dashboard, Système, Nettoyage, Performance, Démarrage, Désinstalleur, Applications,
Disques, Sécurité, Confidentialité, Services, Réseau, Outils réseau, PC Distant,
Maison, Outils Windows, Pilotes, Téléchargeur, Rapport, Historique`.
Toute autre valeur affiche l'icône « plugin » par défaut.

## Robustesse
Si un plugin plante au chargement ou à la construction, l'erreur est **isolée** : elle
est loggée et l'application continue de tourner normalement.

## Exemple
Voir [`notes.py`](notes.py) — un bloc-notes persistant complet.
