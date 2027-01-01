# The shop's fittings: shelving, end panels, counter, TVs, popcorn machine and so on. Writes kit.glb to $WORK.
# Coordinates are the shop's own (x right, y up, z towards the window, metres). Soft shadows are worked out here
# and stored in the corners of each face, so they cost nothing to draw.
import bpy,bmesh,math,os,random
from mathutils import Vector,Matrix
from mathutils.bvhtree import BVHTree
bpy.ops.wm.read_factory_settings(use_empty=True); col=bpy.context.scene.collection; rnd=random.Random(3)
SY=[.26,.76,1.26,1.76]
def B(x,y,z): return Vector((x,-z,y))
MATS={}
def M(n):
    if n not in MATS: MATS[n]=bpy.data.materials.new(n)
    return MATS[n]
class Model:
    def __init__(s,name): s.name=name; s.parts=[]
    def add(s,bm,m,smooth=True):
        me=bpy.data.meshes.new("p"); bm.to_mesh(me); bm.free(); me.materials.append(M(m))
        for p in me.polygons: p.use_smooth=smooth
        o=bpy.data.objects.new("p",me); col.objects.link(o); s.parts.append(o); return o
    def box(s,m,w,h,d,x,y,z,r=.008,seg=2,ry=0,rx=0,rz=0):
        bm=bmesh.new(); bmesh.ops.create_cube(bm,size=1,matrix=Matrix.Diagonal((w,d,h,1)))
        if r: bmesh.ops.bevel(bm,geom=bm.edges[:],offset=min(r,w*.48,h*.48,d*.48),segments=seg,affect="EDGES",profile=.5)
        bm.transform(Matrix.Translation(B(x,y,z))@Matrix.Rotation(ry,4,"Z")@Matrix.Rotation(rx,4,"X")@Matrix.Rotation(rz,4,"Y")); return s.add(bm,m)
    def quad(s,m,w,h,x,y,z):   # one flat face looking along +x
        bm=bmesh.new(); bm.faces.new([bm.verts.new(B(x,y+a*h/2,z+b*w/2)) for a,b in((-1,1),(-1,-1),(1,-1),(1,1))]); s.add(bm,m,False)
    def cyl(s,m,r,h,x,y,z,axis="y",n=20,r2=None,bev=0):
        bm=bmesh.new(); bmesh.ops.create_cone(bm,cap_ends=True,segments=n,radius1=r,radius2=r if r2 is None else r2,depth=h)
        if bev: bmesh.ops.bevel(bm,geom=[e for e in bm.edges if all(len(f.verts)>4 or True for f in e.link_faces) and any(len(f.verts)>4 for f in e.link_faces)],offset=bev,segments=2,affect="EDGES")
        R={"y":Matrix.Identity(4),"x":Matrix.Rotation(math.pi/2,4,"Y"),"z":Matrix.Rotation(math.pi/2,4,"X")}[axis]; bm.transform(Matrix.Translation(B(x,y,z))@R); return s.add(bm,m)
    def lathe(s,m,pts,x,y,z,n=24):
        bm=bmesh.new(); vs=[[bm.verts.new(B(x+math.cos(a*2*math.pi/n)*r,y+h,z+math.sin(a*2*math.pi/n)*r)) for a in range(n)] if r>1e-5 else [bm.verts.new(B(x,y+h,z))] for r,h in pts]
        for a,b in zip(vs,vs[1:]):
            for i in range(n):
                j=(i+1)%n
                if len(a)==1: bm.faces.new((a[0],b[i],b[j]))
                elif len(b)==1: bm.faces.new((a[i],b[0],a[j]))
                else: bm.faces.new((a[i],b[i],b[j],a[j]))
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces); return s.add(bm,m)
    def sheet(s,m,prof,z0,z1,n=1):   # a bent-metal profile (x,y) run along z
        bm=bmesh.new(); rows=[[bm.verts.new(B(x,y,z0+(z1-z0)*k/n)) for x,y in prof] for k in range(n+1)]
        for a,b in zip(rows,rows[1:]):
            for i in range(len(prof)): j=(i+1)%len(prof); bm.faces.new((a[i],a[j],b[j],b[i]))
        bm.faces.new(rows[0]); bm.faces.new(rows[-1][::-1]); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); return s.add(bm,m,False)
    def plate(s,m,pts,z,t):   # a flat shape in x,y with some thickness along z
        return s.sheet(m,pts,z-t/2,z+t/2)
    def tube(s,m,pts,r,n=8):
        bm=bmesh.new(); P=[B(*p) for p in pts]; rings=[]
        for i,p in enumerate(P):
            t=(P[min(i+1,len(P)-1)]-P[max(i-1,0)]).normalized(); u=t.orthogonal().normalized() if i==0 else (u-t*u.dot(t)).normalized(); v=t.cross(u)
            rings.append([bm.verts.new(p+(u*math.cos(k*2*math.pi/n)+v*math.sin(k*2*math.pi/n))*r) for k in range(n)])
        for a,b in zip(rings,rings[1:]):
            for i in range(n): j=(i+1)%n; bm.faces.new((a[i],a[j],b[j],b[i]))
        bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1]); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); return s.add(bm,m)
    def ring(s,m,w,h,bar,d,x,y,z,r=.006):   # a picture-frame moulding facing z
        for e in(-1,1): s.box(m,w+2*bar,bar,d,x,y+e*(h+bar)/2,z,r,1); s.box(m,bar,h,d,x+e*(w+bar)/2,y,z,r,1)
    def done(s,floor=True,ao=1.0,reach=1.0,block=(),cut=.3):
        # split long faces so the shading has somewhere to live
        for o in s.parts:
            if cut:
                bm=bmesh.new(); bm.from_mesh(o.data)
                for _ in range(4):
                    es=[e for e in bm.edges if e.calc_length()>cut]
                    if not es: break
                    bmesh.ops.subdivide_edges(bm,edges=es,cuts=1,use_grid_fill=True)
                bm.to_mesh(o.data); bm.free()
        bpy.ops.object.select_all(action="DESELECT")
        for o in s.parts: o.select_set(True)
        bpy.context.view_layer.objects.active=s.parts[0]
        if len(s.parts)>1: bpy.ops.object.join()
        o=bpy.context.object; o.name=s.name; o.data.name=s.name; bpy.ops.object.shade_smooth_by_angle(angle=.77)
        me=o.data; bm=bmesh.new(); bm.from_mesh(me)
        for w,h,d,x,y,z in block: b2=bmesh.new(); bmesh.ops.create_cube(b2,size=1,matrix=Matrix.Translation(B(x,y,z))@Matrix.Diagonal((w,d,h,1))); t=bpy.data.meshes.new("t"); b2.to_mesh(t); b2.free(); bm.from_mesh(t)
        if floor: vs=[bm.verts.new(v) for v in((-9,-9,0),(9,-9,0),(9,9,0),(-9,9,0))]; bm.faces.new(vs)
        clear={i for i,m in enumerate(me.materials) if m.name in("glassy",)}
        t=bmesh.new(); t.from_mesh(me)
        bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.index<len(me.polygons) and f.index>=0 and f.material_index in clear and f.index!=-1],context="FACES_ONLY"); bmesh.ops.triangulate(bm,faces=bm.faces[:]); bm.normal_update(); T=BVHTree.FromBMesh(bm)
        dirs=[]; N=72
        for i in range(N): zz=1-2*(i+.5)/N; q=math.sqrt(1-zz*zz); a=i*2.399963; dirs.append(Vector((math.cos(a)*q,math.sin(a)*q,zz)))
        sky=lambda d: .55+.75*max(0,d.z) if d.z>0 else .42
        ca=me.color_attributes.new("Col","FLOAT_COLOR","CORNER"); cache={}
        for p in me.polygons:
            c=p.center
            for li in p.loop_indices:
                v=me.vertices[me.loops[li].vertex_index].co; n=me.corner_normals[li].vector.copy(); key=(round(v.x,4),round(v.y,4),round(v.z,4),round(n.x,1),round(n.y,1),round(n.z,1),round((c-v).normalized().dot(Vector((.3,.5,.8))),1))
                if key not in cache:
                    o0=v+(c-v)*min(.12,.006/max(1e-4,(c-v).length))+p.normal*.003; g=t0=0
                    for d in dirs:
                        w=n.dot(d)
                        if w<=.02 or p.normal.dot(d)<=0: continue
                        L=w*sky(d); t0+=L; hit=T.ray_cast(o0,d,reach); g+=L if hit[0] is None else L*(.16+.5*(hit[3]/reach)**1.5 if hit[0].z>.002 or d.z>0 else .62)
                    k=(g/t0) if t0 else 1; cache[key]=round(max(.12,min(1,1-(1-k)*ao))*40)/40
                k=cache[key]; ca.data[li].color=(k,k,k,1)
        bm.free(); t.free(); me.color_attributes.active_color=ca; print(s.name,sum(len(p.vertices)-2 for p in me.polygons)); return o

