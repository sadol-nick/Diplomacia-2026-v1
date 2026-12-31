"""Gera o mapa reduzido para 4 jogadores a partir do mapa v5.0.

Saídas:
  mapa_4j/          tabelas do motor (feudos, territórios, adjacências, mares, reinos)
  mapa_fonte_4j/    dados do desenho (labels.npz, meta.json, graph.json, config.py)
  partida/posicao_inicial_4j.csv

O que muda em relação ao mapa de 6 jogadores:
  - Ilhas Britânicas, Magrebe e Sardenha ficam fora do jogo (London e Fas não existem nesta versão);
  - Granada e Málaga viram um só Feudo (Granada), e La Mancha e Murcia também (Murcia);
  - mares que não tocam terra em jogo saem do jogo; a travessia de Gibraltar e as correntes
    que levavam para fora do mapa deixam de existir.
Rodar de novo sempre que o mapa v5.0 mudar:  python ferramentas/variante_4j.py
"""
import csv
import json
import os
import shutil

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG, FONTE = os.path.join(RAIZ, 'mapa'), os.path.join(RAIZ, 'mapa_fonte')
SAI, SAI_FONTE = os.path.join(RAIZ, 'mapa_4j'), os.path.join(RAIZ, 'mapa_fonte_4j')

REINOS = ['Île-de-France', 'Aquitaine', 'Aragón', 'Portugal']
FORA_GRUPOS = {'Ilhas Britânicas', 'África'}
FORA_FEUDOS = {'Sar'}
# Feudo novo: sigla, nome, território-castelo e os 3 territórios novos (cada um a união de dois antigos)
FUSOES = {
    'Gra': ('Granada', [['Gra1', 'Mal2'], ['Gra2', 'Gra3'], ['Mal1', 'Mal3']]),
    'Mur': ('Murcia', [['Mur1', 'Mur3'], ['LaM1', 'Mur2'], ['LaM2', 'LaM3']]),
}
SOMEM = {'Mal', 'LaM'}          # feudos absorvidos pelas fusões
CIDADE = {'Gra': (-3.60, 37.18), 'Mur': (-0.99, 37.60)}
# Castelos vazios além de Champagne (que compensa Île-de-France): Limoges compensa Aquitaine; Septimanie compensa Aragón, que no
# mapa inteiro alcança La Mancha no 1º ano, e aqui ela faz parte de Murcia
SEM_GUARNICAO = {'Lim1', 'Sep1'}


def ler(nome):
    with open(os.path.join(ORIG, nome), encoding='utf-8') as fh:
        return list(csv.DictReader(fh))


def gravar(pasta, nome, campos, linhas):
    with open(os.path.join(pasta, nome), 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=campos)
        w.writeheader()
        w.writerows(linhas)


