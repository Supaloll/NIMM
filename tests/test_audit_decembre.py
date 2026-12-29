# -*- coding: utf-8 -*-
"""Verrouille les corrections de l'audit du 28/12/2026 (hors-ligne).

Plusieurs chemins de NIMM sont calculés depuis l'emplacement des sources
(images, musiques, vidéos, coach). Les essais (audit_decembre_corps.py)
tournent donc sur une COPIE du code, que ce fichier soit lancé avec python ou
par pytest : aucune écriture ne peut atteindre les données de ce dossier.
"""
import os
import shutil
import subprocess
import sys
import tempfile

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _lancer_sur_copie() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as copie:
        sans = shutil.ignore_patterns('__pycache__', '*.db*', '*.log')
        for nom in ('core', 'modules', 'frontend', 'tests'):
            shutil.copytree(os.path.join(RACINE, nom), os.path.join(copie, nom), ignore=sans)
        for nom in os.listdir(RACINE):
            if nom.endswith('.py'):
                shutil.copy2(os.path.join(RACINE, nom), copie)
        os.makedirs(os.path.join(copie, 'data'))
        return subprocess.call(
            [sys.executable, os.path.join(copie, 'tests', 'audit_decembre_corps.py')],
            env=dict(os.environ, NIMM_TEST_COPIE='1'))


def test_audit_decembre():
    assert _lancer_sur_copie() == 0


if __name__ == '__main__':
    sys.exit(_lancer_sur_copie())
