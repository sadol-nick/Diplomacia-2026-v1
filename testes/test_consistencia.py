"""Conferência independente do Juiz: compara a resolução com TODAS as soluções possíveis, por força bruta.

Em cada posição sorteada, testa todas as combinações de "este movimento acontece / não acontece" e guarda as que
obedecem às regras ao mesmo tempo. Quando só existe uma, o Juiz tem de chegar a ela.
"""
import itertools
import random

from motor.dados import carregar_mapa
from motor.estado import Estado, Unidade
from motor.ordens import ler_mensagem
from motor.resolver import Resolvedor
from testes.util import REGRAS

M = carregar_mapa()
REINOS = ['London', 'Aquitaine', 'Fas']


class _Fixo(Resolvedor):
    """Resolvedor que lê os movimentos e as rotas de uma hipótese, em vez de calculá-los."""
    hipotese = None

    def resolve(self, d):
        if d[0] == 'sup':
            return self._suporte_vale(d[1])
        return self.hipotese[d]


def _posicao(rnd, centro):
    """Unidades amontoadas em volta de uma região do mapa de verdade, com ordens que se atrapalham."""
    viz = {centro}
    for _ in range(2):
        for r in list(viz):
            viz |= M.exercito.get(r, set()) | M.nau.get(r, set())
    viz = sorted(viz)
    rnd.shuffle(viz)
    e = Estado()
    e.niveis = {f: rnd.choice([0, 0, 0, 1, 2]) for f in M.feudos}
    for loc in viz[:rnd.randint(5, 9)]:
        if M.eh_mar(loc):
            tipo = 'N'
        else:
            tipo = rnd.choice('AAIKN' if M.costeiro(loc) else 'AAIK')
        e.unidades.append(Unidade(rnd.choice(REINOS + [None]), tipo, loc, passagem=False))
    return e


def _ordens(rnd, e):
    textos = {r: [] for r in REINOS}
    destino = {}
    for u in e.unidades:
        if u.reino is None:
            continue
        x = rnd.random()
        viz = sorted((M.nau if u.tipo == 'N' else M.exercito).get(u.local, ()))
        ocupadas = [v for v in viz if e.unidade_em(v)]
        if x < 0.55 and viz:
            destino[u.local] = rnd.choice(ocupadas if ocupadas and rnd.random() < 0.7 else viz)
        elif x < 0.65 and u.tipo != 'N' and M.costeiro(u.local):
            naus = [n for n in e.unidades if n.tipo == 'N' and M.eh_mar(n.local) and n.local in M.nau.get(u.local, ())]
            if naus:
                alvos = sorted(t for t in M.nau.get(naus[0].local, ()) if M.eh_terra(t) and t != u.local)
                if alvos:
                    destino[u.local] = rnd.choice(alvos)
    for u in e.unidades:
        if u.reino is None:
            continue
        def quem(v):
            return '' if v.reino == u.reino else (v.reino or 'Neutro') + ' '
        if u.local in destino:
            pas = ' (Passagem)' if rnd.random() < 0.08 else ''
            textos[u.reino].append(f'{u.tipo} {u.local}-{destino[u.local]}{pas}')
            continue
        if u.tipo == 'N' and M.eh_mar(u.local):
            cand = [v for v in e.unidades if v.tipo != 'N' and v.local in destino
                    and destino[v.local] not in M.exercito.get(v.local, ())]
            if cand and rnd.random() < 0.8:
                v = rnd.choice(cand)
                textos[u.reino].append(f'N {u.local} C {v.tipo} {quem(v)}{v.local}-{destino[v.local]}')
                continue
        alc = (M.nau if u.tipo == 'N' else M.exercito).get(u.local, ())
        cand = [v for v in e.unidades if v is not u and destino.get(v.local, v.local) in alc]
        if cand:
            v = rnd.choice(cand)
            d = f'-{destino[v.local]}' if v.local in destino else ''
            textos[u.reino].append(f'{u.tipo} {u.local} S {v.tipo} {quem(v)}{v.local}{d}')
    return [o for r in REINOS for o in ler_mensagem('\n'.join(textos[r]), r, M)]


def _solucoes(e, ordens):
    f = _Fixo(M, REGRAS, e, ordens)
    f.validar()
    dec = [('mv', l) for l in f.mov] + [('path', l) for l in f.mov if f.comboiado.get(l)]
    if len(dec) > 11:
        return None, None
    out = []
    for vals in itertools.product((False, True), repeat=len(dec)):
        f.hipotese = dict(zip(dec, vals))
        if all(f.adjudicar(d) == f.hipotese[d] for d in dec):
            out.append({l for (t, l), v in f.hipotese.items() if t == 'mv' and v})
    return out, f


def test_juiz_chega_sempre_a_solucao_das_regras():
    centros = ['Poi1', 'Gas1', 'Nav2', 'Mal3', 'Tan2', 'IBB', 'ECh', 'Bal', 'Ham1', 'Lon1', 'Tou1', 'Sev1']
    unicas = ciclos = paradoxos = 0
    for semente in range(900):
        rnd = random.Random(semente)
        e = _posicao(rnd, rnd.choice(centros))
        ordens = _ordens(rnd, e)
        sols, _ = _solucoes(e, ordens)
        if sols is None:
            continue
        textos = [(o.texto, o.reino) for o in ordens]
        res = Resolvedor(M, REGRAS, e, [ler_mensagem(t, r, M)[0] for t, r in textos]).resolver()
        juiz = set(res.movidos)
        if len(sols) == 1:
            unicas += 1
            assert juiz == sols[0], (semente, textos, juiz, sols)
        elif len(sols) > 1:
            ciclos += 1
            # movimento circular: vale a solução em que todos andam (a que contém as outras)
            assert juiz in sols and all(s <= juiz for s in sols), (semente, textos, juiz, sols)
        else:
            paradoxos += 1
        fim = list(res.unidades_finais)
        assert len(fim) == len(set(fim)) and len(fim) + len(res.retiradas) == len(e.unidades)
    assert unicas > 700, (unicas, ciclos, paradoxos)
