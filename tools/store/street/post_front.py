# Turns front.py's renders into the pictures of our own shopfront. python3 post_front.py <renders folder> <store/street folder>
import sys, os
import numpy as np
from PIL import Image, ImageFilter
R, O = sys.argv[1], sys.argv[2]
L, RT, TOP = -9.1, 9.9, 6.7; PPM = 140
def load(n, w, h): return Image.open(f"{R}/{n}.png").convert("RGBA").resize((round(w * PPM), round(h * PPM)), Image.LANCZOS)
def save(im, name, q, small=.6):
    im.save(f"{O}/{name}.webp", quality=q, method=6, alpha_quality=90)
    im.resize((round(im.width * small), round(im.height * small)), Image.LANCZOS).save(f"{O}/{name}-s.webp", quality=q, method=6, alpha_quality=80)
arr = lambda im: np.asarray(im).astype("float32")
blur = lambda a, s: arr(Image.fromarray(np.clip(a, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(s)))
screen = lambda c, g: 255 - (255 - c) * (1 - np.clip(g, 0, 255) / 255)
wall = arr(load("o_front", RT - L, TOP)); H, W = wall.shape[:2]
sign = Image.open(f"{R}/o_sign.png").convert("RGBA"); s = np.zeros((H, W, 4), "float32")
sw, sh = round(4.4 * PPM), round(2.0 * PPM); x0, y0 = round((-2.1 - L) * PPM), round((TOP - 4.5) * PPM); s[y0:y0 + sh, x0:x0 + sw] = arr(sign.resize((sw, sh), Image.LANCZOS))
# lamps and the sign glow a little into the air and onto the wall behind
lit = s[..., :3] * s[..., 3:] / 255; hot = np.clip(wall[..., :3] - 190, 0, 65) * wall[..., 3:] / 255
g = blur(lit, 9) * .16 + blur(lit, 34) * .30 + blur(hot, 6) * .8 + blur(hot, 22) * .7
front = wall.copy(); front[..., :3] = screen(wall[..., :3], g)
save(Image.fromarray(np.clip(front, 0, 255).astype("uint8")), "shop", 82)
# the sign hangs on its own, a little in front; its bulbs get a halo
S = arr(sign.resize((1232, 560), Image.LANCZOS)); c = S[..., :3] * S[..., 3:] / 255; lum = c.max(-1, keepdims=True); b = np.clip(c - 205, 0, 50) * (c.min(-1, keepdims=True) > 60)
S[..., :3] = screen(S[..., :3], blur(b, 5) * 1.5 + blur(b, 14) * 1.1); save(Image.fromarray(np.clip(S, 0, 255).astype("uint8")), "shop-sign", 86)
# the paving outside the door, faded out at its edges so it melts into the street's own
a = arr(Image.open(f"{R}/o_apron.png").convert("RGBA").resize((2592, 662), Image.LANCZOS)); h, w = a.shape[:2]
x = np.linspace(0, 1, w)[None, :]; y = np.linspace(0, 1, h)[:, None]; edge = np.clip(np.minimum(x, 1 - x) / .16, 0, 1) * np.clip((1 - y) / .14, 0, 1); a[..., 3] = 255 * edge * edge * (3 - 2 * edge)
save(Image.fromarray(np.clip(a, 0, 255).astype("uint8")), "shop-apron", 78, .5)
# its reflection in the wet: smeared, with the lit windows filled in
m = front[..., :3] * front[..., 3:] / 255 + np.array([255, 236, 205.]) * .82 * (1 - front[..., 3:] / 255); m = m * (1 - s[..., 3:] / 255) + lit
m = Image.fromarray(np.clip(m, 0, 255).astype("uint8")).resize((W // 4, H // 4), Image.LANCZOS); m = np.asarray(m).astype("float32")
k = np.exp(-.5 * (np.arange(-24, 25) / 9) ** 2); k /= k.sum(); m = np.stack([np.stack([np.convolve(np.pad(m[:, i, q], 24, mode="edge"), k, "valid") for i in range(m.shape[1])], 1) for q in range(3)], -1)
Image.fromarray(np.clip(m * 1.15, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.6)).save(f"{O}/shop-wet.webp", quality=80, method=6)
print({f: os.path.getsize(f"{O}/{f}") // 1024 for f in sorted(os.listdir(O)) if f.startswith("shop")})
