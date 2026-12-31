# The street outside the shop, built and lit in Blender (pip install bpy). See README.md in this folder.
import bpy,sys,os,math,random
WORK=os.environ.get("WORK","work")   # downloads and renders live here, outside the repo
from mathutils import Vector,Matrix
W=72.0; rnd=random.Random(5)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene; col=sc.collection
def imp(n):
    before=set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=f"{WORK}/m/{n}/{n}.gltf")
    r={o.name:o for o in bpy.data.objects if o not in before and o.type=="MESH"}
    for o in r.values(): o.hide_render=True; o["mw"]=1
    return r
K=imp("modular_urban_apartments_facade"); bpy.context.view_layer.update()
def mat(name,color=(1,1,1),rough=.6,metal=0,emit=None,es=1,tr=0):
    m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value=(*color,1); b.inputs["Roughness"].default_value=rough; b.inputs["Metallic"].default_value=metal
    if emit: b.inputs["Emission Color"].default_value=(*emit,1); b.inputs["Emission Strength"].default_value=es
    if tr: b.inputs["Transmission Weight"].default_value=tr; b.inputs["IOR"].default_value=1.02
    return m
def srgb(h): h=h.lstrip("#"); return tuple(((int(h[i:i+2],16)/255)**2.2) for i in (0,2,4))
def box(m,x0,x1,y0,y1,z0,z1):
    me=bpy.data.meshes.new("b"); v=[(x,y,z) for x in(x0,x1) for y in(y0,y1) for z in(z0,z1)]
    me.from_pydata(v,[],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]); me.materials.append(m); o=bpy.data.objects.new("b",me); col.objects.link(o); return o
def area(x,y,z,sx,sy,color,power,rot=(0,0,0)):
    l=bpy.data.lights.new("a","AREA"); l.shape="RECTANGLE"; l.size=sx; l.size_y=sy; l.color=color; l.energy=power; o=bpy.data.objects.new("a",l); o.location=(x,y,z); o.rotation_euler=rot; o.visible_camera=False; col.objects.link(o); return o
def text(s,font,size,x,y,z,m,ext=.02,bev=0,fill=True,maxw=None):
    c=bpy.data.curves.new("t","FONT"); c.body=s; c.font=font; c.size=size; c.align_x="CENTER"; c.align_y="CENTER"; c.extrude=ext; c.bevel_depth=bev; c.fill_mode="BOTH" if fill else "NONE"; c.materials.append(m)
    o=bpy.data.objects.new("t",c); o.rotation_euler=(math.pi/2,0,0); o.location=(x,y,z); col.objects.link(o); bpy.context.view_layer.update()
    if maxw and o.dimensions.x>maxw: k=maxw/o.dimensions.x; o.scale=(k,k,k)
    return o
BUNGEE=bpy.data.fonts.load(WORK+"/f/bungee-latin-400-normal.ttf"); ARCH=bpy.data.fonts.load(WORK+"/f/archivo-b.ttf"); MARK=bpy.data.fonts.load(WORK+"/f/permanent-marker-latin-400-normal.ttf")
# the kit's window glass: clear, with a little reflection
for m in bpy.data.materials:
    if "glass" in m.name:
        nt=m.node_tree; nt.nodes.clear(); out=nt.nodes.new("ShaderNodeOutputMaterial"); mx=nt.nodes.new("ShaderNodeMixShader"); t=nt.nodes.new("ShaderNodeBsdfTransparent"); g=nt.nodes.new("ShaderNodeBsdfGlossy"); g.inputs["Roughness"].default_value=.08
        mx.inputs[0].default_value=.07; nt.links.new(t.outputs[0],mx.inputs[1]); nt.links.new(g.outputs[0],mx.inputs[2]); nt.links.new(mx.outputs[0],out.inputs[0])
