"""Base geometry: projection, frame, land raster, playable groups."""
import json, numpy as np
from pyproj import Transformer
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

TR = Transformer.from_crs("EPSG:4326", "+proj=laea +lat_0=44 +lon_0=0 +units=km", always_xy=True)
INV = Transformer.from_crs("+proj=laea +lat_0=44 +lon_0=0 +units=km", "EPSG:4326", always_xy=True)

# frame in projected km
X0, X1 = -1060.0, 1060.0
Y0, Y1 = -1430.0, 1720.0
RES = 1.0  # km per pixel
W = int(round((X1 - X0) / RES))
H = int(round((Y1 - Y0) / RES))


def proj(lon, lat):
    return TR.transform(lon, lat)


def to_px(x, y):
    """projected km -> pixel coords (col,row) with row 0 at top"""
    return (np.asarray(x) - X0) / RES, (Y1 - np.asarray(y)) / RES


def lonlat_px(lon, lat):
    x, y = proj(lon, lat)
    return to_px(x, y)


def px_to_xy(c, r):
    return X0 + (np.asarray(c) + 0.5) * RES, Y1 - (np.asarray(r) + 0.5) * RES


def load_polys(path):
    g = json.load(open(path))
    feats = g['features'] if 'features' in g else [g]
    polys = []
    for f in feats:
        geom = f['geometry']
        cs = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
        for poly in cs:
            polys.append(poly)
    return polys


def rasterize_lonlat_polys(polys, bbox=(-25, 25, 25, 65)):
    img = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(img)
    for poly in polys:
        ext = np.array(poly[0])
        if ext[:, 0].max() < bbox[0] or ext[:, 0].min() > bbox[2] or ext[:, 1].max() < bbox[1] or ext[:, 1].min() > bbox[3]:
            continue
        for k, ring in enumerate(poly):
            r = np.array(ring)
            c, rr = lonlat_px(r[:, 0], r[:, 1])
            d.polygon(list(zip(c.tolist(), rr.tolist())), fill=255 if k == 0 else 0)
    return np.array(img) > 0


def poly_mask_lonlat(pts, densify=40):
    """rasterize a lon/lat polygon (densified so projection curvature is respected)"""
    pts = list(pts) + [pts[0]]
    dense = []
    for (a, b) in zip(pts[:-1], pts[1:]):
        for t in np.linspace(0, 1, densify, endpoint=False):
            dense.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    dense = np.array(dense)
    c, r = lonlat_px(dense[:, 0], dense[:, 1])
    img = Image.new('L', (W, H), 0)
    ImageDraw.Draw(img).polygon(list(zip(c.tolist(), r.tolist())), fill=255)
    return np.array(img) > 0


# --- playable region definitions (lon/lat) ---
# Eastern limit of the Kingdom of France (approx. Scheldt-Meuse-Saone-Rhone + Provence)
CONT_POLY = [(-20, 30), (-20, 52.5), (3.45, 52.5), (3.45, 51.55), (4.15, 51.3), (4.05, 50.75), (4.55, 50.25),
             (4.95, 49.75), (5.35, 49.25), (5.6, 48.65), (5.95, 48.05), (6.45, 47.55), (6.95, 47.15),
             (6.95, 46.45), (7.1, 45.9), (7.0, 45.2), (7.0, 44.45), (7.65, 43.85), (7.65, 30)]
# Africa: coastal band north of an Atlas line
AF_POLY = [(-15, 31.3), (-9.6, 31.3), (-8.0, 31.45), (-6.5, 32.25), (-5.2, 32.9), (-4.0, 33.45), (-3.0, 33.95),
           (-2.0, 34.3), (-1.0, 34.55), (0.3, 35.2), (1.8, 35.7), (3.3, 36.0), (4.8, 36.0), (6.3, 35.9),
           (7.8, 35.8), (9.0, 35.65), (10.4, 35.45), (12.5, 35.3), (12.5, 38.5), (-15, 38.5)]
