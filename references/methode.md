# Méthode : lire un plan et le mettre en scène

## Sommaire

1. Fixer l'échelle
2. Relever les murs
3. Relever les ouvertures
4. Meubler
5. Placer les caméras
6. Travailler avec des références
7. Ce qu'on dit à l'utilisateur

---

## 1. Fixer l'échelle

L'échelle se mesure sur le plan. Ne jamais la déduire d'une mention « 1/100 » : une image n'a pas de taille
d'impression.

**Plan coté.** Mesurer en pixels la plus longue cote totale (de trait de rappel à trait de rappel, sur la grille),
diviser par sa valeur en mètres. Recommencer sur l'autre axe : les deux doivent concorder à 1 % près, sinon l'image
est déformée (photo prise de biais) et il faut redresser l'image ou travailler axe par axe. Ensuite, toutes les
positions viennent des cotes, les pixels servent seulement à savoir où elles s'appliquent : une cote vaut mieux
qu'une mesure dans l'image.

**Barre d'échelle.** Même principe sur la barre.

**Plan sans cote (évacuation, vente, croquis).** Partir de la dimension donnée par l'utilisateur s'il en a une, puis
la recouper avec deux ou trois éléments standards. Si deux lectures sont possibles (par exemple, la « vitre » est le
verre seul ou le module verre + montant), garder celle qui rend les éléments standards plausibles, et le dire.

| Élément | Dimension courante |
|---|---|
| porte intérieure | 0,73 à 0,93 m de passage |
| porte d'entrée | 0,90 à 1,00 m |
| volée d'escalier (logement / ERP) | 0,80 à 1,00 m / 1,20 à 1,40 m |
| marche | giron 0,25 à 0,30 m |
| gaine d'ascenseur | 1,8 à 2,6 m de côté |
| cabine de WC | 0,9 x 1,5 m |
| place de parking | 2,5 x 5,0 m |
| lit double | 1,4 à 1,6 x 1,9 à 2,0 m |
| module de façade de bureaux | 1,20 à 1,50 m |
| bureau individuel | 9 à 12 m² (trame de 2 à 3 modules) |
| couloir de bureaux | 1,4 à 1,8 m |
| épaisseur de mur extérieur | 0,20 à 0,40 m (dont doublage) |
| cloison | 0,07 à 0,10 m |

## 2. Relever les murs

- Origine à l'angle extérieur haut-gauche du bâtiment ; relever `origine_px` sur un zoom de la grille.
- Écrire chaque mur comme un rectangle plein, d'un bout à l'autre, sans les ouvertures : `releve_ortho.py` les
  découpe. Les murs se recouvrent aux angles, c'est voulu.
- Épaisseurs : les cotes des chaînes extérieures donnent l'épaisseur des murs (souvent 0,20 à 0,36 m, « 36 » sur la
  chaîne), les cotes intérieures celle des cloisons (« 7 »). Un garage ou un local non chauffé a souvent des murs plus
  minces que la partie habitable.
- Vérifier chaque chaîne : murs + pièces + cloisons = cote totale. Un écart de 7 à 30 cm, c'est une cloison ou un
  doublage oublié.
- Un espace ouvert sur un autre (séjour sur un dégagement, cuisine ouverte) : pas de mur là où le plan est en
  pointillés.

## 3. Relever les ouvertures

- La largeur se lit sur la chaîne de cotes de la façade (ex. « 1,20 » entre deux murs), la position par cumul.
- Le type se lit au dessin : arc de cercle = porte battante, double arc = porte double ou porte-fenêtre, trait
  simple ou double dans l'épaisseur du mur = fenêtre ou baie, mention « All. 90 » ou « allège » = hauteur d'allège.
- Les codes des menuiseries (« P 73/204 ») donnent largeur et hauteur en cm.
- Un vantail ouvert (`leaf`) part de la charnière, du côté où l'arc touche le mur, et va dans la pièce où l'arc est
  dessiné.

## 4. Meubler

Reprendre le mobilier dessiné quand il y en a (lit, canapé, table, appareils sanitaires), et compléter de façon
plausible quand il n'y en a pas : un séjour sans meuble se lit mal en film.

- Laisser 0,9 m de passage devant chaque porte et sur le trajet de la caméra.
- Jamais un meuble devant une porte-fenêtre ou une fenêtre basse (c'est l'erreur la plus fréquente) : déplacer le
  meuble contre un mur plein.
- Lit : tête contre un mur sans fenêtre, tables de chevet de chaque côté.
- Salle d'eau : douche dans un angle, vasque face à la porte, WC à 0,35 m du mur.
- Une pièce par type de meuble suffit pour l'image d'ensemble : la vue maquette compte plus que l'exhaustivité.

## 5. Placer les caméras

- Vue maquette : orbite du sud-ouest (`az` 220 à 250) pour un bâtiment dont l'entrée est en bas du plan ; choisir
  l'angle qui montre les pièces de vie plutôt que le garage.
- Vue intérieure : dans un angle de la pièce principale, en visant l'angle opposé, de façon à avoir une baie et une
  partie de la cuisine dans l'image. Une caméra qui regarde de dos un écran de télévision, ou un mur nu à moins de
  2 m, est à déplacer.
- Film : se poser au plus près de l'entrée naturelle de la pièce (côté baie ou côté couloir), marcher vers le cœur
  de la pièce, finir en tournant vers la vue la plus parlante.

## 6. Travailler avec des références

Les références (photos du bâtiment, perspective du promoteur, images d'ambiance) décident des matériaux, de la
lumière et des meubles. Sans elles, on fait du plausible ; avec elles, on peut faire du fidèle.

1. Lister ce que chaque référence impose : sol, murs, menuiseries (couleur des cadres), plafond, éclairage,
   mobilier, vue extérieure.
2. Rendre la vue correspondante (même point de vue, même focale autant que possible), la mettre à côté de la
   référence (`assembler.py planche`) et écrire la liste des écarts : proportions, matériaux, lumière, ce qui
   manque, ce qui dépasse.
3. Corriger ce que le relevé permet (meubles, positions, ouvertures, caméras), relancer, recommencer jusqu'à ce que
   la liste soit vide ou ne contienne que des écarts hors de portée. Ce qui demande de toucher aux matériaux se fait
   dans le `build.py` (ou `scene.py`) de la scène, dans le dictionnaire `M` des matériaux : le signaler à
   l'utilisateur, car un nouveau `scene_ortho.py` l'écrasera.

Si l'utilisateur n'a pas de référence mais en veut, proposer d'écrire pour lui 3 descriptions d'images (vue
extérieure, pièce principale, détail), avec les mêmes matériaux dans les trois, qu'il pourra générer ou chercher.

## 7. Ce qu'on dit à l'utilisateur

- L'échelle et d'où elle vient (« 50,45 px/m, mesuré sur la cote totale de 8,70 m et vérifié sur les 15,50 m »).
- Ce qui a été interprété (« les pointillés entre le séjour et le dégagement sont lus comme une ouverture sans
  mur »).
- Ce qui est générique (meubles, matériaux) et ce que des références changeraient.
- Les durées de rendu avant de lancer le film complet.
