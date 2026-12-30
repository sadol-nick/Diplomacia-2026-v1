"""Render the proposal map to SVG/PNG in an antique style."""
import json, math, subprocess, numpy as np
from scipy import ndimage as ndi
from skimage import measure
import os, sys
import base
_D = os.environ.get('DIP_DADOS', '.')          # pasta dos dados do mapa (variante de 4 jogadores: ../mapa_fonte_4j)
sys.path.insert(0, _D)
import config as _cfg
from config import KINGDOMS, CURRENTS, SEAS
GIBRALTAR = getattr(_cfg, 'GIBRALTAR', True)
FORA_DO_JOGO = getattr(_cfg, 'FORA_DO_JOGO', [])

L = np.load(os.path.join(_D, 'labels.npz')); meta = json.load(open(os.path.join(_D, 'meta.json'), encoding='utf-8'))
G = json.load(open(os.path.join(_D, 'graph.json')))
# ---- estado da partida (opcional): donos atuais, níveis dos castelos e título
_EST = json.load(open(os.environ['DIP_ESTADO'], encoding='utf-8')) if os.environ.get('DIP_ESTADO') else {}
# camada do mapa da página (ferramentas/exportar_web.py): sem donos, castelos, título e legenda, que mudam a cada turno.
# A terra em jogo fica transparente, e o celular pinta por baixo a cor do dono de cada Feudo.
SO_FUNDO = bool(os.environ.get('DIP_FUNDO'))
for _f in meta['feudos']:
    _f['origem'] = _f['kingdom']
    if 'donos' in _EST:
        _f['kingdom'] = _EST['donos'].get(_f['abbr'])
NIVEIS = _EST.get('niveis', {})
import sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from motor import icones as _IC
# cores dos Reinos vêm da tabela mapa/reinos.csv (a mesma que o motor usa)
import csv as _csv
_rc = os.environ.get('DIP_REINOS') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mapa', 'reinos.csv')
if os.path.exists(_rc):
    for _l in _csv.DictReader(open(_rc, encoding='utf-8')):
        if _l['reino'] in KINGDOMS:
            KINGDOMS[_l['reino']]['color'] = _l['cor']
TITULO = _EST.get('titulo', 'Mapa v5.0')
ANO = int(_EST.get('ano', 1187))
feudo, terr, sea, group = L['feudo'], L['terr'], L['sea'], L['group']
H, W = feudo.shape
FE, TT, SS = meta['feudos'], meta['territories'], meta['seas']
tby = {t['id']: t for t in TT}
FEID = {f['id']: f for f in FE}
M = 90  # outer margin (px)

INK = '#3a2c1c'; PARCH = '#efe5c9'; SEA = '#9cbdcc'; SEA_DEEP = '#86abbe'


# ------------------------------------------------------------------ geometry helpers
def chaikin(p, it=2):
    for _ in range(it):
        q = np.empty((len(p) * 2, 2))
        a, b = p, np.roll(p, -1, 0)
        q[0::2] = 0.75 * a + 0.25 * b
        q[1::2] = 0.25 * a + 0.75 * b
        p = q
    return p


def mask_path(mask, tol=0.55, smooth=2, min_len=6):
    rr, cc = np.nonzero(mask)
    if len(rr) == 0:
        return ''
    r0, r1, c0, c1 = max(rr.min() - 2, 0), min(rr.max() + 3, H), max(cc.min() - 2, 0), min(cc.max() + 3, W)
    sub = np.pad(mask[r0:r1, c0:c1], 1).astype(float)
    out = []
    for cnt in measure.find_contours(sub, 0.5):
        if len(cnt) < min_len:
            continue
        cnt = measure.approximate_polygon(cnt, tol)
        if len(cnt) < 4:
            continue
        p = np.c_[cnt[:, 1] + c0 - 1 + 0.5, cnt[:, 0] + r0 - 1 + 0.5]
        if np.allclose(p[0], p[-1]):
            p = p[:-1]
        p = chaikin(p, smooth)
        out.append('M' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in p) + 'Z')
    return ''.join(out)


def pole(mask, avoid=None):
    m = mask.copy()
    if avoid is not None:
        m &= ~avoid
        if not m.any():
            m = mask
    d = ndi.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    r, c = np.unravel_index(np.argmax(d), d.shape)
    return float(c) + 0.5, float(r) + 0.5, float(d[r, c])


def disk(cx, cy, rad):
    y, x = np.ogrid[:H, :W]
    return (x - cx) ** 2 + (y - cy) ** 2 <= rad ** 2


def px(lon, lat):
    c, r = base.lonlat_px(lon, lat)
    return float(c), float(r)


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;')


