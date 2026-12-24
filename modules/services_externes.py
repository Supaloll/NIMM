# ============================================
# NIMM — modules/services_externes.py
# Services externes interrogés à la demande :
#   - INSEE Sirene 3.11 (clé d'intégration du portail portail-api.insee.fr)
#   - Annuaire de l'administration, service-public.gouv.fr (sans clé)
# La clé est reçue en argument : le module ne lit ni la base ni les réglages.
# Toute fonction rend un texte lisible, jamais une exception.
# ============================================

import json
import re

import httpx

_DELAI = 10.0
_SIRENE = "https://api.insee.fr/api-sirene/3.11"
_ANNUAIRE = ("https://api-lannuaire.service-public.gouv.fr/api/explore/v2.1/"
             "catalog/datasets/api-lannuaire-administration/records")


def _joindre(*morceaux) -> str:
    return " ".join(str(m).strip() for m in morceaux if m and str(m).strip())


# ══════════════════════════════════════════
# INSEE SIRENE
# ══════════════════════════════════════════

def requete_nom_sirene(saisie: str) -> str:
    """Construit la requête multicritère Sirene à partir d'un nom saisi.

    Un mot : recherche par début de mot. Plusieurs mots : expression entre
    guillemets (sans quoi seul le premier mot reste rattaché au champ), plus
    la lecture « prénom puis nom » pour les entrepreneurs individuels.
    """
    mots = re.sub(r'[+\-&|!(){}\[\]^"~*?:\\/]', ' ', saisie or '').split()
    if not mots:
        return ''
    if len(mots) == 1:
        return f'denominationUniteLegale:{mots[0]}* OR nomUniteLegale:{mots[0]}*'
    phrase = ' '.join(mots)
    reste = ' '.join(mots[1:])
    return (f'denominationUniteLegale:"{phrase}" OR nomUniteLegale:"{phrase}" '
            f'OR (prenom1UniteLegale:"{mots[0]}" AND nomUniteLegale:"{reste}")')


def _periode_courante(bloc: dict, cle: str) -> dict:
    """Les variables historisées vivent dans des périodes ; la courante n'a pas de fin."""
    periodes = bloc.get(cle) or []
    for periode in periodes:
        if not periode.get("dateFin"):
            return periode
    return periodes[0] if periodes else {}


def _nom_unite(unite: dict) -> str:
    return (unite.get("denominationUniteLegale")
            or _joindre(unite.get("prenom1UniteLegale"), unite.get("nomUniteLegale"))
            or "nom non communiqué")


def _adresse_etablissement(etab: dict) -> str:
    a = etab.get("adresseEtablissement") or {}
    return _joindre(a.get("numeroVoieEtablissement"), a.get("typeVoieEtablissement"),
                    a.get("libelleVoieEtablissement"), a.get("codePostalEtablissement"),
                    a.get("libelleCommuneEtablissement"))


def formater_siret(etab: dict) -> str:
    unite = etab.get("uniteLegale") or {}
    ferme = _periode_courante(etab, "periodesEtablissement").get("etatAdministratifEtablissement") == "F"
    lignes = [_nom_unite(unite),
              f"SIRET\u00a0: {etab.get('siret', '')}",
              f"Adresse\u00a0: {_adresse_etablissement(etab) or 'non communiquée'}",
              f"Activité (NAF)\u00a0: {unite.get('activitePrincipaleUniteLegale') or 'non communiquée'}"]
    if ferme:
        lignes.append("Attention\u00a0: établissement fermé.")
    return "\n".join(lignes)


def formater_siren(unite: dict) -> str:
    periode = _periode_courante(unite, "periodesUniteLegale")
    fusion = {**unite, **periode}
    lignes = [_nom_unite(fusion),
              f"SIREN\u00a0: {unite.get('siren', '')}",
              f"Activité (NAF)\u00a0: {fusion.get('activitePrincipaleUniteLegale') or 'non communiquée'}",
              f"Tranche d'effectifs (code INSEE)\u00a0: {unite.get('trancheEffectifsUniteLegale') or 'non communiquée'}"]
    if fusion.get("etatAdministratifUniteLegale") == "C":
        lignes.append("Attention\u00a0: unité légale cessée.")
    return "\n".join(lignes)


def formater_liste_sirene(etabs: list, saisie: str) -> str:
    lignes = [f"Résultats Sirene pour «\u00a0{saisie}\u00a0»\u00a0:"]
    for etab in etabs[:5]:
        unite = etab.get("uniteLegale") or {}
        ferme = _periode_courante(etab, "periodesEtablissement").get("etatAdministratifEtablissement") == "F"
        lignes.append(
            f"• {_nom_unite(unite)} — SIRET {etab.get('siret', '')} — "
            f"{_adresse_etablissement(etab) or 'adresse non communiquée'} — "
            f"NAF {unite.get('activitePrincipaleUniteLegale') or '?'}"
            + (" — fermé" if ferme else ""))
    return "\n".join(lignes)


