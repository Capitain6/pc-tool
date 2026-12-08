<div align="center">

<img src="docs/assets/logo.png" width="90" alt="PC Tool" />

# PC Tool

### Entretenez, sécurisez et pilotez votre PC Windows — sans prise de tête.

Une boîte à outils tout-en-un en Python / CustomTkinter : diagnostic, nettoyage, sécurité,
optimisation, contrôle à distance et maison connectée. Pensée autant pour les **débutants** que pour les **experts**.

![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Droits](https://img.shields.io/badge/Droits-Tous%20réservés-ef4444)

<br/>

<img src="docs/assets/screenshot-accueil.png" width="760" alt="Page d'accueil de PC Tool" />

</div>

## ✨ Fonctionnalités

**Surveillance**
- Tableau de bord temps réel (CPU, RAM, disque, réseau) + score de santé
- Diagnostic complet en 1 clic (note globale + rapport exportable)
- Moniteur de processus, performance, disques

**Maintenance**
- Nettoyage (Temp, corbeille, DNS, SFC, DISM)
- Gestionnaire de démarrage (active/désactive comme le Gestionnaire des tâches)
- Désinstalleur, applications, pilotes, services
- **Analyseur d'espace disque** — voir ce qui occupe le disque, façon WinDirStat
- **Maintenance automatique** — nettoyage hebdomadaire planifié, même app fermée

**Sécurité**
- Audit de sécurité noté (pare-feu, antivirus, UAC, ports, MAJ…)
- Détection de bloatware, confidentialité
- Optimisation / tweaks Windows réversibles (façon Winhance)

**Réseau & distant**
- Outils réseau (speedtest, DNS, ports, Wake-on-LAN)
- **PC à distance** : écran + contrôle souris/clavier, transfert de fichiers,
  presse-papier, chat, alimentation — en réseau local

**🏠 Maison connectée (domotique)**
- Prises Shelly / Tasmota, ampoules Philips Hue, Wake-on-LAN, URL perso
- Scènes « tout allumer / tout éteindre » — 100 % local, sans cloud

## 👋 Pensée pour les débutants

- **Écran d'accueil guidé** : de grandes cartes d'objectifs (Vérifier la santé, Nettoyer, Sécuriser…)
- **Mode Simple / Expert** : affichez l'essentiel, ou débloquez toutes les options avancées
- **Bulles d'aide** au survol et **écran de bienvenue** au premier lancement

## 🧩 Plugins

Les fonctions supplémentaires se déposent dans le dossier [`plugins/`](plugins/).
Chaque plugin est un fichier `.py` qui s'ajoute **automatiquement** comme nouvelle page.

```python
# plugins/mon_plugin.py
PLUGIN = {"name": "Mon outil", "icon": "Performance", "group": "PLUGINS"}

def build(app, page):
    ctk.CTkLabel(page, text="Bonjour 👋", text_color=app.TEXT).pack(padx=16, pady=16)
```

Voir [`plugins/README.md`](plugins/README.md). Plugins inclus : Optimisation, Notes,
Espace disque, Maintenance auto, Tendances (avec historique du débit Internet),
Mises à jour (mise à jour automatique de l'app et des plugins depuis GitHub).

Dans le magasin : **Surveillance & alertes** (processeur, mémoire, disque, température,
batterie), **Bloqueur de pubs** (tout le PC, via le fichier hosts), **Radar réseau**
(appareils connectés + alerte si un inconnu arrive, réseaux WiFi autour), **Mes bots**
(démarrer / arrêter / surveiller ses bots Discord) et **Minuteur** d'extinction.

### 🛍 Magasin de plugins
La page **Magasin** installe de nouveaux plugins **en un clic**, sans redémarrer, et
propose leurs mises à jour. Le catalogue est [`store/catalog.json`](store/catalog.json) ;
pour y publier un plugin, déposez-le dans `store/plugins/` puis lancez
`python store/build_catalog.py`.

## 🛠 Développement

```powershell
# Lancer en dev
python timop.py

# Construire l'exe
pyinstaller timop.spec

# Publier une version (sans PC) : changer VERSION dans timop.py, fusionner dans main,
# puis GitHub > Actions > « Publier une version » > Run workflow.
# GitHub fabrique timop.exe sous Windows et crée la release vX.Y.

# Lancer la maintenance en ligne de commande (utilisé par la tâche planifiée)
python timop.py --maintenance
```

## 📦 Structure

| Fichier | Rôle |
|---|---|
| `timop.py` | Application principale |
| `timop.spec` | Build PyInstaller |
| `make_logo.py` | Génération du logo / de l'icône |
| `icon.ico` / `logo_mark.png` | Assets visuels |
| `plugins/` | Plugins inclus dans l'app (fonctions ajoutées à chaud) |
| `plugin_store.py` | Magasin : téléchargement, vérification, installation |
| `store/` | Catalogue du magasin + plugins disponibles uniquement en ligne |
| `docs/` | Site de présentation (GitHub Pages) |

## 🌐 Site

Le site de présentation est dans [`docs/`](docs/) — activable via **Settings → Pages → branche `main` / dossier `/docs`**.

## ⚖️ Droits

**© 2026 Capitain6 — Tous droits réservés.** Ce dépôt est public à des fins de
démonstration uniquement. Le code peut être **consulté**, mais **pas réutilisé,
copié ni redistribué** sans autorisation écrite. Voir [`LICENSE`](LICENSE).

---

<div align="center">
🤖 Développé avec <a href="https://claude.com/claude-code">Claude Code</a>
</div>