# tinted copies of the brick for each building
def tinted(m,tint,sat=1,val=1):
    m=m.copy(); nt=m.node_tree; b=next(n for n in nt.nodes if n.type=="BSDF_PRINCIPLED"); s=b.inputs["Base Color"]
    if not s.links: return m
    src=s.links[0].from_socket; h=nt.nodes.new("ShaderNodeHueSaturation"); h.inputs["Saturation"].default_value=sat; h.inputs["Value"].default_value=val
    x=nt.nodes.new("ShaderNodeMix"); x.data_type="RGBA"; x.blend_type="MULTIPLY"; x.inputs["Factor"].default_value=1
    nt.links.new(src,h.inputs["Color"]); nt.links.new(h.outputs["Color"],x.inputs[6]); x.inputs[7].default_value=(*tint,1); nt.links.new(x.outputs[2],s); return m
TM={}
def put(name,x,z,skin=None,y=0):
    s=K[name]; o=s.copy(); o.hide_render=False; mw=s.matrix_world.copy()
    # each module sits on a 4 m grid in the kit: bring its 3 m cell back to the origin
    c=[mw@Vector(v) for v in s.bound_box]; cx=min(p.x for p in c); cz=min(p.z for p in c)
    gx,gz=CELL[name]; o.parent=None; o.matrix_world=Matrix.Translation((x-gx,y,z-gz))@mw; col.objects.link(o)
    if skin:
        for i,sl in enumerate(o.material_slots):
            key=(sl.material.name,skin)
            if key not in TM: TM[key]=tinted(sl.material,*skin)
            sl.link="OBJECT"; sl.material=TM[key]
    return o
CELL={}
for n,o in K.items():
    c=[o.matrix_world@Vector(v) for v in o.bound_box]; mx=(min(p.x for p in c)+max(p.x for p in c))/2; mz=(min(p.z for p in c)+max(p.z for p in c))/2
    CELL[n]=(math.floor(mx/4)*4 if mx>0 else -3, math.floor(mz/4)*4)
UP={"large":("wall_window_centered_large_0%d","window_centered_large_0%d"),"double":("wall_window_centered_double_0%d","window_centered_double_0%d"),"small":("wall_window_centered_small_0%d","window_centered_small_0%d")}
curt=[mat("curt%d"%i,srgb(c),.9) for i,c in enumerate(["#e9dcc0","#d8c7b0","#c9d2dc","#e6d9d0"])]
dark=mat("dark",(.012,.013,.02),.8); rooms=[]
for i,(c,s) in enumerate([("#ffb866",.8),("#ffa850",.6),("#ffcf90",1.0),("#ffdcb0",.75),("#7ea6f0",.3),("#ff9d48",.42)]): rooms.append(mat("room%d"%i,(.2,.15,.1),.9,emit=srgb(c),es=s))
def window_room(x,z,lit):
    box(dark if not lit else rnd.choice(rooms),x+.2,x+2.8,.75,.8,z+.1,z+2.9)
    box(dark,x+.15,x+.2,.12,.8,z+.1,z+2.9); box(dark,x+2.8,x+2.85,.12,.8,z+.1,z+2.9)
    r=rnd.random(); cm=rnd.choice(curt)
    if r<.45: # curtains drawn to the sides
        a=rnd.uniform(.35,.75); 
        for x0,x1 in((x+.35,x+.35+a),(x+2.65-a,x+2.65)):
            n=int((x1-x0)/.09)
            for k in range(n): box(cm,x0+k*.09,x0+k*.09+.06,.2+.03*(k%2),.24+.03*(k%2),z+.35,z+2.75)
    elif r<.85: box(cm,x+.3,x+2.7,.2,.21,z+rnd.uniform(1.0,2.0),z+2.8)   # a blind, part way down
    if lit and rnd.random()<.4: box(dark,x+rnd.uniform(.8,1.8),x+rnd.uniform(1.9,2.1),.5,.55,z+.3,z+rnd.uniform(.9,1.3))
