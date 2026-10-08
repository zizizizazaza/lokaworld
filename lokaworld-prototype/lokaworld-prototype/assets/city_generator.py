import json, math
U=24; A=U*math.cos(math.radians(30)); B=U*0.5
CX=600; CY=150
W,H=1200,720
def P(x,y,z=0): return (CX+(x-y)*A, CY+(x+y)*B-z)
def pts(l): return " ".join(f"{a:.1f},{b:.1f}" for a,b in l)
def pc(x,y,z=0):
    a,b=P(x,y,z); return round(a/W*100,2), round(b/H*100,2)
out=[]
defs='''<defs>
<linearGradient id="gTop" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".55" stop-color="#DDE1E6"/><stop offset="1" stop-color="#AEB5BE"/></linearGradient>
<linearGradient id="gL" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#F7F8FA"/><stop offset=".22" stop-color="#A3AAB4"/><stop offset=".42" stop-color="#F0F2F5"/><stop offset=".6" stop-color="#58606A"/><stop offset=".8" stop-color="#CED4DB"/><stop offset="1" stop-color="#8D949D"/></linearGradient>
<linearGradient id="gR" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#C2C8CF"/><stop offset=".28" stop-color="#4A525C"/><stop offset=".5" stop-color="#D7DCE2"/><stop offset=".72" stop-color="#2C3239"/><stop offset="1" stop-color="#9BA2AB"/></linearGradient>
<linearGradient id="gSlab" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FBFBFC"/><stop offset="1" stop-color="#D6D9DD"/></linearGradient>
<linearGradient id="gSlabL" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#C9CDD3"/><stop offset="1" stop-color="#9097A0"/></linearGradient>
<linearGradient id="gSlabR" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7C838C"/><stop offset="1" stop-color="#B4BAC1"/></linearGradient>
<linearGradient id="gStreet" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2B3037"/><stop offset=".5" stop-color="#16191E"/><stop offset="1" stop-color="#2E333A"/></linearGradient>
<linearGradient id="gIris" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#A9E6FF"/><stop offset=".5" stop-color="#D9C2FF"/><stop offset="1" stop-color="#FFC2DF"/></linearGradient>
<radialGradient id="gSphere" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".25" stop-color="#E9ECEF"/><stop offset=".55" stop-color="#7B838D"/><stop offset=".8" stop-color="#D3D8DE"/><stop offset="1" stop-color="#3F454D"/></radialGradient>
<radialGradient id="gSphereIris" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".3" stop-color="#DCEBFF"/><stop offset=".6" stop-color="#C8B4F0"/><stop offset=".85" stop-color="#F3C6DE"/><stop offset="1" stop-color="#6D6680"/></radialGradient>
<filter id="fShadow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6"/></filter>
</defs>'''
out.append(defs)
# base platform
def slab(x0,y0,x1,y1,t=8,top="url(#gSlab)",stroke=None,sw=1.5):
    s=[]
    s.append(f'<polygon points="{pts([P(x0,y1,0),P(x1,y1,0),P(x1,y1,-t),P(x0,y1,-t)])}" fill="url(#gSlabL)"/>')
    s.append(f'<polygon points="{pts([P(x1,y0,0),P(x1,y1,0),P(x1,y1,-t),P(x1,y0,-t)])}" fill="url(#gSlabR)"/>')
    st=f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    s.append(f'<polygon points="{pts([P(x0,y0),P(x1,y0),P(x1,y1),P(x0,y1)])}" fill="{top}"{st}/>')
    return "".join(s)
out.append(slab(-1,-1,21,21,t=26,top="url(#gStreet)"))
# district plates
D={'FIN':(0,0,9.3,9.3,'#7FC7FF'),'IND':(10.7,0,20,9.3,'#FFB36B'),'MED':(0,10.7,4.4,20,'#FF8FC4'),'MKT':(5.6,10.7,9.3,20,'#F5D36B'),'GOV':(10.7,10.7,14.4,20,'#B79BFF'),'LAB':(15.6,10.7,20,20,'#6FE3C4')}
for k,(x0,y0,x1,y1,c) in D.items():
    out.append(slab(x0,y0,x1,y1,t=5,stroke=c,sw=2))