# ---- shelving. One side, one metre long, stretched to length in the shop: bent-steel trays with a ticket rail
def shelves(name,h):
    m=Model(name)
    for y in [.075]+SY:
        top=y+.008
        m.sheet("white",[(.03,top),(h-.016,top),(h-.008,top-.004),(h-.005,top-.010),(h-.005,top-.040),(h-.022,top-.040),(h-.022,top-.018),(.03,top-.018)],-.5,.5)
        m.sheet("yellow",[(h-.005,top+.010),(h+.001,top+.013),(h+.006,top+.011),(h+.019,top-.040),(h+.016,top-.049),(h+.008,top-.052),(h-.005,top-.052)],-.5,.5)
    m.sheet("dark",[(.03,.0),(h-.06,.0),(h-.06,.066),(.03,.066)],-.5,.5)
    m.sheet("blue",[(0,2.18),(.034,2.18),(.040,2.186),(.040,2.226),(.030,2.236),(0,2.236)],-.5,.5)
    return m
def shade_long(name,h):   # shaded as part of a long run, so the open ends of the metre don't show
    m=shelves(name,h); o=m.done(cut=0,block=[(h-.03,.03,9,h/2+.015,y-.001,z) for y in [.068]+[v-.002 for v in SY] for z in (5.0,-5.0)]+[(.03,2.2,9,.015,1.1,0)]); return o
