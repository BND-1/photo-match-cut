"""画出来的东西：光圈、气泡、太阳、月亮、星星、水、热气、鸟、卡片、手写字、沙滩字。单位都是画面坐标"""
import functools, glob, math, os
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
import gl
from gl import layer, shade, tex, within
from ease import *
from common import die, imread
AS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets') + os.sep
SYS = ['/System/Library/Fonts/', '/System/Library/Fonts/Supplemental/', 'C:/Windows/Fonts/', '/usr/share/fonts/opentype/noto/', '/usr/share/fonts/truetype/noto/', '/usr/share/fonts/truetype/dejavu/']
FB = ['PingFang.ttc', 'Hiragino Sans GB.ttc', 'STHeiti Medium.ttc', 'msyhbd.ttc', 'NotoSansCJK-Bold.ttc', 'DejaVuSans-Bold.ttf']
HAND = ['Hanzipen.ttc', 'HanziPen.ttc', 'segoesc.ttf']
FL = ['Arial Rounded Bold.ttf', 'ARLRDBD.TTF'] + FB
J = lambda C, z: np.array([[1 / z, 0, C[0]], [0, 1 / z, C[1]], [0, 0, 1.]])       # 画面 → 原图：原图的 C 点放在画面正中
def sim(p, a, rot=0.): t = math.radians(rot); c, n = math.cos(t), math.sin(t); return np.linalg.inv(np.array([[a * c, -a * n, p[0]], [a * n, a * c, p[1]], [0, 0, 1.]]))   # 外面画面 → 里面画面：缩到 a 倍、转 rot 度、放在 p
def font(user, names, n):
    for p in ([user] if user else []) + [q for f in names for q in ([d + f for d in SYS] + (glob.glob('/System/Library/AssetsV2/com_apple_MobileAsset_Font*/*/AssetData/' + f) if f.startswith('Hanzi') else []))]:
        if os.path.exists(p): return ImageFont.truetype(p, n)
    die('找不到能用的字体，在 plan.json 里写 "font": "字体文件路径"')
def dark(a): shade('dim', 'o=vec4(0.,0.,0.,a);', a=a)
def wash(D, al, n='mixw'):       # 先画到别的纸上，再整张按透明度盖上来（半透明叠图不会露底）
    if al <= 0: return
    if al >= 1: D(); return
    shade(n, 'o=vec4(@TA(s),0.).rgb,a);', TA=gl.grab(D), a=al)
# ── 光圈 ──
def ring(c, R, dr, t, al=1., sq=1., hue=0.):
    """沿圆画亮的能量圈。dr 画到几成；sq 高/宽；hue 0 蓝 1 暖"""
    if al <= 0 or R < 2: return
    shade('ring', '''vec2 d=(s-c)/vec2(1.,sq); float r=length(d),a=atan(d.x,-d.y); float A=mod(a+6.7831853,6.2831853)/6.2831853; float on=dr>=.999?1.:smoothstep(dr*1.02,dr*1.02-.03,A);
     vec2 cs=vec2(cos(a),sin(a)); float w=fbm(cs*3.2+vec2(t*1.7,-t*1.3))-.5,w2=fbm(cs*9.+vec2(-t*3.1,t*2.3))-.5; float k=R/500.,rr=r-R-(w*46.+w2*24.)*k; float core=exp(-abs(rr)/(5.*k)),md=exp(-abs(rr)/(20.*k)),hal=exp(-abs(rr)/(95.*k)); float fl=.6+.8*ns(cs*14.+t*5.); float wi=smoothstep(.55,.9,fbm(vec2(a*6.,r*.012/k-t*2.2)))*exp(-abs(rr-26.*k)/(46.*k));
     vec3 B=vec3(.75,.95,1.)*core*2.4+vec3(.10,.42,1.)*md*1.7*fl+vec3(.02,.13,.62)*hal*.75+vec3(.15,.5,1.)*wi*1.3; o=vec4(mix(B,vec3(B.b,B.g*.72,B.r*.6),hue)*on*al,1.);''', add=True, c=c, R=R, dr=dr, t=t, al=al, sq=sq, hue=hue)
    for i in range(18):
        q = (t * 1.3 + rnd(i)) % 1; an = rnd(i + 50) * 6.283 if dr >= .999 else dr * 6.283 - .5 + (rnd(i + 9) - .5) * .5; g = R * (1 + .05 * rnd(i + 3) + q * .4 * rnd(i + 7)); shade('spk', 'float d=length(s-c); o=vec4(vec3(.5,.8,1.)*exp(-d*d/(r*r))*a*2.2,1.);', add=True, c=(c[0] + math.sin(an) * g, c[1] - math.cos(an) * g * sq + q * q * 120), r=4 + 5 * rnd(i + 1), a=(1 - q) * al * min(1, dr * 6))
