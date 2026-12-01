# Formats des relevés

Deux formats, un par voie. Les deux se génèrent de préférence par un petit script `releve.py` dans le dossier du
projet (on garde les calculs, et une correction se rejoue). Exemple complet en orthogonal :
`exemples/maison-plain-pied/releve.json`.

## Sommaire

1. releve.json (voie orthogonale)
2. Types de meubles (voie orthogonale)
3. scene.json (voie libre)

---

## 1. releve.json (voie orthogonale)

Repère : mètres, origine à l'angle extérieur haut-gauche du bâtiment, x vers la droite, y vers le BAS (comme
l'image). `releve_ortho.py` décale tout dans le repère de l'image, grâce à `origine_px` et `px_par_m`.

Un rectangle s'écrit `[x0, x1, y0, y1]` dans les listes (`murs`, `emprise`), ou `{"x0":…, "x1":…, "y0":…, "y1":…}`
dans les objets (ouvertures, sols, meubles).

| Champ | Contenu |
|---|---|
| `description` | une phrase : type de bâtiment, dimensions, organisation |
| `plan` | `"plan.png"` |
| `px_par_m` | échelle, en pixels du plan par mètre |
| `origine_px` | `[x, y]` : pixel de l'angle extérieur haut-gauche du bâtiment |
| `hauteur` | hauteur sous plafond (2,5 à 2,7 en logement) |
| `linteau_porte` | 2,04 (porte standard) à 2,2 |
| `linteau_fenetre` | haut des fenêtres, 2,15 à 2,3 |
| `murs` | rectangles PLEINS, sans tenir compte des ouvertures (elles sont découpées ensuite) |
| `emprise` | rectangles couvrant le sol et le plafond (le bâtiment sans les terrasses) |
| `ouvertures` | voir ci-dessous |
| `sols` | revêtements locaux : `{"name", "material", x0, x1, y0, y1}`, material parmi `marble` (salle d'eau), `slab` (garage, cellier), `deck`, `oak` |
| `terrasse` | facultatif : `{"poly": [[x, y], …], "garde_corps": [[x, y], …]}`, plancher bois légèrement plus bas |
| `cuisine` | facultatif : voir ci-dessous |
| `mobilier` | liste de meubles (section 2) |
| `rideaux` | `["x", a0, a1, c]` : voile le long de x, de a0 à a1, à y = c (ou `"y"` : le long de y, à x = c), à 6 cm du mur, de chaque côté des baies |
| `spots` | `[[x, y], …]` : spots encastrés au plafond, un tous les 1,5 à 2 m dans les pièces vues de l'intérieur |
| `deco` | `{"model", "at": [x, y], "z", "height"}` : objets Poly Haven posés (vase `ceramic_vase_01` sur une table à z 0,76, plante `potted_plant_04` sur un plan de travail à z 0,9) |
| `tableau` | facultatif : `{"cadre": [x0, x1, y0, y1], "toiles": [[…], […]]}`, cadre de 3,5 cm d'épaisseur collé au mur, toiles 5 mm devant |
| `cameras` | voir ci-dessous |
| `film` | voir ci-dessous |

### Ouvertures

`{"kind", "name", "x0", "x1", "y0", "y1", …}`, rectangle qui recouvre toute l'épaisseur du mur à l'endroit de
l'ouverture.

| kind | Rendu | Champs en plus |
|---|---|---|
| `door` | porte intérieure, linteau au-dessus | `leaf` facultatif : `{"hinge": [x, y], "to": [x, y]}`, le vantail ouvert de la charnière vers `to` (longueur = largeur de la porte) |
| `entrance` | porte d'entrée pleine, fermée | aucun |
| `window` | fenêtre avec allège | `sill` (hauteur d'allège : 0,9 en pièce de vie, 1,2 à 1,4 en salle d'eau, cuisine 1,0), `axis` (`"x"` si le mur court en x) |
| `glazing` | baie vitrée ou porte-fenêtre, jusqu'au sol | `sill: 0`, `axis`, `door: [a0, a1]` facultatif (partie coulissante ouverte) |
| `garage` | porte sectionnelle | aucun |

### Cuisine

`{"run": [x0, x1, y0, y1], "fridge": [x0, x1], "sink": x, "hob": x, "uppers": [x0, x1], "island": [x0, x1, y0, y1]}`

Le linéaire `run` court le long de x, adossé au mur côté y0 (crédence et meubles hauts de ce côté). `fridge` est la
colonne frigo au début du linéaire, `sink` l'abscisse de l'évier, `uppers` l'étendue des meubles hauts (`[]` pour
aucun) : les arrêter avant une fenêtre du mur arrière, la crédence étant de toute façon découpée sous les fenêtres.
Un linéaire adossé à un mur côté y1 ou le long de y n'est pas géré : le placer sur un mur côté y0, ou approcher
par des `console` (meubles bas). Avec
`island`, la plaque (`hob`) passe sur l'îlot, à l'abscisse donnée. Prévoir au moins 0,9 m entre le linéaire et
l'îlot.

