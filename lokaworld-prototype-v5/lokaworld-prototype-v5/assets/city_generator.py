import math, json, random
random.seed(7)
U=24; A=U*math.cos(math.radians(30)); B=U*0.5
CX=600; CY=150; W,H=1200,720
def P(x,y,z=0): return (CX+(x-y)*A, CY+(x+y)*B-z)
def pts(l): return " ".join(f"{a:.1f},{b:.1f}" for a,b in l)
def pc(x,y,z=0):
    a,b=P(x,y,z); return round(a/W*100,2), round(b/H*100,2)
def poly(p,fill,extra=''): return f'<polygon points="{pts(p)}" fill="{fill}"{extra}></polygon>'
defs='''<defs>
<linearGradient id="wL" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F8F9FA"></stop><stop offset="1" stop-color="#E2E5E9"></stop></linearGradient>
<linearGradient id="wR" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E4E7EB"></stop><stop offset="1" stop-color="#C9CED5"></stop></linearGradient>
<linearGradient id="wTop" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFFFFF"></stop><stop offset="1" stop-color="#F3F4F6"></stop></linearGradient>
<radialGradient id="wBall" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#FFFFFF"></stop><stop offset=".6" stop-color="#EDEFF2"></stop><stop offset="1" stop-color="#C3C9D0"></stop></radialGradient>
<radialGradient id="wTree" cx=".35" cy=".3" r=".75"><stop offset="0" stop-color="#FFFFFF"></stop><stop offset=".55" stop-color="#E7EAEE"></stop><stop offset="1" stop-color="#C8CED5"></stop></radialGradient>
</defs>'''
out=[defs]
items=[]
STOPS=[1,3,6,9,12,15,19,23,27,30,33,36,39,41]
def bk(d):
    for i,v in enumerate(STOPS):
        if d<=v: return i
    return len(STOPS)-1
CUR=[None]
def add(k,s,born=None):
    b=born if born is not None else CUR[0]
    if b is None: items.append((k,s))
    else: items.append((k,f'<g class="b bk{bk(b)}">'+s+'</g>'))
def box(x0,y0,x1,y1,h,z=0,top='url(#wTop)',L='url(#wL)',R='url(#wR)',floors=0,edge=True):
    st=' stroke="#FFFFFF" stroke-width=".6" stroke-opacity=".8"' if edge else ''
    s=poly([P(x0,y1,z),P(x1,y1,z),P(x1,y1,z+h),P(x0,y1,z+h)],L,st)
    s+=poly([P(x1,y0,z),P(x1,y1,z),P(x1,y1,z+h),P(x1,y0,z+h)],R,st)
    s+=poly([P(x0,y0,z+h),P(x1,y0,z+h),P(x1,y1,z+h),P(x0,y1,z+h)],top,st)
    if floors:
        f=z+floors
        while f<z+h-4:
            s+=f'<polyline points="{pts([P(x0,y1,f),P(x1,y1,f),P(x1,y0,f)])}" fill="none" stroke="#B7BEC6" stroke-opacity=".35" stroke-width=".8"></polyline>'
            f+=floors
    return s
def shadow(x0,y0,x1,y1,h):
    d=min(2.6,h/45)
    return poly([P(x0,y1),P(x1,y1),P(x1,y0),P(x1+d,y0+d*.35),P(x1+d,y1+d),P(x0+d*.35,y1+d)],'#7F8A96',' opacity=".12"')
def bld(x0,y0,x1,y1,h,key=None,born=None,**kw):
    add(key if key is not None else (x0+x1+y0+y1)/2, shadow(x0,y0,x1,y1,h)+box(x0,y0,x1,y1,h,**kw),born)
def visible(x0,y0,x1,y1,h):
    xs=[P(x,y,z)[0] for x in (x0,x1) for y in (y0,y1) for z in (0,h)]
    ys=[P(x,y,z)[1] for x in (x0,x1) for y in (y0,y1) for z in (0,h)]
    return max(xs)>-40 and min(xs)<W+40 and max(ys)>-40 and min(ys)<H+40