async def chercher_sirene(saisie: str, cle: str) -> str:
    saisie = (saisie or "").strip()
    if not saisie:
        return "[Requête vide]"
    if not cle:
        return ("[Clé INSEE Sirene non configurée — la renseigner dans "
                "Paramètres > Services externes]")
    entetes = {"X-INSEE-Api-Key-Integration": cle.strip(), "Accept": "application/json"}
    compact = saisie.replace(" ", "").replace("\u00a0", "")
    numero = compact if compact.isdigit() and len(compact) in (9, 14) else ""
    try:
        async with httpx.AsyncClient(timeout=_DELAI, headers=entetes) as client:
            if numero:
                chemin = "siret" if len(numero) == 14 else "siren"
                r = await client.get(f"{_SIRENE}/{chemin}/{numero}")
            else:
                q = requete_nom_sirene(saisie)
                if not q:
                    return "[Requête vide]"
                r = await client.get(f"{_SIRENE}/siret", params={"q": q, "nombre": "5"})
        if r.status_code in (401, 403):
            return (f"[Sirene refuse la clé (code {r.status_code}). Vérifier sur "
                    "portail-api.insee.fr que la clé est celle d'une application "
                    "abonnée à l'API Sirene]")
        if r.status_code == 429:
            return "[Sirene\u00a0: trop de demandes, réessayer dans une minute]"
        if r.status_code == 404:
            return f"Aucun résultat Sirene pour «\u00a0{saisie}\u00a0»."
        if r.status_code != 200:
            return f"[Erreur Sirene\u00a0: code {r.status_code}]"
        donnees = r.json()
        if len(numero) == 14:
            return formater_siret(donnees.get("etablissement") or {})
        if len(numero) == 9:
            return formater_siren(donnees.get("uniteLegale") or {})
        etabs = donnees.get("etablissements") or []
        if not etabs:
            return f"Aucun résultat Sirene pour «\u00a0{saisie}\u00a0»."
        return formater_liste_sirene(etabs, saisie)
    except Exception as e:
        return f"[Erreur Sirene\u00a0: {e}]"


# ══════════════════════════════════════════
# ANNUAIRE DU SERVICE PUBLIC
# ══════════════════════════════════════════

def _liste(valeur) -> list:
    """L'annuaire livre ses champs composés sous forme de texte JSON."""
    if isinstance(valeur, str):
        try:
            valeur = json.loads(valeur)
        except ValueError:
            return [valeur] if valeur.strip() else []
    if isinstance(valeur, list):
        return valeur
    return [valeur] if valeur else []


def _valeurs(valeur) -> str:
    sorties = []
    for element in _liste(valeur):
        texte = element.get("valeur") if isinstance(element, dict) else element
        if texte:
            sorties.append(str(texte))
    return ", ".join(sorties)


def _adresses(valeur) -> str:
    adresses = [a for a in _liste(valeur) if isinstance(a, dict)]
    # L'adresse physique d'abord : c'est celle où l'on se rend.
    adresses.sort(key=lambda a: a.get("type_adresse") != "Adresse")
    if not adresses:
        return ""
    a = adresses[0]
    return _joindre(a.get("complement1"), a.get("complement2"), a.get("numero_voie"),
                    a.get("service_distribution"), a.get("code_postal"), a.get("nom_commune"))


def _horaires(valeur) -> str:
    plages = []
    for p in _liste(valeur):
        if not isinstance(p, dict):
            continue
        debut, fin = p.get("nom_jour_debut", ""), p.get("nom_jour_fin", "")
        jours = debut if not fin or fin == debut else f"{debut} à {fin}"
        heures = []
        for n in ("1", "2"):
            de, a = p.get(f"valeur_heure_debut_{n}"), p.get(f"valeur_heure_fin_{n}")
            if de and a:
                heures.append(f"{str(de)[:5]} à {str(a)[:5]}")
        texte = f"{jours} {' et '.join(heures)}".strip()
        if p.get("commentaire"):
            texte += f" ({p['commentaire']})"
        if texte:
            plages.append(texte)
    return "\u00a0; ".join(plages)


def requete_annuaire(saisie: str) -> str:
    """Recherche plein texte : la saisie est citée, donc sans effet sur la syntaxe."""
    propre = " ".join(re.sub(r'["\\]', ' ', saisie or '').split())
    return f'"{propre}"' if propre else ""


def formater_annuaire(resultats: list, saisie: str) -> str:
    blocs = [f"Annuaire du service public, résultats pour «\u00a0{saisie}\u00a0»\u00a0:"]
    for r in resultats[:5]:
        lignes = [r.get("nom") or "Organisme sans nom"]
        for libelle, texte in (
                ("Adresse", _adresses(r.get("adresse"))),
                ("Téléphone", _valeurs(r.get("telephone"))),
                ("Courriel", _valeurs(r.get("adresse_courriel"))),
                ("Site", _valeurs(r.get("site_internet"))),
                ("Horaires", _horaires(r.get("plage_ouverture"))),
                ("Fiche officielle", r.get("url_service_public") or "")):
            if texte:
                lignes.append(f"{libelle}\u00a0: {texte}")
        blocs.append("\n".join(lignes))
    return "\n\n".join(blocs)


async def chercher_annuaire(saisie: str) -> str:
    saisie = (saisie or "").strip()
    where = requete_annuaire(saisie)
    if not where:
        return "[Requête vide]"
    try:
        async with httpx.AsyncClient(timeout=_DELAI, headers={"User-Agent": "NIMM/1.0"}) as client:
            r = await client.get(_ANNUAIRE, params={"where": where, "limit": "5"})
        if r.status_code != 200:
            return f"[Erreur annuaire du service public\u00a0: code {r.status_code}]"
        resultats = r.json().get("results") or []
        if not resultats:
            return (f"Aucun organisme trouvé pour «\u00a0{saisie}\u00a0». "
                    "Essayer avec le type d'organisme et la commune.")
        return formater_annuaire(resultats, saisie)
    except Exception as e:
        return f"[Erreur annuaire du service public\u00a0: {e}]"
