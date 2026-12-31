# The cars that drive past (four bodies from one recipe). Writes cars.glb to $WORK.
import bpy,math,os
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True); col=bpy.context.scene.collection
M={}
for n,c,r,m,e in [("paint",(.35,.02,.03),.28,.4,None),("glass",(.01,.012,.016),.06,.0,None),("dark",(.012,.012,.013),.6,0,None),("rim",(.5,.52,.55),.25,1,None),("head",(1,1,1),.2,0,(1,.93,.78)),("tail",(.5,.01,.01),.2,0,(1,.04,.03))]:
    k=bpy.data.materials.new(n); k.use_nodes=True; b=k.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value=(*c,1); b.inputs["Roughness"].default_value=r; b.inputs["Metallic"].default_value=m
    if e: b.inputs["Emission Color"].default_value=(*e,1); b.inputs["Emission Strength"].default_value=1
    M[n]=k
def ss(a,b,x): t=min(1,max(0,(x-a)/(b-a))); return t*t*(3-2*t)
def lerp(P,x):
    for (x0,v0),(x1,v1) in zip(P,P[1:]):
        if x<=x1: t=(x-x0)/(x1-x0); t=t*t*(3-2*t)*.5+t*.5; return v0+(v1-v0)*t
    return P[-1][1]
def mesh(name,V,F,mats,fm,smooth=True):
    me=bpy.data.meshes.new(name); me.from_pydata(V,[],F); 
    for m in mats: me.materials.append(M[m])
    for p,i in zip(me.polygons,fm): p.material_index=i; p.use_smooth=smooth
    o=bpy.data.objects.new(name,me); col.objects.link(o); return o