# avenue light lines
a1=P(-1,10); a2=P(21,10); b1=P(10,-1); b2=P(10,21)
out.append(f'<line x1="{a1[0]:.1f}" y1="{a1[1]:.1f}" x2="{a2[0]:.1f}" y2="{a2[1]:.1f}" stroke="#E8ECF2" stroke-opacity=".35" stroke-width="1.5" stroke-dasharray="6 8"/>')
out.append(f'<line x1="{b1[0]:.1f}" y1="{b1[1]:.1f}" x2="{b2[0]:.1f}" y2="{b2[1]:.1f}" stroke="#E8ECF2" stroke-opacity=".35" stroke-width="1.5" stroke-dasharray="6 8"/>')
out.append(f'<line class="lm-flow" x1="{a1[0]:.1f}" y1="{a1[1]:.1f}" x2="{a2[0]:.1f}" y2="{a2[1]:.1f}" stroke="url(#gIris)" stroke-width="4" stroke-linecap="round"/>')
out.append(f'<line class="lm-flow lm-flow2" x1="{b1[0]:.1f}" y1="{b1[1]:.1f}" x2="{b2[0]:.1f}" y2="{b2[1]:.1f}" stroke="url(#gIris)" stroke-width="4" stroke-linecap="round"/>')
items=[]
def prism(x0,y0,x1,y1,h,z=0,floors=True,top="url(#gTop)"):
    s=[]
    # shadow
    sh=[P(x0,y1,z),P(x1,y1,z),P(x1+h/40,y1+h/40,z),P(x0+h/40,y1+h/40,z)] if False else None
    s.append(f'<polygon points="{pts([P(x0,y1,z),P(x1,y1,z),P(x1,y1,z+h),P(x0,y1,z+h)])}" fill="url(#gL)"/>')
    s.append(f'<polygon points="{pts([P(x1,y0,z),P(x1,y1,z),P(x1,y1,z+h),P(x1,y0,z+h)])}" fill="url(#gR)"/>')
    s.append(f'<polygon points="{pts([P(x0,y0,z+h),P(x1,y0,z+h),P(x1,y1,z+h),P(x0,y1,z+h)])}" fill="{top}"/>')
    if floors and h>30:
        f=z+14
        while f<z+h-6:
            p1=P(x0,y1,f);p2=P(x1,y1,f);p3=P(x1,y0,f)
            s.append(f'<polyline points="{pts([p1,p2,p3])}" fill="none" stroke="#1B1F25" stroke-opacity=".11" stroke-width="1"/>')
            f+=16
    return "".join(s)
def shadow(x0,y0,x1,y1,h):
    d=h/55
    poly=[P(x0,y1),P(x1,y1),P(x1,y0),P(x1+d,y0+d*0.4),P(x1+d,y1+d),P(x0+d*0.4,y1+d)]
    return f'<polygon points="{pts(poly)}" fill="#0A0C10" opacity=".13"/>'
def sphere(x,y,z,r,fill="url(#gSphere)"):
    a,b=P(x,y,z); return f'<circle cx="{a:.1f}" cy="{b-r:.1f}" r="{r}" fill="{fill}"/>'
def tree(x,y):
    a,b=P(x,y,0)
    return f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{a:.1f}" y2="{b-10:.1f}" stroke="#6E757E" stroke-width="2"/><circle cx="{a:.1f}" cy="{b-17:.1f}" r="8" fill="url(#gSphere)"/>'
def bld(x0,y0,x1,y1,h,extra=""):
    items.append(((x0+x1+y0+y1)/2, shadow(x0,y0,x1,y1,h)+prism(x0,y0,x1,y1,h)+extra))
# FIN: towers
bld(1,1,3.4,3.4,190); bld(5,1.2,7,3.2,140); bld(1.4,5.2,3.4,7.4,120)
bld(5.0,5.0,8.6,8.4,62)
x0,y0,x1,y1=5.0,5.0,8.6,8.4
band=[]
band.append(f'<polygon points="{pts([P(x0,y1,40),P(x1,y1,40),P(x1,y1,52),P(x0,y1,52)])}" fill="#C6FF3D"/>')
band.append(f'<polygon points="{pts([P(x1,y0,40),P(x1,y1,40),P(x1,y1,52),P(x1,y0,52)])}" fill="#9BD12A"/>')
for i in range(9):
    xx=x0+0.25+i*0.38
    band.append(f'<polygon points="{pts([P(xx,y1,43),P(xx+0.22,y1,43),P(xx+0.22,y1,49),P(xx,y1,49)])}" fill="#0B0C0F"/>')
for i in range(8):
    yy=y0+0.25+i*0.4
    band.append(f'<polygon points="{pts([P(x1,yy,43),P(x1,yy+0.24,43),P(x1,yy+0.24,49),P(x1,yy,49)])}" fill="#0B0C0F"/>')
cols=[]
for i in range(6):
    xx=x0+0.3+i*0.58
    cols.append(prism(xx,y1-0.05,xx+0.18,y1+0.25,34,floors=False))
