"""Desenho do mapa de um turno: donos, castelos, pilhagem, unidades e setas das ordens."""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from scipy import ndimage as ndi
from skimage import measure

from .dados import RAIZ
from . import icones

FONTE = os.path.join(RAIZ, 'mapa_fonte')
NEUTRO = '#8a8170'
LETRA = {'A': 'Arqueiro', 'I': 'Infantaria', 'K': 'Cavalaria', 'N': 'Nau'}


def _mix(a, b, t):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#%02x%02x%02x' % tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(3))


def _cor(mapa, reino):
    if reino is None:
        return NEUTRO, '#3b352b'
    c = mapa.reinos[reino]['cor']
    return c, ('#4f4a3e' if reino == 'Portugal' else _mix(c, '#000000', 0.45))


def _icone(tipo, x, y, cor, tam=40, merc=False):
    s = icones.embutido(tipo, x, y, tam, cor)
    if merc:
        s += (f'<g transform="translate({x + tam * 0.38:.1f},{y - tam * 0.38:.1f})"><circle r="8" fill="#f3d36b" stroke="#2b2118" stroke-width="1.6"/>'
              f'<text y="4" text-anchor="middle" font-family="Cinzel" font-weight="700" font-size="11" fill="#2b2118">M</text></g>')
    return s


def _caminho(mask):
    out = []
    for c in measure.find_contours(np.pad(mask, 1).astype(float), 0.5):
        c = measure.approximate_polygon(c, 0.8) - 1
        if len(c) < 3:
            continue
        out.append('M' + ' L'.join(f'{p[1]:.1f},{p[0]:.1f}' for p in c) + ' Z')
    return ''.join(out)


def _fontes_instaladas():
    import shutil
    destino = os.path.expanduser('~/.fonts')
    os.makedirs(destino, exist_ok=True)
    novo = False
    for f in os.listdir(os.path.join(FONTE, 'fontes')):
        if f.endswith('.ttf') and not os.path.exists(os.path.join(destino, f)):
            shutil.copy(os.path.join(FONTE, 'fontes', f), destino)
            novo = True
    if novo:
        subprocess.run(['fc-cache', '-f'], capture_output=True)


def _rasterizar(svg, png, zoom):
    import shutil
    if shutil.which('rsvg-convert'):
        subprocess.run(['rsvg-convert', '-z', str(zoom), svg, '-o', png], check=True)
    else:
        import cairosvg
        cairosvg.svg2png(url=svg, write_to=png, scale=zoom)


# onde a peça pode ficar em volta do Castelo; a primeira posição é a normal, as outras valem quando ela cairia no mar
EM_VOLTA = [(31, -3), (-31, -3), (24, -24), (-24, -24), (0, -33), (24, 26), (-24, 26), (0, 35)]
RAIO_PECA = 20
TERRA_MINIMA = 0.75