shade_long("run",.36); shade_long("runwall",.42)
def upright(name,h):   # slotted post with a bracket under every shelf
    m=Model(name); m.box("steel",.022,2.12,.034,.041,1.12,0,.003,1)
    for i in range(20): m.quad("dark",.008,.045,.0526,.20+i*.1,0)
    for y in SY:
        t=y-.011; m.plate("steel",[(.05,t),(h-.05,t),(h-.05,t-.014),(.12,t-.062),(.05,t-.075)],0,.007)
    m.done(cut=0,reach=.6,block=[(h-.05,.018,3,h/2+.02,y-.002,0) for y in SY])
upright("post",.36); upright("postwall",.42)
def endcap(name,w,cx,head):   # stands at the end of a run; +z faces out
    m=Model(name); m.box("blue",w,2.20,.046,cx,1.11,.025,.016,2)
    m.box("steel",w-.03,.13,.006,cx,.085,.049,.002,1)
    m.box("yellow",w+.012,.03,.056,cx,2.205,.025,.010,2)
    for e in(-1,1): m.box("blue",.022,1.98,.010,cx+e*(w/2-.034),1.17,.050,.004,2)
    if head:
        m.box("blue",1.10,.27,.070,0,2.345,.037,.020,3); m.ring("yellow",1.024,.204,.018,.014,0,2.345,.074,.005)
    m.done(cut=.8,block=[(w-.06,2.1,1.2,cx,1.05,-.62)])