items.append((13.51,"".join(band)))
items.append((13.53,"".join(cols)))
items.append((13.6, prism(5.9,5.9,7.7,7.5,22,z=62,floors=False)))
items.append((13.7, sphere(6.8,6.7,84,12,"url(#gSphereIris)")))
# IND: factory, cafe, farm
bld(11.5,1,15.5,4.2,46); bld(13.6,1.6,14.4,2.4,0)
items.append((16.3, prism(14.1,1.6,14.8,2.3,64,z=46,floors=False)))
items.append((16.2, prism(12.2,1.6,12.8,2.2,44,z=46,floors=False)))
bld(16.6,1.2,19,3.4,38, '')
# cafe awning
x0,y0,x1,y1=16.6,1.2,19,3.4
items.append((20.2, f'<polygon points="{pts([P(x0,y1,26),P(x1,y1,26),P(x1,y1+0.7,18),P(x0,y1+0.7,18)])}" fill="url(#gIris)" stroke="#FFFFFF" stroke-opacity=".6"/>'))
# farm fields
fx=[]
for i in range(5):
    yy=5.4+i*0.75
    fx.append(f'<polygon points="{pts([P(11.4,yy,0.5),P(19.4,yy,0.5),P(19.4,yy+0.45,0.5),P(11.4,yy+0.45,0.5)])}" fill="url(#gIris)" opacity=".55"/>')
items.append((0.5,"".join(fx)))
bld(17.4,5.3,19.2,6.6,30)
# MED: newspaper tower with screen
bld(1,12,3.6,15,104)
sx0,sy0=1,15
items.append((30.1, f'<polygon points="{pts([P(1.3,15,48),P(3.3,15,48),P(3.3,15,92),P(1.3,15,92)])}" fill="#14171C" stroke="url(#gIris)" stroke-width="2"/>'))
bld(1.2,16.6,3.4,18.6,44)
# MKT: stalls
for (sx,sy) in [(6,11.6),(7.8,11.6),(6,13.6),(7.8,13.6),(6,15.6),(7.8,15.6)]:
    bld(sx,sy,sx+1.1,sy+1.1,14)
    items.append(((sx+sy)+1.2, f'<polygon points="{pts([P(sx-0.1,sy-0.1,22),P(sx+1.2,sy-0.1,22),P(sx+1.2,sy+1.2,22),P(sx-0.1,sy+1.2,22)])}" fill="url(#gIris)" stroke="#FFFFFF" stroke-opacity=".7"/>'))
bld(6,17.6,8.9,19.4,36)
# GOV: parliament
bld(11.3,12.2,14,16.8,22)
cols=[]
for i in range(5):
    yy=12.5+i*1.0
    cols.append(prism(14.0,yy,14.25,yy+0.25,22,z=0,floors=False))
items.append((28.4,"".join(cols)))
items.append((28.5, sphere(12.65,14.5,22,26)))
bld(11.4,17.8,13.8,19.4,28)
# LAB
bld(16.2,11.6,19.2,14.4,40, sphere(17.7,13,40,22,"url(#gSphereIris)"))
bld(16.4,16,18.6,18.6,70)
items.append((36.0, sphere(19.3,19.2,0,9)))
# trees along avenues
for t in [0.5,2.5,4.5,6.5,8.5]:
    items.append((t+9.4, tree(t,9.4)))
    items.append((t+10.6+0.2, tree(t+11,10.6)))
    items.append((9.4+t, tree(9.4,t)))
    items.append((10.6+t+11, tree(10.6,t+11)))
items.sort(key=lambda i:i[0])
out += [i[1] for i in items]
svg='<svg viewBox="0 0 1200 720" width="100%" height="100%" role="img" aria-label="城市俯瞰：六个城区与两条主干道" style="display:block;overflow:visible">'+"".join(out)+'</svg>'
open('/home/claude/gen/city.svg','w').write(svg)
# positions
pos={
 'FIN':pc(4.6,4.6,200),'IND':pc(15.3,4.6,130),'MED':pc(2.2,15.3,120),'MKT':pc(7.4,15.3,60),'GOV':pc(12.5,15.3,80),'LAB':pc(17.8,15.3,95),
 'alertMED':pc(2.3,13.5,116),'alertIND':pc(13.5,2.6,62),
}
# walk keyframes along avenues (y=10 and x=10)
def kf(name, path):
    n=len(path)-1
    s=f"@keyframes {name}{{"
    for i,(x,y) in enumerate(path):
        l,t=pc(x,y,0)
        s+=f"{round(i/n*100,1)}%{{left:{l}%;top:{t}%}}"
    return s+"}"
paths={
 'w1':[(0,10),(20,10),(0,10)],
 'w2':[(10,0),(10,20),(10,0)],
 'w3':[(2,10),(10,10),(10,2),(10,10),(2,10)],
 'w4':[(18,10),(10,10),(10,18),(10,10),(18,10)],
 'w5':[(10,3),(10,10),(19,10),(10,10),(10,3)],
 'w6':[(20,10),(0,10),(20,10)],
}
css="".join(kf(k,v) for k,v in paths.items())
json.dump({'pos':pos},open('/home/claude/gen/pos.json','w'))
open('/home/claude/gen/kf.css','w').write(css)
print(pos); print(len(svg))