# ── 水 ──
def water(wl, t, al=1., glow=1.):
    """水面在 wl（往上是负）。水线以下是水下的光"""
    shade('und', '''float wv=wl+34.*sin(s.x*.0052+t*5.)+18.*sin(s.x*.013-t*7.)+(fbm(vec2(s.x*.006,t*2.))-.5)*70.; float d=s.y-wv; vec2 v=vec2(s.x/1440.*.94+.5,(s.y/VH+.5)*.90+.04); v+=.012*vec2(sin(s.y*.012+t*3.),cos(s.x*.010+t*2.6))+.02*(vec2(fbm(s*.003+t*.5),fbm(s*.003-t*.4+9.))-.5);
     vec3 c=texture(TA,clamp(v,0.,1.)).rgb*.95; float a=smoothstep(-3.,8.,d); c+=vec3(.35,.45,.5)*exp(-d*d/160.)*step(-20.,d); c=mix(c,c*.55+vec3(.03,.07,.09),smoothstep(180.,0.,d)*.6); c*=vec3(.80,.93,1.45); o=vec4(c,a*al);''', TA=tex(AS + 'under.jpg'), wl=wl, t=t, al=al)
def bub(c, r, al): shade('bub', 'vec2 q=(s-c)/r; float d=length(q); float rim=smoothstep(.72,.97,d)*smoothstep(1.02,.97,d); float hl=exp(-dot(q-vec2(-.38,-.42),q-vec2(-.38,-.42))*22.); o=vec4(vec3(.55,.78,.80)*(rim*.9+.12*step(d,1.))+hl*1.4,(rim*.8+hl+.10*step(d,1.))*al);', c=c, r=r, al=al) if al > 0 else None
def sun(c, r, k=1., al=1.):
    """k 0 金色气泡 → 1 太阳"""
    if al <= 0: return
    shade('gol', '''vec2 q=(s-c)/r; float d=length(q); float y=clamp(q.y*.5+.5,0.,1.); vec3 S=mix(vec3(1.10,.66,.13),vec3(1.0,.24,.05),smoothstep(.1,1.,y)); vec3 B=mix(vec3(1.1,.62,.18),vec3(.55,.22,.04),smoothstep(.2,1.,d)); B+=vec3(1.,.82,.5)*smoothstep(.80,.96,d)+exp(-dot(q-vec2(-.36,-.42),q-vec2(-.36,-.42))*20.)*1.5; float e=2./r; o=vec4(mix(B,S,k),smoothstep(1.+e,1.-e,d)*al);''', c=c, r=r, k=k, al=al)
    shade('gl2', 'float d=length(s-c); o=vec4(vec3(1.,.45,.14)*(exp(-max(d-r,0.)/(r*.42))*.30+exp(-max(d-r,0.)/(r*1.5))*.10)*smoothstep(r*.98,r*1.02,d)*al,1.);', add=True, c=c, r=r, al=al)