endcap("endcap",.76,0,True); endcap("endwall",.43,0,False)
m=Model("endframe"); m.ring("yellow",.54,.72,.030,.022,0,1.42,.0125,.007); m.box("dark",.56,.74,.006,0,1.42,.008,0); m.ring("white",.58,.145,.012,.014,0,.92,.009,.004); m.done(cut=0,floor=False,block=[(.8,2,.1,0,1.2,-.05)])
m=Model("topper"); m.box("blue",.060,.56,2.70,.327,2.42,0,.018,3)   # the aisle sign's light box, facing +x
for e in(-1,1): m.box("yellow",.014,.018,2.64,.356,2.42+e*.262,0,.005); m.box("yellow",.014,.54,.018,.356,2.42,e*1.312,.005); m.cyl("steel",.012,.08,.32,2.17,e*.9,n=8)
m.done(cut=1.4,floor=False)
# ---- frames on the walls (facing +z, wall at z=0)
m=Model("posterframe"); m.ring("dark",.88,1.26,.036,.044,0,0,.022,.010); m.box("dark",.9,1.28,.02,0,0,.012,0); m.done(cut=0,floor=False,block=[(4,4,.1,0,0,-.05)])
m=Model("lightbox"); m.box("steel",1.03,1.33,.060,0,0,.030,.014,3); m.ring("steel",.9,1.2,.050,.030,0,0,.074,.012); m.done(cut=0,floor=False,block=[(4,4,.1,0,0,-.05)])
m=Model("boardframe"); m.ring("dark",2.06,1.126,.045,.055,0,0,.028,.012); m.box("dark",2.08,1.14,.02,0,0,.02,0); m.done(cut=0,floor=False,block=[(4,4,.1,0,0,-.05)])
# ---- hanging TV: two tubes back to back in one moulded case. Screens at z=+-.305, .56 x .42 or so
m=Model("tv"); TW,TH=TVW,TVH=.62,.465
m.box("black",.76,.60,.46,0,0,0,.055,2)
for f in(-1,1):
    for e in(-1,1): m.box("black",.075,.60,.10,e*.3455,0,f*.285,.022,2); m.box("black",.70,.0725,.10,0,e*.264+(-.0),f*.285,.022,2)
    m.box("dark",.64,.49,.02,0,0,f*.285,0)
    m.box("dark",.17,.018,.004,-.22,-.272,f*.336,.002,1)
    for i in range(5): m.box("dark",.006,.022,.004,.10+i*.014,-.272,f*.336,0)
    for i in range(3): m.cyl("steel",.007,.008,.27+i*.026,-.272,f*.337,"z",10)
for e in(-1,1): m.box("steel",.014,.20,.05,e*.386,.26,0,.004); m.cyl("steel",.016,.014,e*.394,.21,0,"x",12)
m.box("steel",.79,.014,.06,0,.36,0,.004); m.cyl("steel",.022,.32,0,.515,0,n=16); m.cyl("steel",.075,.016,0,.670,0,n=16); m.done(cut=0,floor=False)
# ---- the counter: an L in red laminate with rounded corners. Origin at the old layout's (cx, floor, cz)
def slab(m,mat,pts,y0,y1,r,edge=0,n=8):   # rounded outline (x,z), extruded, with a rounded top edge
    P=[];N=len(pts)
    for i in range(N):
        a,b,c=Vector(pts[i-1]),Vector(pts[i]),Vector(pts[(i+1)%N]); u=(a-b).normalized(); v=(c-b).normalized(); rr=r[i] if isinstance(r,(list,tuple)) else r
        if rr<=0: P.append(b); continue
        ang=u.angle(v); d=rr/math.tan(ang/2); ce=b+(u+v).normalized()*rr/math.sin(ang/2); p0=b+u*d-ce; p1=b+v*d-ce; t=p0.angle(p1)
        sgn=1 if p0.x*p1.y-p0.y*p1.x>0 else -1
        for k in range(n+1): q=sgn*t*k/n; P.append(ce+Vector((p0.x*math.cos(q)-p0.y*math.sin(q),p0.x*math.sin(q)+p0.y*math.cos(q))))
    bm=bmesh.new(); f=bm.faces.new([bm.verts.new(B(p.x,y0,p.y)) for p in P]); g=bmesh.ops.extrude_face_region(bm,geom=[f]); bmesh.ops.translate(bm,verts=[v for v in g["geom"] if isinstance(v,bmesh.types.BMVert)],vec=(0,0,y1-y0)); bmesh.ops.recalc_face_normals(bm,faces=bm.faces)
    if edge: bmesh.ops.bevel(bm,geom=[e for e in bm.edges if abs(e.verts[0].co.z-e.verts[1].co.z)<1e-5],offset=edge,segments=3,affect="EDGES",profile=.5)
    m.add(bm,mat)