# ------------------------------------------------------------------ colours
def mix(h1, h2, t):
    a = [int(h1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(h2[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{int(round(x + (y - x) * t)):02x}' for x, y in zip(a, b))


FILL = {}
for f in FE:
    if f['kingdom']:
        k = KINGDOMS[f['kingdom']]['color']
        FILL[f['id']] = mix(k, PARCH, 0.18) if f['kingdom'] != 'Portugal' else '#faf7ee'
    else:
        FILL[f['id']] = PARCH
DARK = {k: mix(v['color'], '#000000', 0.45) for k, v in KINGDOMS.items()}
DARK['Portugal'] = '#4f4a3e'

# ------------------------------------------------------------------ layers
svg = []
add = svg.append
VW, VH = W + 2 * M, H + 2 * M
add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-M} {-M} {VW} {VH}" width="{VW}" height="{VH}">')
add('''<defs>
<pattern id="hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
 <rect width="9" height="9" fill="#cdc5b1"/><line x1="0" y1="0" x2="0" y2="9" stroke="#bab19a" stroke-width="2.2"/></pattern>
<radialGradient id="seagrad" cx="45%" cy="45%" r="75%"><stop offset="0" stop-color="#a9c8d4"/><stop offset="1" stop-color="#7fa5b9"/></radialGradient>
<marker id="arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
 <path d="M0,0 L10,5 L0,10 L3,5 Z" fill="#a8432f"/></marker>
<marker id="garrow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
 <path d="M0,0 L10,5 L0,10 L3,5 Z" fill="#5a3d22"/></marker>
<filter id="soft" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="2.2"/></filter>
</defs>''')
# parchment margin + sea
if SO_FUNDO:
    add(f'<clipPath id="foradaterra"><path clip-rule="evenodd" d="M{-M},{-M} H{W + M} V{H + M} H{-M} Z {mask_path(terr >= 0, tol=0.5, smooth=2, min_len=4)}"/></clipPath>')
    add('<g clip-path="url(#foradaterra)">')
add(f'<rect x="{-M}" y="{-M}" width="{VW}" height="{VH}" fill="#e6d8b4"/>')
add(f'<rect x="0" y="0" width="{W}" height="{H}" fill="url(#seagrad)"/>')

land_all = group > 0
land_path = mask_path(land_all, tol=0.5, smooth=2, min_len=4)
# graticule over the sea
grat = []
for lon in range(-15, 16, 5):
    pts = [px(lon, la) for la in np.linspace(25, 62, 80)]
    grat.append('M' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts))
for lat in range(30, 61, 5):
    pts = [px(lo, lat) for lo in np.linspace(-20, 20, 120)]
    grat.append('M' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts))
add(f'<path d="{" ".join(grat)}" fill="none" stroke="#ffffff" stroke-opacity="0.22" stroke-width="1.1"/>')
# water-lines around coasts (antique ripple)
for wdt, op in [(46, 0.10), (30, 0.14), (16, 0.20), (7, 0.32)]:
    add(f'<path d="{land_path}" fill="none" stroke="#e9f2f2" stroke-opacity="{op}" stroke-width="{wdt}" stroke-linejoin="round"/>')
add(f'<path d="{land_path}" fill="none" stroke="#5f8796" stroke-opacity="0.35" stroke-width="3.2" stroke-linejoin="round"/>')

# sea-zone borders (dashed), only over water
sea_ext = sea.copy()
_, (ir, ic) = ndi.distance_transform_edt(sea < 0, return_indices=True)
near = ndi.binary_dilation(sea >= 0, iterations=4)
sea_ext[near & (sea < 0)] = sea[ir[near & (sea < 0)], ic[near & (sea < 0)]]
add(f'<clipPath id="seaclip"><path clip-rule="evenodd" d="M0,0 H{W} V{H} H0 Z {land_path}"/></clipPath>')
sp = []
for s in SS:
    sp.append(mask_path(sea_ext == s['id'], tol=1.0, smooth=2))
add(f'<g clip-path="url(#seaclip)"><path d="{"".join(sp)}" fill="none" stroke="#f4f8f8" stroke-opacity="0.75" stroke-width="2.0" stroke-dasharray="9 6"/></g>')

# non-playable land, islets
add(f'<path d="{mask_path(group == 21, tol=0.5, min_len=3)}" fill="url(#hatch)" stroke="none"/>')
add(f'<path d="{mask_path(group == 20, tol=0.4, min_len=3)}" fill="#e3d9bf" stroke="#8d7f63" stroke-width="0.8"/>')

if SO_FUNDO:
    add('</g>')
# feudo fills
fpaths = {}
for f in FE:
    fpaths[f['id']] = mask_path(feudo == f['id'], min_len=3)
    if not SO_FUNDO:
        add(f'<path d="{fpaths[f["id"]]}" fill="{FILL[f["id"]]}" stroke="none"/>')
# territory borders
tp = ''.join(mask_path(terr == t['id']) for t in TT)
add(f'<path d="{tp}" fill="none" stroke="#9b8660" stroke-width="1.15" stroke-linejoin="round"/>')
# kingdom home halos (inner glow along home outline)
for ki, k in enumerate(KINGDOMS):
    m = np.isin(feudo, [f['id'] for f in FE if f['kingdom'] == k])
    kp = mask_path(m)
    add(f'<clipPath id="kc{ki}"><path d="{kp}"/></clipPath>')
    add(f'<path d="{kp}" fill="none" stroke="{DARK[k]}" stroke-opacity="0.55" stroke-width="7" stroke-linejoin="round" clip-path="url(#kc{ki})"/>')
# feudo borders
add(f'<path d="{"".join(fpaths.values())}" fill="none" stroke="{INK}" stroke-width="2.6" stroke-linejoin="round"/>')
# coastline
add(f'<path d="{land_path}" fill="none" stroke="#2b3a40" stroke-width="2.1" stroke-linejoin="round"/>')

# ------------------------------------------------------------------ currents & Gibraltar
CUR_GEO = {
    ('CGa', 'CeS'): [(-11.0, 43.3), (-11.4, 46.8), (-8.6, 49.6)],
    ('IBB', 'LyB'): [(-3.4, 45.3), (-6.9, 47.4), (-4.9, 49.55)],
    ('SBi', 'FiF'): [(3.0, 52.9), (2.6, 55.3), (-0.8, 55.95)],
    ('Alb', 'CSe'): [(-2.2, 36.3), (2.6, 37.85), (8.1, 37.65)],
}
for o, d, name in CURRENTS:
    (x0, y0), (cx, cy), (x1, y1) = [px(*p) for p in CUR_GEO[(o, d)]]
    path = f'M{x0:.1f},{y0:.1f} Q{cx:.1f},{cy:.1f} {x1:.1f},{y1:.1f}'
    add(f'<path d="{path}" fill="none" stroke="#fbf3e4" stroke-opacity="0.55" stroke-width="9" stroke-linecap="round"/>')
    add(f'<path d="{path}" fill="none" stroke="#a8432f" stroke-opacity="0.85" stroke-width="3.6" stroke-linecap="round" marker-end="url(#arrow)"/>')
    add(f'<circle cx="{x0:.1f}" cy="{y0:.1f}" r="7" fill="#a8432f" fill-opacity="0.9" stroke="#fbf3e4" stroke-width="2"/>')
    if name:
        mx = 0.25 * x0 + 0.5 * cx + 0.25 * x1; my = 0.25 * y0 + 0.5 * cy + 0.25 * y1
        tx_, ty_ = x1 - x0, y1 - y0
        ang = math.degrees(math.atan2(ty_, tx_))
        if ang > 90: ang -= 180
        if ang < -90: ang += 180
        nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        off = -16
        add(f'<text transform="translate({mx + nx * off:.1f},{my + ny * off:.1f}) rotate({ang:.1f})" text-anchor="middle" '
            f'font-family="IM FELL English" font-style="italic" font-size="19" fill="#7c2f20" stroke="#e9f0ef" stroke-width="3" '
            f'stroke-opacity="0.7" paint-order="stroke" letter-spacing="0.6">{esc(name)}</text>')
# Gibraltar crossing
gx0, gy0 = px(-5.5, 36.12); gx1, gy1 = px(-5.62, 35.80)
if GIBRALTAR:
  add(f'<line x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx1:.1f}" y2="{gy1:.1f}" stroke="#fbf3e4" stroke-width="7" stroke-linecap="round"/>')
  add(f'<line x1="{gx0:.1f}" y1="{gy0:.1f}" x2="{gx1:.1f}" y2="{gy1:.1f}" stroke="#5a3d22" stroke-width="2.6" stroke-dasharray="4 3" marker-start="url(#garrow)" marker-end="url(#garrow)"/>')

ox0, oy0 = px(-1.30, 45.93); ox1, oy1 = px(-1.12, 45.97)
add(f'<line x1="{ox0:.1f}" y1="{oy0:.1f}" x2="{ox1:.1f}" y2="{oy1:.1f}" stroke="{INK}" stroke-width="1.6" stroke-dasharray="3 2.5"/>')
# ------------------------------------------------------------------ castles
icons = []
avoid = np.zeros((H, W), bool)
castle_pos = {}
import posicoes
LUGARES = posicoes.castelos_e_pecas(terr, meta)
for f in FE:
    cx, cy, ux, uy = LUGARES[f['id']]
    castle_pos[f['id']] = (cx, cy)
    avoid |= disk(cx, cy - 4, 17) | disk(ux, uy, 20)          # nomes e números não ficam sob o Castelo nem sob a peça
    flag = KINGDOMS[f['kingdom']]['color'] if f['kingdom'] else '#8a8170'
    s = 1.0
    nivel = NIVEIS.get(f['abbr'], 0)
    icons.append(f'<ellipse cx="{cx:.1f}" cy="{cy + 7.5:.1f}" rx="13" ry="3" fill="#000" fill-opacity="0.18"/>'
                 + _IC.castelo_embutido(nivel, cx, cy + 7.5, 30, flag))

# ------------------------------------------------------------------ labels
def text_width(s, size, ls, factor=0.74):
    return len(s) * size * factor + max(len(s) - 1, 0) * ls


def run_len(mask, x, y, ang):
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    tot = 0
    for sgn in (1, -1):
        t = 0
        while True:
            xi, yi = int(x + sgn * t * ca), int(y + sgn * t * sa)
            if not (0 <= yi < H and 0 <= xi < W) or not mask[yi, xi]:
                break
            t += 1
        tot += t
    return tot


def caixa_do_nome(lines, size, rot, ls=1.6):
    """Máscara pequena do retângulo que o nome e a sigla ocupam, centrada na âncora do texto."""
    from PIL import Image, ImageDraw
    nl = len(lines)
    hw, hh = max(text_width(l, size, ls, 0.70) for l in lines) / 2 + 2, size * (nl + 1) / 2
    cy_ = -(nl - 1) * size * 0.5 + nl * size / 2 - size * 0.4
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    R = int(math.hypot(hw, hh + abs(cy_))) + 2
    pts = [(R + u * ca - (v + cy_) * sa, R + u * sa + (v + cy_) * ca) for u, v in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
    im = Image.new('L', (2 * R + 1, 2 * R + 1), 0)
    ImageDraw.Draw(im).polygon(pts, fill=1)
    return np.array(im, float)


def desviar(fm, x, y, rot, lines, size, name):
    """Se o nome cobriria o Castelo ou a peça, procura outro lugar no Feudo, diminuindo ou dividindo o nome só se for preciso."""
    from scipy.signal import fftconvolve
    rr, cc = np.nonzero(fm)
    r0, r1, c0, c1 = max(rr.min() - 60, 0), rr.max() + 61, max(cc.min() - 60, 0), cc.max() + 61
    ruim, fora = avoid[r0:r1, c0:c1].astype(float), (~fm[r0:r1, c0:c1]).astype(float)

    def custos(ls_, sz, ang):
        k = caixa_do_nome(ls_, sz, ang)[::-1, ::-1]
        return fftconvolve(ruim, k, mode='same') / k.sum(), fftconvolve(fora, k, mode='same') / k.sum()
    if custos(lines, size, rot)[0][int(y) - r0, int(x) - c0] < 0.01:
        return x, y, rot, lines, size
    formas = [[name]] + ([[name.split(q, 1)[0] + ('-' if q == '-' else ''), name.split(q, 1)[1]] for q in '- ' if q in name][:1])
    yy, xx = np.mgrid[r0:r1, c0:c1]
    dentro = fm[r0:r1, c0:c1]
    melhor = None
    for forma in formas:
        for ang in {rot, 0.0, -25.0, 25.0, -50.0, 50.0}:
            for sz in range(max(size, 15), 10, -1):
                a, b = custos(forma, sz, ang)
                nota = 6 * a + 2 * b + 0.045 * (18 - sz) + 0.0012 * np.hypot(xx - x, yy - y) + 0.0012 * abs(ang - rot) + (~dentro) * 9
                i = np.unravel_index(np.argmin(nota), nota.shape)
                if melhor is None or nota[i] < melhor[0]:
                    melhor = nota[i], float(i[1] + c0) + 0.5, float(i[0] + r0) + 0.5, ang, forma, sz
    print('nome desviado:', name, 'tamanho', size, '->', melhor[5], 'ângulo', round(melhor[3]), file=sys.stderr)
    return melhor[1:]


labels = []
label_boxes = np.zeros((H, W), bool)
for f in FE:
    fm = feudo == f['id']
    if f['abbr'] in ('Mai', 'Sar'):
        fm = terr == f['terrs'][0]
    x, y, r = pole(fm, avoid)
    rr, cc = np.nonzero(fm)
    cov = np.cov(np.c_[cc, rr].T)
    ev, evec = np.linalg.eigh(cov)
    ang = math.degrees(math.atan2(evec[1, 1], evec[0, 1]))
    if ang > 90: ang -= 180
    if ang < -90: ang += 180
    free = fm & ~avoid
    L0 = run_len(free, x, y, 0)
    La = run_len(free, x, y, ang) if abs(ang) < 50 else 0
    rot = ang if La > 1.3 * L0 else 0.0
    Lrun = La if rot else L0
    perp = run_len(free, x, y, rot + 90)
    name = f['name'].upper()
    ls = 1.6
    size = 21 if f['kingdom'] else 18
    lines = [name]
    def fits(lines, size):
        return max(text_width(l, size, ls) for l in lines) <= 0.86 * Lrun and size * (len(lines) + 0.9) <= 0.95 * perp
    while not fits(lines, size) and size > 12:
        size -= 1
    if not fits(lines, size) and ('-' in name or ' ' in name):
        sep = '-' if '-' in name else ' '
        a, b = name.split(sep, 1)
        lines = [a + ('-' if sep == '-' else ''), b]
        size = 20 if f['kingdom'] else 17
        while not fits(lines, size) and size > 12:
            size -= 1
    if f['abbr'] == 'Mai':                       # ilha pequena: o nome vai no mar, logo acima dela
        x, y, rot, lines, size = float(cc.mean()), float(rr.min()) - 26, 0.0, [name], 14
    else:
        x, y, rot, lines, size = desviar(fm, x, y, rot, lines, size, name)
    col = DARK[f['kingdom']] if f['kingdom'] else INK
    nl = len(lines)
    tsp = ''.join(f'<tspan x="0" dy="{(0 if i == 0 else size * 1.0):.1f}">{esc(l)}</tspan>' for i, l in enumerate(lines))
    y0 = -(nl - 1) * size * 0.5
    labels.append(f'<g transform="translate({x:.1f},{y:.1f}) rotate({rot:.1f})">'
                  f'<text y="{y0:.1f}" text-anchor="middle" font-family="Cinzel" font-weight="700" font-size="{size}" letter-spacing="{ls}" '
                  f'fill="{col}" stroke="{FILL[f["id"]]}" stroke-width="4" stroke-opacity="0.85" paint-order="stroke">{tsp}</text>'
                  f'<text y="{y0 + (nl - 1) * size + size * 0.95:.1f}" text-anchor="middle" font-family="EB Garamond" font-style="italic" font-size="{max(size * 0.72, 11):.1f}" '
                  f'fill="{col}" fill-opacity="0.85" stroke="{FILL[f["id"]]}" stroke-width="3" paint-order="stroke">({f["abbr"]})</text></g>')
    w = max(text_width(l, size, ls) for l in lines)
    hgt = size * (nl + 1)
    # footprint: rotated rectangle rasterised as polygon
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    hw, hh = w / 2 + 6, hgt / 2 + 4
    cyo = y0 + (nl * size) / 2 - size * 0.6
    pts = []
    for (u, v) in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]:
        v2 = v + cyo
        pts.append((x + u * ca - v2 * sa, y + u * sa + v2 * ca))
    from PIL import Image, ImageDraw
    im = Image.new('L', (W, H), 0); ImageDraw.Draw(im).polygon(pts, fill=1)
    label_boxes |= np.array(im, bool)
# territory numbers (non-castle)
NUMPOS = {}
nums = []
for t in TT:
    if t['castle']:
        continue
    tm = terr == t['id']
    x, y, r = pole(tm, avoid | label_boxes)
    sz = 17 if r > 10 else 14
    f = FEID[t['feudo']]
    NUMPOS[t['id']] = (float(x), float(y), float(r))
    nums.append(f'<text x="{x:.1f}" y="{y + sz * 0.35:.1f}" text-anchor="middle" font-family="EB Garamond" font-weight="600" font-size="{sz}" '
                f'fill="#6d5a3c" stroke="{FILL[f["id"]]}" stroke-width="3" paint-order="stroke">{t["num"]}</text>')

if os.environ.get('DIP_POS'):
    np.save(os.environ['DIP_POS'] + '.rotulos.npy', label_boxes)
    json.dump({'castle': {str(k): [float(v[0]), float(v[1])] for k, v in castle_pos.items()}, 'peca': {str(k): list(v[2:]) for k, v in LUGARES.items()}, 'num': {str(k): v for k, v in NUMPOS.items()}, 'W': W, 'H': H, 'M': M}, open(os.environ['DIP_POS'], 'w'))
# sea labels
slabels = []
landbuf = ndi.binary_dilation(group > 0, iterations=22)
SEA_POS = {'At5': (-12.2, 56.9), 'LyB': (-3.55, 50.12), 'SBB': (-2.85, 49.2), 'NCh': (-6.1, 55.55)}
SEA_NUDGE = {'At1': (-10, -60), 'At4': (0, 80), 'At5': (120, 120), 'NoS': (40, 0), 'At3': (0, -40)}
for s in SS:
    m = sea == s['id']
    if not m.any():
        continue
    if s['abbr'] in SEA_POS:
        x, y = px(*SEA_POS[s['abbr']])
    else:
        x, y, r = pole(m, landbuf)
        dx, dy = SEA_NUDGE.get(s['abbr'], (0, 0))
        x, y = x + dx, y + dy
    nm = s['name']
    size = 25 if s['area'] > 60000 else (21 if s['area'] > 15000 else 17)
    words = nm.split(' ')
    if len(nm) > 13 and len(words) > 1:
        cut = len(words) // 2 if len(words) > 2 else 1
        lines = [' '.join(words[:cut]), ' '.join(words[cut:])]
    else:
        lines = [nm]
    tsp = ''.join(f'<tspan x="{x:.1f}" dy="{0 if i == 0 else size * 1.05:.1f}">{esc(l)}</tspan>' for i, l in enumerate(lines))
    y0 = y - (len(lines) - 1) * size * 0.5
    slabels.append(f'<text x="{x:.1f}" y="{y0:.1f}" text-anchor="middle" font-family="IM FELL English" font-style="italic" font-size="{size}" '
                   f'fill="#24455c" fill-opacity="0.9" letter-spacing="0.5">{tsp}<tspan x="{x:.1f}" dy="{size * 1.05:.1f}" font-size="{size * 0.8:.1f}">({s["abbr"]})</tspan></text>')

# out-of-play region names
grey_lbl = [('SACRO IMPÉRIO', 7.4, 50.4, 0), ('TERRAS DOS CLÃS', -3.7, 57.05, -10),
            ('ATLAS', -6.3, 31.9, 24), ('ITÁLIA', 11.2, 43.4, -40)]
grey_lbl += [(nm, lo, la, 0) for nm, lo, la in FORA_DO_JOGO]
glabs = []
for nm, lo, la, rot in grey_lbl:
    x, y = px(lo, la)
    if not (0 < x < W and 0 < y < H):
        continue
    glabs.append(f'<text transform="translate({x:.1f},{y:.1f}) rotate({rot})" text-anchor="middle" font-family="Cinzel" font-size="24" '
                 f'letter-spacing="6" fill="#7d745f" fill-opacity="0.8">{nm}</text>')

isl = []
for nm, lo, la in [('Córsega', 9.05, 41.95), ('Menorca', 4.1, 39.72), ('Ibiza', 1.45, 38.72)]:
    x, y = px(lo, la)
    isl.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-family="EB Garamond" font-style="italic" font-size="14" fill="#5a4a32" stroke="#efe5c9" stroke-width="3" paint-order="stroke">{nm}</text>')
add('<g>' + ''.join(slabels) + '</g>')
add('<g>' + ''.join(glabs) + '</g>')
add('<g>' + ''.join(nums) + '</g>')
if not SO_FUNDO:
    add('<g>' + ''.join(icons) + '</g>')
add('<g>' + ''.join(labels) + '</g>')
add('<g>' + ''.join(isl) + '</g>')

# ------------------------------------------------------------------ cartouche, legend, compass, scale
def cartouche(x, y, w, h):
    return (f'<g transform="translate({x},{y})"><rect x="6" y="8" width="{w}" height="{h}" rx="6" fill="#000" fill-opacity="0.15" filter="url(#soft)"/>'
            f'<rect width="{w}" height="{h}" rx="6" fill="#f3e9cf" stroke="{INK}" stroke-width="3"/>'
            f'<rect x="9" y="9" width="{w - 18}" height="{h - 18}" rx="3" fill="none" stroke="{INK}" stroke-width="1.2"/>')


def romano(n):
    out = ''
    for v, s in ((1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while n >= v:
            out, n = out + s, n - v
    return out


tx, ty, tw, th = W - 680, 40, 640, 352
title = cartouche(tx, ty, tw, th)
# título longo diminui para caber na moldura (em média, cada letra ocupa 0,56 do corpo, mais o espaçamento)
esp = 3 if len(TITULO) <= 34 else 1.5
corpo = min(24, (tw - 64 - esp * len(TITULO)) / (0.56 * len(TITULO)))
title += (f'<text x="{tw / 2}" y="98" text-anchor="middle" font-family="Cinzel" font-weight="700" font-size="64" letter-spacing="9" fill="{INK}">DIPLOMACIA</text>'
          f'<text x="{tw / 2}" y="146" text-anchor="middle" font-family="IM FELL English" font-style="italic" font-size="36" fill="#6b3a24">Idade Média</text>'
          f'<line x1="120" y1="170" x2="{tw - 120}" y2="170" stroke="{INK}" stroke-width="1.2"/>'
          f'<text x="{tw / 2}" y="206" text-anchor="middle" font-family="Cinzel" font-size="{corpo:.1f}" letter-spacing="{esp}" fill="{INK}">{esc(TITULO)}</text>'
          f'<text x="{tw / 2}" y="242" text-anchor="middle" font-family="EB Garamond" font-style="italic" font-size="22" fill="#5a4a32">{len(FE)} feudos · {len(TT)} territórios · {len(SS)} regiões marítimas</text>'
          f'<text x="{tw / 2}" y="274" text-anchor="middle" font-family="EB Garamond" font-size="20" letter-spacing="2" fill="#5a4a32">ANNO DOMINI {romano(ANO)}</text>'
          + ''.join(f'<rect x="{170 + i * 100}" y="300" width="100" height="9" fill="{INK if i % 3 == 0 else "#f3e9cf"}" stroke="{INK}" stroke-width="1.2"/>' for i in range(3))
          + ''.join(f'<text x="{170 + i * 100}" y="294" text-anchor="middle" font-family="EB Garamond" font-size="15" fill="{INK}">{i * 100}</text>' for i in range(3))
          + f'<text x="470" y="294" text-anchor="middle" font-family="EB Garamond" font-size="15" fill="{INK}">300 km</text>'
          + f'<text x="{tw / 2}" y="332" text-anchor="middle" font-family="EB Garamond" font-style="italic" font-size="14" fill="#5a4a32">projeção azimutal de Lambert, igual-área</text></g>')
if not SO_FUNDO:
    add(title)

# legend (over the out-of-play Sahara, bottom-right)
lx, ly = 985, 2772
lw, lh = W - 20 - lx, H - 18 - ly
leg = cartouche(lx, ly, lw, lh)
leg += f'<text x="30" y="44" font-family="Cinzel" font-weight="700" font-size="25" letter-spacing="4" fill="{INK}">LEGENDA</text>'
# column 1: kingdoms
yy = 44
leg += f'<text x="200" y="{yy}" font-family="Cinzel" font-size="16" letter-spacing="1.5" fill="#5a4a32">reinos · feudos de origem</text>'
for k, v in KINGDOMS.items():
    homes = [f for f in FE if f['origem'] == k]
    cap = [f for f in homes if f['n'] == 4][0]
    rest = [f for f in homes if f['n'] == 3]
    yy += 35
    fill = mix(KINGDOMS[k]['color'], PARCH, 0.18) if k != 'Portugal' else '#faf7ee'
    leg += (f'<rect x="30" y="{yy - 21}" width="40" height="26" rx="3" fill="{fill}" stroke="{DARK[k]}" stroke-width="3"/>'
            f'<text x="82" y="{yy}" font-family="Cinzel" font-weight="700" font-size="18" fill="{DARK[k]}">{esc(k)}</text>'
            f'<text x="262" y="{yy}" font-family="EB Garamond" font-size="18" fill="#4a3c28">'
            + (f'sem jogador nesta partida: feudos neutros' if k in _EST.get('sem_jogador', []) else
               f'{esc(cap["name"])}* · {esc(rest[0]["name"])} · {esc(rest[1]["name"])}') + '</text>')
yy += 34
leg += (f'<text x="30" y="{yy}" font-family="EB Garamond" font-style="italic" font-size="17" fill="#4a3c28">'
        f'* capital com 4 territórios; todos os outros feudos têm 3.</text>')
yy += 24
leg += (f'<text x="30" y="{yy}" font-family="EB Garamond" font-style="italic" font-size="17" fill="#4a3c28">'
        f'Cada reino: 10 territórios · 10 coroas/ano · Recrutamento 3,5 · 2 castelos costeiros.</text>')
# column 2: symbols
cx0 = 640
leg += f'<line x1="{cx0 - 22}" y1="24" x2="{cx0 - 22}" y2="{lh - 24}" stroke="{INK}" stroke-opacity="0.35" stroke-width="1.2"/>'
sym = [
    ('castle0', 'Paliçada de Madeira (Baronato); flâmula do dono'),
    ('castle1', 'Torre Normanda (Condado)'),
    ('castle2', 'Castelo de Pedra (Ducado)'),
    ('feudo', 'Fronteira de feudo'),
    ('terr', 'Território (número = campo)'),
    ('seab', 'Fronteira de região marítima'),
    ('cur', 'Corrente (só no sentido da seta)'),
    ('grey', 'Fora do jogo'),
    ('islet', 'Ilha/ilhota: do território da mesma cor'),
]
if GIBRALTAR:
    sym.insert(sym.index(('grey', 'Fora do jogo')), ('gib', 'Travessia de Gibraltar'))
yy = 14
for key, txt in sym:
    yy += 32
    sx, sy = cx0 + 22, yy - 6
    if key.startswith('castle'):
        leg += _IC.castelo_embutido(int(key[-1]), sx, sy + 13, 30, '#8a8170')
    elif key == 'feudo':
        leg += f'<line x1="{sx - 22}" y1="{sy}" x2="{sx + 22}" y2="{sy}" stroke="{INK}" stroke-width="3"/>'
    elif key == 'terr':
        leg += f'<line x1="{sx - 22}" y1="{sy}" x2="{sx + 22}" y2="{sy}" stroke="#9b8660" stroke-width="1.6"/><text x="{sx}" y="{sy - 4}" text-anchor="middle" font-family="EB Garamond" font-weight="600" font-size="16" fill="#6d5a3c">2</text>'
    elif key == 'seab':
        leg += f'<rect x="{sx - 24}" y="{sy - 12}" width="48" height="24" fill="{SEA}"/><line x1="{sx - 22}" y1="{sy}" x2="{sx + 22}" y2="{sy}" stroke="#f4f8f8" stroke-width="2.2" stroke-dasharray="9 6"/>'
    elif key == 'cur':
        leg += f'<circle cx="{sx - 20}" cy="{sy}" r="6" fill="#a8432f"/><line x1="{sx - 20}" y1="{sy}" x2="{sx + 18}" y2="{sy}" stroke="#a8432f" stroke-width="3.6" marker-end="url(#arrow)"/>'
    elif key == 'gib':
        leg += f'<line x1="{sx - 20}" y1="{sy}" x2="{sx + 20}" y2="{sy}" stroke="#5a3d22" stroke-width="2.6" stroke-dasharray="4 3" marker-start="url(#garrow)" marker-end="url(#garrow)"/>'
    elif key == 'grey':
        leg += f'<rect x="{sx - 24}" y="{sy - 13}" width="48" height="26" fill="url(#hatch)" stroke="#8d7f63"/>'
    elif key == 'islet':
        leg += f'<rect x="{sx - 24}" y="{sy - 13}" width="48" height="26" fill="{SEA}"/><path d="M{sx-24},{sy+13} L{sx-24},{sy-2} Q{sx-14},{sy-6} {sx-10},{sy+13} Z" fill="{PARCH}" stroke="{INK}" stroke-width="1.5"/><ellipse cx="{sx + 9}" cy="{sy}" rx="8" ry="5" fill="{PARCH}" stroke="#2b3a40" stroke-width="1.2"/><line x1="{sx-12}" y1="{sy+2}" x2="{sx+1}" y2="{sy}" stroke="{INK}" stroke-width="1.2" stroke-dasharray="2 2"/>'
    leg += f'<text x="{cx0 + 62}" y="{yy}" font-family="EB Garamond" font-size="18" fill="#3f3220">{esc(txt)}</text>'
leg += '</g>'
if not SO_FUNDO:
    add(leg)

# compass rose
cx, cy = px(-12.6, 47.2)
rose = [f'<g transform="translate({cx:.1f},{cy:.1f})">',
        '<circle r="78" fill="none" stroke="#3a2c1c" stroke-opacity="0.55" stroke-width="1.4"/>',
        '<circle r="70" fill="none" stroke="#3a2c1c" stroke-opacity="0.35" stroke-width="0.8"/>']
for i in range(8):
    a = i * 45
    L_ = 95 if i % 2 == 0 else 55
    wd = 14 if i % 2 == 0 else 9
    rose.append(f'<g transform="rotate({a})"><path d="M0,-{L_} L{wd},0 L0,0 Z" fill="#3a2c1c" fill-opacity="0.85"/>'
                f'<path d="M0,-{L_} L-{wd},0 L0,0 Z" fill="#efe5c9" stroke="#3a2c1c" stroke-width="0.8"/></g>')
rose.append('<circle r="6" fill="#a8432f" stroke="#3a2c1c"/>')
rose.append('<text y="-104" text-anchor="middle" font-family="Cinzel" font-weight="700" font-size="26" fill="#3a2c1c">N</text></g>')
add(''.join(rose))

# frame
add(f'<rect x="0" y="0" width="{W}" height="{H}" fill="none" stroke="{INK}" stroke-width="4"/>')
add(f'<rect x="-14" y="-14" width="{W + 28}" height="{H + 28}" fill="none" stroke="{INK}" stroke-width="1.6"/>')
# graticule ticks in the margin
ticks = []
for lon in range(-10, 11, 5):
    # bottom edge intersection
    xs = np.linspace(-20, 20, 4000)
    for edge_lat_y, ypos, va in [(H, H + 44, 'b'), (0, -24, 't')]:
        best = None
        for la in np.linspace(25, 62, 1500):
            x, y = px(lon, la)
            if abs(y - edge_lat_y) < 1.5 and 0 <= x <= W:
                best = x; break
        if best is not None:
            ticks.append(f'<text x="{best:.1f}" y="{ypos}" text-anchor="middle" font-family="EB Garamond" font-size="19" fill="{INK}">{abs(lon)}°{"O" if lon < 0 else ("L" if lon > 0 else "")}</text>')
for lat in range(30, 61, 5):
    for xedge, xpos, anc in [(0, -24, 'end'), (W, W + 24, 'start')]:
        for lo in np.linspace(-20, 20, 2000):
            x, y = px(lo, lat)
            if abs(x - xedge) < 1.5 and 0 <= y <= H:
                ticks.append(f'<text x="{xpos}" y="{y + 6:.1f}" text-anchor="{anc}" font-family="EB Garamond" font-size="19" fill="{INK}">{lat}°N</text>')
                break
add(''.join(ticks))
add('</svg>')
open(os.environ.get('DIP_SAIDA', 'mapa_v5.svg'), 'w').write('\n'.join(svg))
print('svg written', sum(len(s) for s in svg) // 1024, 'KB')