def glitter(x, hz, t, al=1.): shade('glt', 'float d=s.y-hz; float w=90.+.42*max(d,0.); float k=exp(-pow((s.x-x)/w,2.))*step(0.,d)*smoothstep(0.,40.,d)*smoothstep(900.,200.,d); float n=ns(vec2(s.x*.012,(d*.05/(1.+d*.0016))-t*1.2))*ns(vec2(s.x*.03+t,d*.11)); o=vec4(vec3(1.,.50,.18)*k*smoothstep(.28,.60,n)*1.1*a,1.);', add=True, hz=hz, x=x, t=t, a=al)
def dusk(hz, k): shade('dks', 'float y=(s.y-hz)/VH; vec3 c=mix(vec3(1.,.30,.06),vec3(.20,.07,.26),smoothstep(0.,-.62,y)); c=mix(c,vec3(.16,.08,.13),smoothstep(0.,.25,y)); o=vec4(c*.62,k*mix(.40,.66,smoothstep(-.5,-.02,y))*mix(1.,.8,step(0.,y)));', hz=hz, k=k) if k > 0 else None
# ── 夜空 ──
def night(t, dusk=0.): shade('nsk', '''float y=s.y/VH+.5; vec3 c=mix(vec3(.010,.020,.052),vec3(.030,.052,.105),smoothstep(0.,.8,y)); float n=fbm(vec2(s.x*.0016+t*.03,s.y*.0034)); c+=vec3(.05,.075,.13)*smoothstep(.45,.85,n)*.8; vec2 u=s*.0588; vec2 i=floor(u),f=fract(u)-.5; float h=h1(i); vec2 q=vec2(h1(i+3.),h1(i+7.))-.5; c+=vec3(.75,.85,1.)*step(.96,h)*smoothstep(.10,0.,length(f-q*.7))*(.12+.7*pow(h1(i+11.),3.))*(1.-smoothstep(.5,.75,n));
 vec3 k=mix(vec3(.030,.060,.13),vec3(.16,.15,.20),smoothstep(.1,.55,y)); k=mix(k,vec3(.62,.24,.08),exp(-pow((y-.66)/.075,2.))); k=mix(k,vec3(.10,.07,.10),smoothstep(.70,.9,y)); k*=.85+.3*fbm(vec2(s.x*.0018,s.y*.009)); o=vec4(mix(c,k,dusk),1.);''', t=t, dusk=dusk)
def moon(c, r, rot=0., al=1.):
    t = tex(AS + 'moon.jpg'); n = t.width;
    if al > 0:
        with within(W=sim(c, 1, rot)): layer(t, J((n / 2, n / 2), 2 * r / (n * .985)), disc=(0, 0, r * .99, r * .99), al=al, ex=1.5, tint=(1., .97, .90))
        shade('mgl', 'float d=length(s-c); o=vec4(vec3(.55,.68,1.)*(exp(-max(d-r,0.)/(r*.35))*.16+exp(-max(d-r,0.)/(r*1.6))*.07)*a,1.);', add=True, c=c, r=r, a=al)
def lights(c, rx, ry, t, al, lit=None):
    """轮圈上的一圈灯。lit=(角度, 软边)：只亮扫过的那段"""
    if al > 0: shade('whl', 'vec2 q=(s-c)/r; float d=length(q),a=atan(q.y,q.x)+t*.35; float n=32.; float k=fract(a/6.2831853*n)-.5; float ds=exp(-pow((d-1.)/.018,2.)-pow(k*6.2831853/n/.026,2.)); float rim=exp(-pow((d-1.)/.012,2.))*.35; float sp=smoothstep(.02,0.,abs(k)*6.2831853/n*d)*smoothstep(1.,.95,d)*.10; o=vec4(vec3(.35,.55,1.)*(rim+sp)+vec3(1.,.75,.95)*ds*1.6,1.)*al*smoothstep(X-60.,X+60.,s.x);', add=True, c=c, r=(rx, ry), t=t, al=al, X=-9e4 if lit is None else lit)
def star(c, h, rot, al=1., glow=.22):
    if h < 2 or al <= 0: return
    shade('sgl', 'float d=length(s-c); o=vec4(vec3(1.,.66,.22)*exp(-d/(r*.55))*a,1.);', add=True, c=c, r=h, a=glow * al); a = tex(AS + 'star.jpg'); layer(a, J((a.width / 2, a.height / 2), h / (a.height * .86)) @ sim(c, 1, rot), mask=AS + 'star_m.png', al=al, ex=.92, edge=True)
