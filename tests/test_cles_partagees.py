# -*- coding: utf-8 -*-
"""Tests permanents — clés d'API partagées entre profils.

Constat du 03/12/2026, mesuré sur les bases réelles de Laurent : les clés
globales (`data/nimm_global.json`) n'étaient prises en compte que par le CHAT.
Tout le reste — voix Mistral, recherche Brave/Tavily, veille Exa, OCR cloud,
vidéo, musique — lisait `get_api_keys()` en direct, donc les clés du profil
seulement. Résultat : nadia héritait de anthropic/mistral/openai pour discuter,
et se voyait répondre « clé manquante » pour la voix. Et l'écran, lui, ne
regardait que le profil : il annonçait « absente » pour des clés qui marchaient.

Ce qui est verrouillé ici : l'ordre de la cascade (profil > globale >
environnement), le fait qu'une valeur vide dans le profil ne masque pas la clé
globale, l'origine annoncée par `source_api_key`, et le fait qu'AUCUN module ne
relit plus les clés du profil en direct.

Exécution : python tests/test_cles_partagees.py   (depuis la racine du projet)
"""
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

import core.database as db     # noqa: E402
import core.hub as hub         # noqa: E402

PASSED = []


def ok(nom):
    PASSED.append(nom)
    print("OK - " + nom)


class Bac:
    """Remplace les clés du profil, les clés globales et l'environnement."""

    def __init__(self, profil=None, globales=None, env=None, routing=None):
        self.profil = profil or {}
        self.globales = globales or {}
        self.env = env or {}
        self.routing = routing or {}
        self.dossier = tempfile.mkdtemp(prefix='nimm_cles_test_')
        self.fichier = os.path.join(self.dossier, 'nimm_global.json')

    def __enter__(self):
        with open(self.fichier, 'w', encoding='utf-8') as f:
            json.dump({'api_keys': self.globales, 'routing': self.routing}, f)
        self._get = db.get_api_keys
        self._fichier = db._API_KEYS_GLOBAL_FILE
        self._env = dict(os.environ)
        db.get_api_keys = lambda: dict(self.profil)
        db._API_KEYS_GLOBAL_FILE = self.fichier
        for var in db.API_KEYS_ENV.values():
            os.environ.pop(var, None)
        for provider, valeur in self.env.items():
            os.environ[db.API_KEYS_ENV[provider]] = valeur
        return self

    def __exit__(self, *a):
        db.get_api_keys = self._get
        db._API_KEYS_GLOBAL_FILE = self._fichier
        os.environ.clear()
        os.environ.update(self._env)
        return False


def test_ordre_de_la_cascade():
    """profil > globale > environnement — et une clé vide ne masque rien."""
    with Bac(profil={'anthropic': 'cle-profil', 'deepseek': '   '},
             globales={'anthropic': 'cle-globale', 'deepseek': 'cle-globale',
                       'mistral': 'cle-globale'},
             env={'mistral': 'cle-env', 'gemini': 'cle-env'}) as bac:
        eff = db.get_api_keys_effectives()
        assert eff['anthropic'] == 'cle-profil', eff
        assert eff['deepseek'] == 'cle-globale', \
            'une valeur vide dans le profil doit laisser passer la cle globale'
        assert eff['mistral'] == 'cle-globale', 'la globale passe avant l environnement'
        assert eff['gemini'] == 'cle-env', eff
        assert 'openai' not in eff, 'aucune cle ne doit etre inventee'
        assert os.path.isfile(bac.fichier)
    ok("cles : profil puis globales puis environnement, cle vide ignoree")


def test_origine_annoncee():
    """source_api_key dit d'où vient la clé — c'est ce que l'écran affiche."""
    with Bac(profil={'anthropic': 'x'}, globales={'mistral': 'y'},
             env={'gemini': 'z'}):
        assert db.source_api_key('anthropic') == 'profil'
        assert db.source_api_key('mistral') == 'globale'
        assert db.source_api_key('gemini') == 'environnement'
        assert db.source_api_key('openai') == ''
    ok("cles : origine annoncee (profil, globale, environnement, aucune)")


