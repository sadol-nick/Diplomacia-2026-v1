"""Teste de estresse: partidas inteiras com ordens aleatórias, nos mapas de 6, 5 e 4 jogadores.

Confere a cada fase: uma unidade por região, unidades só em regiões existentes e do meio certo,
donos de Feudo válidos, limites de Recrutamento respeitados e nenhuma exceção no motor.
Uso:  python testes/estresse.py [partidas por mapa]
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from motor import economia, turno                       # noqa: E402
from motor.dados import carregar_mapa, carregar_regras  # noqa: E402
from motor.estado import estado_inicial                  # noqa: E402

R = carregar_regras()


def ataque_coordenado(m, e, r, rnd):
    """Escolhe uma região vizinha que não é sua, manda uma unidade entrar e todas as vizinhas apoiarem."""
    meus = [u for u in e.unidades if u.reino == r]
    alvos = {}
    for u in meus:
        for d in (m.nau if u.tipo == 'N' else m.exercito).get(u.local, ()):
            ocup = e.unidade_em(d)
            if ocup is None or ocup.reino != r:
                alvos.setdefault(d, []).append(u)
    if not alvos:
        return None
    castelos = [d for d in alvos if d in m.territorios and m.territorios[d]['castelo']]
    alvo = rnd.choice(sorted(castelos or alvos))
    vizinhos = alvos[alvo]
    atac = rnd.choice(vizinhos)
    L = [f'{atac.tipo} {atac.local}-{alvo}']
    for u in meus:
        if u is atac:
            continue
        pode = alvo in (m.nau if u.tipo == 'N' else m.exercito).get(u.local, ())
        L.append(f'{u.tipo} {u.local} S {atac.tipo} {atac.local}-{alvo}' if pode else f'{u.tipo} {u.local} E')
    return '\n'.join(L)


def ordens_fase2(m, e, r, rnd):
    if rnd.random() < 0.6:
        t = ataque_coordenado(m, e, r, rnd)
        if t:
            return t
    L = []
    meus = [u for u in e.unidades if u.reino == r]
    for u in meus:
        viz = sorted((m.nau if u.tipo == 'N' else m.exercito).get(u.local, ()))
        x = rnd.random()
        if x < 0.45 and viz:
            L.append(f'{u.tipo} {u.local}-{rnd.choice(viz)}')
        elif x < 0.65 and len(meus) > 1:
            o = rnd.choice([v for v in meus if v is not u])
            alvo = sorted((m.nau if o.tipo == 'N' else m.exercito).get(o.local, ()))
            if alvo and rnd.random() < 0.5:
                L.append(f'{u.tipo} {u.local} S {o.tipo} {o.local}-{rnd.choice(alvo)}')
            else:
                L.append(f'{u.tipo} {u.local} S {o.tipo} {o.local}')
        elif x < 0.7:
            L.append(f'{u.tipo} {u.local}-ZZZ9')                                   # ordem inválida de propósito
        else:
            L.append(f'{u.tipo} {u.local} E')
    if rnd.random() < 0.3:
        L.append('Bom dia, aliado! Vamos atacar juntos?')                          # conversa
    return '\n'.join(L)


def ordens_fase3(m, e, r, rnd):
    L = []
    for p in e.retiradas:
        if p['reino'] != r:
            continue
        if p['opcoes'] and rnd.random() < 0.8:
            L.append(f"{p['tipo']} {p['local']}-{rnd.choice(p['opcoes'])}")
        else:
            L.append(f"{p['tipo']} {p['local']} D")
    if e.estacao == 'Outono':
        for f in e.feudos_de(r):
            c = m.feudos[f].castelo
            if e.unidade_em(c) is None and rnd.random() < 0.6:
                tipo = rnd.choice('AAIKN' if m.territorios[c]['costeiro'] else 'AAIK')
                L.append(f'{tipo} M {c}' if rnd.random() < 0.15 else f'{tipo} {c}')
        if rnd.random() < 0.3 and e.feudos_de(r):
            L.append(f'ETN {rnd.choice(e.feudos_de(r))}')
        outros = [x for x in m.reinos if x != r and x not in e.eliminados]
        if rnd.random() < 0.2 and outros:
            L.append(f'Transferir {rnd.randint(1, 6)} Coroas a {rnd.choice(outros)}')
        for u in [u for u in e.unidades if u.reino == r]:
            if rnd.random() < 0.03:
                L.append(f'{u.tipo} {u.local} D')
    return '\n'.join(L)


def textos_aleatorios(rnd, m, e):
    """Um texto de ordens por Reino para a fase em que a posição está."""
    f = ordens_fase2 if e.fase == 'ordens' else ordens_fase3
    return {r: f(m, e, r, rnd) for r in sorted(m.reinos) if r not in e.eliminados and r not in e.depostos}


def conferir(m, e, rotulo):
    locais = [u.local for u in e.unidades]
    assert len(locais) == len(set(locais)), f'{rotulo}: duas unidades na mesma região'
    for u in e.unidades:
        assert u.local in m.territorios or u.local in m.mares, f'{rotulo}: região inexistente {u.local}'
        if u.tipo == 'N':
            assert u.local in m.mares or m.territorios[u.local]['costeiro'], f'{rotulo}: Nau em terra {u.local}'
        else:
            assert u.local in m.territorios, f'{rotulo}: unidade terrestre no mar {u.local}'
    for f, dono in e.donos.items():
        assert f in m.feudos and (dono is None or dono in m.reinos), f'{rotulo}: dono inválido {f}={dono}'
    for r in m.reinos:
        if r in e.eliminados:
            continue
        reg = sum(R.unidades[u.tipo].custo_recrutamento for u in e.unidades if u.reino == r and not u.merc)
        assert reg <= economia.recrutamento(m, R, e, r) + 1e-9 or e.fase != 'ordens' or e.estacao != 'Primavera', \
            f'{rotulo}: {r} acima do Recrutamento'


def partida(m, e, semente):
    rnd = random.Random(semente)
    n_fases = 0
    while e.fase != 'encerrada':
        rot = f'{m.pasta} semente {semente} T{e.turno}'
        textos = {r: ordens_fase2(m, e, r, rnd) for r in m.reinos if r not in e.eliminados and rnd.random() < 0.9}
        e, _ = turno.fase_ordens(m, R, e, textos)
        conferir(m, e, rot + ' após Fase 2')
        textos = {r: ordens_fase3(m, e, r, rnd) for r in m.reinos if r not in e.eliminados}
        e, rel3, _ = turno.fase_retiradas_e_atualizacao(m, R, e, textos)
        conferir(m, e, rot + ' após Fase 3')
        n_fases += 2
        assert n_fases < 200
    assert rel3.get('placar') and rel3.get('revelacao') is not None
    return e


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    c5, c4 = R.p['jogadores']['com_5'], R.p['jogadores']['com_4']
    m6, m4 = carregar_mapa(), carregar_mapa(c4['mapa'])
    casos = [('6 jogadores', m6, lambda: estado_inicial(m6, R)),
             ('5 jogadores', m6, lambda: estado_inicial(m6, R, sem_jogador=c5['sem_jogador'], guarnicoes=c5['guarnicoes'])),
             ('4 jogadores', m4, lambda: estado_inicial(m4, R, arquivo=c4['posicao']))]
    for nome, m, novo in casos:
        for s in range(n):
            e = partida(m, novo(), s)
            vivos = [r for r in m.reinos if r not in e.eliminados and r not in e.sem_jogador]
            feudos = {r: len(e.feudos_de(r)) for r in vivos}
            print(f'{nome}, partida {s}: {e.turno} turnos, Feudos no fim {feudos}')
    print('ok')


if __name__ == '__main__':
    main()
