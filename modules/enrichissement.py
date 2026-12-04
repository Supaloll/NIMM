"""
Enrichissement web — ingestion de contenu dans la zone de référence (`web_reference`).

Plusieurs portes d'entrée (texte collé, URL, et plus tard PDF / .docx / OCR Mistral),
un seul cœur commun : normaliser → vectoriser → ranger dans la zone de référence,
TOUJOURS séparée de la mémoire personnelle.

Phase 1 : adaptateurs « texte collé » et « URL » (étage léger via trafilatura,
sans navigateur ; le repli JavaScript façon Playwright viendra en phase 2).

Par défaut, le contenu ingéré est PERMANENT (pas d'expiration) : on l'ajoute pour
le conserver. La classification de périssabilité reste possible plus tard.
"""


def _norm(s):
    return " ".join((s or "").split())


def _embedding_for(texte):
    """Vecteur (sérialisé) pour la recherche par sens, ou None si embeddings indisponibles."""
    try:
        from modules.memory import _embed, _serialize_embedding
        v = _embed(texte)
        return _serialize_embedding(v) if v is not None else None
    except Exception:
        return None


def _chunk_text(text, target=1100, overlap=150):
    """Découpe un texte en passages d'environ `target` caractères, par paragraphes,
    avec un léger chevauchement pour ne pas couper les idées."""
    text = (text or "").strip()
    if not text:
        return []
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if cur and len(cur) + len(p) + 1 > target:
            chunks.append(cur)
            cur = (cur[-overlap:] + " " + p) if overlap else p
        else:
            cur = (cur + "\n" + p) if cur else p
    if cur:
        chunks.append(cur)
    # Redécoupe les passages anormalement longs (paragraphe massif sans saut de ligne).
    final = []
    for c in chunks:
        if len(c) <= target * 1.6:
            final.append(c)
        else:
            step = max(1, target - overlap)
            for i in range(0, len(c), step):
                final.append(c[i:i + target])
    return final


def ingest_text(titre, texte, source="texte", expiration=None):
    """Range un contenu dans la zone de référence ET l'indexe en passages
    (pour « interroge mes documents »). `expiration` None = permanent.
    """
    from core.database import save_web_reference, save_reference_chunks
    titre = _norm(titre) or ("Texte collé" if source == "texte" else source)
    texte = (texte or "").strip()
    if not texte:
        return {"ok": False, "erreur": "Contenu vide."}
    cle = (titre + " — " + texte[:200]).strip()
    emb = _embedding_for(cle)
    try:
        ref_id = save_web_reference(titre, _norm(titre).lower(), texte, emb, expiration, source=source)
    except Exception as e:
        print(f"[ENRICH] Échec d'enregistrement : {e}")
        return {"ok": False, "erreur": "Échec de l'enregistrement du document."}
    # Découpage + vectorisation des passages pour la recherche par sens.
    n_passages = 0
    try:
        from modules.memory import _embed, _serialize_embedding
        rows = []
        for i, c in enumerate(_chunk_text(texte)):
            v = _embed(c)
            rows.append((i, c, _serialize_embedding(v) if v is not None else None))
        if rows:
            save_reference_chunks(ref_id, titre, source, rows)
            n_passages = len(rows)
    except Exception as e:
        print(f"[ENRICH] Découpage/vectorisation impossible : {e}")
    return {"ok": True, "titre": titre, "longueur": len(texte), "passages": n_passages}


