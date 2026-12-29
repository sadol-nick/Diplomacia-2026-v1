"""Gera docs/ antes de existir partida: página inicial, simulador em modo de treino, regras e mapas.

Serve para a página funcionar assim que o GitHub Pages for ligado, antes dos segredos. Depois a rotina assume:
    python ferramentas/preparar_pagina.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from motor import site                                      # noqa: E402
from motor.dados import carregar_regras                      # noqa: E402

site.publicar_aguardando(carregar_regras())
print('docs/ pronta:', sum(len(f) for _, _, f in os.walk(site.DOCS)), 'arquivos')
