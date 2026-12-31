# Turns the Blender renders into the pictures the shop uses. python3 post.py <renders folder> <store/street folder>
import sys, os, glob
import numpy as np
from PIL import Image
R, O = sys.argv[1], sys.argv[2]
def join(pat, w, h):
    fs = sorted(glob.glob(f"{R}/{pat}")); ims = [Image.open(f).convert("RGBA") for f in fs]
    o = Image.new("RGBA", (sum(i.width for i in ims), ims[0].height)); x = 0
    for i in ims: o.paste(i, (x, 0)); x += i.width
    return o.resize((w, h), Image.LANCZOS)
def blur(a, sx, sy):   # wraps left to right, so the street still joins up with itself
    p = max(1, int(sx * 3)); im = np.concatenate([a[:, -p:], a, a[:, :p]], 1)
    def along(im, s, ax):
        if s <= 0: return im
        n = im.shape[ax]; q = min(n - 1, int(s * 3)); w = [(0, 0)] * 3; w[ax] = (q, q); z = np.pad(im, w, mode="edge"); N = z.shape[ax]
        k = np.exp(-.5 * (np.minimum(np.arange(N), N - np.arange(N)) / s) ** 2); k /= k.sum(); sh = [1, 1, 1]; sh[ax] = -1
        r = np.fft.irfft(np.fft.rfft(z, axis=ax) * np.fft.rfft(k).reshape(sh), n=N, axis=ax); return np.take(r, range(q, q + n), axis=ax).astype("float32")
    out = along(along(im, sx, 1), sy, 0)
    return out[:, p:-p]
def save(a, name, q, small=0.5):
    im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")); im.save(f"{O}/{name}.webp", quality=q, method=6)
    im.resize((round(im.width * small), round(im.height * small)), Image.LANCZOS).save(f"{O}/{name}-s.webp", quality=q, method=6)
f = np.asarray(join("o_f*.png", 4096, 1024)).astype("float32"); a = f[..., 3:] / 255; c = f[..., :3]
y = np.linspace(1, 0, 1024)[:, None, None]                       # 1 at the top
top, low = np.array([11, 17, 48.]), np.array([52, 44, 74.])
sky = np.broadcast_to(top + (low - top) * np.clip(1 - (y - .3) / .6, 0, 1) ** 1.6, c.shape)
rng = np.random.default_rng(4); st = np.zeros(c.shape, "float32")
for _ in range(260): st[rng.integers(0, 420), rng.integers(0, 4096)] = rng.uniform(30, 120)
sky = sky + blur(st, .7, .7) * 1.6
hot = np.clip(c - 175, 0, 80) * a
def out(c):
    g = blur(hot, 7, 7) * .55 + blur(hot, 26, 26) * .5             # lamps and signs glow a little into the air
    return 255 - (255 - c) * (1 - np.clip(g, 0, 255) / 255)
front = out(c * a + sky * (1 - a)); save(front, "front", 80)
wet = np.asarray(Image.fromarray(np.clip(front, 0, 255).astype("uint8")).resize((2048, 512), Image.LANCZOS)).astype("float32")
wet = blur(wet, 3, 15) * 1.25; wet = np.asarray(Image.fromarray(np.clip(wet, 0, 255).astype("uint8")).resize((1024, 256), Image.LANCZOS)); save(wet, "front-wet", 78)
g = np.asarray(join("o_g*.png", 4096, 768)).astype("float32")[..., :3]; save(g * 1.05, "ground", 78)
for n in ("lamp", "hydrant", "bin"):
    im = Image.open(f"{R}/o_{n}.png").convert("RGBA"); im = im.resize((round(im.width * min(1, 900 / im.height)), min(900, im.height)), Image.LANCZOS)
    im.save(f"{O}/{n}.webp", quality=82, method=6); im.resize((im.width // 2, im.height // 2), Image.LANCZOS).save(f"{O}/{n}-s.webp", quality=82, method=6)
# what the cars reflect: the street in front, and our own bright window behind
e = np.asarray(Image.open(f"{R}/o_env.png").convert("RGBA")).astype("float32"); e = e[..., :3]
H, W = e.shape[:2]; sk = np.linspace(0, 1, H)[:, None, None]; e = np.maximum(e, (1 - np.clip(sk * 2, 0, 1)) * 0 + np.where(sk < .5, 1, 0) * np.array([14, 19, 46.]))
for k in range(-150, 151):
    x = (k + W) % W; e[215:252, x] = np.array([255, 240, 214.]) * (.9 if (k // 34) % 2 else .75)
Image.fromarray(np.clip(blur(e, 1, 1), 0, 255).astype("uint8")).resize((768, 384), Image.LANCZOS).save(f"{O}/env.webp", quality=80)
print({os.path.basename(p): os.path.getsize(p) // 1024 for p in sorted(glob.glob(O + "/*"))})
