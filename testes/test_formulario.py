"""O formulário da página só pode oferecer ordens que o Juiz aceita, e a página tem de rodar sem nada além do Python puro."""
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from motor import economia, navegador, site
from motor.dados import RAIZ, carregar_regras
from testes.estresse import textos_aleatorios

NODE = shutil.which('node')


def _casos():
    """Posições variadas: partidas de 6, 5 e 4 jogadores com ordens ao acaso, em todas as fases."""
    casos = []
    for n in (6, 5, 4):
        rnd = random.Random(n)
        e = dict(navegador.posicao(n), tesouro={})
        for _ in range(26):
            casos.append(json.loads(json.dumps(e)))
            mapa, est = navegador.abrir(e)
            for r in est.tesouro:
                est.tesouro[r] = max(est.tesouro[r], 30)
            r = json.loads(navegador.chamar('resolver', json.dumps({'estado': navegador._saida(est),
                                                                    'textos': textos_aleatorios(rnd, mapa, est)})))
            e = r['ok']['estado']
            if e['fase'] == 'encerrada':
                break
        # comboios e Passagens são raros em ordens ao acaso: espalha Naus pelos mares e marca Passagens
        for k in range(12):
            e = json.loads(json.dumps(navegador.posicao(n)))
            mares = [m for m in navegador._mapa(e['mapa']).mares]
            rnd.shuffle(mares)
            reinos = [r for r in e['tesouro'] if r not in e['eliminados']]
            e['unidades'] += [{'reino': rnd.choice(reinos), 'tipo': 'N', 'local': m, 'merc': k % 3 == 0, 'passagem': False} for m in mares[:14]]
            for u in e['unidades']:
                u['passagem'] = u['reino'] is not None and rnd.random() < .2
            if k % 4 == 0:
                e['depostos'] = [reinos[0]]
            casos.append(e)
    return casos


@pytest.mark.skipif(not NODE, reason='precisa do Node')
def test_toda_ordem_oferecida_pelo_formulario_vale_para_o_juiz():
    casos = _casos()
    entrada = json.dumps({'tabelas': navegador.tabelas(), 'casos': casos})
    r = subprocess.run([NODE, os.path.join(RAIZ, 'testes', 'formulario_aleatorio.mjs')], input=entrada, capture_output=True,
                       text=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr[-2000:]
    contas, ordens, fases, mudou = {}, 0, set(), 0
    for e, s in zip(casos, json.loads(r.stdout)):
        assert s['link']                                        # o cenário volta igual do link
        fases.add((e['fase'], e['estacao']))
        for k, v in s['conta'].items():
            contas[k] = contas.get(k, 0) + v
        for reino, linhas in s['textos'].items():
            c = json.loads(navegador.chamar('conferir', json.dumps({'estado': e, 'reino': reino, 'texto': '\n'.join(linhas), 'tesouro': 500})))
            assert 'ok' in c, c
            c = c['ok']
            assert not c['ignoradas'], (reino, c['ignoradas'])
            assert len(c['linhas']) == len(linhas)
            for l in c['linhas']:
                ordens += 1
                # em separado, uma ordem pode só não combinar com outra do mesmo Reino; nunca pode ser impossível
                ok = l['situacao'] != 'anulada' or 'comboio ordenado' in l['motivo'] or l['motivo'].startswith(
                    ('Tesouro', 'limite', 'Limite', 'Coroas', 'Recrutamento', 'recrutamento', 'não há', 'o Castelo', 'outra unidade'))
                assert ok, (reino, l)
        # os números que a página mostra antes da Fase 4 são os que o Juiz usa depois de atualizar os Feudos
        m, est = navegador.abrir(e)
        prev = economia.previsto(m, carregar_regras(), est)
        assert s['donos'] == prev.donos
        mudou += prev.donos != est.donos
        assert s['pilhados'] == economia.calcular_pilhagem(m, carregar_regras(), prev)
        for r, d in economia.indicadores(m, carregar_regras(), prev).items():
            x = s['recursos'][r]
            reg = [u.tipo for u in prev.unidades if u.reino == r and not u.merc]
            assert (x['feudos'], x['tn'], x['recrutamento'], x['usado'], x['limI'], x['limK'], x['I'], x['K']) == (
                d['feudos'], d['tn'], d['recrutamento'], d['custo_unidades'], d['limite_I'], d['limite_K'], reg.count('I'), reg.count('K')), r
    assert mudou >= 3
    assert ordens > 2000 and min(contas.get(k, 0) for k in 'EMSC') > 60, contas
    assert ('retiradas', 'Outono') in fases


def test_pacote_do_celular_roda_so_com_python_puro(tmp_path):
    """No celular só existe a biblioteca padrão: nada de yaml, numpy, PIL. E o pacote sai idêntico se nada mudou."""
    dados = site.pacote_do_motor(carregar_regras())
    assert dados == site.pacote_do_motor(carregar_regras())
    for nome, texto in json.loads(dados).items():
        (tmp_path / nome).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / nome).write_text(texto, encoding='utf-8')
    prog = ("import sys, json; sys.path.insert(0, sys.argv[1])\n"
            "from motor import navegador as n\n"
            "for j in (6, 5, 4):\n"
            "    e = json.loads(n.chamar('inicio', json.dumps({'jogadores': j})))['ok']\n"
            "    for _ in range(40):\n"
            "        r = json.loads(n.chamar('resolver', json.dumps({'estado': e, 'textos': {}})))\n"
            "        assert 'ok' in r, r\n"
            "        e = r['ok']['estado']\n"
            "        if e['fase'] == 'encerrada': break\n"
            "    assert e['fase'] == 'encerrada', e['turno']\n"
            "    n.chamar('indicadores', json.dumps({'estado': e}))\n"
            "ruins = {m.split('.')[0] for m in sys.modules} & {'yaml', 'numpy', 'PIL', 'scipy', 'matplotlib', 'cryptography', 'reportlab'}\n"
            "assert not ruins, ruins\nprint('ok')")
    r = subprocess.run([sys.executable, '-I', '-S', '-c', prog, str(tmp_path)], capture_output=True, text=True)
    assert r.stdout.strip() == 'ok', r.stderr[-1500:]