def search_documents(query, k=5):
    """Recherche dans les passages des documents ingérés (base de connaissances locale).
    Essaie d'abord la recherche par SENS (embeddings) ; si le modèle n'est pas disponible
    (option « recherche par sens » désactivée), REPLI automatique sur le recouvrement de
    mots-clés — la base reste donc utilisable hors-ligne. Retourne une liste de dicts
    {titre, source, passage, score, mode}, [] si rien."""
    from core.database import get_all_reference_chunks
    chunks = get_all_reference_chunks()
    if not chunks:
        return []

    # 1) Recherche sémantique (si les embeddings sont disponibles)
    try:
        from modules.memory import _embed, _parse_embedding, _cosine
        qv = _embed(query)
    except Exception:
        qv = None
    if qv is not None:
        scored = []
        for ch in chunks:
            rv, _m = _parse_embedding(ch.get("embedding"))
            if rv is None:
                continue
            scored.append((_cosine(qv, rv), ch))
        if scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            return [{
                "titre":   ch.get("titre"),
                "source":  ch.get("source"),
                "passage": ch.get("content"),
                "score":   round(float(s), 3),
                "mode":    "semantic",
            } for (s, ch) in scored[:k]]

    # 2) Repli mots-clés (embeddings indisponibles ou chunks non vectorisés)
    import re as _re
    mots = set(m for m in _re.findall(r"\w+", (query or "").lower()) if len(m) > 2)
    if not mots:
        return []
    scored = []
    for ch in chunks:
        hay = (ch.get("content") or "").lower()
        score = sum(1 for m in mots if m in hay)
        if score > 0:
            scored.append((score, ch))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{
        "titre":   ch.get("titre"),
        "source":  ch.get("source"),
        "passage": ch.get("content"),
        "score":   int(s),
        "mode":    "keyword",
    } for (s, ch) in scored[:k]]


_SEUIL_TEXTE = 200  # en deçà (caractères), on tente le rendu navigateur (page JavaScript)
_SEUIL_PDF_IMAGE = 40  # un PDF qui rend moins que ça est tenu pour scanné/image → OCR


def _render_playwright(url, timeout_ms=20000):
    """Rend une page via un navigateur headless (Playwright). None si indisponible.
    Headless : aucune fenêtre. Repli réservé aux pages dont le contenu est en JS."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    from modules import net_guard
    if not net_guard.is_public_url(url):
        print(f"[ENRICH] Rendu refusé (cible interne / tailnet) : {url}")
        return None
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch(headless=True)
            page = navigateur.new_page()
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            html = page.content()
            navigateur.close()
        return html
    except Exception as e:
        print(f"[ENRICH] Rendu Playwright impossible : {e}")
        return None


def extract_url(url, allow_browser=True):
    """Récupère et extrait le contenu principal d'une URL.

    Étage léger (trafilatura, sans navigateur) d'abord ; si le texte est trop
    maigre (page JavaScript), repli sur un rendu navigateur headless.
    Retourne (titre, texte), ou (None, None) si rien d'exploitable.
    """
    try:
        import trafilatura
    except Exception:
        raise RuntimeError("trafilatura n'est pas installé (pip install trafilatura).")
    from modules import net_guard
    net_guard.assert_public_url(url)  # anti-SSRF : refuse loopback/privé/tailnet
    downloaded = trafilatura.fetch_url(url)
    html = downloaded
    texte = trafilatura.extract(
        downloaded, include_comments=False, include_tables=True, favor_recall=True
    ) if downloaded else None
    # Repli navigateur si l'étage léger ne ramène pas assez de texte.
    if allow_browser and (not texte or len(texte) < _SEUIL_TEXTE):
        rendu = _render_playwright(url)
        if rendu:
            t2 = trafilatura.extract(
                rendu, include_comments=False, include_tables=True, favor_recall=True
            )
            if t2 and len(t2) > len(texte or ""):
                texte, html = t2, rendu
    titre = None
    if html:
        try:
            meta = trafilatura.extract_metadata(html)
            if meta and getattr(meta, "title", None):
                titre = meta.title
        except Exception:
            pass
    return (titre or url), (texte or None)


def ingest_url(url, expiration=None):
    """Scrape une URL (étage léger) et range son contenu. Retourne un compte rendu."""
    url = _norm(url)
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "erreur": "URL invalide (doit commencer par http:// ou https://)."}
    try:
        titre, texte = extract_url(url)
    except Exception as e:
        print(f"[ENRICH] Échec récupération URL : {e}")
        return {"ok": False, "erreur": "Impossible de récupérer cette page."}
    if not texte:
        return {"ok": False, "erreur": "Aucun texte exploitable extrait (page en JavaScript ?)."}
    res = ingest_text(titre, texte, source=url, expiration=expiration)
    res["url"] = url
    return res


def list_references():
    """Références actives, pour le panneau. Les plus récentes d'abord."""
    from core.database import get_active_web_references
    refs = get_active_web_references()
    out = []
    for r in refs:
        out.append({
            "id":          r.get("id"),
            "titre":       r.get("query"),
            "source":      r.get("source") or "recherche",
            "captured_at": r.get("captured_at"),
            "expiration":  r.get("expiration"),
            "apercu":      (r.get("content") or "")[:160],
        })
    out.sort(key=lambda x: x.get("captured_at") or "", reverse=True)
    return out


