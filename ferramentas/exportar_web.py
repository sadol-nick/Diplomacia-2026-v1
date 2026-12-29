"""Gera o mapa que a página usa no formulário de ordens e no simulador: pagina/jogar/fundo_<mapa>.webp e geo_<mapa>.json.

Só precisa rodar de novo se a geometria do mapa mudar (mapa_fonte/ ou mapa_fonte_4j/):
    python ferramentas/exportar_web.py            os dois mapas (alguns minutos)
    python ferramentas/exportar_web.py mapa_4j    só um

O fundo é o mapa sem nada que muda durante a partida, com a terra em jogo transparente: a página pinta por baixo a cor do
dono de cada Feudo e, por cima, castelos, unidades e setas.
Fronteiras, nomes e forças não estão aqui: a página lê as mesmas tabelas que o Juiz.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy import ndimage as ndi
from skimage import measure

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from motor import desenho                                   # noqa: E402
from motor.dados import carregar_mapa                        # noqa: E402

SAIDA = os.path.join(RAIZ, 'pagina', 'jogar')
MARGEM = 24


def contorno(mask, tol=0.9):
    """Polígonos da região em coordenadas do mapa, uma casa decimal."""
    rr, cc = np.nonzero(mask)
    r0, r1, c0, c1 = max(rr.min() - 2, 0), rr.max() + 3, max(cc.min() - 2, 0), cc.max() + 3
    out = []
    for c in measure.find_contours(np.pad(mask[r0:r1, c0:c1], 1).astype(float), 0.5):
        if len(c) < 8:
            continue
        c = measure.approximate_polygon(c, tol)
        if len(c) < 4:
            continue
        out.append('M' + ' '.join(f'{x + c0 - 0.5:.0f} {y + r0 - 0.5:.0f}' for y, x in c[:-1]) + 'Z')
    return ''.join(out)


def exportar(pasta):
    mapa = carregar_mapa(pasta)
    dados = os.path.join(RAIZ, mapa.fonte)
    desenho._fontes_instaladas()
    tmp = tempfile.mkdtemp()
    svg, pos_arq, est = (os.path.join(tmp, x) for x in ('fundo.svg', 'pos.json', 'estado.json'))
    with open(est, 'w', encoding='utf-8') as fh:
        json.dump({'donos': {}, 'niveis': {}}, fh)
    env = dict(os.environ, DIP_FUNDO='1', DIP_ESTADO=est, DIP_SAIDA=svg, DIP_POS=pos_arq, DIP_DADOS=dados,
               DIP_REINOS=os.path.join(RAIZ, pasta, 'reinos.csv'))
    subprocess.run([sys.executable, 'render_turno.py'], cwd=desenho.FONTE, env=env, check=True)
    pos = json.load(open(pos_arq))
    meta = json.load(open(os.path.join(dados, 'meta.json'), encoding='utf-8'))
    L = np.load(os.path.join(dados, 'labels.npz'))
    terr, sea = L['terr'], L['sea']
    H, W = terr.shape
    ponto = desenho.pontos(terr, sea, meta, pos, np.load(pos_arq + '.rotulos.npy'))
    jogo = (terr >= 0) | (sea >= 0)
    rr, cc = np.nonzero(jogo)
    x0, y0 = max(int(cc.min()) - MARGEM, 0), max(int(rr.min()) - MARGEM, 0)
    x1, y1 = min(int(cc.max()) + MARGEM, W), min(int(rr.max()) + MARGEM, H)
    # o mar é estendido até a costa, para o toque na beirada também valer
    _, (ir, ic) = ndi.distance_transform_edt(sea < 0, return_indices=True)
    perto = ndi.binary_dilation(sea >= 0, iterations=4) & (sea < 0) & (terr < 0)
    mar = sea.copy()
    mar[perto] = sea[ir[perto], ic[perto]]
    regioes = {}
    for t in meta['territories']:
        x, y = ponto(t['code'])
        regioes[t['code']] = {'d': contorno(terr == t['id']), 'x': round(x), 'y': round(y)}
    for s in meta['seas']:
        x, y = ponto(s['abbr'])
        regioes[s['abbr']] = {'d': contorno(mar == s['id'], 1.6), 'x': round(x), 'y': round(y)}
    assert set(regioes) == set(mapa.territorios) | set(mapa.mares)
    castelos = {f['abbr']: [round(v) for v in pos['castle'][str(f['id'])]] for f in meta['feudos']}
    os.makedirs(SAIDA, exist_ok=True)
    with open(os.path.join(SAIDA, f'geo_{pasta}.json'), 'w', encoding='utf-8') as fh:
        json.dump({'x': x0, 'y': y0, 'w': x1 - x0, 'h': y1 - y0, 'regioes': regioes, 'castelos': castelos}, fh,
                  ensure_ascii=False, separators=(',', ':'))
    # recorta o SVG na área de jogo e grava em WebP
    s = open(svg, encoding='utf-8').read()
    s = re.sub(r'viewBox="[^"]+" width="[^"]+" height="[^"]+"',
               f'viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" width="{x1 - x0}" height="{y1 - y0}"', s, count=1)
    open(svg, 'w', encoding='utf-8').write(s)
    png = os.path.join(tmp, 'fundo.png')
    escala = min(1.35, (9.0e6 / ((x1 - x0) * (y1 - y0))) ** 0.5)          # no máximo 9 milhões de pontos (memória do celular)
    desenho._rasterizar(svg, png, escala)
    from PIL import Image
    im = Image.open(png).convert('RGBA')
    arq = os.path.join(SAIDA, f'fundo_{pasta}.webp')
    im.save(arq, quality=74, method=6)
    print(pasta, im.size, os.path.getsize(arq) // 1024, 'KB; geo', os.path.getsize(os.path.join(SAIDA, f'geo_{pasta}.json')) // 1024, 'KB')


if __name__ == '__main__':
    for p in sys.argv[1:] or ['mapa', 'mapa_4j']:
        exportar(p)