# ground
G0,G1=-24,42
out.append(poly([P(G0,G0),P(G1,G0),P(G1,G1),P(G0,G1)],'#EEF0F3'))
# streets every 5, avenue at 10 wider
streets=[s for s in range(-20,41,5)]
def sw(s): return 1.5 if s==10 else 1.0
for s in streets:
    w=sw(s)
    out.append(poly([P(s-w/2,G0),P(s+w/2,G0),P(s+w/2,G1),P(s-w/2,G1)],'#E1E4E8'))
    out.append(poly([P(G0,s-w/2),P(G1,s-w/2),P(G1,s+w/2),P(G0,s+w/2)],'#E1E4E8'))
for k in range(-20,40):
    for s in (10,):
        a1=P(s,k+0.1,0); a2=P(s,k+0.55,0)
        out.append(f'<line x1="{a1[0]:.1f}" y1="{a1[1]:.1f}" x2="{a2[0]:.1f}" y2="{a2[1]:.1f}" stroke="#FFFFFF" stroke-width="1.2"></line>')
        b1=P(k+0.1,s,0); b2=P(k+0.55,s,0)
        out.append(f'<line x1="{b1[0]:.1f}" y1="{b1[1]:.1f}" x2="{b2[0]:.1f}" y2="{b2[1]:.1f}" stroke="#FFFFFF" stroke-width="1.2"></line>')
# crosswalks at central intersection
def flat(x0,y0,x1,y1,fill,z=0.2,extra=''): return poly([P(x0,y0,z),P(x1,y0,z),P(x1,y1,z),P(x0,y1,z)],fill,extra)
for i in range(6):
    xx=9.35+i*0.24
    out.append(flat(xx,8.6,xx+0.12,9.15,'#FFFFFF')); out.append(flat(xx,10.85,xx+0.12,11.4,'#FFFFFF'))
    yy=9.35+i*0.24
    out.append(flat(8.6,yy,9.15,yy+0.12,'#FFFFFF')); out.append(flat(10.85,yy,11.4,yy+0.12,'#FFFFFF'))
# filler city outside core [0,20]^2
def incore(x0,y0,x1,y1): return x1>-0.1 and x0<20.1 and y1>-0.1 and y0<20.1
for i in range(len(streets)-1):
    for j in range(len(streets)-1):
        sx,ex=streets[i]+sw(streets[i])/2+0.2, streets[i+1]-sw(streets[i+1])/2-0.2
        sy,ey=streets[j]+sw(streets[j])/2+0.2, streets[j+1]-sw(streets[j+1])/2-0.2
        if incore(sx,sy,ex,ey): continue
        # subdivide
        mode=random.choice([1,2,2,3,4])
        lots=[]
        if mode==1: lots=[(sx,sy,ex,ey)]
        elif mode==2:
            m=(sx+ex)/2; lots=[(sx,sy,m-0.15,ey),(m+0.15,sy,ex,ey)]
        elif mode==3:
            m=(sy+ey)/2; lots=[(sx,sy,ex,m-0.15),(sx,m+0.15,ex,ey)]
        else:
            mx=(sx+ex)/2; my=(sy+ey)/2
            lots=[(sx,sy,mx-0.15,my-0.15),(mx+0.15,sy,ex,my-0.15),(sx,my+0.15,mx-0.15,ey),(mx+0.15,my+0.15,ex,ey)]
        dist=math.hypot((sx+ex)/2-10,(sy+ey)/2-10)
        for (a,b,c,d) in lots:
            h=random.choice([18,24,30,38,46,56,70,88,110])*(1.15 if dist<20 else 0.85)
            mx_,my_=(a+c)/2,(b+d)/2
            if (mx_>20 or my_>20) and math.hypot(mx_-10,my_-10)<19: h=min(h,random.choice([14,18,24,30]))
            if not visible(a,b,c,d,h): continue
            dd=math.hypot((a+c)/2-10,(b+d)/2-10)
            born=random.randint(4,20) if dd<14 else (random.randint(14,34) if dd<22 else random.randint(26,41))
            CUR[0]=born
            if dd>15 and random.random()<0.09:
                pl=''
                pl+=poly([P(a,b,0.3),P(c,b,0.3),P(c,d,0.3),P(a,d,0.3)],'#F3F4F6',' stroke="#9AA3AD" stroke-width="1.2" stroke-dasharray="5 4"')
                hh=random.choice([30,46,60])
                for (px,py) in [(a+0.2,b+0.2),(c-0.2,b+0.2),(c-0.2,d-0.2),(a+0.2,d-0.2)]:
                    p0=P(px,py,0); p1=P(px,py,hh)
                    pl+=f'<line x1="{p0[0]:.1f}" y1="{p0[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]:.1f}" stroke="#8A939D" stroke-width="1"></line>'
                for zz in (hh*0.5,hh):
                    pl+=f'<polyline points="{pts([P(a+0.2,d-0.2,zz),P(c-0.2,d-0.2,zz),P(c-0.2,b+0.2,zz)])}" fill="none" stroke="#8A939D" stroke-width="1"></polyline>'
                add((a+b+c+d)/2, pl, 36)
                CUR[0]=None
                continue
            fl=random.choice([0,10,12])
            bld(a,b,c,d,h,floors=fl)
            if random.random()<0.35 and (c-a)>1.2 and (d-b)>1.2:
                add((a+b+c+d)/2+0.01, box(a+0.35,b+0.35,c-0.35,d-0.35,random.choice([10,16,22]),z=h))
            if random.random()<0.4:
                ux=a+random.uniform(0.3,max(0.31,c-a-0.7)); uy=b+random.uniform(0.3,max(0.31,d-b-0.7))
                add((a+b+c+d)/2+0.02, box(ux,uy,ux+0.4,uy+0.3,4,z=h,edge=False))
            CUR[0]=None