# ════════════════════════════════════════════════════════════════════
# ADAPTATEURS FICHIERS — PDF (texte / image→OCR), .docx, image, texte
# ════════════════════════════════════════════════════════════════════

_EXT_IMAGE = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff"}
_EXT_TEXTE = {"txt", "md", "csv"}


def mistral_key_from_settings(settings):
    """Clé OCR Mistral selon les réglages, ou None en mode local
    (en mode local, rien n'est envoyé au cloud)."""
    settings = settings or {}
    if settings.get("local_mode"):
        return None
    return (settings.get("api_keys") or {}).get("mistral")


def extract_pdf_text(path):
    """Texte sélectionnable d'un PDF (pypdf). Vide si le PDF est une image."""
    try:
        from pypdf import PdfReader
    except Exception:
        raise RuntimeError("pypdf n'est pas installé (pip install pypdf).")
    reader = PdfReader(path)
    parts = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            pass
    return "\n\n".join(p for p in parts if p.strip())


def extract_docx(path):
    """Texte d'un .docx (python-docx)."""
    try:
        import docx
    except Exception:
        raise RuntimeError("python-docx n'est pas installé (pip install python-docx).")
    d = docx.Document(path)
    return "\n".join(p.text for p in d.paragraphs if p.text.strip())


def extract_rtf(path):
    """Texte d'un .rtf (striprtf)."""
    try:
        from striprtf.striprtf import rtf_to_text
    except Exception:
        raise RuntimeError("striprtf n'est pas installé (pip install striprtf).")
    with open(path, encoding="utf-8", errors="replace") as f:
        return (rtf_to_text(f.read()) or "").strip()


def extract_odt(path):
    """Texte d'un .odt (OpenDocument) — zip dont le corps est dans content.xml.
    Pas de dépendance nouvelle : on réutilise BeautifulSoup."""
    import zipfile, warnings
    from bs4 import BeautifulSoup
    try:
        from bs4 import XMLParsedAsHTMLWarning
        warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
    except Exception:
        pass
    with zipfile.ZipFile(path) as z:
        data = z.read("content.xml").decode("utf-8", errors="replace")
    return BeautifulSoup(data, "html.parser").get_text("\n").strip()


def extract_epub(path):
    """Texte d'un .epub — zip de fichiers (X)HTML. Pas de dépendance nouvelle."""
    import zipfile
    from bs4 import BeautifulSoup
    parts = []
    with zipfile.ZipFile(path) as z:
        noms = sorted(n for n in z.namelist()
                      if n.lower().endswith((".xhtml", ".html", ".htm")))
        for n in noms:
            try:
                html = z.read(n).decode("utf-8", errors="replace")
            except Exception:
                continue
            txt = BeautifulSoup(html, "html.parser").get_text("\n").strip()
            if txt:
                parts.append(txt)
    return "\n\n".join(parts).strip()


def extract_html_file(path):
    """Texte principal d'un fichier .html/.htm local (via trafilatura, déjà dépendance)."""
    import trafilatura
    with open(path, encoding="utf-8", errors="replace") as f:
        html = f.read()
    return (trafilatura.extract(html, include_comments=False,
                                include_tables=True, favor_recall=True) or "").strip()


