# Recherche et choix de B-roll libres, au bon format, jamais répétés d'une vidéo à l'autre, en regardant avant de prendre.
# Sources : Mixkit (sans compte), Coverr et Pexels (clés gratuites). D'autres s'ajouteront (plans/PLAN-BROLL-VARIETE.md).
#
# 1. Chercher : python broll.py chercher <dossier> "requête 1" "requête 2" ... --orientation portrait|landscape|square
#               [--n 12] [--profil <dossier du profil>] [--autre-format] [--delai 10]
#    Écrit <dossier>/candidats.json et <dossier>/planche-<k>.jpg : chaque candidat numéroté, avec sa source et son format.
#    Filtres automatiques, dans cet ordre :
#      - FORMAT : seulement les plans de l'orientation de la vidéo (un 16:9 zoomé dans un 9:16, c'est interdit).
#        --autre-format ajoute en fin de planche les plans de l'autre orientation, marqués « à mettre en carte ».
#      - MÉMOIRE : les plans utilisés pour cette personne dans ses 10 dernières vidéos (et dans celle-ci) sont exclus ;
#        les plus anciens passent en fin de liste, marqués « déjà vu ».
#      - QUASI-DOUBLONS : un plan dont l'image ressemble trop à un plan déjà utilisé, ou à un autre candidat, est écarté.
#    Les sources sont mélangées sur la planche. Regarde les planches et choisis ceux qui montrent EXACTEMENT l'idée.
# 2. Prendre : python broll.py prendre <dossier> <projet montage> <n°> [<n°> ...] [--profil <dossier du profil>]
#    Télécharge la version HD des candidats choisis dans <montage>/assets/broll/, les inscrit dans l'historique de la
#    personne (profils/<nom>/broll-historique.json) et dans <montage>/../CREDITS.md.
# 3. Historique : python broll.py historique [--profil <dossier du profil>]
#    Combien de plans et de vidéos sont mémorisés, et les derniers plans utilisés.
# 4. Clés : python broll.py cles
#    Teste chaque clé de chaque source et dit combien répondent (et lesquelles sont en pause).
# Le profil est trouvé tout seul (~/cutora-studio.json, ou le chemin du projet) ; --profil le force.
# Clés : réserve de l'équipe dans scripts/cles_api.json (voyage avec le skill, mise à jour par git pull), plus les
# clés personnelles de l'utilisateur dans ~/cutora-studio.json ("cles": {"pexels": [...]}, ou l'ancien "pexels_cle"),
# essayées en premier. Une clé au hasard à chaque appel ; refusée (401/403 : 7 jours, 429 quota : 1 h), elle est mise en
# pause dans ~/.cutora-cles-en-pause.json et la suivante prend le relais. Plus aucune clé : la source est sautée.
import json, re, sys, time, random, threading, urllib.error, urllib.request, urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
OPTIONS_A_VALEUR = ("--orientation", "--n", "--profil", "--delai")
SEUIL_DOUBLON = 10  # distance entre empreintes d'image (sur 64) en dessous de laquelle deux plans sont « le même »


def get(url, headers=None, binaire=False, timeout=40):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    data = urllib.request.urlopen(req, timeout=timeout).read()
    return data if binaire else data.decode("utf-8", "ignore")


def opt(nom, defaut=None):
    return sys.argv[sys.argv.index(nom) + 1] if nom in sys.argv else defaut


def positionnels(debut):
    out, i = [], debut
    while i < len(sys.argv):
        if sys.argv[i] in OPTIONS_A_VALEUR:
            i += 2
            continue
        if not sys.argv[i].startswith("--"):
            out.append(sys.argv[i])
        i += 1
    return out


