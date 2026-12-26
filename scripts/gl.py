"""GPU 画布：线性光合成、子帧动态模糊、光晕、调色。
坐标：画面宽固定 1440，高按比例，原点在正中，y 向下。GS['W'] 是「画面 → 当前局部坐标」的 3×3 矩阵，套几层都行。"""
import functools, math, os
from collections import OrderedDict
from contextlib import contextmanager
import cv2, moderngl, numpy as np
from common import imread
VW, SRGB = 1440, 0x8C43
ctx = None; S = {}
VS = '#version 330\nout vec2 p;void main(){vec2 q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);p=q;gl_Position=vec4(q*2.-1.,0,1);}'
NO = '''float h1(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,r=0.;for(int i=0;i<5;i++){r+=a*ns(p);p=p*2.03+7.1;a*=.5;}return r;}
vec2 U(vec2 s){vec2 u=vec2(s.x/VW+.5,.5-s.y/VH); return 1.-abs(1.-mod(u,2.));}
'''
LAY = '''in vec2 p; out vec4 o; uniform sampler2D T,K; uniform vec2 ts,sf; uniform mat3 GW,M; uniform vec4 clip,disc; uniform int msk; uniform float al,ex,sat,fl,ft,rev,bs; uniform vec3 tint;
vec2 mr(vec2 v){return 1.-abs(1.-mod(v,2.));}
vec3 tx(vec2 u){vec2 v=u/ts; return textureGrad(T,mr(v),dFdx(v)*bs,dFdy(v)*bs).rgb;}
void main(){ vec2 s=(GW*vec3((vec2(p.x,1.-p.y)-.5)*vec2(VW,VH),1.)).xy; if(s.x<clip.x||s.x>clip.y||s.y<clip.z||s.y>clip.w) discard;
 vec2 u=(M*vec3(s,1.)).xy, v=u/ts; float a=al; if(sf.x>0.){ vec2 e=fwidth(v)*.7+1e-6; vec2 g=smoothstep(vec2(0),e,v)*smoothstep(vec2(0),e,1.-v); a*=g.x*g.y; }
 if(msk>0){ float m=texture(K,mr(v)).r; a*=smoothstep(.12,.88,msk==2?1.-m:m); }
 vec3 c=tx(u); if(fl>0.){ vec2 d=(u-ts*vec2(.6,.7))*fl; float a1=fract(ft),a2=fract(ft+.5); c=mix(tx(u-d*(a2-.5)),tx(u-d*(a1-.5)),1.-abs(a1*2.-1.)); }
 float l=dot(c,vec3(.2126,.7152,.0722)); c=mix(vec3(l),c,sat)*ex*tint; if(rev<1.) a*=smoothstep(rev*1.25,rev*1.25-.08,v.x+.2*v.y);
 if(disc.z>0.){ vec2 q=(s-disc.xy)/disc.zw; float r=length(q), w=fwidth(r)*sf.y+1e-5; a*=smoothstep(1.+w,1.-w,r); }
 if(a<.002) discard; o=vec4(c,a); }'''
CP = 'in vec2 p;out vec4 o;uniform sampler2D T;uniform float g;void main(){o=vec4(max(texture(T,p).rgb,0.)*g,g);}'
DN = '''in vec2 p;out vec4 o;uniform sampler2D T;uniform vec2 px;uniform float th;
void main(){vec3 c=vec3(0);float w=0.;for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec3 t=texture(T,p+vec2(x,y)*px).rgb;float g=(x==0?2.:1.)*(y==0?2.:1.);if(th>0.){float l=max(t.r,max(t.g,t.b));t*=smoothstep(th,th*2.2,l);t=min(t,vec3(6.));g/=(1.+l);}c+=t*g;w+=g;}o=vec4(c/w,1);}'''
UP = '''in vec2 p;out vec4 o;uniform sampler2D T,B;uniform vec2 px;
void main(){vec3 c=vec3(0);for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++)c+=texture(T,p+vec2(x,y)*px).rgb*(x==0?2.:1.)*(y==0?2.:1.)/16.;o=vec4(texture(B,p).rgb+c*.9,1);}'''
FN = '''in vec2 p;out vec4 o;uniform sampler2D T,B;uniform float bl,sd,fx,vg,look;
vec3 aces(vec3 x){x*=.82;return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
void main(){ vec3 c=(texture(T,p).rgb+texture(B,p).rgb*bl)*fx; vec3 raw=c; c*=vec3(1.018,1.,.982); float l=dot(c,vec3(.2126,.7152,.0722)); float sh=1.-smoothstep(0.,.22,l),hl=smoothstep(.35,1.1,l);
 c*=mix(vec3(1),vec3(.90,.99,1.10),sh*.55); c*=mix(vec3(1),vec3(1.045,1.,.93),hl*.5); c=mix(vec3(l),c,1.10); c=mix(c,aces(c*1.18),.85); c*=1.-vg*smoothstep(.22,.78,length((p-.5)*vec2(.78,1.))*1.15);
 c=pow(clamp(c,0.,1.),vec3(1./2.2)); c=mix(c,c*c*(3.-2.*c),.22); c=mix(pow(clamp(raw,0.,1.),vec3(1./2.2)),c,look);
 float g=fract(sin(dot(floor(p*vec2(VW,VH)),vec2(12.9898,78.233))+sd)*43758.5453)+fract(sin(dot(floor(p*vec2(VW,VH)),vec2(39.3,11.1))+sd)*24634.6345)-1.; o=vec4(c+g*.014*look,1);}'''