def ocr_mistral(path, api_key, is_image=False):
    """OCR via l'API Mistral (cloud UE). Retourne le texte (markdown).

    Gère les PDF (y compris scannés/images) et les images. Nécessite la clé
    Mistral et le paquet `mistralai`.
    """
    if not api_key:
        raise RuntimeError("Clé API Mistral manquante (à renseigner dans les paramètres).")
    try:
        from mistralai.client import Mistral
    except Exception:
        raise RuntimeError("mistralai n'est pas installé ou version incompatible (pip install --upgrade mistralai).")
    import os
    client = Mistral(api_key=api_key)
    with open(path, "rb") as f:
        contenu = f.read()
    uploaded = client.files.upload(
        file={"file_name": os.path.basename(path), "content": contenu}, purpose="ocr"
    )
    signed = client.files.get_signed_url(file_id=uploaded.id)
    doc_type = "image_url" if is_image else "document_url"
    document = {"type": doc_type, doc_type: signed.url}
    resp = client.ocr.process(model="mistral-ocr-latest", document=document)
    pages = getattr(resp, "pages", []) or []
    return "\n\n".join((getattr(p, "markdown", "") or "") for p in pages).strip()


def _binaire_tesseract():
    """Chemin du binaire Tesseract, ou None. Aucun PATH à modifier.

    Constat du 03/12/2026 sur la machine de Laurent : Tesseract 5.5 était BEL ET
    BIEN installé (C:\\Program Files\\Tesseract-OCR) mais absent du PATH, donc
    `pytesseract` levait TesseractNotFoundError. On cherche au lieu de supposer.
    """
    import os
    import shutil
    trouve = shutil.which('tesseract')
    if trouve:
        return trouve
    locaux = os.environ.get('LOCALAPPDATA') or ''
    racine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidats = [
        os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'),
                     'Tesseract-OCR', 'tesseract.exe'),
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'Tesseract-OCR', 'tesseract.exe'),
        os.path.join(locaux, 'Programs', 'Tesseract-OCR', 'tesseract.exe'),
        os.path.join(racine, 'tools', 'tesseract', 'tesseract.exe'),
    ]
    for c in candidats:
        if c and os.path.isfile(c):
            return c
    return None


def _dossier_langues_nimm():
    """Dossier `data/tessdata` de NIMM, s'il contient au moins un pack de langue.

    C'est là que `INSTALLER_OCR_LOCAL.bat` dépose `fra.traineddata` : un dossier
    à nous, donc aucun droit administrateur requis (C:\\Program Files refuse
    l'écriture, vérifié le 03/12/2026).
    """
    import os
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     'data', 'tessdata')
    try:
        if any(f.endswith('.traineddata') for f in os.listdir(d)):
            return d
    except OSError:
        pass
    return None


def _configurer_ocr_local():
    """Prépare pytesseract (binaire + langues). Lève RuntimeError sinon.

    Retourne (pytesseract, langues réellement disponibles).
    """
    import os
    try:
        import pytesseract
    except Exception:
        raise RuntimeError("OCR local indisponible : pip install pytesseract pillow.")
    binaire = _binaire_tesseract()
    if not binaire:
        raise RuntimeError("Binaire Tesseract introuvable : installe « tesseract-ocr » "
                           "(et la langue fra) sur la machine.")
    pytesseract.pytesseract.tesseract_cmd = binaire
    dossier = _dossier_langues_nimm()
    if dossier:
        # Mesuré le 03/12/2026 sur Tesseract 5.5 : la variable doit pointer le
        # dossier « tessdata » LUI-MÊME (son parent échoue). Et `--tessdata-dir`
        # n'est pas une option de repli : sous Windows, pytesseract découpe la
        # config avec posix=False et garde les guillemets du chemin, ce qui
        # produit un chemin « "G:\\...\\tessdata"/fra.traineddata » introuvable.
        os.environ['TESSDATA_PREFIX'] = dossier
    try:
        dispo = list(pytesseract.get_languages(config=''))
    except Exception:
        dispo = []
    return pytesseract, dispo


