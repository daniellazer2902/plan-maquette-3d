---
name: plan-maquette-3d
description: Transforme un plan (plan d'architecte coté, plan de vente, croquis, plan d'évacuation, photo d'un plan affiché) en maquette 3D meublée sous Blender, avec images fixes (vue maquette, vues intérieures) et un film où le bâtiment se construit sur son propre plan puis se visite de l'intérieur. Utiliser dès qu'on veut « voir en 3D » un plan, une maison, un appartement, un étage de bureaux ou un local, faire une visite virtuelle, une maquette, une vidéo de présentation ou un rendu d'archi à partir d'une image de plan, même si le mot Blender n'est pas prononcé. Pas pour un modèle BIM, un dossier technique ou un calcul de surface réglementaire.
---

# Plan → maquette 3D et film

On part d'une image de plan et on rend trois choses : une vue maquette (le bâtiment sans toit, vu du dessus en
biais), une ou deux vues intérieures, et un film d'environ 24 s. Dans le film, le plan est posé au sol, chaque pièce
du bâtiment vient se poser dessus, puis la caméra plonge à l'intérieur et marche dans une pièce.

Le moteur est [Blueprint](https://github.com/Nyxera0x/blueprint) (MIT) : Blender piloté par des scripts Python, où
chaque mur, meuble ou panneau de façade est un objet. Ce skill ajoute ce qui manque pour partir de n'importe quel
plan : la lecture du plan en chiffres, un contrôle en surimpression, deux voies de construction (plans orthogonaux et
plans libres), le rendu et l'assemblage. Dans ce qui suit, `SKILL_DIR` désigne le dossier de ce fichier.

## Première fois sur la machine

```
python SKILL_DIR/scripts/installer.py --assets
```

Il clone Blueprint à une version figée dans `~/.blueprint/repo`, corrige deux défauts connus du dépôt, cherche
Blender (4.2 ou plus), ffmpeg, Pillow et numpy, et télécharge environ 160 Mo de matériaux et meubles libres
(Poly Haven, CC0). S'il manque quelque chose, il dit quoi installer : relayer la ligne à l'utilisateur, en
français simple. Blender existe en version portable (zip sur blender.org), sans droits administrateur ; ensuite
`--blender <chemin de blender.exe>`. Sans carte NVIDIA, tout marche, mais le film prend des heures : le dire avant.

## Déroulé

Travailler dans un dossier de projet `<slug>/` (ex. `maison-dupont/`) : `plan.png`, le relevé, `controle.png`,
`out/`. Le slug sert aussi de nom de scène dans le dépôt Blueprint.

### 1. Recueillir l'entrée

- Le plan, en image (PNG ou JPG ; un PDF se convertit d'abord en image). Le copier dans le dossier du projet ;
  le nommer `plan.png` simplifie, sinon renseigner son nom dans le champ `plan` du relevé.
- L'échelle : des cotes sur le plan, une barre d'échelle, ou une dimension connue donnée par l'utilisateur (« une
  vitre fait 1,50 m »). Si rien de tout ça, déduire l'échelle d'éléments standard (voir references/methode.md) et
  annoncer l'hypothèse retenue.
- Des références visuelles si l'utilisateur en a : photos du bâtiment réel, perspective du constructeur, ambiance
  voulue. C'est ce qui rend le résultat fidèle plutôt que plausible. Sans elles, les matériaux sont génériques
  (parquet chêne, murs blancs) : le préciser au rendu, et proposer d'en fournir pour une deuxième passe.
- Ce que le film doit montrer : par défaut, l'arrivée dans la plus grande pièce de vie et quelques pas dedans.

### 2. Choisir la voie

| Le plan a… | Voie | Données | Outils |
|---|---|---|---|
| des murs droits à angle droit (maison, appartement) | orthogonale | `releve.json` | `releve_ortho.py`, `scene_ortho.py` |
| des murs courbes ou en biais (bureaux, équipement) | libre | `scene.json` | `libre.py` |

La voie orthogonale réutilise l'appartement de Blueprint : vrais meubles, cuisine, rideaux, son. La voie libre
construit un plateau générique (façade en cordes, cloisons entre deux points, noyaux, postes de travail), sans son.
Un plan orthogonal avec un seul mur en biais peut rester en orthogonal, le mur étant approché par des rectangles.

### 3. Lire le plan en chiffres, avant toute 3D

C'est l'étape qui décide de la qualité, et elle se fait à l'œil, pas par détection automatique : sur un plan réel,
l'extraction des hachures troue les murs et prend le mobilier dessiné pour des murs.

1. `python SKILL_DIR/scripts/grille.py plan.png` pour la taille et une vue quadrillée, puis des zooms
   (`grille.py plan.png x0 y0 x1 y1 3`) sur chaque zone et sur les chaînes de cotes.
2. Fixer l'échelle en px/m sur la plus longue cote, la vérifier sur l'autre axe. Vérifier que chaque chaîne de cotes
   tombe juste (somme = cote totale) : c'est là que se cachent les murs de 7 cm oubliés.
3. Écrire le relevé avec un petit script Python dans le dossier du projet (`releve.py` qui écrit `releve.json` ou
   `scene.json`) plutôt qu'à la main : on y garde les calculs (arcs, sommes de cotes), et chaque correction se rejoue.
   Formats complets et types de meubles : references/format-releve.md. Exemple réel (le relevé seul, le plan
   d'origine n'est pas fourni) : `SKILL_DIR/exemples/maison-plain-pied/releve.json`.
4. Générer la surimpression et la regarder :
   - orthogonal : `python SKILL_DIR/scripts/releve_ortho.py <projet>` → `controle.png`
   - libre : `python SKILL_DIR/scripts/libre.py controle <projet>` → `controle.png`

   Chaque mur doit recouvrir un mur dessiné, chaque porte tomber dans son ouverture, aucun meuble ne doit boucher une
   porte ou une fenêtre, le trait de chaque meuble doit pointer du bon côté (assise, tête de lit), et le trajet de la
   caméra (rose) doit passer entre les meubles. Corriger et relancer jusqu'à ce que ce soit juste : la surimpression
   prend une seconde, un rendu une minute. Rideaux, spots, déco, matériaux et regards de caméra ne s'y voient pas :
   ils se vérifient sur les rendus.

### 4. Construire et comparer

```
python SKILL_DIR/scripts/scene_ortho.py <projet> <slug>          (orthogonal)
python SKILL_DIR/scripts/libre.py scene <projet> <slug>          (libre)
python SKILL_DIR/scripts/rendu.py <slug> images <projet>/out
```

Par défaut : `maquette`, `interieur`, `interieur_b` (orthogonal) ou `aerial`, `corridor` (libre).
Regarder chaque image (`out/<slug>/render_*.png`) à côté du plan et des références, et dresser une liste des
écarts : proportions, pièce manquante, meuble qui traverse un mur, porte mal placée, matériau, lumière, caméra qui
regarde un mur. Corriger le relevé, relancer `scene_*` puis `rendu.py ... images`, et recommencer jusqu'à ce que la
liste soit vide. C'est cette boucle qui fait passer de « modèle 3D » à « ça ressemble ».

### 5. Le film

1. `rendu.py <slug> moments <projet>/out` rend 8 instants du film en basse définition, puis
   `assembler.py planche <projet>/planche.png <projet>/out/<slug>/film/still_*.png` les met sur une planche.
   Vérifier : le plan bien sous le bâtiment au début, la construction, l'entrée de la caméra (elle ne doit pas
   traverser un meuble ni s'arrêter face à un mur), la fin de la marche.
   Le plus fréquent à corriger : une marche qui finit face à un mur nu ou un demi-tour final qui balaie un mur
   (voir « Film » dans references/format-releve.md).
2. `rendu.py <slug> estimer <projet>/out` rend 10 vraies images et donne une fourchette de durée. L'annoncer avant
   de lancer le film complet. Au-delà d'une heure, proposer d'abord un aperçu (`--step 3 --res 640x360 --samples 8`).
3. `rendu.py <slug> film <projet>/out` (en tâche de fond). Les images vont dans un dossier propre aux réglages, que la
   commande affiche à la fin ; relancée avec les mêmes réglages, elle reprend où elle s'était arrêtée.
4. `assembler.py video <dossier des images affiché> <projet>/<slug>.mp4 --son <slug>` (`--son` en orthogonal et sur
   le film complet seulement), puis `assembler.py planche-video` pour vérifier le résultat d'un coup d'œil.

### 6. Rendre le travail

Donner les chemins complets des images et de la vidéo, l'échelle retenue et comment elle a été établie, ce qui est
approché (meubles génériques, matériaux sans référence, éléments du plan non modélisés) et ce qu'une deuxième passe
améliorerait. Le résultat est une illustration : il n'a pas valeur de plan technique, le rappeler si l'usage
semble l'exiger.

## Pour aller plus loin

- references/methode.md : lire un plan (échelle sans cotes, épaisseurs, ouvertures), placer meubles et caméras,
  travailler avec des références.
- references/format-releve.md : tous les champs de `releve.json` et `scene.json`, les types de meubles.
- references/pieges.md : erreurs déjà rencontrées et leur remède (Windows, encodage, mémoire, durées).
- Immeuble à plusieurs niveaux, plans de géomètre scannés : moteur/README.md (relevé par niveau, lecture
  automatique, page plan et 3D avec éditeur) et references/regles-plans-multiniveaux.md (règles de murs, portes,
  escaliers et contrôles, à appliquer sans exception).
