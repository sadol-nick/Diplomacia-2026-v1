"""Linha de comando.

  python -m motor iniciar [--5]                cria partida/estado/atual.json a partir da posição inicial
                                               (--5 ou --4: partida com 5 ou 4 jogadores)
  python -m motor ordens PASTA                 resolve a Fase 2 com os arquivos PASTA/<Reino>.txt
  python -m motor retiradas PASTA              resolve a Fase 3 (e a 4, no Outono) com PASTA/<Reino>.txt
  python -m motor conferir REINO ARQUIVO       mostra como cada ordem foi lida e se é válida agora
  python -m motor situacao                     tabela pública de cada Reino
  python -m motor mapa [ARQUIVO.jpg]           desenha o mapa do estado atual
  python -m motor pdf                          refaz o PDF do último turno encerrado
  python -m motor depor REINO                  Deposição Real (jogador abandonou a partida)

  --sem-mapa (em retiradas): não desenha o mapa (o desenho leva cerca de 2 minutos)
"""
import json
import os
import sys

from .dados import carregar_mapa, carregar_regras, RAIZ, resolver_reino
from .estado import Estado, estado_inicial
from . import turno, economia, relatorio
from .ordens import ler_mensagem
from .resolver import Resolvedor

ATUAL = os.path.join(RAIZ, 'partida', 'estado', 'atual.json')


def _textos(mapa, pasta):
    out = {}
    for nome in sorted(os.listdir(pasta)):
        if not nome.endswith('.txt'):
            continue
        reino = resolver_reino(mapa, os.path.splitext(nome)[0])
        with open(os.path.join(pasta, nome), encoding='utf-8') as fh:
            out[reino] = fh.read()
    return out


def _arquivar(estado, sufixo):
    p = os.path.join(RAIZ, 'partida', 'estado', f'T{estado.turno:02d}_{estado.estacao}_{estado.ano}_{sufixo}.json')
    estado.salvar(p)
    estado.salvar(ATUAL)
    return p


def _pdf(mapa, regras, antes, depois, rel3, base, desenhar=True):
    from . import saidas
    r = saidas.fechar_turno(mapa, regras, depois, rel3, base, desenhar)
    print('PDF salvo em', r['pdf'])


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    mapa, regras = carregar_mapa(), carregar_regras()
    cmd = argv[0]
    if cmd == 'iniciar':
        if os.path.exists(ATUAL) and '--forcar' not in argv:
            print('já existe uma partida em andamento (use --forcar para recomeçar)')
            return 1
        n = 5 if '--5' in argv else 4 if '--4' in argv else 6
        c = regras.p['jogadores'].get(f'com_{n}', {})
        mapa = carregar_mapa(c.get('mapa', 'mapa'))
        e = estado_inicial(mapa, regras, arquivo=c.get('posicao', 'partida/posicao_inicial.csv'),
                           sem_jogador=c.get('sem_jogador', ()), guarnicoes=c.get('guarnicoes'))
        print('estado inicial salvo em', _arquivar(e, 'inicio'))
        return 0
    e = Estado.abrir(ATUAL)
    if e.mapa != mapa.pasta:
        mapa = carregar_mapa(e.mapa)
    if cmd == 'ordens':
        novo, rel = turno.fase_ordens(mapa, regras, e, _textos(mapa, argv[1]))
        arq = _arquivar(novo, 'apos_ordens')
        relatorio.escrever(rel, None, novo, mapa, regras, 'fase2')
        print('estado salvo em', arq)
    elif cmd == 'retiradas':
        antes = e
        novo, rel, priv = turno.fase_retiradas_e_atualizacao(mapa, regras, e, _textos(mapa, argv[1]))
        arq = _arquivar(novo, 'inicio')
        base = relatorio.escrever(rel, priv, novo, mapa, regras, 'fase3')
        print('estado salvo em', arq)
        _pdf(mapa, regras, antes, novo, rel, base, desenhar='--sem-mapa' not in argv)
    elif cmd == 'mapa':
        from . import desenho
        saida = argv[1] if len(argv) > 1 and not argv[1].startswith('--') else os.path.join(RAIZ, 'partida', 'relatorios', f'T{e.turno:02d}_{e.estacao}_{e.ano}_inicio.jpg')
        os.makedirs(os.path.dirname(saida), exist_ok=True)
        desenho.desenhar(mapa, regras, e, saida, f'Turno {e.turno} · {e.estacao} de {e.ano} · início')
        print('mapa salvo em', saida)
    elif cmd == 'pdf':
        pasta = os.path.join(RAIZ, 'partida', 'relatorios')
        ult = sorted(f for f in os.listdir(pasta) if f.endswith('_fase3.json'))[-1]
        rel = json.load(open(os.path.join(pasta, ult), encoding='utf-8'))
        _pdf(mapa, regras, None, e, rel, os.path.join(pasta, ult[:-5]), desenhar=False)
    elif cmd == 'conferir':
        reino = resolver_reino(mapa, argv[1])
        with open(argv[2], encoding='utf-8') as fh:
            ords = ler_mensagem(fh.read(), reino, mapa)
        rv = Resolvedor(mapa, regras, e, ords)
        rv.validar()
        for o in ords:
            print(f'{o.texto:40s} -> {o.status or "ok"} {o.motivo}')
    elif cmd == 'depor':
        reino = resolver_reino(mapa, argv[1])
        for x in economia.depor(e, reino, regras):
            print(x)
        _arquivar(e, 'deposicao_' + reino)
    elif cmd == 'situacao':
        print(json.dumps(economia.indicadores(mapa, regras, e), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
