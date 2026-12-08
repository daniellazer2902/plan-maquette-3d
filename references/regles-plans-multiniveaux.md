# Règles de lecture des plans scannés à plusieurs niveaux

Ces règles viennent d'une relecture détaillée, capture par capture, d'un immeuble de cinq niveaux. Elles sont
appliquées par `moteur/geom.py` et `moteur/vecto/`. Le but est un modèle fidèle au plan, sans liberté, que l'on
puisse refaire sur n'importe quel autre plan.

## Principe

- Le plan existant d'abord, au pixel près. Les propositions de rénovation viennent après.
- Le scan donne les droites, le modèle les assemble. La saisie à la main ne sert que de repère : chaque mur est relu
  sur le scan, colonne par colonne dans son propre repère (faces, bouts, interruptions).
- Tout ce que le plan ne tranche pas est noté dans `HYP` et montré à l'utilisateur.

## Lecture du plan

- Un trait fin dans l'épaisseur d'une façade épaisse est un vitrage. Dans une cloison, c'est un vantail fermé.
- Deux petits traits perpendiculaires sur un mur marquent les jambages d'une porte. Les petits bouts de mur qui
  dépassent sont presque toujours des encadrements de porte.
- Un encadrement est souvent dessiné en T au bout du mur : tout trait dans l'épaisseur compte comme jambage.
- Une baie dont seuls les jambages sont dessinés s'ouvre d'un jambage à l'autre.
- Un tireté sous les combles est une limite de hauteur sous rampant ou une cloison mal scannée, jamais une ouverture.
- Une masse noire pleine (pointe d'immeuble, pile, conduit) est de la maçonnerie : on la saisit en bloc, contour relu
  sur le scan, sans déborder de plus de 3 px du contour saisi (cotes et flèches collées au trait).

## Murs

- Un mur, ce sont deux faces droites et le moins de sommets possible. Pas d'arrondi, pas de crénelage, pas de cubes
  empilés.
- Une cloison garde une seule épaisseur d'un bout à l'autre. Un ressaut n'est gardé que s'il est franc (au moins
  6 cm) et long (au moins 40 cm), comme un trumeau ou une pile.
- Aux jonctions, chaque mur est coupé sur la face du mur rencontré, par intersection de droites, et seulement à
  l'intérieur de ce mur. Jamais de rectangle d'équerre, qui déborde dès que l'angle n'est pas droit.
- Des tronçons dans le prolongement l'un de l'autre (moins de 20° d'écart, bouts à moins de 25 cm, même alignement)
  forment un seul mur : une épaisseur commune, des axes qui se rejoignent en un sommet, des faces raccordées à
  l'onglet. Aucun cran à la jonction.
- Un mur saisi sans trait sur le scan (supposé, ou encadrement de baie) se pose sur l'axe et l'épaisseur du mur lu
  qu'il prolonge.
- Un trumeau de façade pris dans une pile disparaît : la pile fait foi.
- Un mur qui passe sous un escalier s'arrête sous les marches qu'il porte, au lieu de les traverser.
- Un trait fin qui borde une coursive à l'air libre est un garde-corps, pas un mur.

## Portes

- Une porte est toujours tenue par un mur. Son encadrement en fait partie : même axe, même épaisseur, relié au mur
  le plus proche s'il ne touche rien.
- La porte est centrée sur la partie libre, entre les jambages dessinés. Elle ne mord jamais sur un mur qui croise
  l'ouverture. Vantail de 83 cm au plus, encadrement d'au moins 6 cm de chaque côté.
- Ouverture saisie nettement plus courte que l'interruption du trait (une porte dans une vitrine) : elle garde ses
  propres extrémités.
- Le battant part de la face réelle du mur, mesurée à l'endroit de la porte, pas de l'épaisseur saisie.
- Sens d'ouverture : sans toucher de mur ni le débattement d'une autre porte. Les arcs ne se croisent pas. On
  préfère ouvrir vers une pièce plutôt que vers un dégagement. Un sens imposé (`vers`) l'emporte.
- En 3D, un vantail intérieur est en bois clair, différent des murs, avec une poignée boule de chaque côté à 1 m du
  sol. L'encadrement (chambranle) est visible.

## Escaliers

- Relevés tels que dessinés : volées et tournants, départ lu sur le plan du bas, arrivée sur le plan du haut.
- La trémie ne s'ouvre qu'au-dessus des marches où l'échappée passerait sous 2,10 m.
- En plan, les marches vues sous la coupe sont pleines, les autres en tireté.

## Ce que le plan ne peut pas dire

Une photo de rue montre parfois ce que le plan ignore : porte au milieu d'une vitrine, baie murée, porte qui ne mène
nulle part. Ces écarts passent en correction ciblée, propre au chantier, jamais dans les règles générales. La
rubrique « Façades » de la page montre ensuite le modèle à côté de la photo.

## Avant de rendre la main

Lancer les contrôles sur tous les niveaux et comparer avant et après chaque changement :

- aucun îlot de mur isolé, aucune arête de moins de 5 cm laissée par une jonction ;
- chaque porte a ses deux jambages dans un mur et un battant qui ne touche aucun mur ;
- toutes les pièces sont accessibles depuis la rue, et chaque porte relie deux pièces ;
- aucune marche n'entre dans un mur.

Puis regarder la page elle-même, rechargée sans cache, à chaque endroit corrigé. Une superposition sur le scan ne
suffit pas.