### Caméras

```json
"cameras": {
  "maquette": {"az": 240, "el": 55, "dist": 31},
  "interieur": {"de": [x, y], "vers": [x, y], "focale": 19},
  "interieur_b": {"de": [x, y], "vers": [x, y], "focale": 18}
}
```

`az` : 0 = caméra à l'est du bâtiment, 90 = au nord (haut du plan), 180 = ouest, 270 = sud. `dist` : environ deux fois
la plus grande dimension du bâtiment. Intérieur : œil à 1,32 m, se placer dans un angle de la pièce et viser l'angle
opposé ; focale 18 à 20 (grand angle).

### Film

```json
"film": {
  "orbite_dist": [40, 37, 36, 33],
  "atterrissage": [x, y],
  "plongee": [[x, y, 11.0], [x, y, 3.4]],
  "regards": [[x, y, 0.0], [x, y, 0.7], [x, y, 1.45]],
  "marche": [[x, y], …],
  "regard_final": [x, y, 1.2]
}
```

- `orbite_dist` : distance de la caméra au début (plan vu du dessus, il doit remplir l'image), puis pendant
  l'orbite. Environ 2,5 fois la plus grande dimension au début, 2 fois à la fin.
- `atterrissage` : où la caméra se pose, à hauteur d'œil, dans la pièce principale, dans un endroit dégagé (pas
  au ras d'un meuble ni d'un mur). C'est aussi le premier point de `marche`.
- `plongee` : deux points de contrôle de la descente, `[x, y, z]`. Le premier, à 11 m de haut, à environ 5 m de
  l'atterrissage, à l'opposé de la direction de marche (la caméra arrive « par derrière ») ; il peut être au-dessus
  du bâtiment ou dehors, peu importe. Le second, à 3,4 m de haut, à 0,5 m de l'atterrissage du même côté. Le plafond
  se referme au-dessus de la caméra quand elle passe sous 7,5 m.
- `regards` : où regarde la caméra pendant la plongée, `[x, y, z]` : le sol (z 0) un peu devant l'atterrissage, puis
  à mi-hauteur (z 0,7) plus loin, puis à hauteur d'œil (z 1,45) dans la direction de la marche.
- `marche` : 4 à 6 points, environ 4 à 6 m au total, à 0,5 m au moins des meubles. Faire finir la marche vers une
  baie ou une profondeur de pièce, jamais face à une cloison proche : la fin de marche dure plusieurs secondes.
- `regard_final` : `[x, y, z]`, ce que la caméra regarde à la fin. Elle y arrive en tournant TOUJOURS vers la gauche
  (sens inverse des aiguilles d'une montre vu du dessus), même si l'autre sens est plus court. Choisir donc une cible
  située à gauche de la direction de fin de marche, à 60 à 150° : au-delà, la caméra balaie un long pan de mur.
  Viser le coin le plus parlant de la pièce (cuisine, baie, salle à manger).

Ces choix se vérifient sur la planche de `rendu.py ... moments`, pas sur `controle.png` (qui ne montre que le trajet).

---

## 2. Types de meubles (voie orthogonale)

`face` et `head` valent `"+x"`, `"-x"`, `"+y"` ou `"-y"`. Rappel : +y, c'est vers le BAS du plan. `face` est la
direction dans laquelle regarde quelqu'un assis (ou celle de l'écran, de la façade du meuble), `head` le côté de la
tête de lit.

