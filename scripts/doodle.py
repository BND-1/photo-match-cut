"""手绘图案：一笔一笔画出来，线条会轻轻抖。图案用折线写，坐标 -1 到 1，y 向下"""
import functools, math
import cv2, numpy as np
from ease import *
from fx import sim
from gl import shade, tex, within
arc = lambda cx, cy, rx, ry, a, b, n=36: [(cx + rx * math.cos(math.radians(a + (b - a) * i / n)), cy + ry * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]
spiral = lambda cx, cy, r, turns, a0=0, n=80: [(cx + r * (1 - i / n) * math.cos(math.radians(a0) + turns * math.tau * i / n), cy + r * (1 - i / n) * math.sin(math.radians(a0) + turns * math.tau * i / n)) for i in range(n + 1)]
heart = [(.95 * math.sin(t) ** 3, -.06 - (.78 * math.cos(t) - .30 * math.cos(2 * t) - .12 * math.cos(3 * t))) for t in np.linspace(0, math.tau, 60)]
star = [((.95 if i % 2 == 0 else .44) * math.sin(i * math.pi / 5), -(.95 if i % 2 == 0 else .44) * math.cos(i * math.pi / 5)) for i in range(11)]
LIB = dict(
    heart=[heart], star=[star],
    note=[arc(-.32, .62, .30, .22, 0, 360), [(-.03, .60), (-.03, -.85)], [(-.03, -.85), (.20, -.55), (.48, -.38), (.42, .02)]],
    notes=[arc(-.58, .60, .26, .19, 0, 360), arc(.50, .44, .26, .19, 0, 360), [(-.33, .58), (-.33, -.62), (.75, -.80), (.75, .42)], [(-.33, -.36), (.75, -.54)]],
    arrow=[arc(-.05, .75, .92, .95, 200, 326), [(.22, .24), (.72, .24), (.80, -.26)]],
    circle=[arc(0, 0, .94, .90, -110, 285, 70)],
    underline=[[(-.95, .0), (-.3, -.06), (.4, -.04), (.95, -.10)]],
    underline2=[[(-.95, -.10), (-.3, -.16), (.4, -.13), (.95, -.20)], [(-.80, .16), (-.1, .08), (.78, .06)]],
    spark=[[(math.cos(a) * .45, math.sin(a) * .45), (math.cos(a) * .95, math.sin(a) * .95)] for a in np.linspace(0, math.tau, 9)[:-1]],
    shine=[[(math.cos(a) * .35, .5 + math.sin(a) * .6), (math.cos(a) * .85, .5 + math.sin(a) * 1.35)] for a in np.radians([-150, -120, -90, -60, -30])],
    bang=[[(0, -.9), (.03, .35)], arc(.03, .80, .06, .06, 0, 360, 10)],
    question=[arc(0, -.45, .42, .42, 190, 400) + [(.02, .15), (.02, .38)], arc(.02, .80, .06, .06, 0, 360, 10)],
    swirl=[spiral(0, 0, .92, 2.3)], wave=[[(-.95 + 1.9 * i / 60, .28 * math.sin(i / 60 * 6 * math.pi)) for i in range(61)]],
    check=[[(-.75, .05), (-.22, .62), (.85, -.65)]], cross=[[(-.7, -.7), (.7, .7)], [(.7, -.7), (-.7, .7)]],
    smile=[arc(0, 0, .92, .92, -90, 270, 60), [(-.30, -.38), (-.30, -.14)], [(.30, -.38), (.30, -.14)], arc(0, .08, .48, .42, 15, 165)],
    plane=[[(-.95, -.10), (.95, -.62), (.18, .72), (-.10, .18), (-.95, -.10)], [(-.10, .18), (.95, -.62)], [(-.10, .18), (-.16, .62), (.05, .46)]],
    crown=[[(-.85, .55), (-.90, -.35), (-.42, .08), (0, -.62), (.42, .08), (.90, -.35), (.85, .55), (-.85, .55)]],
    flower=[arc(0, 0, .22, .22, 0, 360, 20)] + [arc(.55 * math.cos(a), .55 * math.sin(a), .30, .30, math.degrees(a) - 150, math.degrees(a) + 150, 20) for a in np.linspace(0, math.tau, 6)[:-1]],
    bolt=[[(.25, -.95), (-.45, .10), (.05, .05), (-.25, .95), (.55, -.20), (.05, -.12), (.25, -.95)]],
    zzz=[[(-.9, .1), (-.35, .1), (-.9, .8), (-.35, .8)], [(-.2, -.4), (.25, -.4), (-.2, .18), (.25, .18)], [(.45, -.9), (.85, -.9), (.45, -.42), (.85, -.42)]],
    drop=[[(0, -.95), (.30, -.35), (.52, .10)] + arc(0, .30, .56, .56, -20, 200) + [(-.52, .10), (-.30, -.35), (0, -.95)]],
)
FILL = {'heart', 'star', 'bolt', 'drop'}
def paint(L, seed, pen, fill, N=512):
    """→ 线、线外面一圈、画到第几成"""
    rng = np.random.default_rng(seed); m, o, g = (np.zeros((N, N), 'u1') for _ in range(3)); pad = .86; P = []
    for l in L:
        a = np.array(l, 'f8'); d = np.r_[0, np.cumsum(np.hypot(*np.diff(a, axis=0).T))]; n = max(6, int(d[-1] * 40)); t = np.linspace(0, d[-1], n); a = np.stack([np.interp(t, d, a[:, k]) for k in (0, 1)], 1); w = cv2.GaussianBlur(rng.normal(0, 1, (n, 2)).astype('f4'), (1, 0), .1, sigmaY=7) if n > 3 else 0; P.append(((a + w * .10) * pad * .5 + .5) * N)
    T = sum(len(a) for a in P); i = 0
    if fill:
        for a in P: cv2.fillPoly(m, [np.round(a * 16).astype('i4')], 255, cv2.LINE_AA, 4)
    for a in P:
        for p, q in zip(a[:-1], a[1:]):
            i += 1; A, B = [tuple(int(v * 16) for v in r) for r in (p, q)]; k = pen * (1 + .16 * math.sin(i * .21 + seed)); cv2.line(m, A, B, 255, max(2, round(k)), cv2.LINE_AA, 4); cv2.line(o, A, B, 255, round(k + pen * 1.15), cv2.LINE_AA, 4); cv2.line(g, A, B, int(1 + 253 * i / T), round(k + pen * 1.9), 8, 4)
        i += 1
    if fill: o = cv2.dilate(np.maximum(m, o), np.ones((5, 5), 'u1')); y = np.linspace(1, 254, N).astype('u1')[:, None]; g = np.where(g > 0, g, np.where(o > 0, y, 0)).astype('u1')
    return m, o, g
def doodle(d, x, y, h, t, a=0., b=99., rot=0., color=None, draw=.6, pen=None):
    """画一个。d 是图案名，或 [[[x,y],…],…] 自己画的折线；h 高度；t 现在，a 开始画，b 开始消失"""
    rv, al = lin(t, a, a + draw), 1 - ss(t, b, b + .3)
    if rv <= 0 or al <= 0: return
    own = not isinstance(d, str); nm = str(d) if own else d; L = d if own else LIB[d]; fill = not own and d in FILL; pen = pen or (24 if not own else 20); v = int(math.floor(t * 3)) % 3
    T = [tex(f'画:{nm}:{pen:.0f}:{v}:{k}', (lambda k: lambda: paint(L, v + 1, pen, fill)[k])(k)) for k in range(3)]; pop = back(t, a, a + .5, 2.) if fill else 1.
    with within(W=sim((x, y), max(pop, .01), rot + 1.2 * math.sin(math.floor(t * 3) * 2.1))): shade('dod', 'vec2 v=s/h+.5; if(v.x<0.||v.x>1.||v.y<0.||v.y>1.) discard; float g=texture(TG,v).r; float k=smoothstep(rv*1.04+.004,rv*1.04-.02,g); float m=texture(TM,v).r*k,e=texture(TO,v).r*k; float a=max(m,e*.85); if(a<.004) discard; o=vec4(mix(vec3(.018,.017,.02),c,m),a*al);', TM=T[0], TO=T[1], TG=T[2], h=h, rv=rv if not fill else 1.1, al=al, c=tuple(color or (.95, .92, .85)))
