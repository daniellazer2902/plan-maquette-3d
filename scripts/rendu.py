"""Lance Blender sur une scène du dépôt, sans passer par le shell (chemins avec espaces, arguments vides).

  python scripts/rendu.py <slug> images  <dossier de sortie> [vues ...] [--samples 32] [--res 960x540]
  python scripts/rendu.py <slug> moments <dossier de sortie> 0,3,6,10,13,16,19,23 [--samples 16] [--res 640x360]
  python scripts/rendu.py <slug> estimer <dossier de sortie> [--samples 32] [--res 1280x720]
  python scripts/rendu.py <slug> film    <dossier de sortie> [--samples 32] [--res 1280x720] [--step 3] [--from 0 --to 12]

images  : vues fixes (orthogonal : maquette, interieur, interieur_b ; libre : aerial, corridor)
moments : images du film à ces secondes, dans <sortie>/<slug>/film/, pour vérifier caméra et construction
estimer : rend 10 vraies images du film (dans <sortie>/<slug>/estimation/) et annonce la durée totale probable
film    : toutes les images, dans un dossier propre aux réglages (<sortie>/<slug>/film_<res>_<samples>[_step<N>]/),
          affiché à la fin : c'est lui qu'on passe à assembler.py. Relancé avec les mêmes réglages, il reprend là
          où il s'était arrêté ; un aperçu et un film complet ne se mélangent jamais.

Les vues fixes arrivent dans <dossier de sortie>/<slug>/ ; le journal de Blender dans <dossier de sortie>/<slug>_<mode>.log.
"""
import json
import os
import shutil
import subprocess
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

CONF = os.path.join(os.path.expanduser("~"), ".blueprint", "plan-maquette.json")


def main():
    if len(sys.argv) < 4 or sys.argv[2] not in ("images", "moments", "estimer", "film"):
        sys.exit(__doc__)
    slug, mode, out = sys.argv[1], sys.argv[2], os.path.abspath(sys.argv[3])
    rest = sys.argv[4:]
    conf = json.load(open(CONF, encoding="utf-8"))
    house = os.path.join(conf["repo"], "houses", slug)
    libre = os.path.exists(os.path.join(house, "scene.py"))
    if not os.path.isdir(house):
        sys.exit(f"pas de scène {slug} dans {conf['repo']}\\houses : lancer scene_ortho.py ou libre.py scene d'abord")

    def opt(name, default):
        return rest[rest.index(name) + 1] if name in rest else default

    samples = opt("--samples", "16" if mode == "moments" else "32")
    res = opt("--res", {"images": "960x540", "moments": "640x360"}.get(mode, "1280x720"))
    args = ["--samples", samples, "--res", res]
    if mode == "images":
        views = [a for a in rest if not a.startswith("--") and a not in (samples, res)]
        script = "scene.py" if libre else "build.py"
        args = (views or (["aerial", "corridor"] if libre else ["maquette", "interieur", "interieur_b"])) + args
    else:
        script = "scene.py" if libre else "film.py"
        if libre:
            args = ["--film"] + args
        if mode == "moments":
            args += ["--stills", rest[0] if rest and not rest[0].startswith("--") else "0,3,6,10,13,16,19,23"]
        elif mode == "estimer":
            film_dir = os.path.join(out, slug, "estimation")
            shutil.rmtree(film_dir, ignore_errors=True)
            args += ["--from", "9", "--to", "9.33", "--out", film_dir]
        else:
            for k_ in ("--step", "--from", "--to"):
                if k_ in rest:
                    args += [k_, opt(k_, "")]
            film_dir = os.path.join(out, slug, f"film_{res}_{samples}" + (f"_step{opt('--step', '1')}" if opt("--step", "1") != "1" else ""))
            args += ["--out", film_dir]
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, BLUEPRINT_OUT=out)
    log = os.path.join(out, f"{slug}_{mode}.log")
    cmd = [conf["blender"], "-b", "--factory-startup", "-P", os.path.join(house, script), "--"] + args
    t0 = time.time()
    with open(log, "w", encoding="utf-8", errors="replace") as fh:
        r = subprocess.run(cmd, cwd=conf["repo"], env=env, stdout=fh, stderr=subprocess.STDOUT)
    dt = time.time() - t0
    text = open(log, encoding="utf-8", errors="replace").read()
    if "Traceback" in text or "EXCEPTION_ACCESS_VIOLATION" in text or r.returncode not in (0, None):
        i = text.find("Traceback")
        print(text[i:i + 2500] if i >= 0 else text[-2500:])
        sys.exit(f"échec du rendu (journal : {log})")
    keep = [l for l in text.splitlines() if any(w in l for w in ("built in", "rendered", "Saved", "walk", "inside", "film set up", "landings", "stills in"))]
    print("\n".join(keep[-14:]))
    print(f"{mode} terminé en {dt:.0f} s -> {os.path.join(out, slug)}")
    if mode == "estimer":
        stamps = []
        for l in text.splitlines():
            if "Saved:" in l and l[:2].isdigit():
                parts = l.split()[0].split(":")
                stamps.append(sum(float(v) * 60 ** k for k, v in enumerate(reversed(parts))))
        if len(stamps) < 2:
            sys.exit("estimation impossible : moins de deux images rendues, voir le journal " + log)
        per = (stamps[-1] - stamps[0]) / (len(stamps) - 1)
        n = 661 if libre else 739
        print(f"environ {per:.1f} s par image ({res}, {samples} échantillons) mesurées en début de construction ; les images "
              f"d'intérieur coûtent souvent plus. Film complet ({n} images) : entre {per * n / 60:.0f} et {per * n * 1.8 / 60:.0f} min. "
              f"Aperçu en une image sur 3 : entre {per * n / 180:.0f} et {per * n * 1.8 / 180:.0f} min")
    if mode == "film":
        print("images du film :", film_dir)


if __name__ == "__main__":
    main()