# ── 热气、扬尘、鸟 ──
def steam(c, R, t, al): shade('stm', 'vec2 q=(s-c)*540./R; float n=fbm(vec2(q.x*.0042+sin(q.y*.003+t)*.5,q.y*.0026+t*1.5)); o=vec4(vec3(.92,.90,.86),smoothstep(.46,.86,n)*smoothstep(520.,60.,length(q*vec2(1.,.62)+vec2(0.,190.)))*.34*k);', c=c, R=R, t=t, k=al) if al > 0 else None
def puff(c, t, k): shade('puf', 'vec2 q=s-c; float n=fbm(vec2(q.x*.0030+sin(q.y*.004+t*2.)*.35,q.y*.0026+t*2.2)),n2=fbm(q*.0085+vec2(0.,t*4.)); float ra=length(q*vec2(1.,.86)+vec2(0.,160.*k))/900.; float a=smoothstep(0.,.75,k*1.62-ra*.80+(n-.5)*1.3+(n2-.5)*.5-.12); o=vec4(vec3(.47,.44,.40)*(.45+.85*n+.30*n2),a*.985);', c=c, t=t, k=k) if k > 0 else None
def dust(c, a): shade('dst', 'vec2 d=(s-c)/vec2(1.,.30); float r=length(d),R=120.+760.*(1.-exp(-t*2.6)); float n=fbm(vec2(s.x*.007,s.y*.012-t*.9)),n2=fbm(s*.022+t); float w=60.+150.*t; float a=exp(-pow((r-R)/w,2.))*(1.-t/1.5)*smoothstep(.25,.75,n*.75+n2*.35); a+=exp(-r/260.)*exp(-t*3.)*.5*n2; o=vec4(vec3(.50,.47,.43),a*.80);', c=c, t=a) if 0 < a < 1.5 else None
CY = (0, 1, 2, 3, 6, 1)      # 拍翅膀的顺序（birds.jpg 里 4×2 格）
def cell(k): return (k % 4 * .25, k // 4 * .5)
def bird(c, h, rot, k, dr=1, al=1., ex=.5, blur=0.): shade('brd', 'vec2 q=s-c; q=vec2(cs*q.x+sn*q.y,-sn*q.x+cs*q.y)/h; q.x*=dr; if(max(abs(q.x),abs(q.y))>.498) discard; vec2 v=u0+(q+.5)*vec2(.25,.5); float m=textureLod(MK,v,bl).r; o=vec4(textureLod(TA,v,bl).rgb*ex,smoothstep(.08,.8,m)*al);', TA=tex(AS + 'birds.jpg'), MK=tex(AS + 'birds_m.png'), c=c, h=h, cs=math.cos(rot), sn=math.sin(rot), dr=float(dr), u0=cell(k), al=al, ex=ex, bl=blur)
def flock(t, u, n=26, seed=0):
    """一群鸽子从画面里炸开飞走。u 0..1"""
    if not 0 < u < 1: return
    for i in sorted(range(n), key=lambda i: rnd(i + seed + 5)):
        dl = rnd(i + seed) * .20; q = lin(u, dl, dl + .60 + .18 * rnd(i + seed + 1)); d = rnd(i + seed + 5) ** 2
        if 0 < q < 1:
            dr = 1 if rnd(i + seed + 2) > .42 else -1; e = q ** 1.35; h = (190 + 620 * d) * (.6 + 1.5 * e); x0 = (rnd(i + seed + 3) - .5) * 1200; p = (x0 + dr * e * (900 + 1100 * rnd(i + seed + 4)), gl.S['VH'] * .40 - gl.S['VH'] * 1.25 * e * (.55 + .7 * rnd(i + seed + 6)) + 200 * (rnd(i + seed + 8) - .5)); k = CY[int(t * (17 + 7 * rnd(i + seed + 7)) + i * 2.1) % 6]
            bird(p, h, -dr * (.25 + .4 * rnd(i + seed + 9)), k, dr, ss(q, 0, .06), .34 + .22 * rnd(i + seed + 10), 2.6 * d)
def bird_in(B, u, t):
    """一只鸽子张着翅膀扑到镜头前，身体里是下一个画面"""
    z = lmix(200, 9500, u ** 1.5); w = (1 - u) ** 1.6; p = (420 * w - 90 * math.sin(u * math.pi) - z * .03 * u, 560 * w - 240 * math.sin(u * math.pi) * (1 - u) - z * .02 * u); r = -.6 * (1 - u); k = CY[int(u * 15) % 6] if u < .36 else 5; g = ss(u, .36, .62)
    shade('bin', 'vec2 q=s-c; q=vec2(cs*q.x+sn*q.y,-sn*q.x+cs*q.y)/z; vec2 v=u0+(clamp(q,-.498,.498)+.5)*vec2(.25,.5); float m=max(abs(q.x),abs(q.y))>.498?0.:textureLod(MK,v,0.).r; m+=(ns(vec2(q.x+q.y*.4,q.y-q.x*.4)*vec2(150.,38.))-.5)*.75*step(.02,m)*step(m,.98)+(ns(q*70.)-.5)*.2*step(.02,m); float a=max(smoothstep(.38,.62,m),dn); if(a<.003) discard; vec3 b=@TB(s*mix(1.25,1.,g)),0.).rgb; o=vec4(mix(textureLod(TA,v,0.).rgb*.42,b,g),a);', TB=gl.grab(B), TA=tex(AS + 'birds.jpg'), MK=tex(AS + 'birds_m.png'), c=p, z=z, cs=math.cos(r), sn=math.sin(r), g=g, u0=cell(k), dn=ss(u, .92, 1.))
def cloud(x, y, h, al): t = tex(AS + 'cloud.jpg'); layer(t, J((t.width / 2, t.height / 2), h / t.height) @ sim((x, y), 1), mask=AS + 'cloud_m.png', al=al, ex=.85, edge=True)
def vinyl(t, x, y, r, rot, al=1.):      # 唱片：中间贴照片
    shade('vyl', 'vec2 q=s-c; float d=length(q)/r; vec2 e=s-c-vec2(12.,20.); float sh=smoothstep(1.12,.92,length(e)/r)*.5; float a=atan(q.y,q.x); float w=fwidth(d)*1.2; float g=.018+.010*sin(d*r*1.1)+.07*pow(abs(cos(a-.8)),14.)*smoothstep(1.,.5,d); vec2 p=vec2(cs*q.x+sn*q.y,-sn*q.x+cs*q.y)/r/.58; vec3 im=texture(TA,p*asp*.5+.5).rgb*.88; float k=smoothstep(.58+w,.58-w,d); vec3 c3=mix(vec3(g),im,k); c3*=smoothstep(.022,.022+w,d); float A=smoothstep(1.+w,1.-w,d); o=vec4(mix(vec3(0.),c3,A/max(max(A,sh),1e-3)),max(A,sh)*al);', TA=t, c=(x, y), r=r, cs=math.cos(math.radians(rot)), sn=math.sin(math.radians(rot)), asp=(min(1., t.height / t.width), min(1., t.width / t.height)), al=al)
def wing(X, z=5200): bird((X - .159 * z, .159 * z), z, .09, 0, -1, ex=.40, blur=1.5)      # 一只翅膀贴着镜头扫过去，正好盖住接缝
def iris(c, R, rot): shade('iris', 'vec2 d=s-c; float m=-1e9,m2=-1e9,id=0.; for(int i=0;i<9;i++){ float a=rot+float(i)*.6981317; vec2 n=vec2(cos(a),sin(a)); float v=dot(d,n)+.10*dot(d,vec2(-n.y,n.x)); if(v>m){m2=m;m=v;id=float(i);} else if(v>m2) m2=v; } float k=smoothstep(R-1.2,R+1.2,m); float a=rot+id*.6981317; vec2 t=vec2(-sin(a),cos(a)); float br=.014+.034*pow(.5+.5*cos(a-1.1),2.); br*=1.-.65*exp(-max(m-m2,0.)/26.); br+=.16*exp(-max(m-R,0.)/3.5)*(.3+.7*pow(.5+.5*cos(a-1.1),2.)); br*=.93+.14*h1(vec2(floor(dot(d,t)*.7),id)); o=vec4(vec3(.93,.97,1.06)*br,k);', c=c, R=R, rot=rot)
# ── 卡片 ──
def R3(x, y, z):
    x, y, z = map(math.radians, (x, y, z)); c, s = math.cos, math.sin
    return np.array([[c(z), -s(z), 0], [s(z), c(z), 0], [0, 0, 1]]) @ np.array([[c(y), 0, s(y)], [0, 1, 0], [-s(y), 0, c(y)]]) @ np.array([[1, 0, 0], [0, c(x), -s(x)], [0, s(x), c(x)]])
def card(t, x, y, h, rx=0, ry=0, rz=0, shadow=.05, ex=.88, al=1.):
    w0, h0 = t.size; w = h * w0 / h0; P = np.array([[-w / 2, -h / 2, 0], [w / 2, -h / 2, 0], [w / 2, h / 2, 0], [-w / 2, h / 2, 0]]) @ R3(rx, ry, rz).T + [x, y, 0]; q = P[:, :2] * (2200 / (2200 - P[:, 2]))[:, None]; src = np.array([[0, 0], [w0, 0], [w0, h0], [0, h0]], 'f4'); m = tex('white', lambda: np.full((8, 8, 3), 255, 'u1')); k = min(shadow, 1.5)
    H = cv2.getPerspectiveTransform((q + np.array([18, 30]) * (1 + k * 2)).astype('f4'), src); H = H @ np.diag([1., 1., 1.]); shade('csh', 'vec3 h=vec3(dot(a0,vec3(s,1.)),dot(a1,vec3(s,1.)),dot(a2,vec3(s,1.))); vec2 v=h.xy/h.z/wh; vec2 g=smoothstep(vec2(-f),vec2(f),v)*smoothstep(vec2(-f),vec2(f),1.-v); o=vec4(0.,0.,0.,g.x*g.y*a);', a0=H[0], a1=H[1], a2=H[2], wh=(w0, h0), f=.02 + .08 * k, a=.42 * (1 - k * .5) * al)
    M = cv2.getPerspectiveTransform(q.astype('f4'), src); shade('crd', 'vec3 h=vec3(dot(a0,vec3(s,1.)),dot(a1,vec3(s,1.)),dot(a2,vec3(s,1.))); vec2 v=h.xy/h.z/wh; vec2 e=fwidth(v)*.8+1e-6; vec2 g=smoothstep(vec2(0.),e,v)*smoothstep(vec2(0.),e,1.-v); o=vec4(texture(TA,v).rgb*ex,g.x*g.y*al);', TA=t, a0=M[0], a1=M[1], a2=M[2], wh=(w0, h0), ex=ex, al=al)
def polaroid(a, label=None, user=None):                 # 照片加白边
    k = 900 / max(a.shape[:2]); a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); h, w = a.shape[:2]; m = int(.05 * max(h, w)); lb = label; o = np.full((h + m * 2 + int(m * (2.0 if label else 1.2)), w + m * 2, 3), (236, 243, 246), 'f4') + np.random.default_rng(3).normal(0, 2, (h + m * 2 + int(m * (2.0 if label else 1.2)), w + m * 2, 1)); o[m:m + h, m:m + w] = a
    if lb: f = font(user, HAND + FB, int(m * 2.3)); im = Image.new('L', (o.shape[1], o.shape[0])); ImageDraw.Draw(im).text((o.shape[1] / 2, h + m * 2.45), lb, font=f, fill=235, anchor='mm', stroke_width=1); k = np.array(im)[..., None] / 255.; o = o * (1 - k) + np.array([62, 48, 44]) * k
    return np.clip(o, 0, 255).astype('u1')