steel=mat("steel",(.05,.055,.06),.35,.8); alum=mat("alum",(.35,.36,.38),.3,.9); black=mat("black",(.02,.02,.022),.5)
glass=mat("glass",(1,1,1),.02,tr=1); stone=mat("stone",srgb("#6d675e"),.8); wfloor=mat("wf",srgb("#7a5a3c"),.5); white=mat("white",srgb("#e8e4da"),.7)
STK=[mat("s%d"%i,srgb(c),.5) for i,c in enumerate(["#b0412e","#2e6bb0","#d9b23a","#3d8a52","#7a4ab0","#e8e2d2","#20242e","#d77a2c"])]
def shop(x,n,name,kind,frame,wall,light,sign,awn=None):
    w=n*3; f=mat("fr",srgb(frame),.45); wl=mat("wl",srgb(wall),.8); D=3.4
    # room
    box(wl,x+.1,x+w-.1,D,D+.05,0,2.9); box(wl,x+.05,x+.1,.1,D,0,2.9); box(wl,x+w-.1,x+w-.05,.1,D,0,2.9); box(white,x,x+w,.1,D,2.62,2.7); box(wfloor,x,x+w,.0,D,.0,.06)
    for k in range(n): area(x+1.5+3*k,1.6,2.58,1.8,.9,srgb(light),62)
    # front: stall riser, mullions, door, fascia
    dx=x+w-1.5; box(f,x+.12,dx-.05,-.06,.08,.0,.5)
    for a in [x+.12,dx-.09]+[x+.12+(dx-x-.2)*k/(n) for k in range(1,n)]: box(f,a,a+.07,-.06,.08,.5,2.4)
    box(f,x+.12,x+w-.12,-.07,.08,2.3,2.42); box(f,x+.12,x+w-.12,-.05,.08,1.95,1.99); box(glass,x+.15,x+w-.15,-.005,.005,.5,2.32)
    for a in (dx,x+w-.45): box(f,a,a+.09,-.06,.06,0,2.3)
    box(alum,dx+.16,dx+.19,-.12,-.09,.85,1.35); box(f,dx,x+w-.4,-.04,.04,0,.25)
    box(f,x+.05,x+w-.05,-.12,.1,2.42,3.02)
    # the sign: a backlit box or neon tube
    st,sc1,sc2=sign
    if st=="box":
        m=mat("sb",(.5,.5,.5),.4,emit=srgb(sc1),es=1.5); box(m,x+.35,x+w-.35,-.26,-.12,2.47,2.98); box(steel,x+.31,x+w-.31,-.24,-.12,2.44,3.01)
        text(name,BUNGEE,.62,x+w/2,-.27,2.725,mat("st",srgb(sc2),.6),.003,maxw=w-1.2)
    else:
        m=mat("nt",(1,1,1),.4,emit=srgb(sc1),es=3.2); text(name,BUNGEE,.68,x+w/2,-.22,2.74,m,.01,0,maxw=w-1)
        for e in(-1,1): box(mat("nl",(1,1,1),.4,emit=srgb(sc1),es=2.2),x+.3,x+w-.3,-.2,-.18,2.72+e*.28,2.735+e*.28)
    area(x+w/2,-.4,2.75,w-1,.4,srgb(sc1),14,(-math.pi/2,0,0))
    if awn:
        a,b=[mat("aw",srgb(c),.8) for c in awn]; nst=int((w-.3)/.3)
        for k in range(nst):
            o=box(a if k%2 else b,x+.15+k*.3,x+.45+k*.3,-1.15,0,0,.02); o.rotation_euler=(math.radians(26),0,0); o.location=(0,-.1,2.38)
            box(a if k%2 else b,x+.15+k*.3,x+.45+k*.3,-1.16,-1.13,1.68,1.88)
    # inside
    if kind in("shelves","racks"):
        for lv in range(5 if kind=="shelves" else 3):
            z=.35+lv*.42; box(wfloor,x+.3,x+w-.3,D-.4,D-.02,z-.03,z); xx=x+.35
            while xx<x+w-.5: ww=rnd.uniform(.06,.2); box(rnd.choice(STK),xx,xx+ww,D-.34,D-.08,z,z+rnd.uniform(.18,.34)); xx+=ww+rnd.uniform(.01,.06)
        for k in range(n):
            xx=x+.6+k*2.6; box(wfloor,xx,xx+1.5,1.3,1.8,.05,.85)
            for q in range(9): box(rnd.choice(STK),xx+.05+q*.16,xx+.18+q*.16,1.32,1.7,.85,.85+rnd.uniform(.12,.32))
    if kind=="diner":
        box(alum,x+.3,x+w-.3,2.3,2.8,.05,1.0); box(STK[0],x+.3,x+w-.3,2.25,2.85,1.0,1.05)
        for k in range(int(w/.75)): box(alum,x+.62+k*.7,x+.66+k*.7,1.95,1.99,.05,.7); box(STK[0],x+.48+k*.7,x+.8+k*.7,1.8,2.1,.7,.78)
        for k in range(n*2):
            m=mat("bulb",(1,1,1),.4,emit=srgb("#ffd08a"),es=14); box(m,x+.7+k*1.4,x+.86+k*1.4,1.2,1.36,1.86,1.98); box(black,x+.775+k*1.4,x+.785+k*1.4,1.27,1.28,1.98,2.62)
        for k in range(3): box(mat("menu",(.1,.1,.1),.5,emit=srgb("#fff0cf"),es=1.1),x+.5+k*(w-1)/3,x+.3+(k+1)*(w-1)/3,D-.05,D-.01,1.75,2.35)
    if kind=="laundry":
        k=x+.35
        while k<x+w-.9:
            for z in(.1,.98): box(white,k,k+.76,D-.75,D-.02,z,z+.84); bpy.ops.mesh.primitive_torus_add(location=(k+.38,D-.77,z+.45),rotation=(math.pi/2,0,0),major_radius=.24,minor_radius=.03); bpy.context.object.data.materials.append(alum); box(black,k+.2,k+.56,D-.76,D-.755,z+.27,z+.63)
            k+=.8
        box(STK[1],x+.6,x+2.6,1.2,1.6,.4,.5); box(STK[1],x+.6,x+2.6,1.6,1.66,.5,.95)
    # people, as soft silhouettes
    def ball(m,px,py,pz,a,b,c): 
        bpy.ops.mesh.primitive_uv_sphere_add(location=(px,py,pz),segments=20,ring_count=12); o=bpy.context.object; o.scale=(a,b,c); o.data.materials.append(m); bpy.ops.object.shade_smooth()
    def limb(m,a,b,r):
        a,b=Vector(a),Vector(b); bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=(b-a).length,location=(a+b)/2,vertices=14); o=bpy.context.object; o.rotation_mode="QUATERNION"; o.rotation_quaternion=(b-a).to_track_quat("Z","Y"); o.data.materials.append(m); bpy.ops.object.shade_smooth(); ball(m,*a,r,r,r); ball(m,*b,r,r,r)
    def knit(n0,m):   # melt the parts of one garment into a single soft shape
        os=[o for o in col.objects if o not in n0 and o.type=="MESH" and o.data.materials and o.data.materials[0]==m]
        bpy.ops.object.select_all(action="DESELECT")
        for o in os: o.select_set(True)
        bpy.context.view_layer.objects.active=os[0]; bpy.ops.object.join(); o=bpy.context.object; bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
        r=o.modifiers.new("r","REMESH"); r.mode="VOXEL"; r.voxel_size=.018; r.use_smooth_shade=True; k=o.modifiers.new("s","SMOOTH"); k.iterations=9; k.factor=.6
    tops=[srgb(c) for c in("#6e2f2b","#2b4263","#47523a","#5b4a34","#2c2c33")]; flesh=[srgb(c) for c in("#c99a78","#8a5a3c","#e0b796")]
    for k in range(rnd.choice([1,2,2])):
        px=x+rnd.uniform(.8,w-2); py=2.05 if kind!="diner" else 1.5; q=rnd.uniform(.94,1.05); T=mat("top",rnd.choice(tops),.9); L=mat("leg",srgb(rnd.choice(["#26304a","#2a2622","#4a4a4e"])),.9); H=mat("flesh",rnd.choice(flesh),.6); st=rnd.uniform(.05,.12)
        n0=set(col.objects)
        for e in(-1,1): limb(L,(px+e*st,py,.12),(px+e*.075,py,.86*q),.072); limb(T,(px+e*.185,py,1.38*q),(px+e*.225,py+.01,1.12*q),.045); limb(H,(px+e*.225,py+.01,1.1*q),(px+e*.215,py-.05,.86*q),.034)
        ball(T,px,py,.99*q,.135,.1,.15); ball(T,px,py,1.17*q,.14,.1,.24); ball(T,px,py,1.33*q,.175,.1,.12); ball(L,px,py,.9*q,.13,.1,.1); knit(n0,T); knit(n0,L); limb(H,(px,py,1.45*q),(px,py,1.55*q),.05); ball(H,px,py,1.63*q,.082,.095,.115); ball(mat("hair",srgb(rnd.choice(["#2a1c14","#5a3a22","#191919","#8a6a3a"])),.8),px,py+.015,1.665*q,.092,.1,.1)