def test_hub_delegue_a_la_source_unique():
    """Le chat et les autres fonctions lisent la MÊME cascade."""
    with Bac(profil={'deepseek': 'p'}, globales={'mistral': 'g'}):
        assert hub._load_api_keys() == db.get_api_keys_effectives()
        assert set(hub._load_api_keys()) == {'deepseek', 'mistral'}
    ok("cles : hub._load_api_keys delegue a get_api_keys_effectives")


def test_politique_globale():
    """La politique de l'administrateur se range dans nimm_global.json."""
    with Bac(globales={'deepseek': 'cle'}) as bac:
        assert db.get_politique_routing() == {}, 'politique vide au depart'
        db.set_politique_routing({'chat': 'deepseek', 'image': 'gemini'})
        assert db.get_politique_routing() == {'chat': 'deepseek', 'image': 'gemini'}
        # Fusion : une autre tâche ne doit pas effacer les précédentes.
        db.set_politique_routing({'documents': 'mistral'})
        assert db.get_politique_routing()['chat'] == 'deepseek'
        assert db.get_politique_routing()['documents'] == 'mistral'
        # Chaîne vide = retirer la tâche ; None = ne rien toucher.
        db.set_politique_routing({'image': '', 'chat': None})
        politique = db.get_politique_routing()
        assert 'image' not in politique and politique['chat'] == 'deepseek', politique
        # Les clés du même fichier survivent à l'écriture de la politique.
        contenu = json.load(open(bac.fichier, encoding='utf-8'))
        assert contenu['api_keys']['deepseek'] == 'cle', contenu
    ok("politique : enregistree, fusionnee, retirable, cles preservees")


def test_politique_passe_devant_le_profil():
    """La politique s'applique aux AUTRES profils ; l'administrateur garde les siens."""
    with Bac(routing={'chat': 'deepseek', 'image': 'gemini', 'documents': 'mistral'}):
        ancien_get, ancien_admin = hub.get_setting, hub.is_current_user_admin
        hub.get_setting = lambda k, d=None: {
            'provider': 'mistral', 'provider_routing': '{"chat": {"provider": "anthropic"}}'
        }.get(k, d)
        try:
            # 1) Profil ordinaire : la politique gagne.
            hub.is_current_user_admin = lambda: False
            routing = hub._load_provider_routing()
            assert routing['chat'] == 'deepseek', routing
            assert routing['image'] == 'gemini', routing
            settings = {'provider': 'mistral', 'model': 'mistral-small-latest',
                        'provider_routing': routing}
            prov, model = hub.get_task_provider_model('chat', settings)
            assert prov == 'deepseek', (prov, model)
            # Modèle None = celui par défaut du fournisseur (le moteur le résout),
            # sinon on enverrait un modèle Mistral à DeepSeek.
            assert model is None, (prov, model)
            # Le repli reste possible pour les tâches hors politique.
            assert routing['titre'] == {}, routing
            # 2) Administrateur : sa politique ne se retourne pas contre lui.
            hub.is_current_user_admin = lambda: True
            routing_admin = hub._load_provider_routing()
            assert routing_admin['chat'] != 'deepseek', routing_admin
        finally:
            hub.get_setting, hub.is_current_user_admin = ancien_get, ancien_admin
    ok("politique : appliquee aux autres profils, pas a l administrateur")


