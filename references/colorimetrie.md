# Colorimétrie : l'ambiance des couleurs, choisie par la personne

La colorimétrie, c'est l'ambiance des couleurs des images filmées : plus chaudes (dorées), plus froides (bleutées),
plus ou moins de couleur (saturation), de lumière, de contraste, bords assombris. Elle ne touche **que les images
filmées** (rush, B-roll vidéo et photo) : jamais les graphismes, les textes, les logos, la charte ni les captures
d'écran (les couleurs d'une interface doivent rester vraies).

Outil : `<skill>/scripts/colorimetrie.py` (`images`, `page`, `ambiance`, `appliquer`, `filtre`). Tout passe par
ffmpeg (HyperFrames interdit les filtres CSS sur les vidéos) ; l'aperçu de la page est calculé par le même ffmpeg,
donc ce que la personne voit est ce qu'elle aura.

La correction technique de l'image (balance des blancs, peau, netteté : [image-son.md](image-son.md)) se fait
avant, sans demander. La colorimétrie, elle, est **un goût** : on la demande.

## 1. Quand : à la fin du montage, juste avant de montrer l'aperçu

Le montage est construit et contrôlé (méthode § 6, étapes 1 à 4). Avant d'ouvrir l'aperçu HyperFrames :

**Première fois (le style n'a pas encore de colorimétrie)** : explique en une phrase, puis question à choix.
> « Dernière étape avant de te montrer la vidéo : les couleurs. Tu peux garder les couleurs naturelles de tes
> images, ou leur donner une ambiance, par exemple plus chaude et dorée, plus froide et bleutée, plus éclatante ou
> plus douce. »
- **Garder les couleurs naturelles** (rien n'est appliqué)
- **Me proposer des ambiances** (tu choisis dans une liste)
- **Régler moi-même** (une page avec des curseurs, sur une image de ta vidéo)

**Vidéos suivantes (le style a une colorimétrie)** : une seule question à choix.
> « Pour les couleurs, on garde ton ambiance « <nom> » ? »
- **Oui, la même** (recommandé)
- **Revenir aux couleurs naturelles**
- **En changer** (puis les deux voies ci-dessous)

Autonomie 3 et plus, ou la personne a dit « garde toujours la même » : applique sans demander et dis-le en une
phrase au moment de montrer l'aperçu.

## 2. Les deux voies

**« Me proposer des ambiances »** : choisis les 3 ou 4 ambiances qui vont le mieux avec le sujet et le ton de la
vidéo, et propose-les par une question à choix, chacune avec son explication en mots simples :

| Ambiance | Pour qui, pour quoi |
|---|---|
| `naturel` | les couleurs telles que filmées |
| `chaud` | doré, accueillant : coaching, bien-être, lifestyle, coucher de soleil |
| `froid` | bleuté, moderne, sérieux : tech, finance, business |
| `vif` | éclatant, énergique : réseaux sociaux, sport, divertissement |
| `doux` | lumineux, délicat, pastel : beauté, famille, bien-être |
| `cine` | contrasté, moins de couleur, bords assombris : récit, documentaire, témoignage |
| `noir-et-blanc` | sans couleur, intemporel : citation, moment fort |

Puis : `python <skill>/scripts/colorimetrie.py ambiance <nom> <projet>/couleur`.

**« Régler moi-même »** :
```powershell
python <skill>/scripts/colorimetrie.py images <projet>/montage/assets/<rush principal> <projet>/couleur --n 3
python <skill>/scripts/colorimetrie.py page <projet>/couleur [--depart <style>/colorimetrie.json]   # en arrière-plan
```
La page s'ouvre dans son navigateur : 3 images de sa vidéo, les ambiances toutes prêtes, 6 curseurs (lumière,
contraste, saturation, température, teinte, bords assombris), un bouton « Maintenir pour voir l'original ». Dis-lui :
« Pousse les curseurs jusqu'à ce que l'image te plaise, puis clique « Valider ces couleurs ». » Quand il valide, la
commande s'arrête et affiche les réglages (`<projet>/couleur/reglages-couleur.json`).

## 3. Appliquer, puis montrer

```powershell
python <skill>/scripts/colorimetrie.py appliquer <projet>/couleur/reglages-couleur.json <rush> <b-roll 1> <b-roll 2> ...
```
Seulement les fichiers filmés de `montage/assets/` (pas les logos, icônes, captures d'écran, fonds générés). La
première fois, l'original part dans `assets/originaux/` ; un nouveau réglage repart toujours de l'original (jamais
de filtre empilé sur un filtre). Puis `npx hyperframes snapshot` sur 2 ou 3 instants (regarde la peau : jamais grise
ou verte), et montre l'aperçu comme d'habitude.

Retour après l'aperçu (« un peu moins orange », « plus lumineux ») : ajuste la valeur dans `reglages-couleur.json`
(par pas de 10 à 15), relance `appliquer`, remontre. Ou rouvre la page avec `--depart`.

## 4. Mémoriser

Quand la vidéo est validée :
- copie `reglages-couleur.json` dans `<profil>/styles/<style>/colorimetrie.json` ;
- ajoute ou remplace dans `choix.json` la clé `"colorimetrie": {"ambiance", "nom", "lumiere", "contraste",
  "saturation", "chaleur", "teinte", "vignettage"}` ;
- une ligne dans `style.md`, section « Caméra et image » : `Colorimétrie : <nom> (chaleur +35, saturation +8...)
  (choix du <date>)`. « Couleurs naturelles » s'écrit aussi : c'est un choix.

Un style emballé pour un client emporte sa colorimétrie ([partage-style.md](partage-style.md)).
