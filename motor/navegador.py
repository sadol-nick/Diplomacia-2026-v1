"""Ponte entre o Juiz e a página (formulário de ordens e simulador).

O navegador de cada jogador roda este mesmo código em Python (Pyodide), com as mesmas tabelas da partida. Tudo entra
e sai em JSON. Nada aqui lê ou grava a partida de verdade: cada função recebe uma posição e devolve outra.

Quem publica a página usa daqui publico(), que escolhe um a um os campos do estado que podem ser vistos por todos.
"""
import json

from . import conferencia, economia, turno
from .dados import carregar_mapa, carregar_regras, resolver_reino
from .estado import Estado, estado_inicial

_cache = {}


def _regras():
    if 'regras' not in _cache:
        _cache['regras'] = carregar_regras()
    return _cache['regras']


def _mapa(pasta):
    if pasta not in _mapas():
        raise SystemExit(f'mapa desconhecido: {pasta}')
    if pasta not in _cache:
        _cache[pasta] = carregar_mapa(pasta)
    return _cache[pasta]


def _mapas():
    return ['mapa'] + sorted({v['mapa'] for k, v in _regras().p['jogadores'].items() if isinstance(v, dict) and v.get('mapa')})


# ------------------------------------------------------------------ o que pode ser público
PUBLICOS = ('turno', 'estacao', 'ano', 'fase', 'donos', 'niveis', 'pilhados', 'retiradas', 'regioes_empate',
            'elevado_neste_turno', 'depostos', 'eliminados', 'sem_jogador', 'mapa', 'turnos_total', 'onu', 'prazo')


def publico(e):
    """Só os campos da lista. O Tesouro que vai é o estimado, que todos já veem; Transferências, ordens e e-mails não vão."""
    d = e.para_dict()
    out = {c: d[c] for c in PUBLICOS}
    out['unidades'] = [{c: u[c] for c in ('reino', 'tipo', 'local', 'merc', 'passagem')} for u in d['unidades']]
    out['tesouro_estimado'] = dict(d['tesouro_estimado'])
    out['tesouro'] = dict(d['tesouro_estimado'])
    return out


def abrir(d):
    """Estado a partir do que veio da página. Campos desconhecidos são ignorados, e o que faltar é preenchido."""
    d = d or {}
    mapa = _mapa(d.get('mapa') or 'mapa')
    base = Estado()
    limpo = {k: v for k, v in d.items() if hasattr(base, k) and k not in ('registro', 'transferencias', 'acoes_central')}
    vistos, us = set(), []
    for u in limpo.get('unidades', []):
        if u.get('tipo') in _regras().unidades and (u.get('local') in mapa.territorios or u.get('local') in mapa.mares) \
                and u['local'] not in vistos and (u.get('reino') is None or u['reino'] in mapa.reinos):
            vistos.add(u['local'])
            us.append({'reino': u.get('reino'), 'tipo': u['tipo'], 'local': u['local'], 'merc': bool(u.get('merc')),
                       'passagem': bool(u.get('passagem'))})
    limpo['unidades'] = us
    e = Estado.de_dict(limpo)
    e.donos = {f: (e.donos.get(f) if e.donos.get(f) in mapa.reinos else None) for f in mapa.feudos}
    e.niveis = {f: min(max(int(e.niveis.get(f) or 0), 0), len(_regras().niveis) - 1) for f in mapa.feudos}
    for campo in ('tesouro', 'tesouro_estimado'):
        v = getattr(e, campo)
        setattr(e, campo, {r: float(v.get(r) or 0) for r in mapa.reinos})
    return mapa, e


def posicao(n):
    """Posição inicial para 6, 5 ou 4 jogadores."""
    r = _regras()
    c = r.p['jogadores'].get(f'com_{n}', {})
    mapa = _mapa(c.get('mapa', 'mapa'))
    e = estado_inicial(mapa, r, arquivo=c.get('posicao', 'partida/posicao_inicial.csv'),
                       sem_jogador=c.get('sem_jogador', ()), guarnicoes=c.get('guarnicoes'))
    return publico(e)


# ------------------------------------------------------------------ chamadas da página
def _inicio(d):
    return posicao(int(d['jogadores']))


def _conferir(d):
    mapa, e = abrir(d['estado'])
    reino = resolver_reino(mapa, d['reino'])
    t = d.get('tesouro')
    return conferencia.conferir(mapa, _regras(), e, reino, d.get('texto') or '', None if t in (None, '') else float(t))