# ---- core districts (white clay versions)
# plates (subtle)
for (x0,y0,x1,y1) in [(0,0,9.25,9.25),(10.75,0,19.5,9.25),(0,10.75,4.5,19.5),(5.5,10.75,9.25,19.5),(10.75,10.75,14.5,19.5),(15.5,10.75,19.5,19.5)]:
    out.append(flat(x0,y0,x1,y1,'#F6F7F9',0.3))
# canal subtle
out.append(flat(14.55,10.75,15.45,19.5,'#E3EBF0',0.35))
CUR[0]=19
bld(1,1,3.4,3.4,162,floors=10)
add(4.45, box(1,1,3.4,3.4,8,z=162))
CUR[0]=22
bld(5,1.2,7,3.2,140,floors=10)
CUR[0]=24
add(4.6, box(3.4,1.8,5,2.6,10,z=108))
CUR[0]=24
bld(1.4,5.2,3.4,7.4,120,floors=12)
CUR[0]=30
bld(5.0,5.0,8.6,8.4,62,floors=14)
x0,y0,x1,y1=5.0,5.0,8.6,8.4
band=poly([P(x0,y1,40),P(x1,y1,40),P(x1,y1,52),P(x0,y1,52)],'#2A2E34')+poly([P(x1,y0,40),P(x1,y1,40),P(x1,y1,52),P(x1,y0,52)],'#1E2126')
for i in range(9):
    xx=x0+0.25+i*0.38; band+=poly([P(xx,y1,44),P(xx+0.2,y1,44),P(xx+0.2,y1,48),P(xx,y1,48)],'#FFFFFF')
add(13.51,band)
add(13.53,''.join(box(x0+0.3+i*0.58,y1-0.05,x0+0.48+i*0.58,y1+0.25,34) for i in range(6)))
add(13.6, box(5.9,5.9,7.7,7.5,22,z=62))
a,b=P(6.8,6.7,84); add(13.7, f'<circle cx="{a:.1f}" cy="{b-12:.1f}" r="12" fill="url(#wBall)"></circle>')
CUR[0]=15
bld(11.5,1,15.5,4.2,40,floors=12)
add(16.3, box(14.1,1.6,14.8,2.3,64,z=40))
add(16.2, box(12.2,1.6,12.8,2.2,44,z=40))
CUR[0]=16
pass
CUR[0]=12
bld(16.6,1.2,19,3.4,34)
CUR[0]=14
bld(17.4,5.3,19.4,7.0,22,floors=6)
CUR[0]=27
bld(1,12,3.6,15,104,floors=12)
add(30.1, poly([P(1.25,15,46),P(3.35,15,46),P(3.35,15,94),P(1.25,15,94)],'#1E2126'))
CUR[0]=9
pass
CUR[0]=20
pass
CUR[0]=1
for (sx,sy) in [(6,11.4),(7.8,11.4),(6,13.0),(7.8,13.0),(6,14.6),(7.8,14.6),(6,16.2),(7.8,16.2)]:
    bld(sx,sy,sx+1.1,sy+1.0,10)
