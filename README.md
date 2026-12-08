# plan-maquette-3d

À partir d'une image de plan, obtenir une maquette 3D meublée sous Blender, des vues fixes et un court film : le
plan est posé sur la table, le bâtiment se construit dessus pièce par pièce, puis la caméra plonge à l'intérieur et
fait quelques pas dans la pièce principale.

Ça marche avec un plan d'architecte coté, un plan de vente, un croquis ou un plan d'évacuation photographié. Les
murs droits passent par un pipeline complet (meubles, cuisine, rideaux, bruitages) ; les plans à murs courbes ou en
biais passent par une scène plus simple (façade vitrée, cloisons, noyaux, postes de travail).

C'est un skill pour Claude Code : on lui donne le plan en conversation, il relève les murs en chiffres, vous montre
le relevé superposé au plan pour validation, construit la scène, compare les rendus au plan, puis lance le film.

## Ce qu'il faut

- Claude Code
- [Blender](https://www.blender.org/download/lts/) 4.2 ou plus récent ; la version portable (zip) suffit, sans droits
  administrateur
- ffmpeg, Python 3 avec `pillow` et `numpy`, git
- Une carte graphique NVIDIA de 8 Go est recommandée : environ une heure pour un film en 720p. Sans elle, tout marche,
  mais en beaucoup plus de temps.

## Installation

```
npx skills add daniellazer2902/plan-maquette-3d -g -a claude-code
```

ou, à la main :

```
git clone https://github.com/daniellazer2902/plan-maquette-3d ~/.claude/skills/plan-maquette-3d
```

Puis, une fois par machine :

```
python ~/.claude/skills/plan-maquette-3d/scripts/installer.py --assets
```

Ce script récupère le moteur [Blueprint](https://github.com/Nyxera0x/blueprint) à une version figée, vérifie Blender,
ffmpeg et Python, et télécharge environ 160 Mo de matériaux et de meubles libres de droits (Poly Haven).

## Utilisation

Dans Claude Code, depuis un dossier de travail :

> Voici le plan de la maison (plan.png). Fais-en une maquette 3D et un petit film de visite.

Pour un plan sans cotes, donner une dimension connue (« une fenêtre fait 1,20 m », « la façade fait 30 m »). Pour un
rendu fidèle, joindre des photos du bâtiment ou une perspective : sans elles, les matériaux sont génériques.

Chaque projet vit dans son dossier : `plan.png`, le relevé (`releve.json` ou `scene.json`), `controle.png` (le
relevé redessiné sur le plan), `out/` (images et film).

## Immeuble à plusieurs niveaux, plans scannés

Pour les plans de géomètre d'un immeuble (un scan par niveau), le dossier `moteur/` lit les murs sur le scan, les
assemble en droites propres, pose portes, fenêtres et escaliers, et produit une page de consultation en plan et en
3D, avec un éditeur pour corriger la lecture automatique. Mode d'emploi : [moteur/README.md](moteur/README.md).
Règles de lecture : [references/regles-plans-multiniveaux.md](references/regles-plans-multiniveaux.md).

## Limites

- C'est une illustration, pas une maquette technique : pas de structure, pas de réglementation, des meubles et des
  matériaux génériques.
- Le relevé se fait à l'œil sur le plan. Il est vérifié par superposition, mais il vaut ce que vaut l'image fournie :
  une photo prise de biais ou un plan sans cote donnent un résultat approché.
- Un seul niveau à la fois pour le film Blender ; les immeubles à plusieurs niveaux passent par `moteur/`.

## Crédits

- Moteur de rendu : [Blueprint](https://github.com/Nyxera0x/blueprint) de Nyxera0x, licence MIT. Il n'est pas inclus
  ici, `installer.py` le télécharge.
- Matériaux, meubles et ciel : [Poly Haven](https://polyhaven.com), CC0.
- Ce dépôt : licence MIT (voir LICENSE).
