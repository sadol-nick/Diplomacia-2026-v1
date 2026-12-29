"""Minimapas para testar a resolução independentemente do mapa da partida."""
from motor.dados import Mapa, Feudo, carregar_regras, normalizar
from motor.estado import Estado, Unidade
from motor.ordens import ler_mensagem
from motor.resolver import resolver_movimentos

REGRAS = carregar_regras()


def minimapa(terras, mares=(), terra=(), costa=(), mar=(), castelos=(), mao_unica=()):
    """terras: 'X1 X2 ...' (sufixo * = costeiro). terra: pares 'A-B' (exércitos e, se costeiros e em 'costa', Naus).
    costa: pares 'A-B' por onde a Nau anda (costa-costa ou costa-mar). mar: pares mar-mar.
    mao_unica: pares 'A>B' (corrente, só Nau). castelos: territórios que são castelo."""
    m = Mapa()
    for t in terras.split():
        cost = t.endswith('*')
        t = t.rstrip('*')
        fe = ''.join(ch for ch in t if not ch.isdigit())
        m.territorios[t] = {'feudo': fe, 'numero': int(''.join(ch for ch in t if ch.isdigit()) or 1),
                            'castelo': t in castelos, 'costeiro': cost}
        m.feudos.setdefault(fe, Feudo(fe, fe, 'teste', None, [], ''))
        m.feudos[fe].territorios.append(t)
        if t in castelos:
            m.feudos[fe].castelo = t
    for s in mares:
        m.mares[s] = s
    def lig(tab, a, b, ida_e_volta=True):
        tab.setdefault(a, set()).add(b)
        if ida_e_volta:
            tab.setdefault(b, set()).add(a)
    for p in terra:
        a, b = p.split('-')
        lig(m.exercito, a, b)
    for p in costa:
        a, b = p.split('-')
        lig(m.nau, a, b)
    for p in mar:
        a, b = p.split('-')
        lig(m.nau, a, b)
    for p in mao_unica:
        a, b = p.split('>')
        lig(m.nau, a, b, False)
    for r in list(m.territorios) + list(m.mares):
        m.apelidos[normalizar(r)] = r
    for nome in ['London', 'Aragón', 'Fas', 'Île-de-France', 'Aquitaine', 'Portugal']:
        m.reinos[nome] = {}
        m.apelidos_reino[normalizar(nome)] = nome
    m.apelidos_reino['iledefrance'] = 'Île-de-France'
    m.apelidos_reino['neutro'] = None
    return m


def jogar(mapa, unidades, ordens, niveis=None):
    """unidades: 'Reino: A X1, I X2; Outro: ...'. ordens: {'Reino': 'texto'}"""
    e = Estado()
    for bloco in unidades.split(';'):
        reino, us = bloco.split(':')
        reino = reino.strip()
        reino = None if reino == 'Neutro' else reino
        for u in us.split(','):
            t, l = u.split()
            e.unidades.append(Unidade(reino, t, l))
    e.niveis = {f: 0 for f in mapa.feudos}
    if niveis:
        e.niveis.update(niveis)
    todas = []
    for reino, txt in ordens.items():
        todas += ler_mensagem(txt, reino, mapa)
    res = resolver_movimentos(mapa, REGRAS, e, todas)
    return res


def st(res, texto):
    for o in res.ordens:
        if o.texto == texto:
            return o.status
    raise KeyError(texto)
