# Emballer un style mûr en un seul fichier zip, et l'installer chez une autre personne (un client).
#
#   python style_pack.py emballer <profil> <style> [--sortie <dossier>] [--createur "<nom>"] [--tout-garder]
#       chez le monteur : rassemble tout ce qui fait le style (description, acquis, choix visuels, références
#       analysées et images clés, charte, sons aimés, consignes de montage, portrait du goût) dans
#       <atelier>/styles-emballes/style-<style>-<date>.zip, avec une fiche cutora-style.json (version, créateur,
#       nombre de vidéos validées). Ce qui ne concerne que l'ordinateur du monteur (projets, rushs, B-roll lourds,
#       morceaux déjà utilisés) ne part pas.
#       Nettoyage automatique, sans question : le journal des retours (historique avec ses clients) ne part pas,
#       ce qui en a été appris est déjà dans les acquis ; les liens privés (Frame.io, Drive, Dropbox, WeTransfer...)
#       sont remplacés par « (lien privé retiré) ». --tout-garder : rien n'est retiré (style livré à la personne
#       même pour qui il a été construit).
#   python style_pack.py installer <fichier.zip ou dossier> [--profil <nom>] [--remplacer]
#       chez le client : installe le style comme le sien, dans <atelier>/profils/<profil>/styles/<style>/, adapte les
#       chemins à son ordinateur, le rend actif dans ~/cutora-studio.json et saute les étapes 2 et 3 du parcours
#       (choix et création du style) : le client passe directement au dépôt de ses rushs.
#       Si ce style existe déjà chez lui (nouvelle version), l'ancien est gardé à côté et ses propres acquis
#       sont reportés automatiquement dans la nouvelle version.
#   python style_pack.py voir <fichier.zip ou dossier>
#       dit ce que contient un style emballé, sans rien installer.
# Le style peut arriver sous plusieurs formes (Drive, WeTransfer, mail) : le zip lui-même, le zip décompressé en
# dossier, un zip qui contient un dossier, ou un zip qui contient le zip. Tous sont acceptés.
# Option commune : --conf <fichier> pour un autre fichier de réglages que ~/cutora-studio.json (tests).
import io, json, re, shutil, sys, time, zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
LOURD = 40 * 1024 * 1024          # un fichier de plus de 40 Mo ne voyage pas (rushs, vidéos de référence)
MEDIAS_LOURDS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wav", ".aiff"}
PERSONNE = ["acquis.md", "gouts.md", "consignes.md", "journal.md"]
PRIVE = ["journal.md"]  # retiré par défaut : historique de travail avec des clients nommés
HOTES_PRIVES = ("frame.io", "f.io/", "drive.google", "docs.google", "dropbox", "wetransfer", "we.tl", "onedrive",
                "1drv.ms", "sharepoint", "icloud.com", "mega.nz", "box.com", "loom.com", "swisstransfer", "smash")
URL = re.compile(r"https?://[^\s)\]\"'<>|]+")
DOSSIERS_PERSONNE = ["charte", "sons"]


def arg(nom, defaut=None):
    return sys.argv[sys.argv.index(nom) + 1] if nom in sys.argv else defaut


def conf_fichier():
    return Path(arg("--conf", str(Path.home() / "cutora-studio.json")))


def lire_conf():
    f = conf_fichier()
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8-sig"))
    return {"atelier": str(Path.home() / "Documents" / "Cutora-Studio").replace("\\", "/"), "profil_actif": "",
            "machine": "normale", "langue": "fr", "installe_le": time.strftime("%Y-%m-%d"), "profils": {}}


def ecrire_conf(c):
    conf_fichier().write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")


