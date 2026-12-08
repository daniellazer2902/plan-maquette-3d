# Moteur vectoriel : plans scannés à plusieurs niveaux

Pour un immeuble dont on a les plans de géomètre scannés, un par niveau (sous-sol, rez-de-chaussée, étages,
combles). Le moteur lit les murs sur le scan, les assemble en droites propres, pose les portes et les fenêtres,
relie les escaliers d'un niveau à l'autre et produit une page de consultation (plan et 3D) en un seul fichier HTML.

Les règles de lecture et d'assemblage sont décrites dans [references/regles-plans-multiniveaux.md](../references/regles-plans-multiniveaux.md).

## Prérequis

- Python 3 avec `numpy`, `shapely` (2.x), `pillow`, `scipy`, `opencv-python`
- Node.js, une fois : `npm install` dans `moteur/site` (three.js et esbuild)

## Le dossier d'un chantier

Le moteur ne contient aucune donnée. Chaque bâtiment vit dans son propre dossier, désigné par la variable
`CHANTIER` (sinon le dossier courant) :

```
mon-immeuble/
  releve.py                relevé en pixels des plans (nom du module : variable RELEVE_MODULE)
  hd/plan_<niveau>.png     un scan par niveau, même résolution (300 dpi conseillés)
  vecto/                   lecture automatique et corrections (créé par le moteur)
  facades.json, photos/    comparaison avec des photos de rue (facultatif)
  livrables/plans_3d/      page produite
```

Niveaux reconnus : `ss`, `rdc`, `e1` à `e6`.

## Le relevé (`releve.py`)

Tout est en pixels du scan de chaque niveau. Les niveaux sont recalés sur le niveau de référence par les angles
nommés du contour.

| Nom | Contenu |
| --- | --- |
| `PXM` | pixels par mètre du scan (1/100 à 300 dpi : `300 / 2.54`) |
| `OUT[niveau]` | contour extérieur, une droite par façade dans l'ordre du tour : `((x0, y0, x1, y1), épaisseur m, nature, nom d'angle ou None)`. Le niveau de référence doit avoir un angle nommé `A` (origine). |
| `MURS[niveau]` | murs intérieurs : `(polyligne d'axe, épaisseur m)`, avec `"hyp"` pour un mur supposé (pas de trait sur le scan) ou `"plein"` pour un trait interrompu par la qualité du scan |
| `OUV[niveau]` | ouvertures `(type, p1, p2)` : `porte`, `porte_ext`, `passage`, `fenetre`, `petite`, `vitrine`, `porte_vitrine` ; `"baie"` pour une porte entre deux jambages sans mur dessiné ; `{"vers": [x, y]}` pour imposer le côté d'ouverture |
| `BLOCS[niveau]` | maçonnerie pleine (piles, conduits, pointes pleines) : polygones, contour relu sur le scan |
| `PIECES[niveau]` | `(point d'étiquette, type, nom, lot)` |
| `LIM[niveau]` | limites sans mur (tiretés de lots) |
| `GC[niveau]` | garde-corps autour des trémies (polylignes) |
| `ESC` | escaliers : droits (`pied`, `dir`, `lg`, `n`) ou en chaîne de volées et de tournants relevés sur chaque niveau (`chaine`, `tremie`) |
| `HYP` | choix faits là où le plan ne tranche pas, repris dans la page |

Facultatif : `ORDER` (ordre des niveaux), `REF` (niveau de référence, `rdc` par défaut), `Z` et `TOP_Z` (altitudes
en m), `SLAB`, `COMBLES` (dernier niveau sous rampants), `COIN` (angle défini par deux droites), `CAGE` (escalier
principal en U calculé dans sa cage, avec `face_rue` et `face_fond` : natures des façades qui la bordent), `VELUX`,
`NOM`.

Nature de façade `coursive` d'au plus 10 cm : rendue en garde-corps (passage à l'air libre), pas en mur.

## Commandes

```
# relevé manuel -> batiment.json, contrôles, superpositions hd/ctl/ctl_<niveau>.png
CHANTIER=mon-immeuble python moteur/geom.py

# lecture automatique des plans -> vecto/graphe_<niveau>.json et vecto/ctl_<niveau>.png
CHANTIER=mon-immeuble python moteur/vecto/lance.py

# relevé automatique + corrections -> batiment_auto.json
CHANTIER=mon-immeuble RELEVE=auto python moteur/geom.py

# page de consultation (index.html, ou index_auto.html avec RELEVE=auto)
CHANTIER=mon-immeuble python moteur/site/build.py

# éditeur : corriger le relevé automatique dans la page (bouton « Éditer »), reconstruit à l'enregistrement
CHANTIER=mon-immeuble python moteur/vecto/serveur.py   # puis http://127.0.0.1:8770/
```

Les corrections de l'éditeur vont dans `vecto/corrections_<niveau>.json` : `supprime`, `MURS`, `OUV`, `BLOCS`,
`OUT`, `fermer` (interruption du trait à refermer), `ignore`, `zones` (zones où le relevé manuel remplace la
lecture automatique). Une relecture automatique ne les écrase jamais.

## Contrôles

`geom.py` signale ce qui doit être regardé : pièce inaccessible depuis la rue, porte qui ne relie rien, porte sans
place pour son battant, marche qui entre dans un mur, interruption du trait non saisie, étiquette hors pièce. Une
correction n'est terminée qu'après un contrôle sur la page elle-même, rechargée sans cache.

## Comparaison avec des photos de rue (facultatif)

`facades.json` ajoute une rubrique « Façades » à la page : un clic place la caméra au point de vue de la photo et
affiche la photo à côté du modèle.

```json
{"facades": [{"id": "rue", "titre": "Façade sur rue", "photos": ["photos/rue.jpg"],
              "cam": [x, y, hauteur], "cible": [x, y, hauteur], "notes": ["…"]}]}
```

Les photos sont embarquées dans la page. Une capture Street View reste soumise aux conditions de Google : la page
qui la contient est à garder pour un usage privé.