def _pages_pdf_en_images(path, dpi=300):
    """Rend les pages d'un PDF en images, SANS poppler quand c'est possible.

    `pypdfium2` (déjà dans l'environnement) fait le travail en pur wheel ;
    `pdf2image` n'est gardé qu'en secours. Avant le 04/12/2026, seul pdf2image
    servait : sans poppler, TOUT l'OCR local des PDF échouait sur
    « PDFInfoNotInstalledError » — découvert en mesurant deux vrais scans, après
    avoir pourtant réparé Tesseract le 03/12. 300 dpi : les scans dégradés en ont
    besoin, et 72 dpi (la taille d'une page en points) donnerait de la bouillie.
    """
    try:
        import pypdfium2 as pdfium
    except Exception:
        pdfium = None
    if pdfium is not None:
        doc = pdfium.PdfDocument(path)
        try:
            echelle = max(1.0, float(dpi) / 72.0)
            images = []
            for i in range(len(doc)):
                page = doc[i]
                try:
                    bitmap = page.render(scale=echelle)
                    try:
                        images.append(bitmap.to_pil())
                    finally:
                        bitmap.close()
                finally:
                    page.close()
            return images
        finally:
            doc.close()
    from pdf2image import convert_from_path   # secours seulement : exige poppler
    return convert_from_path(path, dpi=dpi)


def ocr_local(path, is_image=False, lang="fra+eng"):
    """OCR LOCAL via Tesseract — plan B sans clé API, rien ne quitte la machine.

    Nécessite : pytesseract + Pillow (pip) + le binaire système `tesseract-ocr`.
    Pour les PDF : `pypdfium2` (déjà installé) ; `poppler` n'est plus nécessaire,
    il ne reste qu'en secours via pdf2image.

    Le binaire est CHERCHÉ (PATH, Program Files, dossier local) et les langues
    viennent de `data/tessdata/` dès qu'il est garni. Seules les langues
    réellement chargées sont demandées : avant le 03/12/2026, le pack français
    manquait et le repli silencieux sur l'anglais rendait « garanti 6tre prêt »
    là où le français rend « garanti être prêt ».
    """
    pytesseract, dispo = _configurer_ocr_local()
    from PIL import Image
    demandees = [x for x in (lang or '').split('+') if x]
    if dispo:
        retenues = [x for x in demandees if x in dispo]
        if not retenues:
            raise RuntimeError(
                "OCR local : aucune langue demandée n'est disponible (" + (lang or '')
                + "). Présentes : " + ', '.join(dispo)
                + ". Dépose le pack français dans data/tessdata/ — voir INSTALLER_OCR_LOCAL.bat.")
        lang_effectif = '+'.join(retenues)
    else:
        lang_effectif = lang   # liste illisible : on tente quand même, comme avant

    def _img_ocr(img):
        try:
            return pytesseract.image_to_string(img, lang=lang_effectif).strip()
        except pytesseract.TesseractNotFoundError:
            raise RuntimeError("Binaire Tesseract introuvable : installe « tesseract-ocr » "
                               "(et la langue fra) sur la machine.")
        except Exception as e:
            # Dernier recours : les langues par défaut, plutôt qu'aucun texte.
            try:
                return pytesseract.image_to_string(img).strip()
            except Exception:
                raise RuntimeError("OCR local en échec : " + str(e))

    if is_image:
        return _img_ocr(Image.open(path))
    try:
        pages = _pages_pdf_en_images(path)
    except Exception as e:
        raise RuntimeError("OCR local des PDF impossible : " + str(e))
    return "\n\n".join(_img_ocr(p) for p in pages).strip()


def _moteur_documents() -> str:
    """Choix de l'administrateur pour les documents : 'deepseek', 'mistral', 'local', ou ''.

    Lue dans la politique globale (`data/nimm_global.json`, section `routing`,
    tâche `documents`). Vide = comportement historique : Mistral si une clé est
    disponible, Tesseract sinon. Trois moteurs depuis le 04/12/2026 : `deepseek`
    (API `/v1/tools/ocr`, meilleur ordre de lecture sur un scan dégradé),
    `mistral`, et `local` (Tesseract, rien ne quitte la machine).
    """
    try:
        from core.database import get_politique_routing
        valeur = (get_politique_routing() or {}).get('documents') or ''
        return valeur.strip().lower() if isinstance(valeur, str) else ''
    except Exception:
        return ''


def _cle_deepseek():
    """Clé DeepSeek effective (profil → clés globales → environnement)."""
    try:
        from core.database import get_api_keys_effectives
        return (get_api_keys_effectives() or {}).get('deepseek') or None
    except Exception:
        return None


