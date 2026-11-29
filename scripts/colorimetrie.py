# Colorimétrie réglée par la personne elle-même : ambiance chaude ou froide, saturation, lumière, contraste...
# Les couleurs des images FILMÉES (rush, B-roll) changent ; les graphismes, textes et couleurs de la charte, non.
# HyperFrames interdit les filtres CSS sur les vidéos : tout passe par ffmpeg, et l'aperçu de la page est calculé
# par le même ffmpeg, donc ce que la personne voit est exactement ce qu'elle aura.
#
#   python colorimetrie.py images <vidéo> <dossier> [--n 3]
#       extrait n images de la vidéo (à 20 %, 50 %, 80 %...) dans <dossier>, pour la page de réglage.
#   python colorimetrie.py page <dossier> [--depart <reglages.json>] [--port 8770] [--sans-navigateur]
#       ouvre la page de réglage (curseurs + ambiances toutes prêtes) sur ces images. À lancer en arrière-plan :
#       le script s'arrête tout seul quand la personne clique « Valider », écrit <dossier>/reglages-couleur.json et
#       affiche son contenu (Claude le lit dans la sortie de la commande).
#   python colorimetrie.py ambiance <nom> [<dossier>]
#       écrit les réglages d'une ambiance toute prête (naturel, chaud, froid, vif, doux, cine, noir-et-blanc)
#       dans <dossier>/reglages-couleur.json, sans page (quand la personne choisit dans la conversation).
#   python colorimetrie.py appliquer <reglages.json> <fichier> [<fichier> ...]
#       applique les réglages aux vidéos et images filmées du montage (assets). L'original est gardé dans
#       assets/originaux/ la première fois ; un nouveau réglage repart toujours de l'original.
#   python colorimetrie.py filtre <reglages.json>
#       affiche la chaîne de filtres ffmpeg correspondante.
#
# Réglages (de -100 à 100, 0 = normal ; vignettage de 0 à 100) :
#   lumiere, contraste, saturation, chaleur (froid < 0 < chaud), teinte (vert < 0 < magenta), vignettage.
import argparse, base64, hashlib, json, shutil, subprocess, sys, threading, time, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = Path(__file__).resolve().parent.parent / "couleur"
CLES = ["lumiere", "contraste", "saturation", "chaleur", "teinte", "vignettage"]
AMBIANCES = {
    "naturel":       {"nom": "Naturel", "explication": "les couleurs telles que filmées"},
    "chaud":         {"nom": "Chaud", "explication": "plus doré, accueillant, coucher de soleil", "chaleur": 35, "saturation": 8, "lumiere": 4},
    "froid":         {"nom": "Froid", "explication": "plus bleuté, moderne, sérieux, tech", "chaleur": -35, "saturation": -5, "contraste": 6},
    "vif":           {"nom": "Vif", "explication": "couleurs éclatantes, énergique, réseaux sociaux", "saturation": 30, "contraste": 12},
    "doux":          {"nom": "Doux", "explication": "lumineux et délicat, pastel, bien-être", "contraste": -18, "saturation": -12, "lumiere": 10, "chaleur": 8},
    "cine":          {"nom": "Ciné", "explication": "contrasté, un peu moins de couleur, bords assombris", "contraste": 22, "saturation": -15, "chaleur": 8, "vignettage": 45},
    "noir-et-blanc": {"nom": "Noir et blanc", "explication": "sans couleur, intemporel", "saturation": -100, "contraste": 15},
}
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
EXT_IMAGE = {".jpg", ".jpeg", ".png", ".webp"}


def reglages_de(d):
    return {k: max(-100, min(100, int(round(float(d.get(k, 0) or 0))))) for k in CLES} | \
           {"vignettage": max(0, min(100, int(round(float(d.get("vignettage", 0) or 0)))))}


