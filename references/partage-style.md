# Emballer un style et l'installer chez quelqu'un d'autre

Un monteur construit un style en montant des vidéos (le style s'affine à chaque correction). Quand il est mûr, on
l'emballe dans **un seul fichier zip**, qu'on installe chez un client : le client monte alors ses vidéos dans ce style,
avec tout ce qui a été appris, sans passer par la page de choix. Il peut ensuite créer d'autres styles comme tout le
monde, et ses propres corrections affinent sa copie du style (celle du monteur ne bouge pas).

Outil : `<skill>/scripts/style_pack.py` (`emballer`, `installer`, `voir`). Aucune connaissance technique n'est
demandée à la personne : elle parle, tu fais.

## 1. Chez le monteur : emballer

Il dit « emballe le style *X* », « prépare le style *X* pour un client », « exporte mon style », etc.

1. Si plusieurs profils ou styles peuvent correspondre, demande lequel par une question à choix (liste les styles
   de `<atelier>/profils/*/styles/`, avec le nombre de vidéos validées).
2. **Vérifie qu'il est mûr** et dis-le honnêtement : nombre de vidéos validées dans `~/cutora-studio.json`, nombre
   d'acquis, corrections des dernières vidéos (`journal.md`). Repère conseillé : au moins 5 vidéos, et les 2 ou 3
   dernières validées presque sans correction. S'il est jeune, dis-le (« 2 vidéos seulement : le client aura un style
   encore approximatif ») et laisse-le décider.
3. **Relis le profil** avant d'emballer : tout ce qui est dans `acquis.md`, `gouts.md`, `consignes.md` du profil
   part chez le client. Si tu y vois quelque chose de personnel au monteur (ses horaires, sa façon de travailler avec
   toi, un client nommé, une information privée), signale-le et propose de le retirer avant.
4. Lance :
   ```powershell
   python <skill>/scripts/style_pack.py emballer <profil> <style> --createur "<nom du monteur ou Équipe Cutora>"
   ```
   Le zip est écrit dans `<atelier>/styles-emballes/`. Les vidéos de référence et les fichiers lourds restent sur
   son ordinateur (les analyses et images clés, elles, partent). Ouvre le dossier pour lui et dis : « Ton style est
   emballé dans ce fichier. C'est lui qu'on donne au client. »

Conseil à lui donner : construire chaque style destiné à un client dans un **profil à part** (« nouveau client :
<nom> »), pour que ses propres goûts ne s'y mélangent pas.

## 2. Chez le client : installer

La personne donne un fichier `style-*.zip` (glissé dans la conversation, ou indiqué dans le fichier d'installation)
et dit « installe ce style », ou rien de plus. Un zip qui contient `cutora-style.json` est un style Cutora Studio.

1. Le studio doit être installé (`~/cutora-studio.json` présent). Sinon, installe-le d'abord
   ([installation.md](installation.md)), puis reviens ici.
2. Montre en une phrase ce que tu vas installer (`style_pack.py voir <zip>`) : « C'est le style *X*, créé par
   *Y*, affiné sur 7 vidéos. »
3. Nom du profil : son prénom (ou celui de son entreprise). S'il a déjà un profil, utilise-le.
4. Lance :
   ```powershell
   python <skill>/scripts/style_pack.py installer <fichier.zip> --profil <nom>
   ```
   Le style devient le sien et le style actif, les chemins sont adaptés à son ordinateur, et le parcours passe
   directement à l'étape 4 (déposer ses rushs) : **ne rouvre pas la page de choix**.
5. Lis entièrement le style installé (`style.md`, `acquis.md`, `choix.json`) et le profil, comme au début de chaque
   appel. Dis : « Ton style *X* est prêt. Dépose tes vidéos dans ce dossier (tu l'ouvres) et dis-moi “monte ma
   vidéo”. »

## 3. Nouvelle version d'un style déjà installé

Le monteur a continué d'affiner le style et ré-emballe. Chez le client, la même commande `installer` :
- garde l'ancienne version dans `profils/<nom>/anciennes-versions/` ;
- reporte automatiquement à la fin du nouveau `acquis.md` les acquis nés des corrections du client ;
- n'écrase jamais sa charte ni ses sons.

Relis ensuite le `journal.md` du client depuis l'installation précédente : si une de ses corrections importantes
n'est pas dans les acquis reportés (une règle de style, un goût), reporte-la dans le nouveau `style.md` en notant
« (correction de <nom>, <date>) ». Dis-lui en une phrase ce que la nouvelle version apporte et que ses retouches
sont gardées.

## 4. Ce qui voyage et ce qui reste

| Part chez le client | Reste chez le monteur |
|---|---|
| `styles/<style>/` : description, acquis, choix visuels, analyses de références et images clés | Vidéos de référence, rushs, projets, exports |
| `acquis.md`, `gouts.md`, `consignes.md`, `journal.md` du profil | Fichiers de plus de 40 Mo |
| `charte/` (logo, polices, couleurs) et `sons/` (sons aimés, avec leur licence) | `musiques-utilisees.json` (le client part de zéro pour l'anti-répétition) |