def _nom_moteur_cloud():
    """Nom du moteur cloud qui recevra le document, pour le dire à l'utilisateur."""
    return 'DeepSeek' if _moteur_documents() == 'deepseek' else 'Mistral'


def _sans_jetons_deepseek(txt):
    """Retire les jetons de position <｜ref｜>… et <｜box｜>[[x1,y1,x2,y2]]…."""
    fs = chr(0xFF5C)                      # le caractère ｜ des jetons
    sortie = []
    i = 0
    while True:
        debut = txt.find('<' + fs, i)
        if debut < 0:
            sortie.append(txt[i:])
            return ''.join(sortie)
        sortie.append(txt[i:debut])
        fin = txt.find('>', debut)
        if fin < 0:
            return ''.join(sortie)
        i = fin + 1
        if txt.startswith('[[', i):
            ferme = txt.find(']]', i)
            if ferme >= 0:
                i = ferme + 2


def _nettoie_rich_layout(brut):
    """Nettoie la sortie de DeepSeek OCR (mode rich_layout_recognition).

    Deux choses à retirer, mesurées le 04/12/2026 : les jetons de position, et
    l'étiquette de type de bloc que le service met en tête de chaque ligne
    (`title`, `sub_title`, `text`, plus une ligne `image` seule). Les laisser
    rendrait le texte illisible pour le modèle de chat.
    """
    txt = _sans_jetons_deepseek(brut or '')
    lignes = []
    for ligne in txt.split(chr(10)):
        s = ligne.strip()
        if not s or s == 'image':
            continue
        for prefixe in ('title ', 'sub_title ', 'text '):
            if s.startswith(prefixe):
                s = s[len(prefixe):].strip()
                break
        s = s.lstrip('#').strip()
        if s:
            lignes.append(s)
    return chr(10).join(lignes).strip()


def ocr_deepseek(path, api_key, is_image=False, purpose='rich_layout_recognition'):
    """OCR via l'API DeepSeek `/v1/tools/ocr` — cloud, 0,225 $ les 1 000 pages.

    Mode `rich_layout_recognition` et NON `text_recognition` : mesuré le
    04/12/2026 sur un scan dégradé, le mode texte est parti en boucle sur une
    ligne de tirets, a rempli sa sortie et s'est arrêté tronqué
    (`finish_reason=length`, 8 192 jetons pour 52 mots) ; rich_layout rendait les
    mêmes phrases complètes et dans le bon ordre, pour 402 mots.

    Limites annoncées par le service : 100 Mio, 1 000 pages, 180 s au total.
    Une réponse sans contenu est une ERREUR, pas un document vide : le service a
    déjà renvoyé un texte vide au tout premier essai.
    """
    import os
    import requests
    if not api_key:
        raise RuntimeError("OCR DeepSeek : aucune clé DeepSeek disponible.")
    with open(path, 'rb') as f:
        reponse = requests.post(
            'https://api.deepseek.com/v1/tools/ocr',
            headers={'Authorization': 'Bearer ' + str(api_key)},
            files={'file': (os.path.basename(path), f)},
            data={'purpose': purpose},
            timeout=200)
    if reponse.status_code != 200:
        raise RuntimeError("OCR DeepSeek : HTTP %s — %s"
                           % (reponse.status_code, (reponse.text or '')[:300]))
    try:
        data = reponse.json()
    except Exception as e:
        raise RuntimeError("OCR DeepSeek : réponse illisible (%s)." % e)
    pages = data.get('pages') or []
    brut = (chr(10) + chr(10)).join(pg.get('text') or '' for pg in pages)
    if not brut.strip():
        raise RuntimeError("OCR DeepSeek : aucun texte reconnu (réponse sans contenu).")
    return _nettoie_rich_layout(brut)


