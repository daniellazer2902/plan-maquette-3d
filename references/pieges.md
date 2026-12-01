# Pièges déjà rencontrés

| Symptôme | Cause | Remède |
|---|---|---|
| `KeyError: 'grass_medium_01'` en rendant la maison à patio de Blueprint | le script d'assets de cet exemple oublie un modèle | `installer.py` l'ajoute ; relancer `installer.py --demo` |
| `KeyError` sur un matériau déjà téléchargé | le script d'assets de l'appartement réécrivait l'index au lieu de le compléter | `installer.py` corrige ce script ; relancer `installer.py --assets` pour reconstruire l'index |
| Rendu enregistré dans `C:\out\…` au lieu du projet | `BLUEPRINT_OUT` relatif, interprété par Blender depuis la racine | passer par `rendu.py`, qui donne un chemin absolu |
| `Got unexpected extra argument` sous PowerShell | PowerShell 5.1 supprime les arguments vides (`""`) passés à un programme | passer par `rendu.py` (ou bash) |
| `UnicodeDecodeError` à la lecture d'un JSON dans Blender | JSON écrit sans encodage explicite sous Windows (cp1252) | toujours `open(..., "w", encoding="utf-8")` dans `releve.py` |
| Blender plante (`EXCEPTION_ACCESS_VIOLATION`) en préparant le film | on modifie des objets en parcourant `collection.all_objects` | parcourir une copie : `for o in list(coll.all_objects)` |
| Accents illisibles dans la console | sortie Windows en cp1252 | les scripts forcent l'UTF-8 ; pour les siens, `sys.stdout.reconfigure(encoding="utf-8")` |
| Image noire ou très sombre à l'arrivée de la caméra | la caméra se pose dans un espace sans lumière (le plafond coupe le ciel) | ajouter des `lights` (voie libre) ou des `spots` (voie orthogonale) autour du point d'atterrissage |
| Couloir ou pièce « brûlés » | trop de lumière artificielle et exposition intérieure trop forte | baisser `spots`/`lights` ; en voie libre, l'exposition intérieure est à +0,2 |
| La caméra traverse un meuble pendant la marche | point de `marche` trop proche | 0,5 m de marge ; vérifier la ligne rose sur `controle.png` |
| Manque de mémoire graphique pendant le film | flou de mouvement sur des milliers de pièces et des arbres scannés très lourds | réduire la résolution, `--samples` plus bas, ou rendre en deux fois (`--from`, `--to` dans les scripts de Blueprint) |
| Le film semble saccadé | aperçu rendu avec `--step 3` : une image sur trois | normal ; le film complet (sans `--step`) est fluide à 30 images/s |
| Film relancé : tout est recalculé, ou aperçu et film mélangés | le film de Blueprint réécrit toutes les images par défaut, dans un dossier unique | `scene_ortho.py` active la reprise ; `rendu.py film` écrit dans un dossier par réglage (résolution, échantillons, pas) |
| Après une correction du relevé, le film garde d'anciennes images | la reprise saute les images déjà présentes | vider le dossier du film (`film_<res>_<samples>…`) avant de relancer |
| Fenêtre de cuisine masquée par la crédence ou les meubles hauts | linéaire adossé au mur de la fenêtre | `uppers` qui s'arrête avant la fenêtre ; la crédence est découpée sous les fenêtres |
| `estimer` annonce une durée trop courte | les images du début (construction) sont plus légères que celles de l'intérieur | la commande donne une fourchette ; prendre le haut |

## Durées mesurées (RTX 4060 portable, 8 Go)

| Rendu | Durée |
|---|---|
| Maison de 140 m² (350 objets), image fixe 960x540, 32 échantillons | 3 s par vue, plus 6 s de construction |
| Même maison, film 738 images en 1280x720, 32 échantillons | 54 min |
| Plateau de bureaux de 1 000 m² (900 pièces), film 660 images en 1280x720 | 58 min |
| Exemple de Blueprint (maison à patio, 2 800 pièces), aperçu 240 images en 480x270, 6 échantillons | 17 min |

Sur CPU seul, compter 10 à 30 fois plus. Toujours lancer `rendu.py ... estimer` avant le film complet, et annoncer la
durée.