S=dict
buildings=[ # modules, floors, brick tint (colour, saturation, value), windows, shops as (modules, ...) or None for the front door
 (5,4,((1,.93,.88),.78,.9),"double",[(2,"PIZZA","diner","#2a1512","#8a3b2a","#ffcf96",("neon","#ff4a2e",""),("#b3261e","#efe6d3")),None,(2,"COMICS","racks","#182642","#d9cfae","#ffe9c8",("box","#ffd23c","#1a1a22"),None)]),
 (4,3,((.75,.72,.72),.25,1.05),"small",[(3,"LAUNDRY","laundry","#d7dbe0","#9fc7cf","#e6f4ff",("box","#bfeaff","#0d4a86"),None),None]),
 (5,4,((.85,.62,.54),.85,.8),"large",[(2,"NOODLES","diner","#111111","#7a2320","#ffbf80",("neon","#ffb52e",""),None),None,(2,"RECORDS","racks","#1e1a24","#4a3a5a","#ffd9b0",("neon","#45c8ff",""),None)]),
 (4,3,((1,.95,.85),.45,1.25),"double",[None,(3,"HARDWARE","shelves","#1f3b2c","#c9bd9c","#fff0d6",("box","#f4efe2","#1f5a34"),("#1f5a34","#efe6d3"))]),
 (6,4,((.9,.8,.78),.62,.75),"small",[(3,"DINER","diner","#a9adb3","#c9b9a0","#ffdcae",("neon","#ff3d6a",""),None),None,(2,"DONUTS","shelves","#f0dfe4","#f2c3cf","#ffeeda",("box","#ff9ec4","#5b1f35"),("#e87aa4","#fff4ee"))]),
]
x=0
for (n,fl,skin,win,gf) in buildings:
    k=x
    for g in gf:
        if g is None:
            put("wall_door_centered_small_01",k,0,skin); put("door_centered_small_01",k,0); box(rooms[1],k+.6,k+2.4,.9,.95,0,2.9)
            box(mat("pl",(1,1,1),.4,emit=srgb("#ffd9a0"),es=9),k+1.42,k+1.58,-.22,-.08,2.86,2.96); area(k+1.5,-.35,2.8,.2,.2,srgb("#ffd09a"),9); k+=3
        else: shop(k,*g); k+=g[0]*3
    wp,wi=UP[win]
    for f in range(1,fl):
        s=1 if f==1 else (3 if f==fl-1 else 2)
        for m in range(n): put(wp%s,x+m*3,f*3,skin); put(wi%s,x+m*3,f*3); window_room(x+m*3,f*3,rnd.random()<.48)
    H=fl*3; w=n*3
    box(stone,x,x+w,-.14,.1,2.98,3.12); box(stone,x-.02,x+w+.02,-.3,.3,H,H+.16); box(stone,x,x+w,-.2,.3,H+.16,H+.3); box(tinted(K["wall_standard_standard_01"].material_slots[0].material,*skin),x,x+w,-.05,.3,H+.3,H+.75); box(stone,x-.02,x+w+.02,-.12,.35,H+.75,H+.85)
    box(dark,x,x+w,4,4.1,0,H+.7)
    for e in (x,x+w-.12): box(stone,e,e+.12,-.1,.05,0,H)
    if fl==3: # a water tank or vents on the lower roofs
        for v in range(3): box(steel,x+2+v*3.1,x+2.7+v*3.1,1.5,2.2,H,H+1.2+.2*v)
    x+=w
