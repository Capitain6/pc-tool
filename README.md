# PC Tool

Outil tout-en-un de **maintenance système Windows**, de **contrôle à distance** et de **maison connectée (domotique)**, avec une interface moderne en Python / CustomTkinter.

> Projet personnel — Windows 10/11.

## ✨ Fonctionnalités

**Surveillance**
- Tableau de bord temps réel (CPU, RAM, disque, réseau) + score de santé
- Diagnostic complet en 1 clic (note globale A→E + rapport exportable)
- Moniteur de processus, performance, disques

**Maintenance**
- Nettoyage (Temp, corbeille, DNS, SFC, DISM)
- Gestionnaire de démarrage (active/désactive comme le Gestionnaire des tâches)
- Désinstalleur, applications, pilotes, services

**Sécurité**
- Audit de sécurité noté (pare-feu, antivirus, UAC, ports, MAJ…)
- Détection de bloatware, confidentialité

**Réseau & distant**
- Outils réseau (speedtest, DNS, ports, Wake-on-LAN)
- **PC à distance** : écran + contrôle souris/clavier, transfert de fichiers,
  presse-papier, chat, alimentation — en réseau local

**🏠 Maison connectée (domotique)**
- Prises Shelly / Tasmota, ampoules Philips Hue, Wake-on-LAN, URL perso
- Scènes « tout allumer / tout éteindre » — 100 % local, sans cloud

## 🧩 Plugins

Les fonctions supplémentaires se déposent dans le dossier [`plugins/`](plugins/).
Chaque plugin est un fichier `.py` qui s'ajoute automatiquement comme nouvelle page.
Voir [`plugins/README.md`](plugins/README.md).

## 🛠 Développement

```powershell
# Lancer en dev
python timop.py

# Construire l'exe
pyinstaller timop.spec
```

## 📦 Structure

| Fichier | Rôle |
|---|---|
| `timop.py` | Application principale |
| `timop.spec` | Build PyInstaller |
| `make_logo.py` / `make_icon.py` | Génération du logo / de l'icône |
| `icon.ico` / `logo_mark.png` | Assets visuels |
| `plugins/` | Plugins (fonctions ajoutées à chaud) |

---

🤖 Développé avec [Claude Code](https://claude.com/claude-code)
