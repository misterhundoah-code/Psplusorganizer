# Takes the picture of the shopfront that covers the loading and hangs on the wall (store/street/entry*.webp, head*.webp).
# It has to be exactly what the 3D camera sees from the pavement, so it is photographed in the shop itself. Run it again
# whenever the front, the spot you start from or the camera changes: serve the repo on port 8765, then python3 tools/store/entry.py
import sys, io, os
from PIL import Image
from playwright.sync_api import sync_playwright
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../store/street"); WHICH = sys.argv[1:] or ["wide", "tall", "header"]
TALL = 1.64                                  # how much the picture covers top to bottom, in camera units (see store/index.html)
SET = "try{localStorage.setItem('psplus-shop-welcomed','1');localStorage.setItem('psplus-shop-quality','max');localStorage.removeItem('psplus-marks')}catch(e){}"
POSE = """v=>{const s=__store,S=s.shop();S.street.cars.forEach(c=>{c.c.visible=false;c.wait=1e9});s.walk.hold=s.walk.on=true;document.getElementById('entry').hidden=true;document.body.classList.add('arriving');
  s.cam.fov=2*Math.atan(v/2)*180/Math.PI;s.cam.updateProjectionMatrix();s.P.x=-S.halfW+3.4;s.walk.path=null;s.setWalk(0);S.door.to=S.door.a=0;S.door.leaf.rotation.y=0}"""
# The wall's header is a long strip of the same view: left, right, bottom, top in camera units, as in CROPS in index.html. The part
# for phones is cut from it. Lamp posts and the like are left out, so nothing stands in front of the windows.
HEAD, PHONE = (-1.64, 5.28, -.37, .60), (-.56, 2.64)
CLEAR = "([w,h,x,vw])=>{const s=__store,st=s.shop().street;for(const m of [...st.cards,...st.lamps])(m.isObject3D?m:m.c||m.g||{}).visible=false;s.cam.setViewOffset(w,h,x,0,vw,h)}"
def header(p, K=320, V=1.24):
    w, h, R = round((HEAD[1] - HEAD[0]) * K), round(V * K), HEAD[1]; args = [round(2 * R * K), h, round((R + HEAD[0]) * K), w]
    return take(p, w, h, 2, V, args), 2 * K, V
def take(p, w, h, scale, v=TALL, strip=None):
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale); pg.set_default_timeout(240000); pg.add_init_script(SET)
    pg.goto("http://127.0.0.1:8765/store/#debug,webgl,walk"); pg.wait_for_function("window.__store&&document.getElementById('entry').classList.contains('gone')")
    for ms in (16000, 6000):
        pg.evaluate(POSE, v); strip and pg.evaluate(CLEAR, strip); pg.wait_for_timeout(ms)
    im = Image.open(io.BytesIO(pg.screenshot(timeout=240000))).convert("RGB"); b.close(); return im
with sync_playwright() as p:
    if "wide" in WHICH:
        wide = take(p, 1240, 656, 2); k = wide.height / TALL    # 3.1 x 1.64
        wide.resize((2170, 1148), Image.LANCZOS).save(f"{OUT}/entry.webp", quality=78, method=6)
        l, r, b, t = -.83, 1.546, -.60, .6474; x, y = wide.width / 2, wide.height / 2        # the share image is a piece of it
        wide.crop((round(x + l * k), round(y - t * k), round(x + r * k), round(y - b * k))).resize((1200, 630), Image.LANCZOS).save(f"{OUT}/../og.jpg", quality=82)
    if "tall" in WHICH: take(p, 620, 820, 2).save(f"{OUT}/entry-tall.webp", quality=78, method=6)   # 1.24 x 1.64
    if "header" in WHICH:
        im, k, v = header(p); y = im.height / 2; im = im.crop((0, round(y - HEAD[3] * k), im.width, round(y - HEAD[2] * k)))
        im.save(f"{OUT}/head.webp", quality=78, method=6); im.resize((im.width // 2, im.height // 2), Image.LANCZOS).save(f"{OUT}/head-s.webp", quality=80, method=6)
        header(p, 160, TALL)[0].resize((1107, 262), Image.LANCZOS).save(f"{OUT}/head-far.webp", quality=72, method=6)   # all of it, small: fills the corners while the header grows
        im.crop((round((PHONE[0] - HEAD[0]) * k), 0, round((PHONE[1] - HEAD[0]) * k), im.height)).save(f"{OUT}/head-m.webp", quality=76, method=6)
print({f: os.path.getsize(f"{OUT}/{f}") // 1024 for f in ("entry.webp", "entry-tall.webp", "head.webp", "head-s.webp", "head-m.webp", "head-far.webp")})