L=lambda o:[(-1.70-o,-.35-o),(1.60+o,-.35-o),(1.60+o,1.25+o),(.90-o,1.25+o),(.90-o,.35+o),(-1.70-o,.35+o)]
R=[.16,.30,.08,.08,.05,.16]
m=Model("counter"); slab(m,"dark",L(-.06),0,.10,[.1,.24,.03,.03,.1,.1]); slab(m,"red",L(0),.10,.955,R)
for y in(.20,.86): slab(m,"steel",L(.006),y-.012,y+.012,[q+.006 for q in R],.003)
slab(m,"yellow",L(.03),.955,.985,[q+.03 for q in R],.006); slab(m,"cream",L(.05),.985,1.043,[q+.05 for q in R],.018)
# the till: a beige computer from about 1995, a receipt printer and a scanner, on the long arm and facing the staff (+z), who stand in
# the crook of the L. Customers see its back. A stack of tapes on the side arm.
T=.50; tz=lambda z:.695-z   # these were drawn facing -z; tz turns them round
m.box("beige",.34,.085,.34,T,1.086,tz(.72),.012,3); m.box("dark",.16,.012,.004,T,1.095,tz(.549),0); m.box("beige",.10,.03,.12,T,1.142,tz(.73),.01)
m.box("beige",.335,.29,.13,T,1.305,tz(.640),.022,3); m.box("beige",.25,.22,.20,T,1.305,tz(.80),.05,3); m.box("screen",.255,.20,.006,T,1.315,tz(.5745),.02,3)
m.box("beige",.36,.022,.15,T,1.054,tz(.44),.007)
for r in range(4):
    for k in range(12): m.box("cream",.0225,.010,.022,T-.148+k*.0262,1.069,tz(.395+r*.028),.003,1)
m.box("beige",.15,.13,.19,T+.36,1.108,.05,.018,3); m.box("white",.075,.09,.002,T+.36,1.21,.04,0,rx=.25)
m.box("black",.055,.10,.045,T-.30,1.093,.05,.014); m.box("black",.06,.045,.11,T-.30,1.155,.08,.018)
for i,cn in enumerate(["blue","white","dark","blue","yellow"]): m.box(cn,.30,.028,.20,1.25+rnd.uniform(-.012,.012),1.058+i*.029,.72+rnd.uniform(-.012,.012),.004,1,ry=rnd.uniform(-.1,.1))
m.done(cut=.25)
# ---- popcorn machine, front to -z and back to +z alike. Origin on the counter top
m=Model("popcorn"); m.box("red",.54,.11,.44,0,.065,0,.02,3); m.box("yellow",.546,.012,.446,0,.112,0,.004)
for e in(-1,1):
    for q in(-1,1): m.cyl("chrome",.012,.47,e*.245,.35,q*.195,n=12); m.cyl("dark",.018,.015,e*.22,.0075,q*.17,n=12)
m.box("red",.56,.135,.46,0,.645,0,.024,3); m.box("yellow",.566,.012,.466,0,.582,0,.004); m.box("yellow",.566,.012,.466,0,.708,0,.004); m.box("red",.42,.05,.34,0,.735,0,.02,3)
n=9
for f in(-1,1):   # a scalloped awning under the sign
    for i in range(n): m.cyl("cream" if i%2 else "red",.0305,.006,-.244+i*.061,.578,f*.226,"z",16)