def filtre(r):
    """Chaîne ffmpeg. Lumière par le gamma (blancs et noirs protégés), chaleur et teinte par la balance des couleurs."""
    r = reglages_de(r)
    w, t = r["chaleur"] / 100, r["teinte"] / 100
    f = []
    if w or t:
        f.append(f"colorbalance=rs={0.05 * w:.3f}:bs={-0.05 * w:.3f}:rm={0.10 * w:.3f}:gm={-0.08 * t:.3f}:bm={-0.10 * w:.3f}"
                 f":rh={0.05 * w:.3f}:bh={-0.05 * w:.3f}")
    if r["lumiere"] or r["contraste"] or r["saturation"]:
        f.append(f"eq=gamma={1 + r['lumiere'] * 0.005:.3f}:contrast={1 + r['contraste'] * 0.004:.3f}"
                 f":saturation={max(0.0, 1 + r['saturation'] * 0.01):.3f}")
    if r["vignettage"]:
        f.append(f"vignette=angle={0.15 + r['vignettage'] * 0.0065:.3f}")
    return ",".join(f) or "null"


def ffmpeg(*a):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *a], capture_output=True)


def duree(v):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def cmd_images(a):
    d = Path(a.dossier); d.mkdir(parents=True, exist_ok=True)
    total = duree(a.video)
    for k in range(a.n):
        t = total * (0.2 + 0.6 * k / max(1, a.n - 1)) if a.n > 1 else total / 2
        sortie = d / f"image-{k + 1}.jpg"
        ffmpeg("-ss", f"{t:.2f}", "-i", a.video, "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "2", str(sortie))
        print(sortie if sortie.exists() else f"Échec de l'extraction à {t:.1f} s")


def cmd_ambiance(a):
    if a.nom not in AMBIANCES:
        sys.exit("Ambiances : " + ", ".join(AMBIANCES))
    amb = AMBIANCES[a.nom]
    r = {"ambiance": a.nom, "nom": amb["nom"], **reglages_de(amb), "date": time.strftime("%Y-%m-%d")}
    r["filtre_ffmpeg"] = filtre(r)
    d = Path(a.dossier); d.mkdir(parents=True, exist_ok=True)
    (d / "reglages-couleur.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False, indent=2))


def cmd_filtre(a):
    print(filtre(json.loads(Path(a.reglages).read_text(encoding="utf-8"))))


def cmd_appliquer(a):
    r = json.loads(Path(a.reglages).read_text(encoding="utf-8"))
    f = filtre(r)
    for fichier in map(Path, a.fichiers):
        ext = fichier.suffix.lower()
        if ext not in EXT_VIDEO | EXT_IMAGE:
            print("ignoré (ni vidéo ni image) :", fichier); continue
        orig = fichier.parent / "originaux" / fichier.name
        if not orig.exists():
            if not fichier.exists():
                print("introuvable :", fichier); continue
            orig.parent.mkdir(exist_ok=True)
            shutil.move(str(fichier), str(orig))
        if f == "null":
            shutil.copy(orig, fichier); print("naturel (original remis) :", fichier.name); continue
        tmp = fichier.with_name(fichier.stem + ".couleur-tmp" + fichier.suffix)
        if ext in EXT_VIDEO:
            res = ffmpeg("-i", str(orig), "-vf", f, "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-crf", "16",
                         "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp))
        else:
            res = ffmpeg("-i", str(orig), "-vf", f, "-q:v", "2", str(tmp))
        if res.returncode or not tmp.exists():
            print("ÉCHEC sur", fichier.name, ":", res.stderr.decode("utf-8", "ignore")[-300:])
            if not fichier.exists():
                shutil.copy(orig, fichier)
            continue
        tmp.replace(fichier)
        print("couleurs appliquées :", fichier.name)
    print("Filtre :", f)


def cmd_page(a):
    dossier = Path(a.dossier).resolve()
    images = sorted(dossier.glob("image-*.jpg"))
    if not images:
        sys.exit(f"Aucune image dans {dossier} : lance d'abord « colorimetrie.py images <vidéo> {dossier} ».")
    depart = reglages_de(json.loads(Path(a.depart).read_text(encoding="utf-8"))) if a.depart and Path(a.depart).exists() else reglages_de({})
    cache = dossier / ".apercus"; cache.mkdir(exist_ok=True)

    class Page(SimpleHTTPRequestHandler):
        def __init__(self, *x, **k):
            super().__init__(*x, directory=str(PAGE), **k)

        def log_message(self, *x):
            pass

        def envoyer(self, corps, type_):
            self.send_response(200); self.send_header("content-type", type_); self.send_header("cache-control", "no-store")
            self.end_headers(); self.wfile.write(corps)

        def do_GET(self):
            chemin, _, q = self.path.partition("?")
            if chemin == "/etat.json":
                self.envoyer(json.dumps({"images": len(images), "depart": depart, "ambiances": AMBIANCES},
                                        ensure_ascii=False).encode("utf-8"), "application/json"); return
            if chemin.startswith("/image/"):
                k = int(chemin.split("/")[2]) - 1
                self.envoyer(images[k].read_bytes(), "image/jpeg"); return
            if chemin.startswith("/apercu/"):  # /apercu/<k>?r=<réglages en base64>
                k = int(chemin.split("/")[2]) - 1
                r = json.loads(base64.urlsafe_b64decode(q.split("r=", 1)[1] + "==").decode("utf-8"))
                f = filtre(r)
                sortie = cache / f"{k}-{hashlib.md5(f.encode()).hexdigest()[:12]}.jpg"
                if not sortie.exists():
                    ffmpeg("-i", str(images[k]), "-vf", f, "-q:v", "3", str(sortie))
                self.envoyer(sortie.read_bytes() if sortie.exists() else images[k].read_bytes(), "image/jpeg"); return
            super().do_GET()

        def do_POST(self):
            if self.path != "/valider":
                self.send_error(404); return
            data = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))).decode("utf-8", "replace"))
            r = {"ambiance": data.get("ambiance", "perso"), "nom": data.get("nom", "Réglage personnel"),
                 **reglages_de(data), "date": time.strftime("%Y-%m-%d")}
            r["filtre_ffmpeg"] = filtre(r)
            f = dossier / "reglages-couleur.json"
            f.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
            self.envoyer(b'{"ok": true}', "application/json")
            print("COLORIMETRIE VALIDEE :", f, flush=True)
            print(json.dumps(r, ensure_ascii=False, indent=2), flush=True)
            shutil.rmtree(cache, ignore_errors=True)
            threading.Thread(target=serveur.shutdown, daemon=True).start()

    port = a.port
    for _ in range(10):
        try:
            serveur = ThreadingHTTPServer(("127.0.0.1", port), Page); break
        except OSError:
            port += 1
    else:
        sys.exit("Aucun port libre.")
    url = f"http://localhost:{port}/"
    print("Page de colorimétrie ouverte :", url, flush=True)
    if not a.sans_navigateur:
        webbrowser.open(url)
    serveur.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("images"); p.add_argument("video"); p.add_argument("dossier"); p.add_argument("--n", type=int, default=3)
    p = sp.add_parser("page"); p.add_argument("dossier"); p.add_argument("--depart"); p.add_argument("--port", type=int, default=8770)
    p.add_argument("--sans-navigateur", action="store_true")
    p = sp.add_parser("ambiance"); p.add_argument("nom"); p.add_argument("dossier", nargs="?", default=".")
    p = sp.add_parser("appliquer"); p.add_argument("reglages"); p.add_argument("fichiers", nargs="+")
    p = sp.add_parser("filtre"); p.add_argument("reglages")
    a = ap.parse_args()
    {"images": cmd_images, "page": cmd_page, "ambiance": cmd_ambiance, "appliquer": cmd_appliquer, "filtre": cmd_filtre}[a.cmd](a)
