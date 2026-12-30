"""Onde ficam o Castelo e a peça dentro do território-castelo de cada Feudo.

Os dois são tratados como um par: procura-se, no território, o lugar em que ambos cabem inteiros, com folga da fronteira e perto do
meio. A peça fica abaixo do Castelo, ao lado ou, em último caso, acima. Para forçar um lado num Feudo, use LADO.
"""
import numpy as np
from scipy import ndimage as ndi
from scipy.signal import fftconvolve

RAIO_CASTELO, RAIO_PECA = 16, 20
SOBE = 4                       # o meio do desenho do Castelo fica um pouco acima do ponto dele
# deslocamento da peça em relação ao Castelo, e quanto esse lado perde na escolha
LADOS = {'baixo': ((0, 31), 0.0), 'direita': ((33, 0), 0.05), 'esquerda': ((-33, 0), 0.1), 'baixo-direita': ((25, 24), 0.1),
         'baixo-esquerda': ((-25, 24), 0.1), 'cima-direita': ((25, -26), 0.25), 'cima-esquerda': ((-25, -26), 0.25), 'cima': ((0, -38), 0.35)}
LADO = {'Fla': 'baixo', 'Aqu': 'baixo'}


def _dentro(m, raio):
    y, x = np.ogrid[-raio:raio + 1, -raio:raio + 1]
    disco = (x * x + y * y <= raio * raio).astype(float)
    return fftconvolve(m.astype(float), disco, mode='same') / disco.sum()


def _desloca(a, dx, dy, vazio):
    """b[y, x] = a[y + dy, x + dx]"""
    H, W = a.shape
    b = np.full_like(a, vazio)
    ys, xs = slice(max(0, -dy), min(H, H - dy)), slice(max(0, -dx), min(W, W - dx))
    b[ys, xs] = a[slice(ys.start + dy, ys.stop + dy), slice(xs.start + dx, xs.stop + dx)]
    return b


def castelos_e_pecas(terr, meta):
    """{id do Feudo: (x do Castelo, y do Castelo, x da peça, y da peça)}"""
    out = {}
    for f in meta['feudos']:
        m = terr == f['terrs'][0]
        rr, cc = np.nonzero(m)
        r0, c0 = max(rr.min() - 45, 0), max(cc.min() - 45, 0)
        m = m[r0:rr.max() + 46, c0:cc.max() + 46]
        folga = ndi.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
        dc, dp = _dentro(m, RAIO_CASTELO), _dentro(m, RAIO_PECA)
        dc, fc = _desloca(dc, 0, -SOBE, 0.0), _desloca(folga, 0, -SOBE, 0.0)
        yy, xx = np.mgrid[:m.shape[0], :m.shape[1]]
        meio = rr.mean() - r0, cc.mean() - c0
        melhor = None
        for lado, ((dx, dy), custo) in LADOS.items():
            if LADO.get(f['abbr'], lado) != lado:
                continue
            cabe = np.minimum(dc, _desloca(dp, dx, dy, 0.0))
            sobra = np.minimum(fc - RAIO_CASTELO, _desloca(folga, dx, dy, 0.0) - RAIO_PECA)
            longe = np.hypot(yy + (dy - SOBE) / 2 - meio[0], xx + dx / 2 - meio[1])
            nota = 12 * np.minimum(cabe, 0.995) + 0.12 * np.clip(sobra, -6, 6) - 0.02 * longe - custo
            i = np.unravel_index(np.argmax(nota), nota.shape)
            if melhor is None or nota[i] > melhor[0]:
                melhor = nota[i], i[1] + c0 + 0.5, i[0] + r0 + 0.5, dx, dy
        _, x, y, dx, dy = melhor
        out[f['id']] = float(x), float(y), float(x + dx), float(y + dy)
    return out
