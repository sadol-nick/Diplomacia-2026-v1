import numpy as np, sys
from PIL import Image, ImageFilter
from scipy import ndimage as ndi
im = Image.open(sys.argv[1]).convert('RGB')
W, H = im.size
rng = np.random.default_rng(11)
def fbm(h, w):
    out = np.zeros((h, w), np.float32)
    for s, a in [(2, 0.35), (6, 0.3), (18, 0.2), (60, 0.15)]:
        n = rng.standard_normal((h // s + 2, w // s + 2)).astype(np.float32)
        n = ndi.zoom(n, s, order=3)[:h, :w]
        out += a * n / (n.std() + 1e-6)
    return out
n = fbm(H, W)
tex = 1.0 + 0.035 * n
# soft vignette
yy, xx = np.mgrid[0:H, 0:W]
r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
vig = 1.0 - 0.10 * np.clip(r - 0.55, 0, None) ** 1.6
a = np.asarray(im).astype(np.float32) * (tex * vig)[..., None]
out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
out.save(sys.argv[2], optimize=True)
print(out.size)