# fire escape on the third building
F=imp("modular_fire_escape"); bpy.context.view_layer.update()
def fire(n,x,z):
    s=F[n]; c=[s.matrix_world@Vector(v) for v in s.bound_box]; o=s.copy(); o.hide_render=False; o.parent=None; o.matrix_world=Matrix.Translation((x,-.85,z))@s.matrix_world; col.objects.link(o)
for bx in(34.5,):
    for lv,z in((0,6.05),(1,9.05)):
        fire("modular_fire_escape_platform_middle",bx,z-4.12); fire("modular_fire_escape_railing_middle",bx,z-5.05)
    fire("modular_fire_escape_stairs",bx,6.05+.75)
    fire("modular_fire_escape_platform_middle",bx,3.2-4.12); fire("modular_fire_escape_railing_middle",bx,3.2-5.05); fire("modular_fire_escape_stairs",bx,3.2+.75)
# ground: far pavement, kerb, road, near pavement. y: 0 facade, -2.6 far kerb, -10.1 near kerb, -13.5 our shop
def pbr(name,tex,scale,val=1,rough=1,tint=(1,1,1)):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; b=nt.nodes["Principled BSDF"]; co=nt.nodes.new("ShaderNodeTexCoord"); mp=nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value=(1/scale,)*3; nt.links.new(co.outputs["Object"],mp.inputs[0])
    def im(k,nc): t=nt.nodes.new("ShaderNodeTexImage"); t.image=bpy.data.images.load(f"{WORK}/a/{tex}/{tex}_1K-JPG_{k}.jpg"); t.image.colorspace_settings.name="Non-Color" if nc else "sRGB"; nt.links.new(mp.outputs[0],t.inputs[0]); return t
    h=nt.nodes.new("ShaderNodeHueSaturation"); h.inputs["Value"].default_value=val; x=nt.nodes.new("ShaderNodeMix"); x.data_type="RGBA"; x.blend_type="MULTIPLY"; x.inputs["Factor"].default_value=1; x.inputs[7].default_value=(*tint,1)
    nt.links.new(im("Color",0).outputs[0],h.inputs["Color"]); nt.links.new(h.outputs[0],x.inputs[6]); nt.links.new(x.outputs[2],b.inputs["Base Color"]); nt.links.new(im("Roughness",1).outputs[0],b.inputs["Roughness"])
    nm=nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(im("NormalGL",1).outputs[0],nm.inputs["Color"]); nt.links.new(nm.outputs[0],b.inputs["Normal"]); return m