def test_verrouillage_administrateur():
    """Clés globales, politique et routage : l'administrateur seul écrit."""
    main = open(os.path.join(RACINE, 'main.py'), encoding='utf-8').read()
    assert "Seul le profil administrateur définit la politique" in main, \
        'la politique doit etre refusee aux non-administrateurs (403)'
    assert "Seul le profil administrateur peut modifier les clés globales" in main, \
        'les cles globales doivent etre refusees aux non-administrateurs'
    assert 'ignorees = sorted([k for k in utiles if k in fournies])' in main, \
        'une cle fournie par le serveur ne doit pas etre enregistree par un profil'
    assert "refusees = sorted([k for k in updates if k in politique])" in main, \
        'une tache fixee par la politique ne doit pas etre modifiee par un profil'
    assert '/api/settings/policy' in main
    enr = open(os.path.join(RACINE, 'modules', 'enrichissement.py'),
               encoding='utf-8').read()
    assert 'def _moteur_documents' in enr and "== 'local'" in enr, \
        'la politique documents doit etre lue par l OCR'
    ok("politique : ecritures reservees a l administrateur, OCR branche dessus")


def test_vision_deepseek_route():
    """Choisir DeepSeek pour la vision ne doit pas retomber en silence sur Gemini.

    `deepseek-flash` accepte les images (Vision ✓ sur la page de tarifs de l'API
    DeepSeek, vérifiée le 03/12/2026) et `_call_openai_compat` savait déjà les
    envoyer. `call_vision` ne connaissait pas le fournisseur : tout choix inconnu
    partait sur Gemini, sans le dire.
    """
    import asyncio
    import core.engine as eng

    appels = {}

    async def faux_call_llm(**kw):
        appels['provider'] = kw.get('provider')
        appels['images'] = kw.get('images')
        return 'description'

    ancien = eng.call_llm
    eng.call_llm = faux_call_llm
    try:
        asyncio.run(eng.call_vision('AAAA', 'image/png', 'décris', 'deepseek', {'deepseek': 'x'}))
    finally:
        eng.call_llm = ancien
    assert appels.get('provider') == 'deepseek', appels
    assert appels.get('images'), 'les images doivent etre transmises au fournisseur'
    ok("vision : DeepSeek route vers le moteur, pas vers Gemini")


def test_plus_aucune_lecture_en_direct():
    """Aucun module ne doit relire les clés du profil pour s'en servir."""
    fautifs = []
    cibles = ('modules/tts.py', 'modules/websearch.py', 'modules/veille.py',
              'modules/coanimm_ops.py', 'main.py')
    for chemin in cibles:
        source = open(os.path.join(RACINE, chemin.replace('/', os.sep)),
                      encoding='utf-8').read()
        # `get_api_keys()` nu, mais PAS l'alias `_db_get_api_keys()` (sauvegarde).
        if re.search(r'(?<![\w])get_api_keys\(\)', source):
            fautifs.append(chemin)
    assert not fautifs, ('lecture des cles du profil sans cascade : '
                         + ', '.join(fautifs))
    ok("cles : voix, recherche, veille, OCR et routes passent par la cascade")


def test_sauvegarde_reste_sur_le_profil():
    """Enregistrer une clé ne doit PAS recopier les clés globales dans le profil."""
    main = open(os.path.join(RACINE, 'main.py'), encoding='utf-8').read()
    assert 'existing = _db_get_api_keys()' in main, \
        'la sauvegarde doit relire les cles du PROFIL (alias brut)'
    assert 'keys = get_api_keys_effectives()' in main, \
        'le statut affiche doit refleter les cles effectives'
    assert '/api/settings/api-keys/sources' in main, \
        'la route qui dit l origine des cles a disparu'
    ok("cles : sauvegarde sur le profil, statut et origine sur les effectives")


if __name__ == '__main__':
    for fn in (test_ordre_de_la_cascade, test_origine_annoncee,
               test_hub_delegue_a_la_source_unique, test_politique_globale,
               test_politique_passe_devant_le_profil, test_verrouillage_administrateur,
               test_vision_deepseek_route,
               test_plus_aucune_lecture_en_direct,
               test_sauvegarde_reste_sur_le_profil):
        fn()
    print()
    print("TOUS LES TESTS PASSENT (" + str(len(PASSED)) + " scenarios).")