def _resolver(d):
    """Resolve a fase da posição recebida. Na Primavera sem retiradas, segue direto até o fim do turno, como na partida."""
    mapa, e = abrir(d['estado'])
    r = _regras()
    textos = {resolver_reino(mapa, k): v for k, v in (d.get('textos') or {}).items() if v and v.strip()}
    if e.fase == 'encerrada':
        raise SystemExit('esta partida já terminou')
    out = {'fase2': None, 'fase3': None, 'extratos': None}
    if e.fase == 'ordens':
        e, out['fase2'] = turno.fase_ordens(mapa, r, e, textos)
        textos = {}
    if e.fase == 'retiradas' and (not out['fase2'] or (e.estacao == 'Primavera' and not e.retiradas)):
        e, out['fase3'], out['extratos'] = turno.fase_retiradas_e_atualizacao(mapa, r, e, textos)
    out['estado'] = _saida(e)
    return out


def _saida(e):
    """No simulador não há segredo: o Tesouro que sai é o da própria simulação."""
    d = publico(e)
    d['tesouro'] = {r: v for r, v in e.tesouro.items()}
    return d


def _indicadores(d):
    mapa, e = abrir(d['estado'])
    return {'reinos': economia.indicadores(mapa, _regras(), e), 'placar': economia.pontos_de_vitoria(mapa, _regras(), e)}


FUNCOES = {'inicio': _inicio, 'conferir': _conferir, 'resolver': _resolver, 'indicadores': _indicadores}


def chamar(nome, dados_json):
    """Entrada única do JavaScript: recebe e devolve texto JSON."""
    try:
        return json.dumps({'ok': FUNCOES[nome](json.loads(dados_json))}, ensure_ascii=False)
    except (SystemExit, Exception) as ex:
        return json.dumps({'erro': str(ex) if isinstance(ex, SystemExit) else f'{type(ex).__name__}: {ex}'}, ensure_ascii=False)


# ------------------------------------------------------------------ tabelas para o JavaScript
def tabelas():
    """Tudo o que a página precisa das tabelas, lido na hora de publicar: mudou a regra, mudou a página."""
    from . import icones                                # só na publicação; o celular recebe os desenhos já prontos
    r = _regras()
    mapas = {}
    for pasta in _mapas():
        m = _mapa(pasta)
        mapas[pasta] = {
            'mares': m.mares,
            'territorios': {t: {'feudo': d['feudo'], 'numero': d['numero'], 'castelo': bool(d['castelo']), 'costeiro': bool(d['costeiro'])}
                            for t, d in m.territorios.items()},
            'feudos': {f.sigla: {'nome': f.nome, 'grupo': f.grupo, 'origem': f.reino_origem, 'castelo': f.castelo,
                                 'territorios': f.territorios, 'recrutamento': r.recrutamento_feudo(len(f.territorios))}
                       for f in m.feudos.values()},
            'reinos': {n: {'cor': d['cor'], 'cor_clara': d['cor_clara']} for n, d in m.reinos.items()},
            'exercito': {a: sorted(b) for a, b in sorted(m.exercito.items()) if b},
            'nau': {a: sorted(b) for a, b in sorted(m.nau.items()) if b},
        }
    return {
        'unidades': {t: {'nome': u.nome, 'forca': u.forca, 'custo': u.custo_recrutamento, 'custo_merc': u.custo_mercenario, 'meio': u.meio}
                     for t, u in r.unidades.items()},
        'niveis': [{'titulo': n.titulo, 'hierarquia': n.hierarquia, 'castelo': n.castelo, 'tn': n.tn, 'producao': n.producao,
                    'custo': n.custo_elevacao} for n in r.niveis],
        # limite de Infantarias e Cavalarias para cada TN inteira, de 0 ao máximo possível
        'limites': {u: [r.limite(u, t) for t in range(int(max(len(m.feudos) for m in map(_mapa, _mapas())) * max(n.tn for n in r.niveis)) + 1)]
                    for u in ('I', 'K')},
        'pilhagem': {'castelo': bool(r.p['pilhagem']['castelo_ocupado_pilha_feudo']), 'neutros': bool(r.p['pilhagem']['neutros_produzem_para_ocupante']),
                     'neutras': bool(r.p['pilhagem'].get('unidades_neutras_pilham', True))},
        'turnos': r.p['partida']['turnos'],
        'mapas': mapas,
        'pecas': dict(icones.PECAS),
        'castelos': [icones.CASTELOS[n.nivel] for n in r.niveis],
        'neutro': '#8a8170',
        'inicios': {n: posicao(n) for n in range(r.p['jogadores']['minimo'], r.p['jogadores']['maximo'] + 1)},
    }