| type | Champs | Notes |
|---|---|---|
| `sofa` | x0, x1, y0, y1, face | profondeur 0,9, longueur 1,6 à 2,4 ; dossier côté opposé à `face` |
| `coffee_table` | at, r, h | r 0,4 à 0,5, h 0,36 |
| `side_table` | at, r, h | r 0,25, h 0,45 |
| `tv_console` | x0, x1, y0, y1, face, tv | `tv: true` pose un écran de la longueur du meuble : 1 m de long suffit |
| `dining_table` | x0, x1, y0, y1 | 1,4 à 1,8 x 0,85 |
| `chair` | at, face | à 0,3 du bord de table, `face` vers la table |
| `pendant` | at | suspension au-dessus de la table |
| `rug` | x0, x1, y0, y1, material | material `teddy` (séjour), `boucle` (chambre) |
| `bed` | x0, x1, y0, y1, head | 1,4 à 1,6 x 2,0 ; tête contre un mur |
| `nightstand` | at | de chaque côté de la tête de lit |
| `wardrobe` | x0, x1, y0, y1 | profondeur 0,55 à 0,6 ; sert aussi pour les placards |
| `console` | x0, x1, y0, y1, h | bureau de travail : h 0,75, profondeur 0,6 |
| `shower` | x0, x1, y0, y1, glass | `glass` : côté de la paroi vitrée, parmi `x0`, `x1`, `y0`, `y1` |
| `bathtub` | x0, x1, y0, y1 | |
| `vanity` | x0, x1, y0, y1, face | meuble vasque avec miroir |
| `toilet` | at, face | à 0,35 du mur, `face` vers la porte |
| `washer` | at, face | lave-linge |
| `plant` | model, at, size | `potted_plant_01`, `potted_plant_02` (grande), `potted_plant_04` (petite) ; size = hauteur en m |
| `model` | model, at, yaw, size | n'importe quel modèle téléchargé, ex. `outdoor_table_chair_set_01` sur une terrasse, `modern_arm_chair_01`, `mid_century_lounge_chair` |

Pour un meuble absent (îlot sans plaque, banc), approcher par `console` (meuble bas) ou `wardrobe` (meuble haut).

---

## 3. scene.json (voie libre)

Repère : mètres, origine au coin haut-gauche de l'IMAGE, x vers la droite, y vers le HAUT, donc
`y = -pixel_y / px_per_m`. Un point s'écrit `[x, y]`.

| Champ | Contenu |
|---|---|
| `plan`, `px_per_m`, `image_px` | image, échelle, taille de l'image `[largeur, hauteur]` en pixels |
| `height`, `door_head` | hauteur sous plafond (3,0 en bureaux), haut des portes (2,1) |
| `outline` | contour extérieur du plateau, dans l'ordre, sans répéter le premier point ; un arc s'écrit en 20 à 50 points |
| `facade` | `{"module": 1.5, "motif": "alterne"}` : vitre puis trumeau sombre tous les `module` mètres, ou `"vitre"` pour un mur-rideau |
| `walls` | `{"a": [x, y], "b": [x, y], "kind": "cloison" | "noyau"}` : cloison 10 cm blanche, noyau 20 cm béton ; un mur courbe = une suite de segments |
| `doors` | `{"a", "b"}` : linteau au-dessus d'une porte. La porte elle-même est un TROU entre deux murs : couper le mur, ne pas le prolonger |
| `lifts` | `{"c": [x, y], "side": 2.3, "rot": 45}` : gaine d'ascenseur orientée (degrés) |
| `stairs` | `{"x0", "x1", "y0", "y1"}` (escalier droit à deux volées le long de y) ou `{"c", "w", "l", "rot"}` (orienté) |
| `desks` | `{"c": [x, y], "yaw": degrés}` : poste de travail (bureau 1,6 x 0,8, écran, fauteuil côté intérieur), `yaw` = direction de la longueur du bureau |
| `tables` | `{"c", "r"}` : table ronde de réunion et 6 chaises |
| `plants` | `[[x, y], …]` : plantes en pot |
| `lights` | `[[x, y], …]` : plafonniers des halls et des grands espaces (les postes et la marche sont éclairés d'office) |
| `walk` | trajet de la caméra, premier point = atterrissage. Le premier point doit être dans un grand espace (hall, plateau ouvert) : la caméra y descend à la verticale, elle ne passe pas dans un couloir de 1,4 m. Ensuite, 15 à 40 points serrés le long des couloirs |
| `center` | facultatif : point visé par l'orbite (par défaut, le centre du contour) |
| `orbit` | facultatif : `az_start`, `az_end`, `el_end`, `dist_end`, `aerial_az`, `aerial_el`, `aerial_dist` |

### Aides pour les formes courbes

```python
import math

def cercle(p1, p2, p3):
    """centre et rayon du cercle qui passe par trois points relevés sur la façade"""
    (ax, ay), (bx, by), (cx, cy) = p1, p2, p3
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax*ax + ay*ay) * (by - cy) + (bx*bx + by*by) * (cy - ay) + (cx*cx + cy*cy) * (ay - by)) / d
    uy = ((ax*ax + ay*ay) * (cx - bx) + (bx*bx + by*by) * (ax - cx) + (cx*cx + cy*cy) * (bx - ax)) / d
    return (ux, uy), math.hypot(ax - ux, ay - uy)
```

Travailler en pixels du plan, puis convertir chaque point en mètres à la fin (`[px / s, -py / s]`). Pour des
bureaux en éventail, les cloisons suivent les rayons du cercle de façade, du rayon R au rayon R - profondeur, et le
couloir est un second arc, concentrique.