def fall(t, x, y, h, r, q, a):   # 从镜头这边落到地上，落地弹一下
    H = 1 - q ** 1.8; L = H + (.05 * math.exp(-a * 7) * abs(math.sin(a * 13)) if a > 0 else 0); card(t, x * (1 + L * .7), y * (1 + L * .7) - L * 200, h * (1 + L * 2.6), 24 * H, -18 * H, r + 40 * H, min(1.5, .04 + L * 1.6))
# ── 手写字 ──
def word(w, user=None):
    def mk():
        f = font(user, HAND + FB, 220); im = Image.new('L', (10, 10)); b = ImageDraw.Draw(im).multiline_textbbox((0, 0), w, font=f, stroke_width=7, align='center'); m = 34; im = Image.new('L', (int(b[2] - b[0]) + m * 2, int(b[3] - b[1]) + m * 2)); ImageDraw.Draw(im).multiline_text((m - b[0], m - b[1]), w, font=f, fill=255, stroke_width=7, align='center'); return np.array(im)
    return tex(f'字:{w}:{user}', mk)
def write(w, x, y, h, t, a, b, rot=0., user=None, color=(.95, .92, .86), line=0):
    """h 每行字高；t 现在，a 开始写，b 开始消失"""
    al = 1 - ss(t, b, b + .35); rv = lin(t, a, a + .5)
    if rv <= 0 or al <= 0: return
    m = word(w, user); n = w.count('\n') + 1; z = min(h * n / (m.height - 68), 1330 / m.width); x = min(max(x, -690 + m.width * z / 2), 690 - m.width * z / 2); W = sim((x, y), 1, rot + .5 * math.sin(math.floor(t * 4) * 2.3)); wh = tex('white'  , lambda: np.full((8, 8, 3), 255, 'u1')); M = J((m.width / 2, m.height / 2), z)
    with within(W=W): shade('wrt', 'vec2 v=(s/z)/wh+.5; float k=smoothstep(rv*1.25,rv*1.25-.08,v.x+.2*v.y); if(v.x<0.||v.x>1.||v.y<0.||v.y>1.) discard; float m=texture(TA,v).r,b=textureLod(TA,v+vec2(-3.,-5.)/wh,3.4).r,e=smoothstep(.05,.22,textureLod(TA,v,3.6).r); float a=smoothstep(.35,.65,m); o=vec4(c*a,max(a,max(e*.80,b*.5))*k*al);', TA=m, c=tuple(color), wh=tuple(map(float, m.size)), z=z, rv=rv, al=al)
    if line:                      # 写完在下面划一道或两道
        import doodle; r = math.radians(rot); D = m.width * z * .92; H = (m.height - 68) * z / 2
        for j in range(line): d = H + h * (.12 + .15 * j); doodle.doodle('underline', x - d * math.sin(r), y + d * math.cos(r), D * (1 - .12 * j), t, a + .45 + .3 * j, b, rot, color, .35, max(5, 512 * .07 * h / D))