def main():
    os.makedirs(SAI, exist_ok=True)
    os.makedirs(SAI_FONTE, exist_ok=True)
    feudos = ler('feudos.csv')
    terrs = ler('territorios.csv')
    adj = ler('adjacencias.csv')
    mares = ler('mares.csv')
    reinos = ler('reinos.csv')
    grupo = {f['sigla']: f['grupo'] for f in feudos}

    # ---------------------------------------------------------------- territórios
    novo = {}                                   # código antigo -> código novo (ou None se saiu do jogo)
    for t in terrs:
        f = t['feudo']
        novo[t['codigo']] = None if grupo[f] in FORA_GRUPOS or f in FORA_FEUDOS else t['codigo']
    for sig, (_, partes) in FUSOES.items():
        for i, par in enumerate(partes, 1):
            for c in par:
                novo[c] = f'{sig}{i}'
    T = {t['codigo']: t for t in terrs}
    t_out = {}
    for c, n in novo.items():
        if n is None:
            continue
        sig = n.rstrip('0123456789')
        r = t_out.setdefault(n, {'codigo': n, 'feudo': sig, 'numero': int(n[len(sig):]), 'castelo': 'N', 'costeiro': 'N'})
        if T[c]['costeiro'] == 'S':
            r['costeiro'] = 'S'
        if sig in FUSOES:
            r['castelo'] = 'S' if r['numero'] == 1 else 'N'
        elif T[c]['castelo'] == 'S':
            r['castelo'] = 'S'

    # ---------------------------------------------------------------- mares em jogo: os que tocam terra em jogo
    siglas_mar = {m['sigla'] for m in mares}
    mar_ok = set()
    for a in adj:
        for x, y in ((a['origem'], a['destino']), (a['destino'], a['origem'])):
            if x in siglas_mar and novo.get(y):
                mar_ok.add(x)

    def cod(x):
        return x if x in siglas_mar and x in mar_ok else novo.get(x)

    # ---------------------------------------------------------------- adjacências (união, sem as internas da fusão)
    junta = {}
    for a in adj:
        o, d = cod(a['origem']), cod(a['destino'])
        if not o or not d or o == d:
            continue
        r = junta.setdefault((o, d), {'origem': o, 'destino': d, 'exercito': 'N', 'nau': 'N', 'tipo': a['tipo']})
        if a['exercito'] == 'S':
            r['exercito'] = 'S'
        if a['nau'] == 'S':
            r['nau'] = 'S'
    for r in junta.values():
        r['tipo'] = ('Terra e costa' if r['exercito'] == 'S' and r['nau'] == 'S' else
                     'Terra' if r['exercito'] == 'S' else 'Mar' if r['origem'] in mar_ok or r['destino'] in mar_ok else 'Costa')

    # mares conectados entre si?
    viz = {}
    for (o, d), r in junta.items():
        if r['nau'] == 'S':
            viz.setdefault(o, set()).add(d)
    comp, pilha = set(), [next(iter(mar_ok))]
    while pilha:
        u = pilha.pop()
        if u in comp:
            continue
        comp.add(u)
        pilha += [v for v in viz.get(u, ()) if v not in comp]
    soltos = mar_ok - comp
    if soltos:
        print('AVISO: mares sem ligação por Nau com o resto:', sorted(soltos))

    # ---------------------------------------------------------------- feudos
    f_out = []
    for f in feudos:
        s = f['sigla']
        if novo.get(f['castelo']) is None and s not in FUSOES:
            continue
        if s in SOMEM:
            continue
        r = dict(f)
        if s in FUSOES:
            r['nome'] = FUSOES[s][0]
            r['castelo'] = f'{s}1'
        r['territorios'] = sum(1 for t in t_out.values() if t['feudo'] == s)
        f_out.append(r)

    gravar(SAI, 'territorios.csv', ['codigo', 'feudo', 'numero', 'castelo', 'costeiro'],
           sorted(t_out.values(), key=lambda t: (t['feudo'], t['numero'])))
    gravar(SAI, 'feudos.csv', list(feudos[0].keys()), f_out)
    gravar(SAI, 'adjacencias.csv', ['origem', 'destino', 'exercito', 'nau', 'tipo'], list(junta.values()))
    gravar(SAI, 'mares.csv', ['sigla', 'nome'], [m for m in mares if m['sigla'] in mar_ok])
    gravar(SAI, 'reinos.csv', list(reinos[0].keys()), [r for r in reinos if r['reino'] in REINOS])

    # ---------------------------------------------------------------- desenho
    L = np.load(os.path.join(FONTE, 'labels.npz'))
    meta = json.load(open(os.path.join(FONTE, 'meta.json'), encoding='utf-8'))
    terr, sea, feudo, group = L['terr'].copy(), L['sea'].copy(), L['feudo'].copy(), L['group'].copy()
    tid = {t['code']: t['id'] for t in meta['territories']}
    fid = {f['abbr']: f['id'] for f in meta['feudos']}
    # fora do jogo: terra vira cinza hachurada
    for t in meta['territories']:
        if novo[t['code']] is None:
            m = terr == t['id']
            terr[m], feudo[m], group[m] = -1, -1, 21
    # fusões: pixels passam ao território e ao feudo novos
    novos_terr = []
    for sig, (nome, partes) in FUSOES.items():
        for f_ab in {c.rstrip('0123456789') for par in partes for c in par}:
            feudo[feudo == fid[f_ab]] = fid[sig]
        ids = []
        for i, par in enumerate(partes, 1):
            alvo = tid[par[0]]
            for c in par[1:]:
                terr[terr == tid[c]] = alvo
            ids.append((alvo, f'{sig}{i}', i))
        novos_terr.append((sig, ids))
    for s in meta['seas']:
        if s['abbr'] not in mar_ok:
            sea[sea == s['id']] = -1
    np.savez_compressed(os.path.join(SAI_FONTE, 'labels.npz'), terr=terr, sea=sea, feudo=feudo, group=group)

    vivos = {t_id for t_id in np.unique(terr) if t_id >= 0}
    mt = []
    for t in meta['territories']:
        if t['id'] not in vivos:
            continue
        t = dict(t)
        t['code'] = novo[t['code']] if novo[t['code']] else t['code']
        sig = t['code'].rstrip('0123456789')
        t['feudo'] = fid[sig]
        t['num'] = int(t['code'][len(sig):])
        t['castle'] = t_out[t['code']]['castelo'] == 'S'
        m = terr == t['id']
        t['area'] = int(m.sum())
        rr, cc = np.nonzero(m)
        t['cy'], t['cx'] = float(rr.mean()), float(cc.mean())
        mt.append(t)
    mf = []
    for f in meta['feudos']:
        if f['abbr'] in SOMEM or not any(t['feudo'] == f['id'] for t in mt):
            continue
        f = dict(f)
        ts = sorted([t for t in mt if t['feudo'] == f['id']], key=lambda t: t['num'])
        f['terrs'] = [t['id'] for t in ts]
        f['n'] = len(ts)
        f['area'] = int((feudo == f['id']).sum())
        if f['abbr'] in FUSOES:
            f['name'] = FUSOES[f['abbr']][0]
            f['city'] = list(CIDADE[f['abbr']])
        if f['kingdom'] not in REINOS:
            f['kingdom'] = None
        mf.append(f)
    ms = [s for s in meta['seas'] if s['abbr'] in mar_ok]
    json.dump({'feudos': mf, 'territories': mt, 'seas': ms}, open(os.path.join(SAI_FONTE, 'meta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    shutil.copy(os.path.join(FONTE, 'graph.json'), os.path.join(SAI_FONTE, 'graph.json'))
    # config: só os 4 Reinos e a corrente que fica dentro do mapa
    src = open(os.path.join(FONTE, 'config.py'), encoding='utf-8').read()
    ns = {}
    exec(src, ns)
    kingdoms = {k: v for k, v in ns['KINGDOMS'].items() if k in REINOS}
    currents = [c for c in ns['CURRENTS'] if c[0] in mar_ok and c[1] in mar_ok]
    with open(os.path.join(SAI_FONTE, 'config.py'), 'w', encoding='utf-8') as fh:
        fh.write('"""Gerado por ferramentas/variante_4j.py a partir de mapa_fonte/config.py. Não editar à mão."""\n')
        fh.write(f'KINGDOMS = {kingdoms!r}\n')
        fh.write(f'CURRENTS = {currents!r}\n')
        fh.write(f'SEAS = {ns["SEAS"]!r}\n')
        fh.write('GIBRALTAR = False\n')
        fh.write('FORA_DO_JOGO = [("FORA DO JOGO", -2.6, 53.6), ("FORA DO JOGO", -5.0, 34.3)]\n')

    # ---------------------------------------------------------------- posição inicial
    with open(os.path.join(RAIZ, 'partida', 'posicao_inicial.csv'), encoding='utf-8') as fh:
        pos = list(csv.DictReader(fh))
    saida = []
    for u in pos:
        n = novo.get(u['local'])
        if not n or n in SEM_GUARNICAO or (u['reino'] != 'Neutro' and u['reino'] not in REINOS):
            continue
        if u['local'] in {c for _, partes in FUSOES.values() for par in partes for c in par}:
            if t_out[n]['castelo'] != 'S' or any(x['local'] == n for x in saida):
                continue                      # só o castelo do feudo novo mantém guarnição
        saida.append(dict(u, local=n))
    for sig in FUSOES:                        # todo castelo neutro com Arqueiro
        if not any(x['local'] == f'{sig}1' for x in saida):
            saida.append({'reino': 'Neutro', 'tipo': 'A', 'local': f'{sig}1', 'mercenario': 'N'})
    gravar(os.path.join(RAIZ, 'partida'), 'posicao_inicial_4j.csv', ['reino', 'tipo', 'local', 'mercenario'], saida)

    print(f'{len(f_out)} feudos, {len(t_out)} territórios, {len(mar_ok)} mares, {len(junta)} adjacências, '
          f'{len(saida)} unidades iniciais; correntes: {[c[2] for c in currents]}')


if __name__ == '__main__':
    main()