def test_pagina_recusa_posicao_quebrada_sem_travar():
    """Um link de cenário pode chegar cortado ou adulterado: o Juiz do celular responde com erro ou conserta, sem cair."""
    for lixo in ({}, {'mapa': 'xx'}, {'mapa': '../..'}, {'unidades': [{'tipo': 'Z', 'local': 'Lon1'}, {'tipo': 'A', 'local': 'Nada'}]},
                 {'fase': 'encerrada'}, {'turno': 'a'}, {'donos': {'Lon': 'Marte'}, 'niveis': {'Lon': 99}}, {'retiradas': [{}], 'fase': 'retiradas'}):
        r = json.loads(navegador.chamar('resolver', json.dumps({'estado': lixo, 'textos': {}})))
        assert ('ok' in r) != ('erro' in r)


def test_simulador_em_um_arquivo_so(tmp_path):
    """ferramentas/pagina_unica.py junta tudo: não sobra nada para buscar além das fontes, e o código é válido."""
    import re
    from ferramentas.pagina_unica import montar
    h = montar(python={})
    assert '"motor/resolver.py"' in h and '"fundo_mapa_4j.webp"' in h and '../' not in h.split('<body>')[1].split('<script>')[0]
    assert not re.search(r'(src|href)="(?!https://fonts\.|data:)[^"]+"', h.split('window.DIP_DENTRO')[0])
    codigo = h.split('<script type="module">')[1].split('</script>')[0]
    (tmp_path / 'tudo.mjs').write_text(codigo, encoding='utf-8')
    if shutil.which('node'):
        r = subprocess.run(['node', '--check', str(tmp_path / 'tudo.mjs')], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-800:]


@pytest.mark.parametrize('pasta,fonte', [('mapa', 'mapa_fonte'), ('mapa_4j', 'mapa_fonte_4j')])
def test_mapa_da_pagina_pinta_toda_a_terra_e_nao_poe_peca_no_mar(pasta, fonte):
    """O fundo é transparente sobre todo território (Lon1 tem o número 0 e já ficou azul), e toda peça fica em terra."""
    import numpy as np
    from PIL import Image
    raiz = Path(__file__).resolve().parent.parent
    g = json.loads((raiz / 'pagina/jogar' / f'geo_{pasta}.json').read_text(encoding='utf-8'))
    meta = json.loads((raiz / fonte / 'meta.json').read_text(encoding='utf-8'))
    terr = np.load(raiz / fonte / 'labels.npz')['terr']
    a = np.array(Image.open(raiz / 'pagina/jogar' / f'fundo_{pasta}.webp').convert('RGBA'))[..., 3]
    ex, ey = a.shape[1] / g['w'], a.shape[0] / g['h']
    r = 20
    yd, xd = np.ogrid[-r:r + 1, -r:r + 1]
    disco = xd ** 2 + yd ** 2 <= r ** 2
    for t in meta['territories']:
        ys, xs = np.where(terr == t['id'])
        ys, xs = ys[::29], xs[::29]
        opaco = (a[((ys - g['y']) * ey).astype(int), ((xs - g['x']) * ex).astype(int)] > 200).mean()
        assert opaco < 0.6, (t['code'], opaco)
        x, y = g['regioes'][t['code']]['x'], g['regioes'][t['code']]['y']
        terra = (terr[y - r:y + r + 1, x - r:x + r + 1][disco] >= 0).mean()
        assert terra > (0.4 if t['code'].startswith('Mai') else 0.74), (t['code'], terra)      # Menorca e Ibiza são menores que a peça