def conf():
    try:
        return json.loads((Path.home() / "cutora-studio.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


# ---------- Les clés d'API (réserve partagée, rotation, pauses) ----------
CLES_SKILL = Path(__file__).resolve().parent / "cles_api.json"
PAUSES = Path.home() / ".cutora-cles-en-pause.json"
VERROU = threading.Lock()


def lire_pauses():
    try:
        return json.loads(PAUSES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def cles(source):
    """Clés utilisables pour une source : d'abord celles de l'utilisateur, puis la réserve du skill, sans les pauses."""
    c = conf()
    perso = list((c.get("cles") or {}).get(source, []))
    if source == "pexels" and c.get("pexels_cle"):
        perso.insert(0, c["pexels_cle"])
    try:
        equipe = json.loads(CLES_SKILL.read_text(encoding="utf-8")).get(source, [])
    except Exception:
        equipe = []
    random.shuffle(equipe)
    pauses, maintenant = lire_pauses(), time.time()
    return [k for k in dict.fromkeys(perso + equipe) if k and pauses.get(f"{source}:{k[:8]}", 0) < maintenant]


def pause(source, cle, secondes):
    with VERROU:
        p = lire_pauses()
        p[f"{source}:{cle[:8]}"] = time.time() + secondes
        p = {k: v for k, v in p.items() if v > time.time()}
        PAUSES.write_text(json.dumps(p, indent=1), encoding="utf-8")


def appel_api(source, url, entete):
    """Appelle l'API avec une clé de la réserve ; si elle est refusée, la met en pause et essaie la suivante."""
    for k in cles(source):
        try:
            return json.loads(get(url, entete(k)))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                pause(source, k, 7 * 86400)
            elif e.code == 429:
                pause(source, k, 3600)
            else:
                return None
        except Exception:
            return None
    return None


# ---------- La mémoire de la personne ----------
def trouver_profil(dossier=None):
    """Le dossier du profil : --profil, sinon le chemin du projet (<atelier>/projets/<nom>/...), sinon le profil actif."""
    if opt("--profil"):
        return Path(opt("--profil")).resolve()
    if dossier is not None:
        parts = dossier.parts
        if "projets" in parts:
            i = len(parts) - 1 - parts[::-1].index("projets")
            if i + 1 < len(parts):
                return Path(*parts[:i]) / "profils" / parts[i + 1]
    c = conf()
    if c.get("atelier") and c.get("profil_actif"):
        return Path(c["atelier"]) / "profils" / c["profil_actif"]
    return None


def projet_de(dossier):
    """Nom du projet (la vidéo) auquel appartient ce dossier : <atelier>/projets/<nom>/<projet>/..."""
    parts = dossier.parts
    if "projets" in parts:
        i = len(parts) - 1 - parts[::-1].index("projets")
        if i + 2 < len(parts):
            return parts[i + 2]
    return dossier.name


def charger_historique(profil):
    if profil is None:
        return []
    f = profil / "broll-historique.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    # Première fois : on reprend les plans notés projet par projet par l'ancienne version du script
    hist, atelier = [], profil.parent.parent
    for d in (atelier / "projets" / profil.name).rglob("deja-utilises.json") if (atelier / "projets" / profil.name).exists() else []:
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(d.stat().st_mtime))
        for i in json.loads(d.read_text(encoding="utf-8")):
            hist.append({"id": i, "projet": projet_de(d.parent), "date": date, "source": i.split("-")[0]})
    if hist:
        profil.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Historique repris des anciens projets : {len(hist)} plans.")
    return hist


def videos_recentes(hist, n):
    """Les n dernières vidéos (projets) de la personne, de la plus récente à la plus ancienne."""
    ordre = {}
    for e in hist:
        ordre[e["projet"]] = max(ordre.get(e["projet"], ""), e.get("date", ""))
    return [p for p, _ in sorted(ordre.items(), key=lambda x: x[1], reverse=True)][:n]


# ---------- Empreinte d'image (pour les quasi-doublons) ----------
def empreinte(fichier):
    from PIL import Image
    im = Image.open(fichier).convert("L").resize((9, 8))
    px = list(im.tobytes())
    bits = "".join("1" if px[r * 9 + c] > px[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    return f"{int(bits, 2):016x}"


def distance(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def orientation_de(l, h):
    if not l or not h:
        return None
    r = l / h
    return "landscape" if r > 1.15 else ("portrait" if r < 0.87 else "square")


# ---------- Sources ----------
def mixkit(requete, page=1):
    slug = re.sub(r"[^a-z0-9]+", "-", requete.lower()).strip("-")
    url = f"https://mixkit.co/free-stock-video/{slug}/" if "-" not in slug else f"https://mixkit.co/free-stock-video/discover/{slug}/"
    if page > 1:
        url += f"?page={page}"
    try:
        p = get(url)
    except Exception:
        return []
    out, vus = [], set()
    for m in re.finditer(r'href="/free-stock-video/([a-z0-9-]+)-(\d+)/"', p):
        titre, vid = m.group(1).replace("-", " "), m.group(2)
        if vid in vus:
            continue
        vus.add(vid)
        t = re.search(rf"videos/{vid}/{vid}-thumb-360-(\d)\.jpg", p)
        out.append({"id": f"mixkit-{vid}", "source": "Mixkit", "titre": titre,
                    "page": f"https://mixkit.co/free-stock-video/{m.group(1)}-{vid}/",
                    "vignette": f"https://assets.mixkit.co/videos/{vid}/{vid}-thumb-360-{t.group(1) if t else 0}.jpg",
                    "hd": [f"https://assets.mixkit.co/videos/{vid}/{vid}-1080.mp4", f"https://assets.mixkit.co/videos/{vid}/{vid}-720.mp4"],
                    "licence": "Licence Mixkit (gratuite, sans crédit obligatoire)", "requete": requete})
    return out


def pexels(requete, orientation, n, page=1):
    q = {"query": requete, "per_page": n, "page": page}
    if orientation:
        q["orientation"] = orientation
    d = appel_api("pexels", "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(q), lambda k: {"Authorization": k})
    if not d:
        return []
    out = []
    for v in d.get("videos", []):
        fichiers = sorted([f for f in v.get("video_files", []) if f.get("link") and f.get("width")], key=lambda f: -f["width"] * f["height"])
        hd = [f["link"] for f in fichiers if max(f["width"], f["height"]) <= 1920] or [f["link"] for f in fichiers]
        slug = re.search(r"/video/([a-z0-9-]+)-\d+/?$", v.get("url", ""))
        out.append({"id": f"pexels-{v['id']}", "source": "Pexels", "titre": (slug.group(1).replace("-", " ") if slug else requete),
                    "page": v.get("url"), "vignette": v.get("image"), "hd": hd[:2], "duree": v.get("duration"),
                    "auteur": (v.get("user") or {}).get("name"), "licence": "Licence Pexels (gratuite, crédit apprécié)",
                    "requete": requete, "largeur": v.get("width"), "hauteur": v.get("height")})
    return out


def coverr(requete, orientation, page=1):
    """Coverr ne filtre pas par format : on demande large (40 par page) et on garde la bonne orientation."""
    q = {"query": requete, "page": page - 1, "page_size": 40, "urls": "true"}
    d = appel_api("coverr", "https://api.coverr.co/videos?" + urllib.parse.urlencode(q), lambda k: {"Authorization": f"Bearer {k}"})
    if not d:
        return []
    out = []
    for v in d.get("hits", []):
        if v.get("is_premium"):
            continue
        u = v.get("urls") or {}
        l, h = v.get("max_width"), v.get("max_height")
        if v.get("is_vertical") and l and h and l > h:
            l, h = h, l
        out.append({"id": f"coverr-{v['id']}", "source": "Coverr", "titre": (v.get("title") or requete).strip(),
                    "page": f"https://coverr.co/videos/{v.get('slug', '')}", "vignette": v.get("thumbnail"),
                    "hd": [x for x in (u.get("mp4_download"), u.get("mp4")) if x], "duree": float(v.get("duration") or 0),
                    "licence": "Licence Coverr (gratuite, usage commercial, sans crédit obligatoire)",
                    "requete": requete, "largeur": l, "hauteur": h, "ia": bool(v.get("is_ai_generated"))})
    return out


def melanger_sources(cands):
    """Alterne les sources (Mixkit, Pexels, ...) pour que la planche ne soit pas dominée par une seule."""
    par = {}
    for c in cands:
        par.setdefault(c["source"], []).append(c)
    out, ordre = [], list(par)
    random.shuffle(ordre)  # la source qui ouvre la planche change d'une recherche à l'autre
    while any(par.values()):
        for s in ordre:
            if par[s]:
                out.append(par[s].pop(0))
    return out


# ---------- Chercher ----------
def chercher():
    dossier = Path(sys.argv[2]).resolve()
    dossier.mkdir(parents=True, exist_ok=True)
    requetes = positionnels(3)
    orient, n = opt("--orientation"), int(opt("--n", 12))
    if orient not in ("portrait", "landscape", "square"):
        sys.exit("Précise le format de la vidéo : --orientation portrait (9:16), landscape (16:9) ou square (1:1).")
    profil = trouver_profil(dossier)
    hist = charger_historique(profil)
    projet = projet_de(dossier)
    delai = int(opt("--delai", conf().get("broll_delai_videos", 10)))
    recentes = set(videos_recentes([e for e in hist if e["projet"] != projet], delai)) | {projet}
    interdits = {e["id"] for e in hist if e["projet"] in recentes}
    anciens = {e["id"]: e for e in hist if e["projet"] not in recentes}
    emp_interdites = [e["empreinte"] for e in hist if e.get("empreinte") and e["projet"] in recentes]
    rang_video = {p: k + 1 for k, p in enumerate(videos_recentes(hist, 10 ** 6))}

    # Recherche large : 2 pages par source, et pour une vidéo verticale, la variante « vertical » de chaque requête
    taches = []
    for r in requetes:
        variantes = [r] + ([f"vertical {r}"] if orient == "portrait" else [])
        for v in variantes:
            taches += [("mixkit", v, 1), ("mixkit", v, 2)]
        taches += [("pexels", r, 1), ("pexels", r, random.choice([2, 3]))]
        taches += [("coverr", r, 1)] + ([("coverr", r, random.choice([2, 3]))] if orient == "portrait" else [])
    def lancer(t):
        src, r, page = t
        res = (mixkit(r, page) if src == "mixkit" else pexels(r, orient, n, page) if src == "pexels"
               else coverr(r, orient, page))
        for c in res:
            c["requete"] = r.replace("vertical ", "") if src == "mixkit" else r
        return res
    with ThreadPoolExecutor(8) as ex:
        resultats = list(ex.map(lancer, taches))
    bruts, vus = [], set()
    for res in resultats:
        for c in res:
            if c["id"] not in vus:
                vus.add(c["id"]); bruts.append(c)

    # Vignettes : elles donnent le format (Mixkit) et l'empreinte d'image
    vdir = dossier / "vignettes"; vdir.mkdir(exist_ok=True)
    for f in vdir.glob("*.jpg"):
        f.unlink()
    def vign(c):
        f = vdir / f"{c['id']}.jpg"
        try:
            f.write_bytes(get(c["vignette"], binaire=True))
            from PIL import Image
            with Image.open(f) as im:
                c.setdefault("largeur", im.width); c.setdefault("hauteur", im.height)
                if c["source"] == "Mixkit":
                    c["largeur"], c["hauteur"] = im.width, im.height
            c["empreinte"] = empreinte(f); c["fichier_vignette"] = str(f)
        except Exception:
            c["fichier_vignette"] = None
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(vign, [c for c in bruts if c["id"] not in interdits]))

    stats = {"deja": 0, "format": 0, "doublon": 0}
    bons, autres, vieux, gardes_emp = [], [], [], []
    for c in bruts:
        if c["id"] in interdits:
            stats["deja"] += 1; continue
        if not c.get("fichier_vignette"):
            continue
        e = c["empreinte"]
        if any(distance(e, x) <= SEUIL_DOUBLON for x in emp_interdites + gardes_emp):
            stats["doublon"] += 1; continue
        c["orientation"] = orientation_de(c.get("largeur"), c.get("hauteur"))
        if c["orientation"] != orient:
            stats["format"] += 1
            if "--autre-format" in sys.argv:
                c["note"] = "AUTRE FORMAT : à mettre en carte, jamais zoomé"; autres.append(c); gardes_emp.append(e)
            continue
        gardes_emp.append(e)
        if c["id"] in anciens:
            k = rang_video.get(anciens[c["id"]]["projet"], "?")
            c["note"] = f"déjà vu il y a {k} vidéos"; vieux.append(c)
        else:
            bons.append(c)
    mots = lambda c: len(set(re.findall(r"[a-z]+", c["requete"].lower())) & set(c["titre"].split()))
    bons.sort(key=lambda c: -mots(c))  # le titre décrit le plan : les plus proches d'abord, puis sources alternées
    cands = melanger_sources(bons) + vieux + autres
    for i, c in enumerate(cands, 1):
        c["n"] = i
    # Même tournage : numéros très proches chez une même source (souvent la même personne, le même décor).
    # Signalé sur la planche : un seul par vidéo, sauf si l'idée l'exige.
    def num(c):
        m = re.search(r"(\d+)$", c["id"])
        return int(m.group(1)) if m else None
    for c in cands:
        for d in cands:
            if d is c or d["n"] > c["n"] or d["source"] != c["source"] or num(c) is None or num(d) is None:
                continue
            if abs(num(c) - num(d)) <= 15:
                c["note"] = (c.get("note", "") + f" même tournage que n°{d['n']}").strip()
                break
    proches = set(videos_recentes([e for e in hist if e["projet"] != projet], 3)) | {projet}
    for c in cands:  # même tournage qu'un plan utilisé dans les 3 dernières vidéos : à éviter
        for e in hist:
            m = re.search(r"(\d+)$", e["id"])
            if e["projet"] in proches and e.get("source") == c["source"] and m and num(c) is not None \
                    and abs(int(m.group(1)) - num(c)) <= 15:
                c["note"] = (c.get("note", "") + " même tournage qu'un plan récent").strip()
                break
    (dossier / "candidats.json").write_text(json.dumps(cands, ensure_ascii=False, indent=1), encoding="utf-8")

    sources = sorted({c["source"] for c in bons})
    print(f"{len(bons)} plans neufs au bon format ({', '.join(sources) or 'aucune source'}), "
          f"{len(vieux)} déjà vus il y a plus de {delai} vidéos, pour {len(requetes)} requêtes.")
    print(f"Écartés : {stats['deja']} déjà utilisés récemment pour cette personne, {stats['doublon']} quasi-doublons, "
          f"{stats['format']} dans un autre format{' (ajoutés en fin de planche)' if autres else ''}.")
    if len(bons) < 6:
        print("PEU DE PLANS : élargis les recherches (synonymes, autre angle, objet, lieu, métaphore) avant de prendre "
              "un plan d'un autre format.")
    if profil is None:
        print("ATTENTION : aucun profil trouvé, la mémoire entre vidéos est désactivée (utilise --profil).")
    planches(dossier, cands)


def planches(dossier, cands):
    from PIL import Image, ImageDraw, ImageFont
    for f in dossier.glob("planche-*.jpg"):
        f.unlink()
    try:
        font = ImageFont.truetype("arial.ttf", 15); big = ImageFont.truetype("arialbd.ttf", 22)
    except Exception:
        font = big = ImageFont.load_default()
    for k in range(0, len(cands), 16):
        lot = cands[k:k + 16]
        cw, ch = 320, 240
        plan = Image.new("RGB", (4 * (cw + 10) + 10, ((len(lot) + 3) // 4) * (ch + 78) + 10), "white")
        d = ImageDraw.Draw(plan)
        for j, c in enumerate(lot):
            x, y = 10 + (j % 4) * (cw + 10), 10 + (j // 4) * (ch + 78)
            if c.get("fichier_vignette"):
                im = Image.open(c["fichier_vignette"]).convert("RGB"); im.thumbnail((cw, ch))
                plan.paste(im, (x + (cw - im.width) // 2, y + (ch - im.height) // 2))
            d.rectangle([x, y, x + 46, y + 30], fill="black"); d.text((x + 6, y + 3), str(c["n"]), fill="white", font=big)
            fmt = {"portrait": "9:16", "landscape": "16:9", "square": "1:1"}.get(c.get("orientation"), "?")
            d.text((x, y + ch + 4), f"{c['source']} {fmt} : {c['titre'][:36]}", fill="black", font=font)
            d.text((x, y + ch + 24), f"« {c['requete'][:40]} »", fill=(110, 110, 110), font=font)
            if c.get("note"):
                d.text((x, y + ch + 44), c["note"][:44], fill=(200, 60, 30), font=font)
        plan.save(dossier / f"planche-{k // 16 + 1}.jpg", quality=85)
    print("Planches :", ", ".join(str(p) for p in sorted(dossier.glob("planche-*.jpg"))))


# ---------- Prendre ----------
def prendre():
    dossier, montage = Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    nums = [int(a) for a in positionnels(4) if a.isdigit()]
    cands = {c["n"]: c for c in json.loads((dossier / "candidats.json").read_text(encoding="utf-8"))}
    dest = montage / "assets" / "broll"; dest.mkdir(parents=True, exist_ok=True)
    profil = trouver_profil(dossier) or trouver_profil(montage)
    hist = charger_historique(profil)
    projet = projet_de(dossier)
    fdeja = dossier / "deja-utilises.json"
    utilises = json.loads(fdeja.read_text(encoding="utf-8")) if fdeja.exists() else []
    credits = montage.parent / "CREDITS.md"
    for n in nums:
        c = cands[n]
        sortie = dest / f"{c['id']}.mp4"
        for url in c["hd"]:
            try:
                sortie.write_bytes(get(url, binaire=True, timeout=180)); break
            except Exception:
                continue
        if not sortie.exists():
            print("échec du téléchargement :", n, c["titre"]); continue
        utilises.append(c["id"])
        hist.append({"id": c["id"], "source": c["source"], "titre": c["titre"], "auteur": c.get("auteur"),
                     "empreinte": c.get("empreinte"), "orientation": c.get("orientation"), "requete": c.get("requete"),
                     "projet": projet, "date": time.strftime("%Y-%m-%d %H:%M")})
        with open(credits, "a", encoding="utf-8") as f:
            f.write(f"- B-roll {c['source']} : {c['titre']} ({c['page']}){', auteur ' + c['auteur'] if c.get('auteur') else ''}, {c['licence']}\n")
        if c.get("orientation") and c.get("note", "").startswith("AUTRE FORMAT"):
            print(f"pris : {n} -> {sortie.relative_to(montage)}  (AUTRE FORMAT : le mettre en carte, ne jamais zoomer)")
        else:
            print("pris :", n, "->", sortie.relative_to(montage))
    fdeja.write_text(json.dumps(sorted(set(utilises)), indent=0), encoding="utf-8")
    if profil is not None:
        profil.mkdir(parents=True, exist_ok=True)
        (profil / "broll-historique.json").write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Mémorisé pour {profil.name} : {len(hist)} plans sur {len(videos_recentes(hist, 10 ** 6))} vidéos.")
    else:
        print("ATTENTION : aucun profil trouvé, ces plans ne sont pas mémorisés pour les prochaines vidéos (utilise --profil).")


def historique():
    profil = trouver_profil(None)
    hist = charger_historique(profil)
    if not hist:
        print("Aucun B-roll mémorisé pour", profil.name if profil else "(profil introuvable)"); return
    vids = videos_recentes(hist, 10 ** 6)
    print(f"{profil.name} : {len(hist)} plans mémorisés sur {len(vids)} vidéos. Dernières vidéos : {', '.join(vids[:5])}")
    for e in hist[-10:]:
        print(f"  {e.get('date', '')}  {e['id']}  {e.get('titre', '')}  ({e['projet']})")


def tester_cles():
    sources = {"coverr": ("https://api.coverr.co/videos?query=city&page_size=1", lambda k: {"Authorization": f"Bearer {k}"}),
               "pexels": ("https://api.pexels.com/videos/search?query=city&per_page=1", lambda k: {"Authorization": k})}
    pauses = lire_pauses()
    for src, (url, entete) in sources.items():
        try:
            equipe = json.loads(CLES_SKILL.read_text(encoding="utf-8")).get(src, [])
        except Exception:
            equipe = []
        perso = list((conf().get("cles") or {}).get(src, [])) + ([conf()["pexels_cle"]] if src == "pexels" and conf().get("pexels_cle") else [])
        toutes = list(dict.fromkeys(perso + equipe))
        ok = 0
        for k in toutes:
            try:
                get(url, entete(k), timeout=20); ok += 1
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    pause(src, k, 7 * 86400)
                elif e.code == 429:
                    pause(src, k, 3600)
            except Exception:
                pass
        en_pause = sum(1 for k in toutes if pauses.get(f"{src}:{k[:8]}", 0) > time.time())
        print(f"{src} : {ok} clé(s) sur {len(toutes)} répondent" + (f", {en_pause} en pause" if en_pause else "")
              + ("" if toutes else " (aucune clé : source sautée)"))
    print("Mixkit : sans clé.")


if __name__ == "__main__":
    {"chercher": chercher, "prendre": prendre, "historique": historique, "cles": tester_cles}[sys.argv[1]]()
