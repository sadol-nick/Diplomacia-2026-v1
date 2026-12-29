"""Uma partida inteira com ordens aleatórias em cada mapa (6, 5 e 4 jogadores). Mais partidas: python testes/estresse.py N"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import estresse  # noqa: E402


def test_partidas_aleatorias_completas():
    c5, c4 = estresse.R.p['jogadores']['com_5'], estresse.R.p['jogadores']['com_4']
    m6, m4 = estresse.carregar_mapa(), estresse.carregar_mapa(c4['mapa'])
    for m, e in ((m6, estresse.estado_inicial(m6, estresse.R)),
                 (m6, estresse.estado_inicial(m6, estresse.R, sem_jogador=c5['sem_jogador'], guarnicoes=c5['guarnicoes'])),
                 (m4, estresse.estado_inicial(m4, estresse.R, arquivo=c4['posicao']))):
        fim = estresse.partida(m, e, 11)
        assert fim.fase == 'encerrada'
