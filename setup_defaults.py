# -*- coding: utf-8 -*-
"""Appelé par les installateurs : note la voix et la recherche par le sens
choisies, appliquées ensuite à chaque nouveau profil.

Usage : python setup_defaults.py <voix> <true|false>
"""
import json
import os
import sys

FICHIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'install_defaults.json')


def main(arguments: list) -> int:
    if len(arguments) != 2 or arguments[1] not in ('true', 'false'):
        print("Usage : setup_defaults.py <voix> <true|false>")
        return 1
    os.makedirs(os.path.dirname(FICHIER), exist_ok=True)
    with open(FICHIER, 'w', encoding='utf-8') as f:
        json.dump({'tts_voice': arguments[0], 'embeddings_enabled': arguments[1]}, f)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
