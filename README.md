========================================
  🥔 MARCTATO — Guide d'installation
========================================

Prérequis
---------
  • Python 3.8 ou supérieur
    Téléchargement : https://www.python.org/downloads/

Installation
------------
  1. Ouvrir un terminal dans le dossier du jeu

  2. Installer les dépendances :

         pip install -r requirements.txt

  3. Lancer le jeu :

         python marctato.py

Contrôles
---------
  ZQSD / WASD / Flèches   Se déplacer
  ESPACE                   Dash (esquive rapide + invincibilité)
  ENTRÉE                   Valider (menus, choix d'amélioration)
  ESC                      Retour au menu / Quitter

  Le tir est automatique vers l'ennemi le plus proche.

Principe du jeu
---------------
  Survivez le plus longtemps possible aux vagues d'ennemis !
  Éliminez-les pour gagner de l'XP et monter de niveau.
  À chaque niveau, choisissez une amélioration parmi :
    • 2 améliorations de STATS (dégâts, vitesse, armure…)
    • 1 amélioration d'ARME (projectiles, laser, orbes orbitales)

Types d'ennemis
---------------
  ●  Basique    — Lent mais résistant
  ▲  Rapide     — Vite mais fragile
  ⬡  Tank       — Gros PV, gros dégâts
  ◆  Tireur     — Tire à distance, garde ses distances
  ★  Boss       — Apparaît toutes les 3 vagues à partir de la 5e

Armes spéciales
---------------
  🔫 Projectile +   Ajoute un projectile à chaque salve
  ⚡ Laser           Rayon perçant continu qui traverse les ennemis
  🔮 Orbes           Orbes qui tournent autour de vous et frappent au contact