m.box("steel",.50,.01,.40,0,.124,0,.003,1)
m.lathe("chrome",[(0,-.13),(.075,-.13),(.088,-.12),(.09,-.02),(.095,-.015),(.095,-.008),(0,-.004)],.06,.535,0,24); m.tube("chrome",[(.06,.53,0),(.06,.60,0)],.008); m.tube("chrome",[(.15,.47,0),(.20,.47,0),(.225,.44,0)],.006); m.box("dark",.05,.018,.018,.232,.435,0,.006)
for _ in range(230):   # popped corn, heaped to one side
    a,r=rnd.uniform(0,6.283),rnd.random()**.6; x,z=math.cos(a)*r*.225,math.sin(a)*r*.175; h=.105*(1-(abs(x+.05)/.29)**1.6)*(1-(abs(z)/.21)**2)
    y=.13+max(0,h)*rnd.uniform(.72,1.05)+.006; bm=bmesh.new(); bmesh.ops.create_icosphere(bm,subdivisions=1,radius=rnd.uniform(.0105,.016)); 
    for v in bm.verts: v.co*=rnd.uniform(.7,1.25)
    bm.transform(Matrix.Translation(B(x,y,z))); m.add(bm,"corn")
m.lathe("corn",[(0,.09),(.08,.082),(.15,.05),(.19,.015),(.2,0)],-.03,.128,0,18)
m.box("glassy",.47,.455,.004,0,.35,-.197,0); m.box("glassy",.47,.455,.004,0,.35,.197,0)
for e in(-1,1): m.box("glassy",.004,.455,.37,e*.247,.35,0,0)
m.done(cut=.3,floor=True,reach=.35)
# ---- returns bin, slot facing the shop (-z)
m=Model("returns"); m.box("blue",.70,.98,.50,0,.53,0,.035,4); m.box("dark",.60,.05,.40,0,.025,0,.01); m.box("blue",.74,.10,.54,0,1.06,0,.04,4); m.box("yellow",.745,.014,.545,0,1.005,0,.005)
m.box("steel",.52,.17,.02,0,.86,-.253,.012); m.box("dark",.44,.085,.006,0,.865,-.265,.004); m.box("steel",.46,.085,.012,0,.885,-.285,.005,2,rx=.55); m.tube("chrome",[(-.09,.845,-.30),(-.09,.84,-.325),(.09,.84,-.325),(.09,.845,-.30)],.007)
for e in(-1,1):
    for q in(.15,.95): m.cyl("steel",.010,.006,e*.31,q,-.252,"z",10)
m.box("steel",.05,.075,.008,.27,.45,-.253,.004); m.ring("steel",.60,.19,.014,.010,0,.68,-.253,.003); m.done()
# ---- shopping baskets, nested, on a little wheeled stand
m=Model("baskets"); m.box("dark",.50,.03,.36,0,.085,0,.012)
for e in(-1,1):
    for q in(-1,1): m.cyl("black",.028,.018,e*.21,.03,q*.15,"x",14); m.box("steel",.02,.04,.02,e*.21,.06,q*.15,.004)
for i in range(6):
    y=.105+i*.072
    m.box("red",.44,.008,.29,0,y,0,.003,1)
    for f in(-1,1):
        m.box("red",.52,.026,.014,0,y+.205,f*.176,.005); m.box("red",.014,.026,.36,f*.254,y+.205,0,.005)
        for lv in((.07,.14) if i==5 else(.17,)): m.box("red",.46+lv*.28,.012,.007,0,y+lv,f*(.147+lv*.14),0); m.box("red",.007,.012,.30+lv*.28,f*(.222+lv*.14),y+lv,0,0)
        if i in(0,5):
            for k in range(12): m.box("red",.009,.205,.006,-.21+k*.0382,y+.1,f*.162,0,rx=f*-.14)
            for k in range(8): m.box("red",.006,.205,.009,f*.238,y+.1,-.133+k*.038,0,rz=f*.14)
