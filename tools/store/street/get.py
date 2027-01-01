# Downloads the CC0 models and materials the street is built from, into the current folder.
import json,urllib.request,os,sys,concurrent.futures as cf
UA={"User-Agent":"WallOfPSPlus/1.0 (https://wallofpsplus.com/about)"}
def get(u,p):
    os.makedirs(os.path.dirname(p),exist_ok=True)
    if not os.path.exists(p): open(p,"wb").write(urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=120).read())
def api(n): return json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{n}",headers=UA)).read())
jobs=[]
for n,res in [("modular_urban_apartments_facade","2k"),("street_lamp_01","1k"),("fire_hydrant","1k"),("metal_trash_can","1k"),("covered_car","1k"),("modular_fire_escape","1k"),("modular_street_seating","1k"),("utility_box_01","1k")]:
    f=api(n)["gltf"]; f=f.get(res) or f["1k"]; g=f["gltf"]
    jobs.append((g["url"],f"m/{n}/{n}.gltf"))
    for k,v in g["include"].items(): jobs.append((v["url"],f"m/{n}/{k}"))
for a in ["Terrazzo001","Terrazzo009","Terrazzo013","Tiles040","Carpet012","Asphalt031","Road012A","Bricks090"]: jobs.append((f"https://ambientcg.com/get?file={a}_1K-JPG.zip",f"a/{a}.zip"))
def t(j):
    try: get(*j); return None
    except Exception as e: return (j[0],str(e))
with cf.ThreadPoolExecutor(8) as ex: print([r for r in ex.map(t,jobs) if r])