def fbo(w, h):
    t = ctx.texture((w, h), 4, dtype='f2'); t.filter = (moderngl.LINEAR,) * 2; t.repeat_x = t.repeat_y = False; return ctx.framebuffer([t])
def init(w, h):
    """开画布。要能开 OpenGL 3.3 的显卡；Linux 无显示器时用 EGL"""
    global ctx
    try: ctx = moderngl.create_standalone_context(require=330)
    except Exception as e:
        try: ctx = moderngl.create_standalone_context(require=330, backend='egl')
        except Exception: raise SystemExit(f'错误：打不开显卡画布（OpenGL 3.3）：{e}')
    n = 7; S.update(W=w, H=h, VH=VW * h / w, main=fbo(w, h), acc=fbo(w, h), pool=[], used=0, out=ctx.framebuffer([ctx.texture((w, h), 3)]), B=[fbo(max(1, w >> i), max(1, h >> i)) for i in range(1, n)], B2=[fbo(max(1, w >> i), max(1, h >> i)) for i in range(1, n)], P={}); S['cur'] = S['main']
    GS.update(W=np.eye(3), clip=BIG, al=1.)
BIG = (-9e5, 9e5, -9e5, 9e5); GS = dict(W=np.eye(3), clip=BIG, al=1.)
@contextmanager
def within(W=None, clip=None, al=None):
    """里面画的东西整体变形 / 裁切 / 变淡。W：外面坐标 → 里面坐标"""
    o = dict(GS)
    if W is not None: GS['W'] = np.asarray(W) @ GS['W']; GS['clip'] = BIG
    if clip: c = GS['clip']; GS['clip'] = (max(c[0], clip[0]), min(c[1], clip[1]), max(c[2], clip[2]), min(c[3], clip[3]))
    if al is not None: GS['al'] = GS['al'] * al
    try: yield
    finally: GS.update(o)
def prog(name, fs):
    if name not in S['P']:
        try: pr = ctx.program(vertex_shader=VS, fragment_shader=f'#version 330\n#define VW 1440.\n#define VH {S["VH"]:.4f}\n' + fs)
        except moderngl.Error as e: raise SystemExit(f'错误：着色器「{name}」编译不过（参数名不能叫 s、p、o，也别和里面的变量重名）：\n{e}')
        S['P'][name] = (pr, ctx.vertex_array(pr, []))
    return S['P'][name]
def us(pr, **k):
    for a, b in k.items():
        if a in pr:
            if isinstance(b, np.ndarray): pr[a].write(np.asarray(b, 'f4').T.tobytes())
            else: pr[a].value = b
_T = OrderedDict(); CAP = 1500
def tex(key, make=None):
    """贴图缓存。key 是文件路径，或自定名字加 make() 返回的 BGR / 灰度数组"""
    if key in _T: _T.move_to_end(key); return _T[key][0]
    a = make() if make else imread(key) if not key.endswith('_m.png') else cv2.imdecode(np.fromfile(key, 'u1'), 0)
    if a.ndim == 2: t = ctx.texture(a.shape[1::-1], 1, a.tobytes(), alignment=1)
    else: t = ctx.texture(a.shape[1::-1], 4, cv2.cvtColor(a[..., :3], cv2.COLOR_BGR2RGBA).tobytes(), internal_format=SRGB)
    t.build_mipmaps(); t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR); t.anisotropy = 8.; t.repeat_x = t.repeat_y = False; _T[key] = (t, a.shape[0] * a.shape[1] * (5.3 if a.ndim == 3 else 1.33) / 1e6)
    while sum(v[1] for v in _T.values()) > CAP and len(_T) > 12: _T.popitem(last=False)[1][0].release()
    return t