walk=pbr("walk","Tiles040",4.5,.55,tint=(1,.97,.92)); road=pbr("road","Road012A",4.5,.75); kerb=mat("kerb",srgb("#8b887f"),.8)
box(walk,-2,W+2,-2.6,0,-.2,0); box(walk,-2,W+2,-13.5,-10.1,-.2,0); box(road,-2,W+2,-10.1,-2.6,-.3,-.13)
paint=mat("paint",srgb("#c9a02c"),.7); wp=mat("wpaint",srgb("#b9b9b2"),.7)
for a in(-6.42,-6.22): box(paint,-2,W+2,a-.05,a+.05,-.131,-.127)
for a,b in((-2.78,-2.6),(-10.1,-9.92)):
    k=-2
    while k<W+2: box(kerb,k,k+1.49,a+.02 if a<-5 else a+.18,b+.02 if a<-5 else b+.18,-.2,.012); k+=1.5
P={}
for n in["street_lamp_01","metal_trash_can","modular_street_seating","utility_box_01","fire_hydrant"]: P[n]=imp(n)
bpy.context.view_layer.update()
def prop(n,x,y,z=0,rot=0,pick=None,off=(0,0),cam=True,s=1):
    for k,o0 in P[n].items():
        if pick and not pick(k): continue
        o=o0.copy(); o.hide_render=False; o.parent=None; o.matrix_world=Matrix.Translation((x,y,z))@Matrix.Rotation(rot,4,"Z")@Matrix.Scale(s,4)@Matrix.Translation((-off[0],-off[1],0))@o0.matrix_world; o.visible_camera=cam; o.visible_shadow=n!="street_lamp_01"; o["prop"]=1; col.objects.link(o)
