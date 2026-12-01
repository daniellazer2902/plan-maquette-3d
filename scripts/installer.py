"""Prépare le moteur de rendu : Blueprint (MIT, Nyxera0x/blueprint) à une version figée, Blender, ffmpeg, Pillow.

  python scripts/installer.py                 vérifie tout, clone Blueprint si besoin, applique les correctifs
  python scripts/installer.py --assets        télécharge aussi les matériaux et meubles CC0 (Poly Haven, environ 160 Mo)
  python scripts/installer.py --demo          en plus : les assets de la maison à patio de Blueprint (environ 2 Go)
  python scripts/installer.py --blender CHEMIN   indique le Blender à utiliser s'il n'est pas trouvé tout seul

Écrit ~/.blueprint/plan-maquette.json (chemins de Blender et du dépôt), lu par rendu.py.
"""
import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

REPO_URL = "https://github.com/Nyxera0x/blueprint.git"
PIN = "2d3463e42de902bef64157fdfb0dc1d09790b740"
HOME = os.path.join(os.path.expanduser("~"), ".blueprint")
REPO = os.path.join(HOME, "repo")
CONF = os.path.join(HOME, "plan-maquette.json")


def say(ok, what, detail=""):
    print(f"[{'OK' if ok else '!!'}] {what}" + (f" : {detail}" if detail else ""), flush=True)


def find_blender(hint=None):
    cands = [hint, os.environ.get("BLENDER"), shutil.which("blender")]
    sysname = platform.system()
    if sysname == "Windows":
        for root in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            cands += sorted(glob.glob(os.path.join(root, "Blender Foundation", "Blender*", "blender.exe")), reverse=True)
            cands += sorted(glob.glob(os.path.join(root, "blender-*", "blender.exe")), reverse=True)
    elif sysname == "Darwin":
        cands.append("/Applications/Blender.app/Contents/MacOS/Blender")
    else:
        cands += sorted(glob.glob(os.path.expanduser("~/blender-*/blender")), reverse=True)
    for c in cands:
        if c and os.path.isfile(c):
            try:
                v = subprocess.run([c, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=120).stdout
            except Exception:
                continue
            line = next((l for l in v.splitlines() if l.startswith("Blender")), "")
            parts = line.split()
            try:
                major, minor = map(int, parts[1].split(".")[:2])
            except (IndexError, ValueError):
                continue
            if (major, minor) >= (4, 2):
                return c, line
    return None, None


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True)


def patch_file(path, old, new, label):
    s = open(path, encoding="utf-8").read()
    if new in s:
        return say(True, f"correctif déjà appliqué ({label})")
    if old not in s:
        return say(False, f"correctif impossible ({label})", "le texte attendu n'est plus là, vérifier à la main")
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    say(True, f"correctif appliqué ({label})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blender")
    ap.add_argument("--assets", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    os.makedirs(HOME, exist_ok=True)
    ok = True

    if not shutil.which("git"):
        say(False, "git", "à installer (https://git-scm.com)")
        sys.exit(1)
    if not os.path.isdir(os.path.join(REPO, ".git")):
        r = git("clone", REPO_URL, REPO)
        say(r.returncode == 0, "clone de Blueprint", r.stderr.strip()[-200:])
    head = git("rev-parse", "HEAD", cwd=REPO).stdout.strip()
    if head != PIN:
        git("fetch", "origin", cwd=REPO)
        r = git("checkout", "--quiet", PIN, cwd=REPO)
        say(r.returncode == 0, "Blueprint à la version figée", PIN[:7] if r.returncode == 0 else r.stderr.strip()[-200:])
    else:
        say(True, "Blueprint à la version figée", PIN[:7])

    # défauts de Blueprint rencontrés au premier essai
    patch_file(os.path.join(REPO, "houses", "courtyard", "fetch_assets.py"),
               '"stone_01", "fern_02"', '"stone_01", "grass_medium_01", "fern_02"',
               "herbe manquante de la maison à patio")
    patch_file(os.path.join(REPO, "houses", "apartment", "fetch_assets.py"),
               "\nmeta = {}\n", '\nmeta = json.load(open(os.path.join(ROOT, "assets.json"))) if os.path.exists(os.path.join(ROOT, "assets.json")) else {}\n',
               "l'index des matériaux est complété, plus écrasé")

    blender, ver = find_blender(a.blender)
    say(bool(blender), "Blender 4.2 ou plus", ver or "introuvable : télécharger la version portable (zip) sur https://www.blender.org/download/lts/ puis relancer avec --blender <chemin de blender.exe>")
    ok &= bool(blender)
    ff = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    say(bool(ff), "ffmpeg", ff or "à installer (Windows : winget install Gyan.FFmpeg ; Mac : brew install ffmpeg)")
    ok &= bool(ff)
    try:
        import PIL  # noqa: F401
        import numpy  # noqa: F401
        say(True, "Pillow et numpy")
    except ImportError:
        say(False, "Pillow et numpy", f"{sys.executable} -m pip install pillow numpy")
        ok = False
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True, timeout=20).stdout.strip()
        say(bool(out), "carte graphique NVIDIA", out or "non détectée : le rendu marchera sur CPU, en beaucoup plus lent")
    except Exception:
        say(False, "carte graphique NVIDIA", "non détectée : le rendu marchera sur CPU, en beaucoup plus lent")

    json.dump({"blender": blender, "repo": REPO, "ffmpeg": ff}, open(CONF, "w", encoding="utf-8"), indent=1)

    if (a.assets or a.demo) and ok:
        for house in ("apartment",) + (("courtyard",) if a.demo else ()):
            print(f"matériaux et modèles CC0 pour {house} (Poly Haven)...", flush=True)
            r = subprocess.run([sys.executable, os.path.join(REPO, "houses", house, "fetch_assets.py")], cwd=REPO)
            say(r.returncode == 0, f"assets {house}")
    print("prêt" if ok else "il reste des prérequis à installer (voir les lignes !!)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