def _ocr(path, mistral_key, is_image=False):
    """Choisit l'OCR : Mistral si une clé est dispo (meilleure qualité),
    sinon Tesseract en local (sans clé). Erreur explicite si aucun n'est dispo.

    La politique des documents passe devant : `local` force Tesseract (rien ne
    quitte la machine), `mistral` exige Mistral et le dit clairement si la clé
    manque, au lieu de retomber en silence sur un OCR de moindre qualité.
    """
    choix = _moteur_documents()
    if choix == 'local':
        return ocr_local(path, is_image=is_image)
    if choix == 'deepseek':
        cle = _cle_deepseek()
        if not cle:
            raise RuntimeError(
                "La politique des documents demande DeepSeek, mais aucune clé DeepSeek "
                "n'est disponible. Vérifie les clés globales, ou choisis « local ».")
        return ocr_deepseek(path, cle, is_image=is_image)
    if choix == 'mistral':
        if not mistral_key:
            raise RuntimeError(
                "La politique des documents demande Mistral, mais aucune clé Mistral "
                "n'est disponible. Vérifie les clés globales, ou choisis « local ».")
        return ocr_mistral(path, mistral_key, is_image=is_image)
    if mistral_key:
        return ocr_mistral(path, mistral_key, is_image=is_image)
    try:
        return ocr_local(path, is_image=is_image)
    except RuntimeError as e:
        raise RuntimeError(
            "Aucun OCR disponible. Renseigne une clé API Mistral dans les paramètres, "
            "ou installe l'OCR local (Tesseract). Détail : " + str(e)
        )


def _message_erreur_fournisseur(e):
    """Traduit un refus de fournisseur en message utile, au lieu de « illisible ».

    Mesuré le 04/12/2026 : la clé Mistral était valide mais le compte n'avait pas
    de budget API (HTTP 402, code 2314). NIMM répondait « Impossible de lire ce
    fichier » — on cherchait du côté du fichier, alors que le fournisseur refusait
    la demande. Le message doit dire QUI refuse et QUOI FAIRE.
    """
    txt = str(e or '')
    bas = txt.lower()
    if '402' in bas or 'subscription' in bas or 'billing' in bas:
        return ("le fournisseur d'OCR refuse la demande : budget API absent ou épuisé. "
                "Recharge le budget dans sa console, ou passe la politique des documents "
                "sur « local » (Tesseract, sur ta machine).")
    if '401' in bas or 'unauthorized' in bas or 'invalid api key' in bas \
            or 'authentication' in bas:
        return ("le fournisseur d'OCR refuse la clé (invalide ou expirée). "
                "Vérifie la clé API dans ⚙️ Paramètres.")
    if '429' in bas or 'rate limit' in bas or 'quota' in bas:
        return "le fournisseur d'OCR limite les appels (quota atteint). Réessaie plus tard."
    return txt