def lamp(x,y,cam):
    prop("street_lamp_01",x,y,cam=cam,s=1.12); l=bpy.data.lights.new("l","POINT"); l.energy=420; l.color=srgb("#ffc27a"); l.shadow_soft_size=.12; o=bpy.data.objects.new("l",l); o.location=(x,y,3.95); o.visible_camera=False; col.objects.link(o)
for i in range(4): lamp(9+18*i,-2.2,True)
for i in range(4): lamp(18*i+.0001,-10.5,False)
lamp(W,-10.5,False)
for m in bpy.data.materials:
    if m.name.startswith("street_lamp_01_"):
        nt=m.node_tree; nt.nodes.clear(); out=nt.nodes.new("ShaderNodeOutputMaterial"); e=nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value=(1,.62,.26,1); e.inputs[1].default_value=3.2; nt.links.new(e.outputs[0],out.inputs[0])
new=lambda k:"aged" not in k and "rust" not in k
prop("metal_trash_can",10.6,-.6,pick=lambda k:"rust" not in k,off=(.5,0)); prop("metal_trash_can",11.5,-.55,pick=lambda k:"rust" in k,off=(-.5,0),rot=.4)
prop("utility_box_01",23.2,-.5); prop("utility_box_01",58.1,-.45); prop("metal_trash_can",50.3,-.5,pick=lambda k:"rust" in k,off=(-.5,0))
prop("fire_hydrant",30.6,-2.1,pick=new,off=(-.3,0)); prop("fire_hydrant",66.6,-2.1,pick=lambda k:"aged" in k,off=(.3,0))
for bx in(20.5,41.5):
    for keys,dx in((("back_support_l","back_support_r","crossbar","seat","seat_back"),0),(("legs_single",),.32),(("legs_double",),-.36)): prop("modular_street_seating",bx,-1.9,pick=lambda k:k in keys,off=(-1.16-dx,0))
