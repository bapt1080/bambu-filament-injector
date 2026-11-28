# Bambu Filament Injector

> This document is also available in [English](README.md).
> L’interface de l’extension et de l’installeur est actuellement en français.

Extension Chrome + petit programme local : sur la fiche d'un filament (par exemple
`https://3dfilamentprofiles.com/filament/details/<id>`), un clic sur l'extension crée le
filament comme **filament personnalisé dans Bambu Studio**, visible dans
**Appareil > AMS > clic sur une bobine > liste des filaments**.

Aucune IA, rien n'est envoyé à l'imprimante, aucun preset n'est supprimé.

L'imprimante par défaut est la **Bambu Lab P2S** (buse 0,4). Toutes les imprimantes
connues de ton Bambu Studio sont proposées dans les options.

![Aperçu de l'extension](docs/popup-apercu.png)

**v1.0.1 n'a pas encore été validée sur un Windows réel ni dans l'AMS d'une imprimante.**
Les tests automatiques ont tourné sous Linux (faux dossier Bambu Studio + vrai Chrome).

## Installation (Windows, une seule fois, sans droits administrateur)

Tu n'as **pas** besoin d'installer Python : le zip de release contient déjà une copie
officielle (python.org), vérifiée par empreinte SHA-256.

1. Télécharge `BambuFilamentInjector-1.0.1.zip` depuis la page
   [Releases](https://github.com/bapt1080/bambu-filament-injector/releases) de ce dépôt.
2. Décompresse-le (n'importe où, par ex. Téléchargements).
3. Double-clique sur **`Installer.cmd`**.
   - Il installe tout dans `%LOCALAPPDATA%\BambuFilamentInjector` : le programme
     d'injection, le Python embarqué et une copie de l'extension.
   - Il déclare le programme auprès de Chrome (clé de registre utilisateur ; aussi
     Edge et Brave s'ils sont présents).
   - Il fait un auto-test, copie le chemin de l'extension dans le presse-papiers et
     ouvre `chrome://extensions`.
   - Si Windows affiche un avertissement de sécurité, choisis Exécuter.
4. Dans `chrome://extensions` : active **Mode développeur** (en haut à droite), clique
   **Charger l'extension non empaquetée**, colle le chemin avec Ctrl+V :
   ```
   %LOCALAPPDATA%\BambuFilamentInjector\extension
   ```
5. Épingle l'extension (icône puzzle > punaise). Terminé.

Pour supprimer cette dernière étape manuelle, il faudrait publier l'extension sur le
Chrome Web Store (compte développeur payant, plus une revue par Google).

**Mise à jour :** relancer `Installer.cmd` de la nouvelle release, puis cliquer
« Recharger » sur la carte de l'extension.

**Désinstallation :** double-clique sur `Desinstaller.cmd` (les sauvegardes du dossier
filament sont conservées, sauf si tu lances `uninstall.ps1 -All`), puis « Supprimer »
l'extension dans `chrome://extensions`. Aucun preset Bambu Studio n'est effacé.

### Pourquoi un programme en plus de l'extension ?

Chrome interdit à une extension (et à toute page web) d'écrire dans `%APPDATA%` : ce
dossier est sur la liste noire de l'API File System Access
(`DIR_ROAMING_APP_DATA`, bloqué avec tous ses sous-dossiers ; les liens symboliques
sont résolus avant le contrôle). Les presets de Bambu Studio sont dans
`%APPDATA%\BambuStudio`, donc un petit programme local est obligatoire. L'extension
lui parle par la messagerie native de Chrome, uniquement depuis cette extension
(identifiant fixe `lffegheepcpkmcjjidmgldlhdajpalcm`).

## Utilisation

1. Ouvre la fiche du filament dans Chrome.
2. Clique sur l'icône de l'extension : les valeurs de la page sont pré-remplies
   (marque, type, série, couleur, températures buse/plateau, densité, diamètre,
   ratio de débit, débit volumétrique max, ramollissement, K, prix/kg). Tout est
   modifiable.
3. Vérifie l'imprimante (P2S 0.4 par défaut) et le preset de base proposé (★, par ex.
   `Generic PLA @BBL P2S`, `Generic PETG HF @BBL P2S 0.4 nozzle` si la fiche parle de
   HF/rapide, `Generic PLA Silk`…).
4. **Aperçu** : nom, fichier, `filament_id`, tableau des réglages modifiés par rapport
   à la base, JSON complet.
5. **Injecter dans Bambu Studio**.
   - Studio doit être **fermé** pendant l'écriture (sinon il écrase ou supprime le
     fichier). S'il est ouvert, la popup propose **Fermer Studio et injecter** :
     fermeture propre (comme un clic sur ✕), **refusée si un projet a des
     modifications non enregistrées** (`*` dans le titre) ou si la fenêtre est
     illisible. Jamais de fermeture forcée.
   - Le dossier `filament` est sauvegardé avant écriture dans
     `%LOCALAPPDATA%\BambuFilamentInjector\backups\`.
   - Studio est relancé (option) ; une notification confirme ensuite que le preset
     est chargé et synchronisé (`setting_id = PFUS…` dans le fichier `.info`).

Pour un premier essai, laisse Bambu Studio fermé, ou enregistre d'abord ton projet.

## Options

L'icône ⚙ de la popup (ou la page d'options de l'extension) permet de régler :

- l'imprimante par défaut et le dossier utilisateur Bambu (si plusieurs comptes) ;
- le comportement si Studio est ouvert (demander, ou fermer automatiquement s'il n'y
  a pas de projet non enregistré) ;
- la relance de Studio après l'injection, et le chemin de `bambu-studio.exe` ;
- l'écriture du pressure advance (K) par défaut (déconseillée : calibrage par buse) ;
- l'ajout de la couleur dans le nom du filament.

## Autres imprimantes

N'importe quel preset imprimante présent dans
`%APPDATA%\BambuStudio\system\*\machine` est listé. Un preset imprimante
*utilisateur* est rattaché à son preset système parent (c'est ce nom système qui
doit figurer dans `compatible_printers` pour apparaître dans l'AMS).

## Ce qui est écrit (règles de Bambu Studio)

Dans `%APPDATA%\BambuStudio\user\<uid>\filament\base\` :

- `<Marque> <Type> <Série> @<imprimante>.json` : configuration **complète** du preset
  système cloné (chaîne `inherits` + `include` aplatie) + `filament_vendor`,
  `filament_type`, `compatible_printers = [imprimante]`, `filament_settings_id`,
  `filament_id`, `from = "User"`, `inherits = ""`, `name`, `version`. Clés triées,
  indentation 4, UTF-8 sans BOM, fins de ligne CRLF.
- `.info` : `sync_info = `, `user_id = `, `setting_id = `, `base_id = `,
  `updated_time = <epoch>`.
- `filament_id = "P" + md5("<Marque> <Type> <Série>@<uid>")[:7]` (collision : `#n`),
  réutilisé si ce filament existe déjà pour une autre buse ou imprimante.

Conditions de visibilité AMS (`AMSMaterialsSetting::get_filaments_info`) : preset
racine, `filament_id` unique non vide, `compatible_printers` contenant
**explicitement** le preset imprimante système, nom `<alias> @<imprimante>`.

Garde-fous : marques « Bambu » et « Generic » refusées ; caractères refusés par le
dialogue de Studio (`. , ; @ # _ ( ) * ! $ % & < > ? \ ^ | ~` ainsi que `/ : "`)
refusés ; types limités à la liste de Studio ; valeurs numériques bornées ; aucun
champ libre envoyé à l'hôte ; écriture uniquement dans `filament\base\` (chemin
vérifié) ; refus si un preset du même nom existe ; pressure advance non écrit par
défaut ; variantes d'extrudeur (3 sur P2S) recopiées à longueur constante ; jamais
de commande à l'imprimante.

## Lecture de la page (3dfilamentprofiles.com)

Les conditions d'utilisation du site interdisent le scraping et l'automatisation
(et le site est derrière une vérification anti-bot Vercel). L'extension **ne lit que
la page que tu as ouverte, au moment du clic** (permission `activeTab`), sans aucune
requête réseau, sans ouvrir d'autres pages. Méthodes, dans l'ordre :

1. données déjà présentes dans la page (React Server Components `self.__next_f`,
   objet `filament` avec `properties` + `default_properties`) — indépendant de la
   langue d'affichage ;
2. repli par étiquettes du texte visible (« Nozzle », « Bed », « Density: »…, aussi
   en français) ;
3. JSON-LD schema.org `Product` (marque, matière, couleur, prix).

Les autres sites passent par l'extracteur générique (JSON-LD + étiquettes FR/EN).
Pour en ajouter un : créer `extension/extractors/<site>.js` sur le modèle de
`threedfp.js` et l'ajouter à `EXTRACT_FILES` dans `popup.js`.

## Développement

Prérequis : Python 3.10+, Node 20+, Git. PowerShell 7 (`pwsh`) est optionnel (test
de l'installeur). Chrome est optionnel (test de bout en bout).

```sh
git clone https://github.com/bapt1080/bambu-filament-injector.git
cd bambu-filament-injector
python3 -m pip install pytest
python3 tools/fetch_bbl_profiles.py    # profils Bambu Studio (AGPL-3.0, cache local)
python3 tools/fetch_python_embed.py    # zip officiel python.org, SHA-256 vérifié
python3 -m pytest tests
cd tests/js && npm ci && node --test
# optionnel, nécessite google-chrome :
# tests/e2e/run_e2e.sh
python3 tools/build_package.py         # -> release/BambuFilamentInjector-<version>.zip
```

La construction du zip **n'a pas besoin** de `keys-private/` : l'identifiant stable
de l'extension est fixé par la **clé publique** déjà présente dans
`extension/manifest.json`.

Structure :

- `extension/` — Manifest V3 (popup, options, extracteurs par site, mapping)
- `host/` — programme local, bibliothèque standard uniquement
  (`bambu_core.py`, `bambu_host.py`, `studio_win.py`)
- `windows/` — `install.ps1`, `uninstall.ps1`
- `vendor/` — métadonnées du Python embarqué (le zip est téléchargé à la construction)
- `tests/` — pytest, tests JS, test E2E Chrome
- `.github/workflows/` — CI (push/PR) et release (tag `v*`)

Les tags `v*` (ex. `v1.0.0`) déclenchent les tests, la construction du zip et la
création d'une [GitHub Release](https://github.com/bapt1080/bambu-filament-injector/releases)
avec le zip en pièce jointe.

## Limites

- v1.0.1 n'a pas été testée sur Windows, ni avec un vrai Bambu Studio, ni dans
  l'AMS d'une imprimante.
- La détection, la fermeture propre et la relance de Studio sont du code Windows
  non exécuté dans la CI Linux (elles sont testées avec des bouchons).
- L'extracteur 3dfilamentprofiles s'appuie sur la structure actuelle des pages ;
  si le site change, le repli par étiquettes / JSON-LD prend le relais, et les
  champs restent éditables à la main.

## Licence et crédits

Ce projet est sous licence [MIT](LICENSE).

- Les profils système de [Bambu Studio](https://github.com/bambulab/BambuStudio)
  (Bambu Lab) sont sous **AGPL-3.0**. Ils ne sont **pas** inclus dans ce dépôt ni
  dans le zip utilisateur : l'outil lit ceux déjà installés par Bambu Studio sur le
  PC, et les tests les téléchargent à un commit épinglé au moment de l'exécution.
  Ça permet de conserver une licence MIT pour ce code, sans redistribuer de matériel
  AGPL.
- Le Python embarqué du zip de release est le paquet officiel de la
  [Python Software Foundation](https://www.python.org/) (licence PSF).
- Les conditions d'utilisation de 3dfilamentprofiles.com s'appliquent à l'usage du
  site ; cette extension ne fait que lire la page déjà ouverte.

Bambu Lab, Bambu Studio et AMS sont des marques de leurs titulaires.