def blend(add): ctx.enable(moderngl.BLEND); ctx.blend_func = (1, 1) if add else (0x0302, 0x0303, 1, 0x0303)
def layer(img, M, mask=None, inv=False, al=1., ex=1., sat=1., tint=(1, 1, 1), flow=0., ft=0., disc=None, soft=1., rev=1., edge=False, blur=1.):
    """画一张图。M：局部坐标 → 原图像素；edge=True 不镜像补边；disc=(x,y,rx,ry) 只画椭圆里面"""
    al *= GS['al']
    if al <= .002 or rev <= 0: return
    t = img if isinstance(img, moderngl.Texture) else tex(img); pr, va = prog('lay', LAY); t.use(0)
    if mask is not None: (mask if isinstance(mask, moderngl.Texture) else tex(mask)).use(1)
    us(pr, T=0, K=1, ts=tuple(map(float, t.size)), sf=(1. if edge else 0., soft), GW=GS['W'], M=np.asarray(M, 'f8'), clip=GS['clip'], disc=tuple(map(float, disc)) if disc else (0., 0., 0., 1.), msk=(2 if inv else 1) if mask is not None else 0, al=float(al), ex=float(ex), sat=float(sat), tint=tuple(map(float, tint)), fl=float(flow), ft=float(ft), rev=float(rev), bs=float(blur)); blend(False); va.render(moderngl.TRIANGLES, 3); ctx.disable(moderngl.BLEND)
def shade(name, body, add=False, **k):
    """自写一层：body 里 s 是局部坐标，S0 是画面坐标，写 o=vec4(线性色, 透明度)。贴图用 @名(坐标) 取样"""
    tn = [a for a, v in k.items() if isinstance(v, moderngl.Texture)]
    if name not in S['P']:
        for a in tn: body = body.replace(f'@{a}(', f'textureLod({a},U(')
        un = ''.join(f'uniform {"sampler2D" if a in tn else "float" if isinstance(v, (int, float, np.floating)) else "vec%d" % len(v)} {a};' for a, v in k.items())
        body = 'in vec2 p;out vec4 o;uniform mat3 GW;uniform vec4 GC;uniform float GA;' + un + NO + 'void main(){vec2 S0=(vec2(p.x,1.-p.y)-.5)*vec2(VW,VH);vec2 s=(GW*vec3(S0,1.)).xy;if(s.x<GC.x||s.x>GC.y||s.y<GC.z||s.y>GC.w) discard;o=vec4(0.);' + body + (' o.rgb*=GA;}' if add else ' o.a*=GA;}')
    pr, va = prog(name, body); us(pr, GW=GS['W'], GC=GS['clip'], GA=float(GS['al']))
    for i, a in enumerate(tn): k[a].use(i + 2)
    us(pr, **{a: tn.index(a) + 2 if a in tn else float(v) if isinstance(v, (int, float, np.floating)) else tuple(map(float, v)) for a, v in k.items()}); blend(add); va.render(moderngl.TRIANGLES, 3); ctx.disable(moderngl.BLEND)
def grab(D, W=None):
    """把 D() 画到另一张纸上，返回贴图，拿来揉、混合"""
    i = S['used']; S['used'] += 1
    if i >= len(S['pool']): S['pool'].append(fbo(S['W'], S['H']))
    f, prev, o = S['pool'][i], S['cur'], dict(GS); S['cur'] = f; f.use(); f.clear(); GS.update(W=np.eye(3) if W is None else np.asarray(W, 'f8'), clip=BIG, al=1.); D(); GS.update(o); S['cur'] = prev; prev.use(); return f.color_attachments[0]
def run(nm, fs, dst, tx, **k):
    pr, va = prog(nm, fs); dst.use()
    for i, (a, t) in enumerate(tx.items()): t.use(i); us(pr, **{a: i})
    us(pr, **k); va.render(moderngl.TRIANGLES, 3)
def frame(draw, b, db, n=6, bl=.09, fx=1., vg=.36, look=1.):
    """draw(b) 画一个瞬间；db 快门开多久（拍）；n 一帧叠几次"""
    A = S['acc']; A.clear()
    for i in range(n):
        S['used'] = 0; S['cur'] = S['main']; S['main'].use(); S['main'].clear(); draw(b + db * ((i + .5) / n - .5)); blend(True); run('cp', CP, A, dict(T=S['main'].color_attachments[0]), g=1 / n); ctx.disable(moderngl.BLEND)
    s = A.color_attachments[0]
    for i, d in enumerate(S['B']): run('dn', DN, d, dict(T=s), px=(1 / s.width, 1 / s.height), th=.85 if i == 0 else 0.); s = d.color_attachments[0]
    for i in range(len(S['B']) - 2, -1, -1): d = S['B2'][i]; run('up', UP, d, dict(T=s, B=S['B'][i].color_attachments[0]), px=(1 / s.width, 1 / s.height)); s = d.color_attachments[0]
    run('fn', FN, S['out'], dict(T=A.color_attachments[0], B=s), bl=bl, sd=(b * 37.) % 61, fx=fx, vg=vg, look=look); return np.frombuffer(S['out'].read(components=3, alignment=1), 'u1').reshape(S['H'], S['W'], 3)[::-1]