def slug(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "style"


def garde(f):
    """Ce qui voyage : les textes, réglages et images ; pas les vidéos ni les sons longs, ni les gros fichiers."""
    if f.name.startswith(".") or f.name == "musiques-utilisees.json":
        return False
    if f.suffix.lower() in MEDIAS_LOURDS and f.parent.name != "sons":
        return False
    return f.stat().st_size <= LOURD


def sans_liens_prives(texte):
    """Remplace les liens de partage privés (vidéos de clients, dossiers partagés) ; garde les liens publics."""
    n = 0

    def remplacer(m):
        nonlocal n
        if any(h in m.group(0).lower() for h in HOTES_PRIVES):
            n += 1
            return "(lien privé retiré)"
        return m.group(0)
    return URL.sub(remplacer, texte), n


def lire_paquet(chemin):
    """Renvoie {nom: contenu} d'un style emballé, quelle que soit la forme reçue (zip, dossier, zip dans un zip)."""
    p = Path(chemin)
    if p.is_dir():
        fiches = sorted(p.rglob("cutora-style.json"), key=lambda f: len(f.parts))
        if fiches:
            r = fiches[0].parent
            return {f.relative_to(r).as_posix(): f.read_bytes() for f in r.rglob("*") if f.is_file()}
        zips = sorted(p.rglob("*.zip"), key=lambda f: f.stat().st_mtime)
        if zips:
            return lire_paquet(zips[-1])
        sys.exit(f"Aucun style Cutora Studio dans ce dossier (fiche cutora-style.json absente) : {p}")
    if not p.exists():
        sys.exit(f"Fichier introuvable : {p}")
    return lire_zip(zipfile.ZipFile(p), p.name)


def lire_zip(z, nom):
    with z:
        noms = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
        fiches = sorted((n for n in noms if n == "cutora-style.json" or n.endswith("/cutora-style.json")), key=len)
        if fiches:
            prefixe = fiches[0][:-len("cutora-style.json")]
            return {n[len(prefixe):]: z.read(n) for n in noms if n.startswith(prefixe)}
        internes = [n for n in noms if n.lower().endswith(".zip")]
        if internes:  # Drive ou WeTransfer ont remis le zip dans un autre zip
            return lire_zip(zipfile.ZipFile(io.BytesIO(z.read(internes[0]))), internes[0])
    sys.exit(f"Ce fichier n'est pas un style Cutora Studio (fiche cutora-style.json absente) : {nom}")


def version_skill():
    try:
        import subprocess
        return subprocess.run(["git", "-C", str(SKILL), "log", "-1", "--format=%h %cs"], capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def emballer():
    profil, style = sys.argv[2], sys.argv[3]
    c = lire_conf()
    atelier = Path(c["atelier"])
    dp = atelier / "profils" / profil
    ds = dp / "styles" / style
    if not ds.exists():
        dispo = [p.name for p in (dp / "styles").glob("*") if p.is_dir()] if (dp / "styles").exists() else []
        sys.exit(f"Style introuvable : {ds}\nStyles de {profil} : {', '.join(dispo) or 'aucun'}")
    sortie = Path(arg("--sortie", str(atelier / "styles-emballes")))
    sortie.mkdir(parents=True, exist_ok=True)
    zf = sortie / f"style-{slug(style)}-{time.strftime('%Y-%m-%d')}.zip"
    infos = c.get("profils", {}).get(profil, {})
    fiche = {
        "format": "cutora-style", "version_format": 1,
        "style": style, "profil_origine": profil,
        "createur": arg("--createur", "Équipe Cutora"),
        "emballe_le": time.strftime("%Y-%m-%d %H:%M"),
        "videos_validees": infos.get("videos_validees", 0),
        "autonomie": infos.get("autonomie", 1),
        "atelier_origine": str(atelier).replace("\\", "/"),
        "version_skill": version_skill(),
    }
    tout = "--tout-garder" in sys.argv
    gardes, laisses, liens, retires = 0, [], 0, []

    def ajouter(z, f, nom):
        nonlocal gardes, liens
        if not tout and f.suffix.lower() in (".md", ".json", ".txt", ".html"):
            texte, n = sans_liens_prives(f.read_text(encoding="utf-8", errors="replace"))
            liens += n
            z.writestr(nom, texte)
        else:
            z.write(f, nom)
        gardes += 1

    with zipfile.ZipFile(zf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("cutora-style.json", json.dumps(fiche, ensure_ascii=False, indent=2))
        for f in sorted(ds.rglob("*")):
            if f.is_file():
                if garde(f):
                    ajouter(z, f, "style/" + f.relative_to(ds).as_posix())
                else:
                    laisses.append(f.relative_to(dp).as_posix())
        for n in PERSONNE:
            if (dp / n).exists():
                if n in PRIVE and not tout:
                    retires.append(n)
                    continue
                ajouter(z, dp / n, "personne/" + n)
        for d in DOSSIERS_PERSONNE:
            for f in sorted((dp / d).rglob("*")) if (dp / d).exists() else []:
                if f.is_file():
                    if garde(f):
                        ajouter(z, f, f"personne/{d}/" + f.relative_to(dp / d).as_posix())
                    else:
                        laisses.append(f.relative_to(dp).as_posix())
    print(f"Style « {style} » emballé : {zf}")
    print(f"{gardes} fichiers, {zf.stat().st_size / 1e6:.1f} Mo, {fiche['videos_validees']} vidéos validées.")
    if laisses:
        print(f"Laissés de côté (trop lourds ou propres à cet ordinateur) : {len(laisses)}, par exemple : {', '.join(laisses[:5])}")
    if not tout:
        print(f"Nettoyage automatique : {liens} lien(s) privé(s) retiré(s)"
              + (", journal des retours non emballé (ce qui en a été appris est dans les acquis)." if retires else "."))


def voir():
    paquet = lire_paquet(sys.argv[2])
    fiche = json.loads(paquet["cutora-style.json"])
    noms = list(paquet)
    print(json.dumps(fiche, ensure_ascii=False, indent=2))
    print(f"{len(noms)} fichiers, dont : {', '.join(n for n in noms if n.count('/') <= 1)[:600]}")


def fusionner(dest, contenu, titre):
    """Le client a déjà ce fichier : on ajoute le contenu du style à la suite, sans rien effacer."""
    ancien = dest.read_text(encoding="utf-8") if dest.exists() else ""
    if contenu.strip() in ancien:
        return
    dest.write_text((ancien.rstrip() + f"\n\n## {titre}\n\n" + contenu.strip() + "\n") if ancien.strip() else contenu, encoding="utf-8")


def installer():
    zf = Path(sys.argv[2]).resolve()
    paquet = lire_paquet(zf)
    c = lire_conf()
    atelier = Path(c["atelier"])
    for d in ("profils", "projets", "a-monter", "_sons", "_musiques"):
        (atelier / d).mkdir(parents=True, exist_ok=True)
    if True:  # même bloc qu'avant, le paquet est déjà lu
        fiche = json.loads(paquet["cutora-style.json"])
        profil = arg("--profil") or c.get("profil_actif") or "moi"
        style = fiche["style"]
        dp = atelier / "profils" / profil
        ds = dp / "styles" / style
        ancien_acquis = ""
        sauvegarde = None
        if ds.exists():  # nouvelle version d'un style déjà installé : on garde l'ancien à côté
            ancien_acquis = (ds / "acquis.md").read_text(encoding="utf-8") if (ds / "acquis.md").exists() else ""
            sauvegarde = dp / "anciennes-versions" / f"{style}-avant-{time.strftime('%Y-%m-%d-%H%M')}"
            sauvegarde.parent.mkdir(parents=True, exist_ok=True)  # hors de styles/ : ce n'est pas un style de plus
            shutil.move(str(ds), str(sauvegarde))
        ds.mkdir(parents=True, exist_ok=True)
        ancien_chemin = fiche.get("atelier_origine", "")
        nouveau_chemin = str(atelier).replace("\\", "/")
        ancien_profil, nouveau_profil = f"/profils/{fiche.get('profil_origine', '')}/", f"/profils/{profil}/"
        for n, data in paquet.items():
            if n == "cutora-style.json":
                continue
            if n.endswith((".md", ".json", ".txt")) and ancien_chemin:  # chemins de l'ordinateur du monteur
                data = data.decode("utf-8").replace(ancien_chemin, nouveau_chemin) \
                    .replace(ancien_chemin.replace("/", "\\"), nouveau_chemin)
                data = data.replace(nouveau_chemin + ancien_profil, nouveau_chemin + nouveau_profil).encode("utf-8")
            if n.startswith("style/"):
                dest = ds / n[len("style/"):]
            elif n.startswith("personne/") and n.count("/") == 1:  # acquis, goûts, consignes, journal
                dest = dp / n[len("personne/"):]
                if dest.exists() and dest.read_text(encoding="utf-8").strip():
                    fusionner(dest, data.decode("utf-8"), f"Repris du style « {style} » ({fiche.get('createur', '')}, {fiche.get('emballe_le', '')[:10]})")
                    continue
            elif n.startswith("personne/"):
                dest = dp / n[len("personne/"):]
                if dest.exists():
                    continue  # jamais écraser un fichier de charte ou un son du client
            else:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    for n in ("style.md", "acquis.md", "gouts.md", "consignes.md", "journal.md"):  # fichiers manquants : modèles vides
        cible = (ds if n in ("style.md", "acquis.md") else dp) / n
        if not cible.exists() and (SKILL / "profil-modele" / n).exists():
            shutil.copy(SKILL / "profil-modele" / n, cible)
    (ds / "provenance.json").write_text(json.dumps({**fiche, "installe_le": time.strftime("%Y-%m-%d %H:%M"),
                                                    "fichier": zf.name}, ensure_ascii=False, indent=2), encoding="utf-8")
    p = c.setdefault("profils", {}).setdefault(profil, {"etape": 1, "autonomie": 1, "videos_validees": 0})
    p["etape"] = max(p.get("etape", 1), 4)  # choix et création du style : déjà faits par le créateur du style
    p["autonomie"] = max(p.get("autonomie", 1), min(int(fiche.get("autonomie", 1)), 2))
    p["style_actif"] = style
    p.setdefault("styles_fournis", {})[style] = {"de": fiche.get("createur"), "version": fiche.get("emballe_le"),
                                                  "videos_validees_chez_le_createur": fiche.get("videos_validees", 0)}
    c["profil_actif"] = profil
    ecrire_conf(c)
    print(f"Style « {style} » installé pour « {profil} » : {ds}")
    print(f"Créé par {fiche.get('createur')} le {fiche.get('emballe_le', '')[:10]}, affiné sur {fiche.get('videos_validees', 0)} vidéos.")
    print("Parcours : étapes 2 et 3 (choix et création du style) passées. Prochaine étape : déposer ses rushs.")
    if sauvegarde:
        print(f"Ancienne version gardée : {sauvegarde}")
        propres = [l for l in ancien_acquis.splitlines() if l.startswith("|") and l not in (ds / "acquis.md").read_text(encoding="utf-8")]
        propres = [l for l in propres if not re.match(r"^\|\s*#|^\|[-\s|]+\|$|^\|\s*\|", l)]
        if propres:  # ses propres retouches ne sont jamais perdues : reportées à la suite
            fusionner(ds / "acquis.md", "\n".join(["| # | Règle | Né de | Vérification |", "|---|---|---|---|", *propres]),
                      f"Acquis propres à {profil} (repris de la version précédente)")
            print(f"{len(propres)} acquis propres à {profil} reportés dans la nouvelle version (fin de acquis.md).")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    {"emballer": emballer, "installer": installer, "voir": voir}.get(
        action, lambda: print(open(__file__, encoding="utf-8").read().split("import json")[0]))()