def pontos(terr, sea, meta, pos, rotulos=None):
    """Função regiao -> (x, y): onde fica a peça em cada região, fora do nome do Feudo, do número e do Castelo."""
    tid = {t['code']: t for t in meta['territories']}
    H, W = terr.shape
    centro = {}
    for s in meta['seas']:
        m = sea == s['id']
        d = ndi.distance_transform_edt(m)
        r, c = np.unravel_index(np.argmax(d), d.shape)
        centro[s['abbr']] = (c + 0.5, r + 0.5)
    ocupados = np.zeros((H, W), bool)
    yy, xx = np.ogrid[:H, :W]
    for k, (x, y, _) in pos['num'].items():
        ocupados |= (xx - x) ** 2 + (yy - y) ** 2 < 20 ** 2
    for k, (x, y) in pos['castle'].items():
        ocupados |= (xx - x) ** 2 + (yy - y) ** 2 < 16 ** 2
    livre_sem_rotulo = ~ocupados
    if rotulos is not None and rotulos.shape == ocupados.shape:
        ocupados = ocupados | rotulos                   # nomes dos feudos: a peça não cobre o rótulo

    r = RAIO_PECA
    yd, xd = np.ogrid[-r:r + 1, -r:r + 1]
    disco = xd ** 2 + yd ** 2 <= r ** 2
    feudo_de = np.full(max(t['id'] for t in meta['territories']) + 2, -1)          # a última casa atende o -1 (nada)
    for t in meta['territories']:
        feudo_de[t['id']] = t['feudo']

    def fatia(m, x, y):
        """Parte do lugar da peça em que m é verdadeiro."""
        x, y = int(round(x)), int(round(y))
        if not (r <= x < W - r and r <= y < H - r):
            return 0.0
        return float(m[y - r:y + r + 1, x - r:x + r + 1][disco].mean())

    def ao_lado_do_castelo(t):
        x, y = pos['castle'][str(t['feudo'])]
        opcoes = [(x + dx, y + dy) for dx, dy in EM_VOLTA]
        if fatia(terr >= 0, *opcoes[0]) >= TERRA_MINIMA:
            return opcoes[0]
        dele = feudo_de[terr] == t['feudo']
        coberto = ocupados & ((xx - x) ** 2 + (yy - y) ** 2 >= 16 ** 2)            # nomes, números e outros Castelos
        return max(opcoes, key=lambda p: fatia(dele, *p) - 0.6 * fatia(coberto, *p))

    def ponto(regiao):
        if regiao in centro:
            return centro[regiao]
        t = tid[regiao]
        if t['castle']:
            return ao_lado_do_castelo(t)
        m = (terr == t['id']) & ~ocupados
        d = ndi.distance_transform_edt(m)
        if d.max() < 14:                                # território pequeno, quase todo coberto pelo nome
            d = ndi.distance_transform_edt((terr == t['id']) & livre_sem_rotulo)
        li, co = np.unravel_index(np.argmax(d), d.shape)
        if fatia(terr >= 0, co, li) < TERRA_MINIMA:     # ilha pequena: vale o ponto com mais terra, mesmo sobre o número
            ys, xs = np.nonzero(terr == t['id'])
            passo = max(1, len(ys) // 1500)
            li, co = max(zip(ys[::passo], xs[::passo]), key=lambda p: fatia(terr >= 0, p[1], p[0]))
        return co + 0.5, li + 0.5
    return ponto


def desenhar(mapa, regras, estado, saida_jpg, titulo, movimentos=(), falhas=(), pilhados=None, rapido=False, desalojadas=()):
    """Gera o JPG do mapa. movimentos/falhas: [(origem, destino, reino)]; desalojadas: [(reino, tipo, local)]."""
    if os.environ.get('DIP_SEM_DESENHO'):
        # testes: imagem simples no lugar do mapa (o desenho real leva cerca de 2 minutos)
        from PIL import Image
        Image.new('RGB', (300, 434), (246, 239, 220)).save(saida_jpg, quality=70)
        return saida_jpg
    _fontes_instaladas()
    tmp = tempfile.mkdtemp()
    est = {'donos': estado.donos, 'niveis': estado.niveis, 'titulo': titulo,
           # o ano da moldura é o do título: no fim do Outono o estado já está no ano seguinte
           'ano': int((re.findall(r'\b1\d{3}\b', titulo) or [estado.ano])[0]),
           'sem_jogador': list(getattr(estado, 'sem_jogador', []))}
    pe = os.path.join(tmp, 'estado.json')
    json.dump(est, open(pe, 'w', encoding='utf-8'), ensure_ascii=False)
    svg_base = os.path.join(tmp, 'base.svg')
    pos_arq = os.path.join(tmp, 'pos.json')
    dados = os.path.join(RAIZ, getattr(mapa, 'fonte', 'mapa_fonte'))       # variante do mapa (ex.: 4 jogadores)
    env = dict(os.environ, DIP_ESTADO=pe, DIP_SAIDA=svg_base, DIP_POS=pos_arq, DIP_DADOS=dados,
               DIP_REINOS=os.path.join(RAIZ, getattr(mapa, 'pasta', 'mapa'), 'reinos.csv'))
    subprocess.run([sys.executable, 'render_turno.py'], cwd=FONTE, env=env, check=True, capture_output=True)
    pos = json.load(open(pos_arq))
    meta = json.load(open(os.path.join(dados, 'meta.json')))
    L = np.load(os.path.join(dados, 'labels.npz'))
    terr, sea = L['terr'], L['sea']
    tid = {t['code']: t for t in meta['territories']}
    ponto = pontos(terr, sea, meta, pos, np.load(pos_arq + '.rotulos.npy') if os.path.exists(pos_arq + '.rotulos.npy') else None)

    camadas = []
    # pilhagem: hachurado na cor de quem recebe a Produção
    if pilhados:
        defs = []
        for i, (t, r) in enumerate(sorted(pilhados.items())):
            _, escura = _cor(mapa, r)
            pid = f'pil{i}'
            defs.append(f'<pattern id="{pid}" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                        f'<line x1="0" y1="0" x2="0" y2="10" stroke="{escura}" stroke-width="3" stroke-opacity="0.55"/></pattern>')
            camadas.append(f'<path d="{_caminho(terr == tid[t]["id"])}" fill="url(#{pid})" stroke="none"/>')
        camadas.insert(0, '<defs>' + ''.join(defs) + '</defs>')
    # setas das ordens
    for a, b, r in list(movimentos) + [(a, b, None) for a, b, _ in falhas]:
        (x0, y0), (x1, y1) = ponto(a), ponto(b)
        v = np.array([x1 - x0, y1 - y0]); n = np.linalg.norm(v) or 1
        x0, y0 = x0 + v[0] / n * 16, y0 + v[1] / n * 16
        x1, y1 = x1 - v[0] / n * 20, y1 - v[1] / n * 20
        if r is None:
            camadas.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#5a5048" stroke-width="3" '
                           f'stroke-dasharray="7 5" marker-end="url(#arrow)" opacity="0.8"/>')
        else:
            _, escura = _cor(mapa, r)
            camadas.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="#fbf3e4" stroke-width="8" stroke-linecap="round" opacity="0.8"/>'
                           f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{escura}" stroke-width="4" stroke-linecap="round" marker-end="url(#arrow)"/>')
    # unidades
    for u in estado.unidades:
        x, y = ponto(u.local)
        cor, _ = _cor(mapa, u.reino)
        camadas.append(_icone(u.tipo, x, y, cor, merc=u.merc))
    # unidades desalojadas aguardando retirada: menores, ao lado de quem as desalojou, com anel vermelho
    for reino, tipo, local in desalojadas:
        x, y = ponto(local)
        cor, _ = _cor(mapa, reino)
        camadas.append(f'<circle cx="{x + 22:.1f}" cy="{y + 20:.1f}" r="15" fill="none" stroke="#b3261e" stroke-width="3"/>')
        camadas.append(_icone(tipo, x + 22, y + 20, cor, tam=26))
    svg = open(svg_base, encoding='utf-8').read()
    i = svg.rfind('</svg>')
    svg = svg[:i] + '<g id="turno">' + ''.join(camadas) + '</g>' + svg[i:]
    svg_final = os.path.join(tmp, 'turno.svg')
    open(svg_final, 'w', encoding='utf-8').write(svg)
    raw = os.path.join(tmp, 'raw.png')
    _rasterizar(svg_final, raw, 0.8 if rapido else 1.3)
    png = os.path.join(tmp, 'final.png')
    subprocess.run([sys.executable, 'post.py', raw, png], cwd=FONTE, check=True, capture_output=True)
    from PIL import Image
    Image.open(png).convert('RGB').save(saida_jpg, quality=88, optimize=True, progressive=True)
    return saida_jpg
