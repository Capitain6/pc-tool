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