# ── 沙滩字 ──
def sand(text, H, user=None, decor=True, bold=0.):
    """返回 (刻字, 贝壳字, 每个字的外框)。1440×H"""
    W = 1440; base = imread(AS + 'sand.jpg'); k = max(W / base.shape[1], H / base.shape[0]); base = cv2.resize(base, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC); y, x = (base.shape[0] - H) // 2, (base.shape[1] - W) // 2; base = base[y:y + H, x:x + W].astype('f4'); rng = np.random.default_rng(4)
    L = text.split('\n'); n = 400; sp = .06
    for _ in range(40):
        f = font(user, FL, n); w = max(sum(f.getlength(c) for c in l) + sp * n * (len(l) - 1) for l in L)
        if w < W * .80 and n * 1.05 * len(L) < H * .5: break
        n = int(n * .93)
    im = Image.new('L', (W, H)); g = ImageDraw.Draw(im); box = []; lh = n * 1.02
    for j, l in enumerate(L):
        x = (W - sum(f.getlength(c) for c in l) - sp * n * (len(l) - 1)) / 2; cy = H / 2 + (j - (len(L) - 1) / 2) * lh
        for c in l: dy = rng.normal(0, .018) * n; g.text((x, cy + dy), c, font=f, fill=255, anchor='lm', stroke_width=int(bold * n)); b = g.textbbox((x, cy + dy), c, font=f, anchor='lm', stroke_width=int(bold * n)); box.append((c, *b)); x += f.getlength(c) + sp * n
    m = (np.array(im) > 128).astype('u1'); r = max(3, int(n * .012)); th = cv2.erode(m, np.ones((r, r), 'u1')); d = cv2.distanceTransform(th, cv2.DIST_L2, 5); dep = np.minimum(d / max(d.max() * .8, 1), 1) ** .7; o = cv2.distanceTransform(1 - th, cv2.DIST_L2, 5); no = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype('f4'), (0, 0), 3) * 6
    hgt = -dep * 26 + 15 * np.exp(-((o - 15 - no * 2.2) / 11) ** 2) * (o > 0) + no * 1.2 * (o < 46) + rng.normal(0, 1, (H, W)).astype('f4') * 1.1 * (o < 40); hgt = cv2.GaussianBlur(hgt.astype('f4'), (0, 0), 1.7); gx, gy = cv2.Sobel(hgt, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(hgt, cv2.CV_32F, 0, 1, ksize=3) / 8; li = 1 / np.sqrt(1 + (gx ** 2 + gy ** 2) * .30) * (1 + .34 * (gx + gy)); li = np.clip(li, .32, 1.7) * (1 - .34 * cv2.GaussianBlur(dep, (0, 0), 3)); carve = np.clip(base * li[..., None], 0, 255)
    # 贝壳：沿笔画撒，互相不压太多，带影子和扇形纹
    ys, xs = np.nonzero(d > 1); S = base * np.clip(li * .35 + .65, .5, 1.2)[..., None]; pal = np.array([[228, 236, 240], [214, 226, 236], [196, 176, 142], [214, 190, 150], [168, 134, 96], [206, 218, 228], [190, 204, 222], [232, 238, 238]], 'f4'); used = np.zeros((H, W), 'u1'); want = int((d > 0).sum() / (n * .052) ** 2 * 1.15); idx = rng.permutation(len(ys))[:want * 14]; cnt = 0
    far = cv2.distanceTransform((d < 1).astype('u1'), cv2.DIST_L2, 5) if decor else None; more = [(int(rng.uniform(20, W - 20)), int(rng.uniform(20, H - 20))) for _ in range(150)] if decor else []; loose = []
    for q in list(idx) + more:
        lo = isinstance(q, tuple)
        if not lo and cnt >= want: continue
        cx, cy = q if lo else (int(xs[q]), int(ys[q])); R = n * rng.uniform(.030, .050); R = min(R, max(d[cy, cx] * .95 + n * .012, n * .02))
        if lo:                    # 字外面零星撒一点
            if far[cy, cx] < n * .16 or rng.random() > .25 + .75 * (abs(cy / H - .5) * 2) ** 2: continue
            R = rng.uniform(5, 19)
        a = int(R * 1.5) + 3
        if cy - a < 0 or cx - a < 0 or cy + a >= H or cx + a >= W or used[cy, cx]: continue
        cv2.circle(used, (cx, cy), max(2, int(R * .92)), 1, -1); cnt += 1; Y, X = np.mgrid[-a:a + 1, -a:a + 1].astype('f4'); an = rng.uniform(0, 6.283); u, v = (X * math.cos(an) + Y * math.sin(an)) / R, (-X * math.sin(an) + Y * math.cos(an)) / R; kind = rng.random(); sl = (slice(cy - a, cy + a + 1), slice(cx - a, cx + a + 1))
        if kind < .72: ph = np.arctan2(u, v + 1.05); rr = np.hypot(u, v + 1.05); e = 1.9 * (1 - .12 * np.abs(ph) ** 2) + .035 * np.cos(ph * 22); q_ = np.minimum((e - rr) * R, (1.05 - np.abs(ph)) * rr * R + 1.2); z = 1 - np.clip(rr / 2, 0, 1) * .35 + .10 * np.cos(ph * 22) + .06 * np.cos(rr * 16)
        else: q_ = (1 - np.hypot(u / 1.05, v / .72)) * R * .72; z = .92 + .08 * np.cos(v * 26 + u * 4)
        al = np.clip(q_ * .8 + .5, 0, 1); dome = np.clip(q_ / (R * .55), 0, 1) ** .6; shd = z * (.66 + .42 * dome) * (1 + .22 * (-(X + Y)) / (R * 1.4) * (1 - dome * .5)); c = pal[rng.integers(len(pal))] * rng.uniform(.86, 1.05); s_ = cv2.GaussianBlur(np.roll(al, (int(R * .16) + 2, int(R * .13) + 2), (0, 1)), (0, 0), max(1, R * .09)); P = S[sl] * (1 - .55 * s_[..., None]); S[sl] = P * (1 - al[..., None]) + np.clip(c * shd[..., None], 0, 250) * al[..., None]
        if lo: loose.append((sl, S[sl].copy(), np.maximum(al, s_ * .6)))
    for sl, v, k in loose: carve[sl] = carve[sl] * (1 - k[..., None]) + v * k[..., None]
    return carve.astype('u1'), np.clip(S, 0, 255).astype('u1'), box
FOAM = '''float e=(s.x+720.)*.62+(VH*.5-s.y)*.78+(fbm(s*.004+3.)-.5)*220.;'''
def shells(img, fr): shade('shl', FOAM + 'float a=smoothstep(fr-120.,fr-420.,e); vec3 c=texture(TA,vec2(s.x/1440.+.5,s.y/VH+.5)).rgb*ex; c*=mix(.70,1.,smoothstep(fr-200.,fr-900.,e)); o=vec4(c,a);', TA=img, fr=fr, ex=.90)
def foam(fr, t, al): shade('foam', FOAM + '''e+=(fbm(s*.016+t*.4)-.5)*90.; float d=fr-e; float n=fbm(s*.013+vec2(t*.8,-t*.5)),n2=fbm(s*.045-vec2(t*.6,t*.3)),la=1.-abs(fbm(s*.0085+vec2(t*.25,0.)+n*.5)*2.-1.); la=smoothstep(.80,.97,la); float bb=smoothstep(.42,.75,n2);
 float ed=smoothstep(-6.,26.,d)*smoothstep(330.,40.,d-150.*n),tl=smoothstep(0.,60.,d)*smoothstep(1500.,250.,d); float a=max(ed*(.62+.38*bb),tl*la*(.35+.5*bb)); float w=smoothstep(0.,40.,d)*smoothstep(1900.,300.,d)*.42; vec3 wc=vec3(.10,.115,.11)+.25*smoothstep(.62,.8,fbm(s*.006+vec2(t*.5,t*.2))); vec3 fc=vec3(.80,.82,.82)*(.70+.42*bb)*mix(.82,1.08,smoothstep(120.,0.,d)); float sh=smoothstep(-46.,-4.,d)*smoothstep(6.,-6.,d)*.42;
 float A=max(max(a,w),sh); vec3 c=mix(wc,fc,a/max(a+w*(1.-a),1e-3)); if(d<0.) c=vec3(.03,.025,.02); o=vec4(c,A*k);''', fr=fr, t=t, k=al)