CUR[0]=6
pass
CUR[0]=33
bld(11.3,12.0,14.0,16.2,22)
add(28.5, ''.join(box(14.0,12.3+i*0.95,14.25,12.55+i*0.95,22) for i in range(5)))
a,b=P(12.65,14.1,22); add(28.6, f'<circle cx="{a:.1f}" cy="{b-26:.1f}" r="26" fill="url(#wBall)"></circle>')
CUR[0]=35
bld(16.2,11.6,19.2,14.4,36,floors=12)
a,b=P(17.7,13,36); add(30.5, f'<circle cx="{a:.1f}" cy="{b-24:.1f}" r="24" fill="url(#wBall)"></circle>')
CUR[0]=39
bld(17.0,17.6,19.4,19.4,56,floors=10)
CUR[0]=25
pass
CUR[0]=None
# trees (white spheres) along avenues
def tree(x,y):
    a,b=P(x,y)
    return f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{a:.1f}" y2="{b-8:.1f}" stroke="#C9CED5" stroke-width="1.6"></line><circle cx="{a:.1f}" cy="{b-13:.1f}" r="6.5" fill="url(#wTree)"></circle>'
for v in [1,2.5,4,6,7.5,12.5,14,16,17.5,19]:
    add(v+9.0, tree(v,8.95)); add(v+11.05, tree(v,11.05)); add(8.95+v, tree(8.95,v)); add(11.05+v, tree(11.05,v))

CUR[0]=20
bld(0.6,17.6,3.8,19.2,46,floors=12)
CUR[0]=9
bld(1.0,16.0,3.4,17.0,26)
CUR[0]=None
PLOTS={'p1':(6.0,17.8,8.9,19.4,30),'p2':(11.2,17.3,14.0,19.6,40),'p3':(11.8,5.6,15.2,8.5,38),'p4':(15.8,15.2,18.8,16.9,44)}
for k,(x0,y0,x1,y1,h) in PLOTS.items():
    if k=='p4': continue
    out.append(poly([P(x0,y0,0.4),P(x1,y0,0.4),P(x1,y1,0.4),P(x0,y1,0.4)],'#F7F8FA',' stroke="#111214" stroke-opacity=".35" stroke-width="1.4" stroke-dasharray="6 4"'))
GH={}
for k,(x0,y0,x1,y1,h) in PLOTS.items():
    L=pts([P(x0,y1,0),P(x1,y1,0),P(x1,y1,h),P(x0,y1,h)]); R=pts([P(x1,y0,0),P(x1,y1,0),P(x1,y1,h),P(x1,y0,h)]); T=pts([P(x0,y0,h),P(x1,y0,h),P(x1,y1,h),P(x0,y1,h)])
    cx,cy=(x0+x1)/2,(y0+y1)/2
    F=pts([P(x0,y0,0.5),P(x1,y0,0.5),P(x1,y1,0.5),P(x0,y1,0.5)])
    C=[[round(P(x,y,0)[0],1),round(P(x,y,0)[1],1)] for (x,y) in [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]]
    GH[k]={'L':L,'R':R,'T':T,'F':F,'C':C,'top':pc(cx,cy,h),'base':pc(cx,cy,0)}
json.dump(GH,open('plots7.json','w'))
items.sort(key=lambda i:i[0])
out+=[s for _,s in items]
svg='<svg viewBox="0 0 1200 720" width="100%" height="100%" role="img" aria-label="LOKA 城市白模：密集楼群、主干道与六个核心城区，边缘有正在建设的空地" style="display:block;overflow:visible;position:relative;z-index:1">'+''.join(out)+'</svg>'
open('city7.svg','w').write(svg)
anch={'BANK':[pc(2.2,2.2,170),pc(2.2,2.2,0)],'MER':[pc(6,2.2,140),pc(6,2.2,0)],'AUR':[pc(2.4,6.3,120),pc(2.4,6.3,0)],'PRESS':[pc(2.3,13.5,104),pc(2.3,13.5,0)],
 'STAR':[pc(13.5,2.6,104),pc(13.5,2.6,0)],'CAFE':[pc(17.8,2.3,34),pc(17.8,2.3,0)],'FARM':[pc(18.4,6.15,22),pc(18.4,6.15,0)],'LAB':[pc(17.7,13,84),pc(17.7,13,0)],'ZERO':[pc(18.2,18.5,56),pc(18.2,18.5,0)]}
json.dump(anch,open('anch5.json','w'))
print(len(svg), len(items))
