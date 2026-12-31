"""Desenha o mapa inicial de uma partida:  python ferramentas/desenhar_inicio.py 6 mapa.jpg   (4, 5 ou 6 jogadores)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from motor import desenho                                    # noqa: E402
from motor.dados import carregar_mapa, carregar_regras        # noqa: E402
from motor.estado import estado_inicial                       # noqa: E402

n, saida = int(sys.argv[1]), sys.argv[2]
regras = carregar_regras()
cfg = regras.p['jogadores'].get(f'com_{n}', {})
mapa = carregar_mapa(cfg.get('mapa') or 'mapa')
e = estado_inicial(mapa, regras, arquivo=cfg.get('posicao', 'partida/posicao_inicial.csv'),
                   sem_jogador=cfg.get('sem_jogador', ()), guarnicoes=cfg.get('guarnicoes'))
desenho.desenhar(mapa, regras, e, saida, f'Posição inicial · {n} jogadores')
print(saida, os.path.getsize(saida) // 1024, 'KB')
