# Takes the picture of the shopfront that covers the loading and hangs on the wall (store/street/entry*.webp, door*.webp).
# It has to be exactly what the 3D camera sees from the pavement, so it is photographed in the shop itself. Run it again
# whenever the front, the spot you start from or the camera changes: serve the repo on port 8765, then python3 tools/store/entry.py
import sys, io, os
from PIL import Image
from playwright.sync_api import sync_playwright
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../store/street"); WHICH = sys.argv[1:] or ["wide", "tall"]
TALL = 1.64                                  # how much the picture covers top to bottom, in camera units (see store/index.html)
SET = "try{localStorage.setItem('psplus-shop-welcomed','1');localStorage.setItem('psplus-shop-quality','max');localStorage.removeItem('psplus-marks')}catch(e){}"
POSE = """v=>{const s=__store,S=s.shop();S.street.cars.forEach(c=>{c.c.visible=false;c.wait=1e9});s.walk.hold=s.walk.on=true;document.getElementById('entry').hidden=true;document.body.classList.add('arriving');
  s.cam.fov=2*Math.atan(v/2)*180/Math.PI;s.cam.updateProjectionMatrix();s.P.x=-S.halfW+3.4;s.walk.path=null;s.setWalk(0);S.door.to=S.door.a=0;S.door.leaf.rotation.y=0}"""
def take(p, w, h, scale):
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale); pg.set_default_timeout(240000); pg.add_init_script(SET)
    pg.goto("http://127.0.0.1:8765/store/#debug,webgl,walk"); pg.wait_for_function("window.__store&&document.getElementById('entry').classList.contains('gone')")
    pg.evaluate(POSE, TALL); pg.wait_for_timeout(16000); pg.evaluate(POSE, TALL); pg.wait_for_timeout(5000)
    im = Image.open(io.BytesIO(pg.screenshot(timeout=240000))).convert("RGB"); b.close(); return im
with sync_playwright() as p:
    if "wide" in WHICH:
        wide = take(p, 1240, 656, 2); k = wide.height / TALL    # 3.1 x 1.64
        wide.resize((2170, 1148), Image.LANCZOS).save(f"{OUT}/entry.webp", quality=78, method=6)
        # the two doorways on the wall are pieces of it: left, right, bottom, top, as in CROPS in index.html. So is the share image.
        for name, (l, r, b, t), size in (("street/door.webp", (-.43, .47, -.66, .56), (720, 976)), ("street/door-wide.webp", (-.5, 1, -.70, .82), (900, 912)), ("og.jpg", (-.83, 1.546, -.60, .6474), (1200, 630))):
            x, y = wide.width / 2, wide.height / 2
            wide.crop((round(x + l * k), round(y - t * k), round(x + r * k), round(y - b * k))).resize(size, Image.LANCZOS).save(f"{OUT}/../{name}", quality=82 if name[-3:] == "jpg" else 80, **({} if name[-3:] == "jpg" else {"method": 6}))
    if "tall" in WHICH: take(p, 620, 820, 2).save(f"{OUT}/entry-tall.webp", quality=78, method=6)   # 1.24 x 1.64
print({f: os.path.getsize(f"{OUT}/{f}") // 1024 for f in ("entry.webp", "entry-tall.webp", "door.webp", "door-wide.webp")})
