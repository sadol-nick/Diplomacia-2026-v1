"""No mapa, o Castelo e a peça do território-castelo ficam inteiros dentro dele, sem um cobrir o outro."""
import json
import os

import numpy as np
import pytest

from motor.dados import RAIZ


@pytest.mark.parametrize('fonte,geo', [('mapa_fonte', 'mapa'), ('mapa_fonte_4j', 'mapa_4j')])
def test_castelo_e_peca_dentro_do_territorio(fonte, geo):
    meta = json.load(open(os.path.join(RAIZ, fonte, 'meta.json'), encoding='utf-8'))
    terr = np.load(os.path.join(RAIZ, fonte, 'labels.npz'))['terr']
    g = json.load(open(os.path.join(RAIZ, 'pagina', 'jogar', f'geo_{geo}.json'), encoding='utf-8'))
    yy, xx = np.ogrid[:terr.shape[0], :terr.shape[1]]
    codigo = {t['id']: t['code'] for t in meta['territories']}
    assert len(meta['feudos']) == len(g['castelos'])
    for f in meta['feudos']:
        m = terr == f['terrs'][0]
        dentro = lambda x, y, r: m[(xx - x) ** 2 + (yy - y) ** 2 <= r * r].mean()
        (cx, cy), p = g['castelos'][f['abbr']], g['regioes'][codigo[f['terrs'][0]]]
        assert dentro(cx, cy - 4, 15) > 0.95 and dentro(p['x'], p['y'], 18) > 0.95, f['abbr']
        assert np.hypot(p['x'] - cx, p['y'] - cy) >= 30, f['abbr']