yy=.105+5*.072+.205
for f in(-1,1): m.tube("chrome",[(-.25,yy,f*.05)]+[(-.25+.5*k/10,yy+math.sin(math.pi*k/10)*.13,f*(.05+math.sin(math.pi*k/10)*.05)) for k in range(1,10)]+[(.25,yy,f*.05)],.006,6)
m.done(cut=.35,reach=.5)
# ---- the feature table: a rounded plinth and a step, with a sign on two posts
m=Model("table"); T=lambda w,d:[(-w,-d),(w,-d),(w,d),(-w,d)]
slab(m,"dark",T(1.08,.58),0,.07,.10); slab(m,"blue",T(1.15,.65),.07,.60,.12); slab(m,"steel",T(1.156,.656),.12,.145,.126,.003); slab(m,"yellow",T(1.18,.68),.60,.645,.14,.014)
slab(m,"white",T(.875,.31),.645,1.0,.06,.0); slab(m,"yellow",T(.895,.33),1.0,1.035,.075,.012)
for e in(-1,1): m.cyl("chrome",.018,.68,e*.80,1.37,0,n=16); m.cyl("chrome",.034,.012,e*.80,1.04,0,n=20,bev=.003)
m.box("blue",1.90,.42,.044,0,1.86,0,.016,3)
for f in(-1,1): m.ring("yellow",1.805,.338,.020,.012,0,1.86,f*.025,.004)
m.done()
# ---- staff door in the back wall, facing +z
m=Model("door"); m.ring("steel",1.06,2.12,.06,.09,0,1.03,.03,.008); m.box("blue",1.06,2.09,.045,0,1.045,.025,.006); m.box("steel",.98,.22,.005,0,.14,.049,.002,1); m.box("dark",.30,.62,.006,0,1.52,.048,.004); m.ring("steel",.29,.61,.022,.014,0,1.52,.050,.004)
m.box("steel",.07,.26,.008,.44,1.04,.051,.003); m.tube("chrome",[(.44,1.06,.05),(.44,1.06,.098),(.43,1.06,.105),(.33,1.06,.105)],.009); m.cyl("chrome",.012,.006,.44,.97,.057,"z",14)
for y in(.3,1.05,1.8): m.cyl("steel",.010,.10,-.535,y,.055,n=10)
m.done(block=[(4,4,.1,0,2,-.05)])
# ---- gumball machine
m=Model("gumball"); m.lathe("dark",[(0,0),(.17,0),(.175,.012),(.15,.03),(.05,.045),(.03,.06),(.026,.5),(.03,.62),(.09,.655),(0,.66)],0,0,0,28)
m.box("red",.225,.26,.225,0,.785,0,.03,4); m.box("chrome",.10,.13,.02,0,.80,-.118,.01,3); m.cyl("chrome",.034,.02,0,.825,-.132,"z",22,bev=.004); m.box("chrome",.012,.052,.018,0,.825,-.15,.005); m.box("dark",.055,.045,.02,0,.725,-.122,.008); m.box("chrome",.075,.05,.012,0,.722,-.135,.006,2,rx=.25)
m.lathe("red",[(.105,.905),(.125,.915),(.125,.935),(.10,.945)],0,0,0,28); m.lathe("red",[(.085,1.235),(.105,1.24),(.105,1.258),(.07,1.29),(.02,1.302),(0,1.302)],0,0,0,28); m.cyl("chrome",.014,.02,0,1.31,0,n=12)
g0=.165
for _ in range(230):
    while True:
        x,y,z=[rnd.uniform(-1,1) for _ in range(3)]
        if .66<x*x+y*y+z*z<.87 and y<.42 or (abs(y-.42)<.08 and x*x+z*z<.75): break
    bm=bmesh.new(); bmesh.ops.create_icosphere(bm,subdivisions=1,radius=.0165); bm.transform(Matrix.Translation(B(x*g0,1.088+y*g0*.93,z*g0))); m.add(bm,"gum%d"%rnd.randrange(5))
m.lathe("glassy",[(.095,.94),(.13,.965),(.160,1.02),(.172,1.09),(.160,1.16),(.128,1.215),(.088,1.24)],0,0,0,28)
m.done(cut=0,reach=.4)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=os.environ.get("WORK","work")+"/kit.glb",export_apply=True,export_yup=True,export_texcoords=False,export_vertex_color="ACTIVE",export_materials="EXPORT")
