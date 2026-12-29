# -*- coding: utf-8 -*-
"""Fait annoncer un profil aux scripts qui interrogent un NIMM en marche.

Depuis le 29/12/2026, NIMM refuse une demande qui ne désigne aucun profil.
Importer ce module suffit : l'en-tête X-User-ID est ajouté aux demandes
adressées à ce poste, et à elles seules.

    Windows :        set NIMM_TEST_PROFIL=essai
    macOS / Linux :  export NIMM_TEST_PROFIL=essai

Ces scripts écrivent dans le profil désigné : prendre un profil d'essai,
sans PIN, jamais le profil de quelqu'un.
"""
import os
import sys
import urllib.request
from urllib.parse import urlsplit

PROFIL = os.environ.get('NIMM_TEST_PROFIL', '').strip()
_LOCAL = ('localhost', '127.0.0.1', '::1')


def _local(adresse) -> bool:
    return urlsplit(str(adresse)).hostname in _LOCAL


def _installer():
    try:
        import requests
    except ImportError:
        requests = None
    if requests:
        origine_requests = requests.Session.request

        def request(self, method, url, *args, **kwargs):
            if _local(url):
                kwargs['headers'] = {'X-User-ID': PROFIL, **(kwargs.get('headers') or {})}
            return origine_requests(self, method, url, *args, **kwargs)

        requests.Session.request = request

    try:
        import httpx
    except ImportError:
        httpx = None
    if httpx:
        envoi, envoi_async = httpx.Client.send, httpx.AsyncClient.send

        def send(self, requete, *args, **kwargs):
            if _local(requete.url):
                requete.headers.setdefault('X-User-ID', PROFIL)
            return envoi(self, requete, *args, **kwargs)

        async def send_async(self, requete, *args, **kwargs):
            if _local(requete.url):
                requete.headers.setdefault('X-User-ID', PROFIL)
            return await envoi_async(self, requete, *args, **kwargs)

        httpx.Client.send, httpx.AsyncClient.send = send, send_async

    ouverture = urllib.request.OpenerDirector.open

    def ouvrir(self, demande, *args, **kwargs):
        if isinstance(demande, str):
            demande = urllib.request.Request(demande)
        if _local(demande.full_url) and not demande.has_header('X-user-id'):
            demande.add_header('X-User-ID', PROFIL)
        return ouverture(self, demande, *args, **kwargs)

    urllib.request.OpenerDirector.open = ouvrir


if PROFIL:
    _installer()
else:
    print("[essais] NIMM_TEST_PROFIL n'est pas défini : NIMM refusera les demandes. "
          "Indiquer un profil d'essai sans PIN.", file=sys.stderr)