# Pyrenees crest: splits the continent into France (north) and Iberia (south)
PYR = [(-1.78, 43.37), (-1.4, 43.05), (-0.75, 42.95), (0.0, 42.72), (0.7, 42.85), (1.45, 42.6), (2.1, 42.42), (3.17, 42.43)]
IBERIA_POLY = [(-20, 30), (-20, 44.6), (-1.95, 44.6), (-1.95, 43.38)] + PYR[1:] + [(3.4, 42.43), (8, 42.0), (8, 30)]
# Ireland: Anglo-Norman lordship (south-east of the Gaelic kingdoms of Ulster/Connacht)
IE_POLY = [(-12, 50), (-12, 52.95), (-9.3, 53.1), (-8.3, 53.4), (-7.6, 53.75), (-7.0, 54.0), (-6.2, 54.05),
           (-4.5, 54.1), (-4.5, 50)]
# Great Britain south of the Highland line
GB_POLY = [(-9, 49), (-9, 55.95), (-6.2, 55.95), (-4.75, 56.05), (-3.9, 56.2), (-3.1, 56.45), (-2.4, 56.6),
           (-1.0, 56.65), (3, 56.65), (3, 49)]

# component identification points (lon, lat)
COMP_POINTS = {
    'GB': (-1.5, 52.5), 'IE': (-8.0, 53.0), 'EU': (2.0, 47.0), 'AF': (-5.0, 34.0),
    'CO': (9.1, 42.2), 'SA': (9.0, 40.0), 'MA': (2.95, 39.6), 'ME': (4.1, 39.95), 'IB': (1.42, 38.98),
}


def build():
    polys = load_polys('land-10m.geojson')
    land = rasterize_lonlat_polys(polys)
    lab, n = ndi.label(land)  # 4-connectivity
    sizes = ndi.sum(land, lab, index=np.arange(1, n + 1))
    comp = {}
    for k, (lo, la) in COMP_POINTS.items():
        c, r = lonlat_px(lo, la)
        comp[k] = lab[int(r), int(c)]
        assert comp[k] > 0, (k, lo, la)
    group = np.zeros((H, W), np.uint8)  # 0 sea, 1..: playable groups, 20 islet, 21 grey land
    codes = {'GB': 1, 'IE': 2, 'FR': 3, 'AF': 4, 'CO': 5, 'SA': 6, 'MA': 7, 'ME': 8, 'IB': 9, 'IBR': 10}
    contm = poly_mask_lonlat(CONT_POLY)
    afm = poly_mask_lonlat(AF_POLY)
    gbm = poly_mask_lonlat(GB_POLY)
    group[land] = 21
    ibm = poly_mask_lonlat(IBERIA_POLY)
    group[(lab == comp['EU']) & contm & ~ibm] = codes['FR']
    group[(lab == comp['EU']) & contm & ibm] = codes['IBR']
    group[(lab == comp['AF']) & afm] = codes['AF']
    group[(lab == comp['GB']) & gbm] = codes['GB']
    group[lab == comp['IE']] = codes['IE']
    for k in ['CO', 'SA', 'MA', 'ME', 'IB']:
        group[lab == comp[k]] = codes[k]
    # islets: small components not used as playable
    used = set(comp.values())
    small = np.isin(lab, [i + 1 for i in range(n) if sizes[i] < 3000 and (i + 1) not in used])
    group[small] = 20
    # tidy: playable groups must be single connected blobs (drop slivers created by cut lines)
    for code in codes.values():
        m = group == code
        l2, n2 = ndi.label(m)
        if n2 > 1:
            s2 = ndi.sum(m, l2, index=np.arange(1, n2 + 1))
            keep = 1 + int(np.argmax(s2))
            group[(l2 != keep) & m] = 21
    np.savez_compressed('base.npz', group=group, land=land)
    print('W,H', W, H)
    for k, v in codes.items():
        print(k, int((group == v).sum()), 'km2')
    print('islet px', int((group == 20).sum()), 'grey', int((group == 21).sum()))
    return group, codes


if __name__ == '__main__':
    build()