def car(tag,L,top,roof,H,Wd=.88,wb=1.34):
    objs=[]; X=[-L+2*L*(.5-.5*math.cos(math.pi*i/46)) for i in range(47)]
    V=[];F=[];fm=[]; K=11
    for x in X:
        e=max(0,(abs(x)-(L-.42))/.42); rd=math.sqrt(max(0,1-e*e)); W=Wd*(.70+.30*rd)*(1-.05*(x/L)**2); T=lerp(top,x); B=.19+.13*(1-rd); mid=.56; T2=mid+(T-mid)*(.35+.65*rd)
        sec=[(0,T2),(W*.45,T2-.006),(W*.78,T2-.03),(W*.92,T2-.075),(W*.985,T2-.17),(W,mid+.06),(W*.995,mid-.06),(W*.97,B+.13),(W*.94,B+.03),(W*.86,B),(0,B)]
        V+= [(x,y,z) for y,z in sec]+[(x,-y,z) for y,z in sec[1:-1][::-1]]
    R=2*K-2
    for i in range(len(X)-1):
        for j in range(R): F.append((i*R+j,(i+1)*R+j,(i+1)*R+(j+1)%R,i*R+(j+1)%R)); fm.append(0 if j not in(8,9,10,11) else 1)
    F.append(tuple(range(R))); fm.append(0); F.append(tuple(range((len(X)-1)*R,len(X)*R))[::-1]); fm.append(0)
    body=mesh("body",V,F,["paint","dark"],fm)
    for wx in(-wb,wb+.04):
        bpy.ops.mesh.primitive_cylinder_add(radius=.385,depth=3,location=(wx,0,.335),rotation=(math.pi/2,0,0),vertices=40); c=bpy.context.object; c.data.materials.append(M["dark"])
        md=body.modifiers.new("b","BOOLEAN"); md.object=c; md.operation="DIFFERENCE"; md.solver="EXACT"; bpy.context.view_layer.objects.active=body; bpy.ops.object.modifier_apply(modifier=md.name); bpy.data.objects.remove(c)
    objs.append(body)
    # the cabin
    x0,x1=roof[0][0],roof[-1][0]; N=44; V=[];F=[];fm=[]
    xs=[x0+(x1-x0)*i/N for i in range(N+1)]
    for x in xs:
        b=lerp(top,x)-.05; r=lerp(roof,x); h=max(0,r-b); t=min(1,h/(H-b)); wb0=Wd*.885; wt=Wd*(.885-.225*t)
        sec=[(0,r+.012*t),(wt*.55,r+.006*t),(wt*.86,r-.022*t),(wt,r-.075*t),(wt+(wb0-wt)*.5,b+h*.46),(wb0-(wb0-wt)*.06,b+h*.12),(wb0,b)]
        V+=[(x,y,z) for y,z in sec]+[(x,-y,z) for y,z in sec[1:][::-1]]
    R=13
    xa,xb=roof[1][0],roof[2][0]   # where the roof itself starts and ends
    for i in range(N):
        xm=(xs[i]+xs[i+1])/2
        for j in range(R):
            if j==6: continue
            jj=j if j<6 else 12-j   # the same on both sides, 0 top centre .. 5 sill
            side=jj in(3,4); topg=jj in(0,1); p=1
            if side: p=1 if xa-.30<xm<xb+.42 and min(abs(xm-q) for q in PIL[tag])>.035 else 0
            elif topg: p=0 if xa<xm<xb else 1
            else: p=0
            F.append((i*13+j,(i+1)*13+j,(i+1)*13+(j+1)%13,i*13+(j+1)%13)); fm.append(p)
    objs.append(mesh("cab",V,F,["paint","glass"],fm))
    def bx(m,x,y,z,a,b,c,bev=.0):
        bpy.ops.mesh.primitive_cube_add(size=1,location=(x,y,z)); o=bpy.context.object; o.scale=(a,b,c); bpy.ops.object.transform_apply(location=False,rotation=False,scale=True); o.data.materials.append(M[m])
        if bev: md=o.modifiers.new("v","BEVEL"); md.width=bev; md.segments=3; bpy.ops.object.modifier_apply(modifier="v"); bpy.ops.object.shade_smooth()
        objs.append(o); return o
    for wx in(-wb,wb+.04):
        for s in(-1,1):
            y=s*(Wd-.12)
            for m,r,d,yy in(("dark",.335,.21,y),("rim",.225,.03,y+s*.095),("dark",.19,.034,y+s*.096),("rim",.06,.05,y+s*.1)):
                bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=d,location=(wx,yy,.335),rotation=(math.pi/2,0,0),vertices=28); o=bpy.context.object; o.data.materials.append(M[m]); md=o.modifiers.new("v","BEVEL"); md.width=min(.03,d*.3); md.segments=2; md.limit_method="ANGLE"; bpy.ops.object.modifier_apply(modifier="v"); bpy.ops.object.shade_smooth_by_angle(angle=.7); objs.append(o)
            for q in range(5):
                a=q*2*math.pi/5; o=bx("rim",wx+math.cos(a)*.12,y+s*.11,.335+math.sin(a)*.12,.2,.02,.05,.008); o.rotation_euler=(0,-a,0)
    for s in(-1,1):
        bx("head",L-.13,s*Wd*.60,.63,.12,.34,.11,.045); bx("tail",-L+.12,s*Wd*.62,.74,.10,.34,.12,.04)
        bx("paint",xb+.33,s*(Wd+.05),lerp(top,xb)+.10,.12,.2,.12,.05)
        for d in PIL[tag][:3]: bx("dark",d,s*(Wd-.004),.62,.012,.014,.5)
        for d in PIL[tag][1:3]: bx("rim",d+.13 if d<0 else d-.2,s*(Wd-.004),.79,.15,.025,.025,.01)
        bx("dark",0,s*(Wd-.03),.24,2*wb-.75,.06,.08,.02)
    bx("dark",L-.02,0,.42,.08,1.05,.16,.03); bx("dark",L-.055,0,.63,.06,.62,.09,.02); bx("dark",-L+.03,0,.38,.08,1.1,.12,.03); bx("rim",-L+.012,0,.60,.03,.42,.11)
    if tag=="taxi": bx("head",roof[2][0]-.45,0,H+.09,.18,.62,.15,.03)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active=body; bpy.ops.object.join(); body.name=tag; md=body.modifiers.new("w","WEIGHTED_NORMAL"); md.keep_sharp=True
    return body
PIL={"sedan":(-.86,-.02,.78,-1.42),"taxi":(-.86,-.02,.78,-1.42),"hatch":(-.75,.02,.78,-1.35),"van":(-.55,.18,1.0,-1.3)}
sed=dict(L=2.28,top=[(-2.28,.80),(-1.75,.96),(-1.0,.95),(.7,.92),(1.5,.85),(2.05,.72),(2.28,.60)],roof=[(-1.72,.93),(-.80,1.40),(.02,1.43),(.98,.89)],H=1.43)
car("sedan",**sed); car("taxi",**sed)
car("hatch",L=2.02,top=[(-2.02,.92),(-1.7,.98),(-1.0,.96),(.7,.94),(1.35,.87),(1.8,.76),(2.02,.62)],roof=[(-1.94,.95),(-1.45,1.46),(.05,1.50),(.98,.90)],H=1.50,wb=1.24)
car("van",L=2.32,top=[(-2.32,1.02),(-2.0,1.08),(-1.0,1.06),(1.0,1.03),(1.75,.93),(2.15,.80),(2.32,.66)],roof=[(-2.24,1.04),(-2.05,1.90),(.35,1.93),(1.42,.98)],H=1.93,Wd=.93,wb=1.42)
for o in col.objects: print(o.name,sum(len(p.vertices)-2 for p in o.data.polygons))
bpy.ops.export_scene.gltf(filepath=os.environ.get("WORK","work")+"/cars.glb",export_apply=True,export_yup=True,export_texcoords=False)