# the distant skyline, and a deep blue evening
def skymat(seed):
    m=bpy.data.materials.new("sk"); m.use_nodes=True; nt=m.node_tree; b=nt.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value=(.05,.07,.15,1); b.inputs["Roughness"].default_value=1
    co=nt.nodes.new("ShaderNodeTexCoord"); br=nt.nodes.new("ShaderNodeTexBrick"); br.offset=0; br.inputs["Scale"].default_value=1; br.inputs["Brick Width"].default_value=.3; br.inputs["Row Height"].default_value=.36; br.inputs["Mortar Size"].default_value=.1; br.inputs["Mortar Smooth"].default_value=0; br.inputs["Color1"].default_value=(0,0,0,1); br.inputs["Color2"].default_value=(1,1,1,1); br.inputs["Mortar"].default_value=(0,0,0,1)
    mp=nt.nodes.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value=(math.pi/2,0,0); mp.inputs["Location"].default_value=(seed,0,seed*.7); nt.links.new(co.outputs["Object"],mp.inputs[0]); nt.links.new(mp.outputs[0],br.inputs["Vector"])
    r=nt.nodes.new("ShaderNodeValToRGB"); r.color_ramp.elements[0].position=.68; r.color_ramp.elements[0].color=(0,0,0,1); r.color_ramp.elements[1].position=.95; r.color_ramp.elements[1].color=(1,.72,.38,1); nt.links.new(br.outputs["Color"],r.inputs[0]); nt.links.new(r.outputs[0],b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value=.16; return m
k=-1.0; i=0
while k<W+1:
    w=rnd.uniform(3,6.5); h=rnd.uniform(9.5,15); box(skymat(i*3.1),k,min(k+w,W+1),14+i%3,15+i%3,0,h); k+=w+rnd.uniform(0,1.6); i+=1
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; w.node_tree.nodes["Background"].inputs[0].default_value=(.10,.16,.42,1); w.node_tree.nodes["Background"].inputs[1].default_value=.16
# light from our own window onto our pavement
area(36,-13.4,1.6,66,1.9,srgb("#fff2de"),900,(math.pi/2,0,math.pi))
sc.render.engine="CYCLES"; c=sc.cycles; c.device="CPU"; c.use_denoising=True; c.denoiser="OPENIMAGEDENOISE"; c.max_bounces=5; c.transparent_max_bounces=8; c.caustics_reflective=c.caustics_refractive=False; c.sample_clamp_indirect=4
sc.render.film_transparent=True; sc.view_settings.view_transform="AgX"; sc.view_settings.look="AgX - Punchy"; sc.view_settings.exposure=float(0.9)
sc.render.image_settings.file_format="PNG"; sc.render.image_settings.color_mode="RGBA"
cam=bpy.data.cameras.new("c"); co=bpy.data.objects.new("c",cam); col.objects.link(co); sc.camera=co; cam.clip_end=200
def elev(x0,x1,z0,z1,ppm,out,spp):
    cam.type="ORTHO"; cam.ortho_scale=max(x1-x0,z1-z0); co.location=((x0+x1)/2,-9,(z0+z1)/2); co.rotation_euler=(math.pi/2,0,0); sc.render.resolution_x=round((x1-x0)*ppm); sc.render.resolution_y=round((z1-z0)*ppm); c.samples=spp; sc.render.filepath=out; bpy.ops.render.render(write_still=True)
def plan(x0,x1,ppm,out,spp):
    cam.type="ORTHO"; cam.ortho_scale=x1-x0; co.location=((x0+x1)/2,-13.5/2,30); co.rotation_euler=(0,0,0); sc.render.resolution_x=round((x1-x0)*ppm); sc.render.resolution_y=round(13.5*ppm); c.samples=spp; sc.render.filepath=out
    hid=[o for o in col.objects if o.type in("MESH","FONT","CURVE") and max((o.matrix_world@Vector(v)).z for v in o.bound_box)>.05]
    for o in hid: o.visible_camera=False
    bpy.ops.render.render(write_still=True)
    for o in hid: o.visible_camera=True
import time; t=time.time()
# close-up street furniture, on a clear background
everything=[o for o in col.objects if o.type in("MESH","FONT","CURVE")]
def solo(fn,out,x0,x1,z1,ppm,y):
    vis={}
    for o in everything: vis[o]=o.visible_camera; o.visible_camera=False
    n0=set(col.objects); fn(); 
    cam.type="ORTHO"; cam.ortho_scale=max(x1-x0,z1); co.location=((x0+x1)/2,y-2,z1/2); co.rotation_euler=(math.pi/2,0,0); sc.render.resolution_x=round((x1-x0)*ppm); sc.render.resolution_y=round(z1*ppm); c.samples=128; sc.render.filepath=out; bpy.ops.render.render(write_still=True)
    for o in set(col.objects)-n0: bpy.data.objects.remove(o)
    for o in everything: o.visible_camera=vis[o]
solo(lambda:prop("street_lamp_01",36.0,-10.5,s=1.12),WORK+"/o_lamp.png",35.5,36.5,4.4,220,-10.5)
solo(lambda:prop("fire_hydrant",44,-10.6,pick=new,off=(-.3,0),s=1),WORK+"/o_hydrant.png",43.75,44.25,.85,400,-10.6)
solo(lambda:prop("metal_trash_can",30,-10.6,pick=lambda k:"rust" not in k and "lid" not in k,off=(.5,0)),WORK+"/o_bin.png",29.6,30.4,.95,400,-10.6)
print("T sprites",time.time()-t,flush=True)
# what a passing car reflects
cam.type="PANO"; cam.panorama_type="EQUIRECTANGULAR"; co.location=(39,-6.3,.9); co.rotation_euler=(math.pi/2,0,0); sc.render.resolution_x=1024; sc.render.resolution_y=512; c.samples=64; sc.render.filepath=WORK+"/o_env.png"; bpy.ops.render.render(write_still=True)
print("T env",time.time()-t,flush=True)
for i in range(4): plan(i*18,i*18+18,4096/72,fWORK+"/o_g{i}.png",80); print("T g",i,time.time()-t,flush=True)
for i in range(8): elev(i*9,i*9+9,0,18,4096/72,fWORK+"/o_f{i}.png",64); print("T f",i,time.time()-t,flush=True)
