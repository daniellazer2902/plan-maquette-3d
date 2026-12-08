"""Serveur local de l'éditeur : sert la maquette automatique et enregistre les corrections.

    CHANTIER=<dossier> python moteur/vecto/serveur.py [port]   puis ouvrir http://127.0.0.1:8770/  (bouton « Éditer »)

« Enregistrer » envoie les corrections : elles sont écrites dans vecto/corrections_<niveau>.json, puis la maquette est
reconstruite (moteur/geom.py en relevé automatique, puis la page) et rechargée. La lecture automatique n'est pas relancée :
les graphes détectés restent tels quels, seules les corrections changent.
"""
import json
import os
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

MOTEUR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.environ.get("CHANTIER", os.getcwd()))
HERE = os.path.join(ROOT, "vecto")
PAGES = os.path.join(ROOT, "livrables", "plans_3d")


def reconstruit():
    env = dict(os.environ, RELEVE="auto", CHANTIER=ROOT)
    for cmd in ([os.path.join(MOTEUR, "geom.py")], [os.path.join(MOTEUR, "site", "build.py")]):
        r = subprocess.run([sys.executable] + cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            return r.stderr[-2000:]
    return None


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=PAGES, **k)

    def do_GET(self):
        if self.path in ("/", ""):
            self.path = "/index_auto.html"
        return super().do_GET()

    def do_POST(self):
        if self.path.rstrip("/") != "/corrections":
            self.send_error(404)
            return
        data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        for lv, c in data.items():
            if lv.isidentifier():
                json.dump(c, open(os.path.join(HERE, f"corrections_{lv}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        err = reconstruit()
        self.send_response(500 if err else 200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write((err or "ok").encode("utf-8"))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    print(f"éditeur : http://127.0.0.1:{port}/")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