def extract_any(path, filename, mistral_key=None, force_ocr=False, allow_cloud=False):
    """Extrait le texte d'un fichier SANS le stocker (contrairement à ingest_file).

    Politique « cloud sur confirmation » : si le document nécessite un OCR et qu'une
    clé Mistral est disponible, l'envoi au cloud n'a lieu que si allow_cloud=True ;
    sinon on renvoie {'status':'confirmation_required', ...}. Sans clé Mistral, l'OCR
    local (Tesseract) est utilisé directement (rien ne quitte la machine).

    Retourne l'un de :
      {'status':'ok', 'text':..., 'method':...}
      {'status':'confirmation_required', 'reason':...}
      {'status':'error', 'message':...}
    """
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()

    def _do_ocr(is_image):
        # Politique des documents : « local » veut dire rien ne quitte la machine,
        # quel que soit le fournisseur disponible. Sinon, l'accord cloud reste
        # demandé à l'utilisateur (aucune donnée ne part sans son feu vert).
        moteur = _moteur_documents()
        if moteur == 'local':
            return ('ok', ocr_local(path, is_image=is_image))
        if moteur == 'deepseek':
            if not allow_cloud:
                return ('confirm', None)
            cle = _cle_deepseek()
            if not cle:
                raise RuntimeError(
                    "La politique des documents demande DeepSeek, mais aucune clé "
                    "DeepSeek n'est disponible. Vérifie les clés, ou choisis « local ».")
            return ('ok', ocr_deepseek(path, cle, is_image=is_image))
        # OCR requis : appliquer la politique cloud-sur-confirmation (Mistral).
        if mistral_key and not allow_cloud:
            return ('confirm', None)
        if mistral_key and allow_cloud:
            return ('ok', ocr_mistral(path, mistral_key, is_image=is_image))
        return ('ok', ocr_local(path, is_image=is_image))  # pas de clé -> OCR local

    try:
        if ext == "docx":
            return {'status': 'ok', 'text': extract_docx(path), 'method': 'Word'}
        if ext == "pdf":
            if force_ocr:
                kind, txt = _do_ocr(False)
            else:
                txt = extract_pdf_text(path)
                if len((txt or "").strip()) >= _SEUIL_PDF_IMAGE:
                    return {'status': 'ok', 'text': txt, 'method': 'PDF (texte)'}
                kind, txt = _do_ocr(False)  # PDF scanné -> OCR
            if kind == 'confirm':
                return {'status': 'confirmation_required',
                        'reason': "Ce PDF est scanné (pas de texte sélectionnable). Pour le lire, son image sera envoyée à l'OCR " + _nom_moteur_cloud() + " (cloud)."}
            return {'status': 'ok', 'text': txt, 'method': 'PDF (OCR)'}
        if ext in _EXT_IMAGE:
            kind, txt = _do_ocr(True)
            if kind == 'confirm':
                return {'status': 'confirmation_required',
                        'reason': "Cette image sera envoyée à l'OCR " + _nom_moteur_cloud() + " (cloud) pour en extraire le texte."}
            return {'status': 'ok', 'text': txt, 'method': 'image (OCR)'}
        if ext == "rtf":
            return {'status': 'ok', 'text': extract_rtf(path), 'method': 'RTF'}
        if ext == "odt":
            return {'status': 'ok', 'text': extract_odt(path), 'method': 'ODT'}
        if ext == "epub":
            return {'status': 'ok', 'text': extract_epub(path), 'method': 'EPUB'}
        if ext in ("html", "htm"):
            return {'status': 'ok', 'text': extract_html_file(path), 'method': 'HTML'}
        if ext in _EXT_TEXTE:
            with open(path, encoding="utf-8", errors="replace") as f:
                return {'status': 'ok', 'text': f.read(), 'method': 'texte'}
        return {'status': 'error', 'message': f"Format non pris en charge : .{ext}"}
    except RuntimeError as e:
        return {'status': 'error', 'message': str(e)}
    except Exception as e:
        return {'status': 'error',
                'message': "Lecture impossible : " + _message_erreur_fournisseur(e)}


def ingest_file(path, filename, mistral_key=None, expiration=None, force_ocr=False):
    """Ingestion d'un fichier vers la zone de référence.

    .docx → texte ; .pdf → texte sélectionnable, sinon OCR Mistral (PDF image) ;
    image → OCR Mistral ; .txt/.md/.csv → lecture directe.
    """
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    try:
        if ext == "docx":
            texte = extract_docx(path)
        elif ext == "pdf":
            if force_ocr:
                texte = _ocr(path, mistral_key, is_image=False)
            else:
                texte = extract_pdf_text(path)
                if len((texte or "").strip()) < _SEUIL_PDF_IMAGE:
                    texte = _ocr(path, mistral_key, is_image=False)  # PDF scanné / image
        elif ext in _EXT_IMAGE:
            texte = _ocr(path, mistral_key, is_image=True)
        elif ext == "rtf":
            texte = extract_rtf(path)
        elif ext == "odt":
            texte = extract_odt(path)
        elif ext == "epub":
            texte = extract_epub(path)
        elif ext in ("html", "htm"):
            texte = extract_html_file(path)
        elif ext in _EXT_TEXTE:
            with open(path, encoding="utf-8", errors="replace") as f:
                texte = f.read()
        else:
            return {"ok": False, "erreur": f"Format non pris en charge : .{ext}"}
    except RuntimeError as e:
        # Messages déjà clairs (clé OCR manquante, dépendance, Tesseract introuvable…).
        return {"ok": False, "erreur": str(e)}
    except Exception as e:
        print(f"[ENRICH] Échec lecture fichier : {e}")
        return {"ok": False,
                "erreur": "Lecture impossible : " + _message_erreur_fournisseur(e)}
    return ingest_text(filename, texte, source="fichier:" + filename, expiration=expiration)
