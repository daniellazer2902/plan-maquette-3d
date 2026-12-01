"""Assemble les images d'un film en vidéo, ajoute le son si demandé, et fait une planche contact.

  python scripts/assembler.py video <dossier des images f_0001.png...> <sortie.mp4> [--son <slug>]
  python scripts/assembler.py planche <sortie.png> <image> <image> ...      (jusqu'à 10 images, 5 par ligne)
  python scripts/assembler.py planche-video <video.mp4> <sortie.png>        (10 images réparties dans la vidéo)

video : 30 images/s. Si le film a été rendu avec --step N, la cadence est divisée d'autant (aperçu saccadé, c'est
normal). --son (scènes orthogonales seulement) : bruitages générés en code sur chaque pièce qui se pose, d'après le
timeline.json du film ; sans clé ElevenLabs, pas de musique, seulement les bruitages et leur nappe.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

CONF = os.path.join(os.path.expanduser("~"), ".blueprint", "plan-maquette.json")


def ffmpeg():
    try:
        return json.load(open(CONF, encoding="utf-8")).get("ffmpeg") or "ffmpeg"
    except OSError:
        return "ffmpeg"


def video(frames, out, son=None):
    fs = sorted(glob.glob(os.path.join(frames, "f_*.png")))
    if not fs:
        sys.exit(f"aucune image f_*.png dans {frames}")
    nums = [int(re.findall(r"f_(\d+)", os.path.basename(f))[0]) for f in fs]
    step = min((b - a for a, b in zip(nums, nums[1:])), default=1) or 1
    tmp = tempfile.mkdtemp()
    for i, f in enumerate(fs, 1):
        shutil.copy(f, os.path.join(tmp, f"s_{i:04d}.png"))
    silent = out if not son else out.replace(".mp4", "_muet.mp4")
    subprocess.run([ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(30 / step), "-i", os.path.join(tmp, "s_%04d.png"),
                    "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", silent], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{len(fs)} images (une sur {step}) -> {silent}")
    if son:
        conf = json.load(open(CONF, encoding="utf-8"))
        house = os.path.join(conf["repo"], "houses", son)
        score = os.path.join(house, "score.py")
        if not os.path.exists(score) or not os.path.exists(os.path.join(house, "timeline.json")):
            sys.exit("pas de score.py ou de timeline.json pour cette scène : le son n'existe que pour les scènes orthogonales, après le rendu du film")
        if step != 1:
            print("note : le son est calé sur le film complet, il sera décalé sur un aperçu rendu avec --step")
        env = {k: v for k, v in os.environ.items() if k != "ELEVENLABS_API_KEY"}
        env["BLUEPRINT_OUT"] = os.path.dirname(os.path.abspath(out))
        subprocess.run([sys.executable, os.path.join(conf["repo"], "tools", "music.py"), "--film", os.path.abspath(silent), "--score", score,
                        "--out", os.path.abspath(out)], cwd=conf["repo"], env=env, check=True)
        print("avec son ->", out)


def planche(out, images):
    from PIL import Image
    ims = []
    for p in images[:10]:
        im = Image.open(p).convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        ims.append(Image.alpha_composite(bg, im).convert("RGB"))
    w = 400
    h = int(w * ims[0].height / ims[0].width)
    cols = min(5, len(ims))
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h), (255, 255, 255))
    for i, im in enumerate(ims):
        sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(out)
    print(out)


def planche_video(vid, out):
    ff = ffmpeg()
    probe = os.path.join(os.path.dirname(ff), "ffprobe" + (".exe" if ff.lower().endswith(".exe") else "")) if os.path.dirname(ff) else "ffprobe"
    dur = float(subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", vid], capture_output=True, text=True).stdout.strip() or 20)
    tmp = tempfile.mkdtemp()
    paths = []
    for i in range(10):
        p = os.path.join(tmp, f"c{i}.png")
        subprocess.run([ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{dur * (i + 0.5) / 10:.2f}", "-i", vid, "-frames:v", "1", p], check=True)
        paths.append(p)
    planche(out, paths)
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == "video":
        video(a[1], a[2], a[a.index("--son") + 1] if "--son" in a else None)
    elif len(a) >= 3 and a[0] == "planche":
        planche(a[1], a[2:])
    elif len(a) == 3 and a[0] == "planche-video":
        planche_video(a[1], a[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
