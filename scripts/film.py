"""镜头和转场。每个镜头都能整张画进别的画面里的一个洞，所以圆套圆可以一直往里冲。
时间单位是拍；画面坐标宽 1440，原点在正中。"""
import functools, glob, json, math, os
import cv2, numpy as np
import doodle as dd, fx, gl, kit
from common import *
from ease import *
from fx import J, sim
from gl import grab, layer, shade, tex, within
#        默认拍数, 前一张要什么, 后一张要什么
KINDS = dict(tunnel=(2, 'circle', None), lens=(2.5, 'circle', None), vortex=(1.5, 'circle', None), circle=(1.5, 'circle', 'circle'), wall=(4, 'circle', 'wall'), twist=(1.1, None, None), doors=(.8, None, None), push=(.7, None, None), birds=(1.8, None, None), water=(3, None, 'circle'), sink=(1.6, None, None), passby=(1.4, None, None), moon=(2.3, 'sky', 'circle'), scan=(1, None, None), shutter=(.9, None, None), line=(1.5, 'line', 'line'), whip=(.8, None, None), cut=(0, None, None))
clip = lambda x, a, b: min(max(x, a), b)

class Cut:
    def __init__(s, d, i, T):
        s.i, s.d, s.type = i, d, {'through': 'tunnel', 'wipe': 'scan'}.get(d.get('type'), d.get('type'))
        s.my = kit.CUTS.get(s.type)
        if s.type not in KINDS and not s.my: die(f'第 {i + 1} 个转场类型不对：{s.type}，可用 {" ".join([*KINDS, *kit.CUTS])}；想要没有的效果可以自己写，见 references/custom.md')
        s.need = s.my['need'] if s.my else KINDS[s.type][1:]
        s.n = float(d.get('beats', s.my['beats'] if s.my else KINDS[s.type][0])); s.T = T; s.t0, s.t1 = T - s.n * float(d.get('lead', .5)), T + s.n * (1 - float(d.get('lead', .5)))
    def get(s, k, v=None): return s.d.get(k, v)

class Film:
    def __init__(s, work, P, k=1.):
        s.work, s.P, s.media, s.base = work, P, load(work), P.get('_base', '.'); W, H = P.get('size', [1080, 1440]); s.W, s.H = int(W * k) // 2 * 2, int(H * k) // 2 * 2; s.fps = P.get('fps', 60); s.bpm = float(P.get('bpm') or 120); s.spb = 60 / s.bpm; s.warn = []
        s.S = [dict(x) for x in P.get('shots') or die('plan.json 里没有 shots')]; C = P.get('cuts', [])
        if len(s.S) < 2: die('至少要两个镜头')
        if len(C) != len(s.S) - 1: die(f'cuts 要比 shots 少一个：现在 {len(s.S)} 个镜头、{len(C)} 个转场')
        s.T = np.cumsum([0] + [float(x['beats']) for x in s.S]); s.beats = float(s.T[-1]); s.total = s.beats * s.spb; s.N = int(round(s.total * s.fps)); s.C = [Cut(c, i, float(s.T[i + 1])) for i, c in enumerate(C)]
        want = float(P.get('seconds', 26))
        if abs(s.total - want) > 1: s.warn.append(f'现在 {s.total:.1f} 秒，想要 {want:g} 秒（要 {want / s.spb:.1f} 拍，现在 {s.beats:.1f} 拍）；就要这个长度的话，在 plan.json 写 "seconds"')
        gl.init(s.W, s.H); s.VH = gl.S['VH']; s.now = 0.; s._gain = None
        for i, x in enumerate(s.S): s.check(i, x)
        for i, c in enumerate(s.C):
            a = s.C[i - 1].t1 if i else 0; b = s.C[i + 1].t0 if i + 1 < len(s.C) else s.beats
            if c.t0 < a - 1e-6 and c.t0 < s.C[i - 1].t0 + .3: die(f'第 {i + 1} 个转场开始得太早，和前一个撞了')
            if i and c.t0 < a - .35: die(f'第 {i + 1} 个镜头 {s.S[i]["beats"]} 拍放不下前后两个转场（重叠 {a - c.t0:.2f} 拍，最多 0.35）')
            if c.t1 > s.beats + 1e-6: die('最后一个转场超出片尾')
            wa, wb = c.need
            for j, side, w in ((i, 'out', wa), (i + 1, 'in', wb)):
                an = s.S[j].get(side) or s.S[j].get('anchor')
                if w in ('circle', 'line') and s.kind(j) != 'sand' and not (c.type == 'water' and s.S[j].get('sun')) and (not an or an.get('type') != w): die(f'第 {i + 1} 个转场是 {c.type}，镜头 {s.name(j)} 要有 {side} 或 anchor，类型 {w}')
                if w == 'wall' and not (s.S[j].get('hole') and isinstance(s.S[j].get('holes', []), list)): die(f'镜头 {s.name(j)} 要写 hole（中间那个洞的外框）和 holes（周围的洞）')
        s.prep()
    # ── 素材 ──
    def kind(s, i): return s.S[i].get('kind', 'media')
    def flat(s, i): return 'id' not in s.S[i]      # 没有照片的镜头：位置按画面本身算
    def size(s, i): return (1440., s.VH) if s.flat(i) else s.dim(s.S[i]['id'])
    def name(s, i): return s.S[i].get('id') or s.kind(i)
    def check(s, i, x):
        k = s.kind(i); k in ('media', 'sand', 'panels') or k in kit.SHOTS or die(f'第 {i + 1} 个镜头 kind 不对：{k}；想要没有的镜头可以自己写，见 references/custom.md')
        ids = [x['id']] if k != 'panels' and 'id' in x else [p['id'] for p in x.get('panels', [])] if k == 'panels' else []
        if k == 'media' and not ids: die(f'第 {i + 1} 个镜头没写 id')
        ids += [q['id'] for q in x.get('swap', []) + x.get('orbit', {}).get('items', []) + x.get('photos', [])] + ([x['front']['id']] if x.get('front') else [])
        for q in ids: q in s.media or die(f'没有编号 {q}')
        for a in [x.get(q) for q in ('in', 'out', 'anchor')] + [q for q in x.get('orbit', {}).get('items', [])]:
            if a and a.get('type', 'circle') == 'circle' and a.get('type') and not s.box(a): die(f'镜头 {s.name(i)} 的圆要写 "box": [左, 上, 右, 下]')
    def box(s, a): b = a.get('box') if isinstance(a, dict) else a; return b if isinstance(b, (list, tuple)) and len(b) == 4 and b[0] < b[2] and b[1] < b[3] else None
    def path(s, id): return os.path.join(s.work, 'media', id + '.jpg')
    def aux(s, p): q = os.path.join(s.work, p); return q if os.path.exists(q) else die(f'找不到 {q}，先用 mask.py 做')
    def dim(s, id): m = s.media[id]; return float(m['w']), float(m['h'])
    def prep(s):                 # 视频抽帧：只抽用到的那一段
        for i, x in enumerate(s.S):
            lo = s.C[i - 1].t0 if i else 0.; hi = s.C[i].t1 if i < len(s.C) else s.beats
            for d, at in [(x, 0.)] * ('id' in x) + [(q, q['at']) for q in x.get('swap', [])] + [(q, q.get('at', 0)) for q in x.get('panels', [])]:
                if s.media[d['id']]['kind'] != 'video': continue
                m = s.media[d['id']]; b0 = lo if d is x or not at else s.T[i] + at - .3; sp = float(d.get('speed', 1)); st = float(d.get('start', 0)); n = max(.3, (hi - b0) * s.spb * sp + .1); f = os.path.join(s.work, 'frames', f'{d["id"]}_{st:g}_{n:.2f}_{s.fps}')
                if not os.path.exists(f + '/ok'):
                    os.makedirs(f, exist_ok=True); run('ffmpeg', '-v', 'error', '-y', '-ss', st, '-i', m['src'], '-t', n, '-vf', f"fps={s.fps},scale='min(iw,2000)':-2:flags=area", '-q:v', 2, f + '/%05d.jpg'); open(f + '/ok', 'w').close()
                c = len(glob.glob(glob.escape(f) + '/*.jpg')) or die(f'视频 {d["id"]} 从 {st:g} 秒开始取不到画面'); c = max(2, min(c, int(float(d.get('take', 99)) * s.fps))) if c > 1 else c; d['_v'] = (f, c, b0, sp)
                if n * s.fps > c + 3: s.warn.append(f'视频 {d["id"]} 不够长（要 {n:.1f} 秒，只有 {c / s.fps:.1f} 秒），会来回放')
                if d.get('lock'): d['_H'] = s.track(d, f, c)
    def track(s, d, f, c):       # 跟住圆边，让锅 / 盘子钉在画面里不动
        p = f + '/lock.npy'; bx = s.box(d.get('anchor') or d.get('out') or d.get('in') or d) or die(f'{d["id"]} 写了 lock 就要有圆的 box')
        if os.path.exists(p) and np.load(p).shape[0] == c: return np.load(p)
        o = cv2.ORB_create(1500); R = 700
        def feat(k): a = cv2.cvtColor(imread(f'{f}/{k + 1:05d}.jpg'), 6); z = R / max(a.shape); a = cv2.resize(a, None, fx=z, fy=z, interpolation=3); return a, z
        a, z = feat(0); h, w = a.shape; m = np.zeros((h, w), 'u1'); e = lambda g, v: cv2.ellipse(m, (int((bx[0] + bx[2]) / 2 * w), int((bx[1] + bx[3]) / 2 * h)), (max(2, int((bx[2] - bx[0]) / 2 * w * g)), max(2, int((bx[3] - bx[1]) / 2 * h * g))), 0, 0, 360, v, -1); e(1.35, 255); e(.80, 0); k0, d0 = o.detectAndCompute(a, m); bf = cv2.BFMatcher(cv2.NORM_HAMMING, True); H = [np.eye(3)]
        for k in range(1, c):
            g, _ = feat(k); k1, d1 = o.detectAndCompute(g, None); M = None
            if d0 is not None and d1 is not None and len(k0) > 8:
                q = sorted(bf.match(d0, d1), key=lambda v: v.distance)[:220]
                if len(q) > 12: M, inl = cv2.estimateAffinePartial2D(np.float32([k0[v.queryIdx].pt for v in q]), np.float32([k1[v.trainIdx].pt for v in q]), ransacReprojThreshold=3); M = M if M is not None and inl.sum() > 10 else None
            if M is None: H.append(H[-1]); continue
            M = np.vstack([M, [0, 0, 1]]); M[:2, 2] /= z; H.append(M)
        H = np.array(H); r = np.exp(-.5 * (np.arange(-6, 7) / 2.5) ** 2); r /= r.sum(); q = np.pad(H, ((6, 6), (0, 0), (0, 0)), 'edge'); H = np.array([(q[k:k + 13] * r[:, None, None]).sum(0) for k in range(c)]); np.save(p, H); return H
    def img(s, d, b=None):       # → (贴图路径, 原图坐标 → 贴图像素)
        w, h = s.dim(d['id']); v = d.get('_v')
        if not v: p = s.path(d['id']); return p, np.eye(3)
        f, c, b0, sp = v; k = int(max(0, (s.now if b is None else b) - b0) * s.spb * s.fps * sp + 1e-4); k = k if c < 2 else abs((k + c - 1) % (2 * c - 2) - (c - 1)); p = f'{f}/{k + 1:05d}.jpg'; t = tex(p); A = np.diag([t.width / w, t.height / h, 1.]); return p, d['_H'][k] @ A if '_H' in d else A
    @property
    def gain(s):                 # 各镜头的亮度冷暖往一起拉一点
        if s._gain is None:
            g = float(s.P.get('grade', .35)); L = {}
            for i, x in enumerate(s.S):
                if s.kind(i) == 'media' and not x.get('night'): L[i] = cv2.resize(imread(s.path(x['id'])), (64, 64), interpolation=3).reshape(-1, 3).astype('f4').mean(0) + 8
            m = np.exp(np.log(np.array(list(L.values()))).mean(0)) if L else None; s._gain = {i: tuple(np.clip((m / v) ** (g * 2.2), .6, 1.7)[::-1]) for i, v in L.items()}
        return s._gain
    # ── 机位 ──
    def cam(s, i, b, d=None):
        d = d or s.S[i]; w, h = s.dim(d['id']); x = s.S[i]; u = (b - s.T[i]) / x['beats']; push = float(d.get('push', x.get('push', .05))); z = max(1440 / w, s.VH / h) * float(d.get('zoom', 1)) * (1 + abs(push) * clip(u if push >= 0 else 1 - u, 0, 1.2)); c = d.get('center', [.5, .5])
        hw, hh = 720 / z, s.VH / 2 / z; return (clip(c[0] * w, hw, max(w - hw, hw)), clip(c[1] * h, hh, max(h - hh, hh))), z
    def anchor(s, i, side):      # → 圆心、半径（原图像素）
        if s.kind(i) == 'sand': b = s.letter(i); return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), ((b[2] - b[0]) / 2, (b[3] - b[1]) / 2)
        x = s.S[i]; a = (x.get('hole') if side == 'hole' else None) or x.get(side) or x.get('anchor') or x.get('sun'); w, h = s.size(i); b = s.box(a); return ((b[0] + b[2]) / 2 * w, (b[1] + b[3]) / 2 * h), ((b[2] - b[0]) / 2 * w, (b[3] - b[1]) / 2 * h)
    def letter(s, i): x = s.S[i]; B = s.sand(i)[2]; n = x.get('letter'); q = B[n] if isinstance(n, int) else next((v for v in B if v[0] in 'O0oDQ口回日'), B[0]); return q[1:]
    def rest(s, i, b): return ((720., s.VH / 2), 1.) if s.flat(i) else s.cam(i, b)
    def on(s, i, b, side):       # 圆现在在画面哪儿
        (cx, cy), (rx, ry) = s.anchor(i, side); C, z = s.rest(i, b); return ((cx - C[0]) * z, (cy - C[1]) * z), (rx * z, ry * z)
    def put(s, c, r, p, R): return c[0] - p[0] * r[0] / R[0], c[1] - p[1] * r[1] / R[1]
    # ── 画一个镜头 ──
    def shot(s, i, b, cam=None, front=True, mid=None, M=None, sky=True, **k):
        # 被放进圆里、被推近时，自己写的镜头和叠层跟着照片一起变：先换算回这个镜头平时的坐标
        kd = s.kind(i); m = M if M is not None else J(*cam) if cam else None; W = None if m is None else np.linalg.inv(J(*s.rest(i, b))) @ m
        if kd not in kit.SHOTS: s._shot(i, b, cam, front, mid, M, sky, **k)
        with within(W=W):
            if kd in kit.SHOTS: kit.SHOTS[kd](s, i, b)
            s.overs(i, b)
            if kd in kit.SHOTS: s.words(i, b)
    def doodles(s, i, b):        # 手绘图案。pin 就贴在照片上那一点，跟着镜头走
        t = b - s.T[i]
        for d in s.S[i].get('doodles', []):
            k = d.get('path') or d.get('type')
            if isinstance(k, str) and k not in dd.LIB: die(f'没有图案 {k}，可用 {" ".join(dd.LIB)}，或用 path 自己画')
            x, y = d.get('at', [.5, .5]); a, e = float(d.get('from', .3)), float(d.get('to', 99)); x, y = s.pin(i, b, x, y) if d.get('pin') else ((x - .5) * 1440, (y - .5) * s.VH); g = d.get('drift', [0, 0]); u = max(0, t - a); q = u / max(e + .3 - a, .1) if e < 90 else u / s.S[i]['beats']
            sw = float(d.get('sway', 0)); x += g[0] * 1440 * q + sw * 1440 * math.sin(u * 2.6) * .5; y += g[1] * s.VH * q; dd.doodle(k, x, y, float(d.get('h', .12)) * 1440, t, a, e, float(d.get('rot', 0)) + float(d.get('spin', 0)) * u + sw * 220 * math.cos(u * 2.6), d.get('color'), float(d.get('draw', .6)))
    def overs(s, i, b):
        s.doodles(i, b)
        for n, g in kit.OVERS.items():
            if s.S[i].get(n) not in (None, False): g(s, i, b, s.S[i][n])
    def pin(s, i, b, x, y):      # 照片上的一点（0–1）现在在画面哪儿
        C, z = s.rest(i, b); w, h = s.size(i); return (x * w - C[0]) * z, (y * h - C[1]) * z
    def _shot(s, i, b, cam=None, front=True, mid=None, M=None, sky=True, **k):
        x = s.S[i]; kd = s.kind(i)
        if kd == 'sand': return s.s_sand(i, b, cam)
        if kd == 'panels': return s.s_panels(i, b)
        p, A = s.img(x); C, z = cam or s.cam(i, b); M = J(C, z) if M is None else M; kw = dict(ex=.92 * x.get('ex', 1), tint=s.gain.get(i, (1, 1, 1))); kw.update(k); t = (b - s.T[i]) * s.spb; mk = s.aux(x['sky']) if x.get('sky') else None; al = kw.get('al', 1.); moon_out = i < len(s.C) and s.C[i].type == 'moon' and mid is None
        if moon_out and b < s.C[i].t0 + 1e-6: mid = lambda: fx.moon(*s.mpos(s.C[i], b))
        if x.get('night'):
            if sky and mk: fx.night(b * s.spb, float(x.get('dusk', 0)))
            if mid and mk: mid()
            n = float(x['night']); kw.update(ex=kw['ex'] * mix(1, .20, n), tint=(mix(1, .62, n), mix(1, .82, n), mix(1, 1.35, n)), sat=mix(1, .7, n)); layer(p, A @ M, mask=mk, inv=bool(mk), **kw)
            if mid and not mk: mid()
        else:
            if sky or not mk: layer(p, A @ M, **kw)
            if x.get('sun'): fx.dusk(s.sunpos(i, b)[2], float(x['sun'].get('warm', .75))) if sky else None; s.s_sun(i, b, M, z)
            if x.get('sun', {}).get('clouds') and sky: s.clouds(i, b, 0)
            if mid: mid()
            if mk and (mid or x.get('sun') or not sky): layer(p, A @ M, mask=mk, inv=True, **kw)
        if x.get('sun') and mk and float(x['sun'].get('warm', .75)) > 0: fx.dark(.30 * float(x['sun'].get('warm', .75)) * float(al)) if sky else None
        if x.get('sun') and sky: S, r, hz = s.sunpos(i, b); fx.glitter(S[0], hz, t)
        if cam is None and x.get('swap'): s.s_swap(i, b)
        if x.get('lights') and not (i and s.C[i - 1].type == 'moon' and b < s.C[i - 1].t1): c, r = s.on(i, b, 'lights') if s.box(x['lights']) else s.on(i, b, 'in'); fx.lights(c, r[0], r[1], t, float(ss(b, s.T[i] - .2, s.T[i] + .5)))
        if x.get('clock'): s.s_clock(i, b, M)
        if x.get('orbit') and cam is None: s.s_orbit(i, b)
        if front and x.get('front'): s.s_front(x['front'], b)
        s.words(i, b)
    def words(s, i, b):
        for w in s.S[i].get('write', []): x, y = w.get('at', [.5, .12]); a = float(w.get('from', .3)); fx.write(w['text'], (x - .5) * 1440, (y - .5) * s.VH, float(w.get('h', .09)) * 1440, b - s.T[i], a, float(w.get('to', 99)), float(w.get('rot', -3)), s.P.get('hand'), w.get('color', (.95, .92, .86)), int(w.get('line', 0)))
    def s_front(s, f, b):        # 抠出来的主体，跨镜头不动
        w, h = s.dim(f['id']); z = float(f.get('h', .9)) * s.VH / h; x, y = f.get('at', [.5, .6]); t = b * 1.3
        with within(W=sim(((x - .5) * 1440 + 6 * math.sin(t), (y - .5) * s.VH + 5 * math.sin(t * 1.3)), 1, 1.6 * math.sin(t * .8))): layer(s.path(f['id']), J((w / 2, h / 2), z), mask=s.aux(f['mask']), ex=.86, edge=True)
    def s_clock(s, i, b, M):     # 指针往回飞转。照片上原来的指针先用 mask.py erase 擦掉
        k = s.S[i]['clock']; w, h = s.dim(s.S[i]['id']); q = s.box(k) or die('clock 要写表盘的 box'); I = np.linalg.inv(M); c = I @ [(q[0] + q[2]) / 2 * w, (q[1] + q[3]) / 2 * h, 1]; r = (q[2] - q[0]) / 2 * w * math.hypot(I[0, 0], I[1, 0]); a, p = k.get('time', [10, 10]); lo = s.C[i - 1].t0 if i else s.T[i]; t = max(0, b - lo - .3); d = k.get('spin', -1) * t ** 2.1 * 80; ro = math.atan2(I[1, 0], I[0, 0])
        shade('hnd', '''vec2 d=(s-c)/r*100.; float A=0.; for(int i=0;i<5;i++){ float g=m+(float(i)-2.)*sp; vec2 n=vec2(sin(g),-cos(g)); float x=dot(d,n),y=abs(d.x*n.y-d.y*n.x); A+=.2*smoothstep(.9,-.9,y-mix(3.4,1.4,clamp(x/88.,0.,1.)))*step(-22.,x)*step(x,88.); }
         vec2 n=vec2(sin(h),-cos(h)); float x=dot(d,n),y=abs(d.x*n.y-d.y*n.x); float B=smoothstep(.9,-.9,y-(x>36.?mix(6.5,0.,clamp((x-36.)/18.,0.,1.)):3.4))*step(-13.,x)*step(x,54.); o=vec4(.012,.018,.035,max(max(A,B),smoothstep(7.,5.5,length(d))));''', c=(c[0], c[1]), r=r, m=math.radians(p * 6 + d) + ro, h=math.radians((a % 12) * 30 + p / 2 + d / 12) + ro, sp=math.radians(min(9, t * 3.2)))
    def sunpos(s, i, b):
        x = s.S[i]; w, h = s.dim(x['id']); q = s.box(x['sun']) or die('sun 要写太阳的 box'); C, z = s.cam(i, b); c = (((q[0] + q[2]) / 2 * w - C[0]) * z, ((q[1] + q[3]) / 2 * h - C[1]) * z); r = (q[2] - q[0]) / 2 * w * z; hz = (float(x['sun'].get('horizon', 1)) * h - C[1]) * z; e = s.C[i].t1 if i < len(s.C) else s.beats; return (c[0], mix(c[1], hz + r * .3, .6 * ss(b, s.T[i] + .3, e))), r, hz
    def s_sun(s, i, b, M, z):
        c, r, hz = s.sunpos(i, b)
        with within(clip=(-9e4, 9e4, -9e4, hz)): fx.sun(c, r)
    def clouds(s, i, b, dy):
        (sx, sy), r, _ = s.sunpos(i, s.T[i]); t = b - s.T[i]; e = 1 - out(t, -.3, 1.2, 3)
        for h, x, y, v in ((.85, -.6, .85, 16), (.62, 1.45, -.3, -14), (.5, .65, .35, 10)): fx.cloud(sx + x * r + t * v + (-900 if v > 0 else 900) * e, sy + y * r + dy, h * r, .96 * ss(t, -.3, .2))
    def s_swap(s, i, b):         # 同一个圆里换内容：一团热气扑上来，散开已经是下一道
        c, R = s.on(i, b, 'anchor')
        for q in s.S[i]['swap']:
            t = b - s.T[i] - q['at']; a = ss(t, .16, .34)
            if a > 0 and q is not None:
                nx = min([v['at'] for v in s.S[i]['swap'] if v['at'] > q['at']], default=1e9)
                if b - s.T[i] < nx + .4: p, A = s.img(q); layer(p, A @ s.swapM(i, b, q)[0], al=a, ex=.92)
        for q in s.S[i]['swap']: t = b - s.T[i] - q['at']; fx.puff(c, b * s.spb, ss(t, -.12, .20) * (1 - ss(t, .24, .85)))
    def swapM(s, i, b, q):       # 换上来的画面：圆尽量对齐，但画面要铺满，不露边
        c, R = s.on(i, b, 'anchor'); w, h = s.dim(q['id']); v = s.box(q) or die('swap 的每一项要有圆的 box'); r = ((v[2] - v[0]) / 2 * w, (v[3] - v[1]) / 2 * h); m = ((v[0] + v[2]) / 2 * w, (v[1] + v[3]) / 2 * h); g = max(R[0] / r[0], 1440 / w * 1.03, s.VH / h * 1.03); hw, hh = 720 / g, s.VH / 2 / g; C = (clip(m[0] - c[0] / g, hw, w - hw), clip(m[1] - c[1] / g, hh, h - hh)); return J(C, g), ((m[0] - C[0]) * g, (m[1] - C[1]) * g), (r[0] * g, r[1] * g)
    def now_on(s, i, b):         # 圆里现在那样东西的圆心、半径（换过内容就用换过的）
        q = next((q for q in reversed(s.S[i].get('swap', [])) if b - s.T[i] > q['at'] + .25), None); return s.swapM(i, b, q)[1:] if q else s.on(i, b, 'out')
    # ── 绕圈 ──
    def orb(s, i, b):
        x = s.S[i]; O = x['orbit']; L = O['items']; n = len(L); c, R = s.on(i, b, 'anchor'); R = max(R); t = b - s.T[i]; a0, ev, st = float(O.get('at', .5)), float(O.get('every', .4)), float(O.get('stand', x['beats'] * .45)); th = math.radians(mix(58, 0, io(t, st, st + 1.8))); w = .46 * t + .22 * max(0, t - st - 1); X = min(585, 720 - 135); Y = min(800, s.VH / 2 - 160); o = []
        for k, q in enumerate(L):
            t0 = a0 + k * ev
            if t < t0: continue
            u = out(t, t0, t0 + 1, 2.6); a = w - k * math.tau / n + .6; ca, sa = math.cos(a), math.sin(a); xx = X * math.copysign(abs(ca) ** .72, ca); yy = Y * math.copysign(abs(sa) ** .72, sa); y, z = yy * math.cos(th), yy * math.sin(th); g = 2300 / (2300 - z); r = min(172, 4.8 * R if n > 6 else 200, X * math.tau / n * .9 * (Y / X * .5 + .5)) * g * (.12 + .88 * back(t, t0, t0 + .9, 1.5))
            b1 = t0 + .44; z1 = 800 * math.sin(.46 * b1 - k * math.tau / n + .6) * math.sin(math.radians(58)); zz = z if u > .75 else (-41 if z1 < -40 else 900); o.append((zz, k, c[0] + xx * g * u, c[1] + y * g * u - 300 * math.sin(u * math.pi) * (1 - u * .4), r, (1 - u) * -420 + 10 * math.sin(b * 1.1 + k)))
        return sorted(o)
    def item(s, q, x, y, r, rot, f=1., li=.3, al=1.):
        if f <= .02 or r < 2: return
        shade('dsk', 'vec2 q=(s-c-vec2(12.,26.)*(.4+li*2.))/vec2(1.,f); float d=length(q)/R; o=vec4(0.,0.,0.,al*.62*smoothstep(1.16+li*.3,.84,d));', c=(x, y), R=r, li=li, f=f, al=al); w, h = s.dim(q['id']); v = s.box(q) or die(f'绕圈的 {q["id"]} 要有圆的 box'); m = ((v[0] + v[2]) / 2 * w, (v[1] + v[3]) / 2 * h); a, e = (v[2] - v[0]) / 2 * w * .985, (v[3] - v[1]) / 2 * h * .985; t = math.radians(rot); cs, sn = math.cos(t), math.sin(t)
        M = np.array([[a, 0, m[0]], [0, e, m[1]], [0, 0, 1.]]) @ np.array([[cs, sn, 0], [-sn, cs, 0], [0, 0, 1]]) @ np.array([[1 / r, 0, -x / r], [0, 1 / r / f, -y / r / f], [0, 0, 1.]]); layer(s.path(q['id']), M, disc=(x, y, r, r * f), ex=.90, al=al)
    def s_orbit(s, i, b, items=True):
        x = s.S[i]; O = s.orb(i, b); L = x['orbit']['items']; c, R = s.on(i, b, 'anchor'); st = float(x['orbit'].get('stand', x['beats'] * .45)); f = mix(.80, .92, io(b - s.T[i], st, st + 1.8))
        bk = [o for o in O if o[0] < -40]
        for z, k, X, Y, r, rt in bk: s.item(L[k], X, Y, r, rt, f)
        if bk:                    # 圆心那样东西盖回去，后面的就真在它后面
            s._disc(i, b, *s.now_on(i, b))
        if x['orbit'].get('steam', False): fx.steam(c, R[0], b * s.spb, ss(b - s.T[i], 0, 1))
        for z, k, X, Y, r, rt in O:
            if z >= -40: s.item(L[k], X, Y, r, rt, f)
    def _disc(s, i, b, c, R):
        x = s.S[i]; d = x; t = b - s.T[i]
        for q in x.get('swap', []):
            if t > q['at'] + .25: d = q
        p, A = s.img(d); w, h = s.dim(d['id'])
        if d is x: C, z = s.cam(i, b); M = J(C, z)
        else: M = s.swapM(i, b, d)[0]
        layer(p, A @ M, disc=(c[0], c[1], R[0] * 1.01, R[1] * 1.01), ex=.92, tint=s.gain.get(i, (1, 1, 1)) if d is x else (1, 1, 1))
    # ── 分格 ──
    def s_panels(s, i, b):
        L = s.S[i]['panels']; t = b - s.T[i]; q = [1.] + [io(t, p.get('at', 0) - .1, p.get('at', 0) + .45, 2.6) for p in L[1:]]; w = [1440.]
        for k in range(1, len(L)):
            if q[k] > 0: w = [v * (1 - q[k] / (k + 1)) for v in w] + [1440 * q[k] / (k + 1)]
        x = -720.
        for k, v in enumerate(w):
            p = L[k]; W, H = s.dim(p['id']); z = max(s.VH / H, 1440 / len(L) / W) * float(p.get('zoom', 1.04)); c = p.get('center', [.5, .5]); cx = clip(c[0] * W, v / 2 / z, W - v / 2 / z) if v / z < W else W / 2; hh = s.VH / 2 / z; im, A = s.img(p)
            with within(clip=(x, x + v, -9e4, 9e4)): layer(im, A @ J((cx - (x + v / 2) / z, clip(c[1] * H, hh, max(H - hh, hh))), z), ex=.92)
            x += v
            if k < len(w) - 1: shade('sep', 'o=vec4(vec3(.93,.90,.84),step(abs(s.x-x),4.));', x=x)
        s.words(i, b)
    # ── 沙滩字 ──
    @functools.lru_cache(maxsize=4)
    def sand(s, i):
        x = s.S[i]; H = int(round(s.VH))
        if x.get('art'):          # 自己的两张图：刻字、贝壳字（铺满画面）
            o = []
            for p in x['art']: a = imread(os.path.join(s.base, p)); k = max(1440 / a.shape[1], H / a.shape[0]); a = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); y, w = (a.shape[0] - H) // 2, (a.shape[1] - 1440) // 2; o.append(np.ascontiguousarray(a[max(y, 0):max(y, 0) + H, max(w, 0):max(w, 0) + 1440]))
            q = s.box(x.get('anchor')) or die('沙滩字用了 art，就要在 anchor 里写当圆的那个字的 box'); return o[0], o[-1], [('O', q[0] * 1440, q[1] * H, q[2] * 1440, q[3] * H)]
        return fx.sand(x.get('text') or die('sand 镜头要写 text'), H, x.get('font') or s.P.get('font'), bool(x.get('decor', True)), float(x.get('bold', 0)))
    def s_sand(s, i, b, cam=None):
        x = s.S[i]; a, sh, _ = s.sand(i); C, z = cam or s.rest(i, b); t = b - s.T[i]; M = J(C, z); A = tex(f'沙:{i}:刻', lambda: a); B = tex(f'沙:{i}:贝', lambda: sh); w = x.get('wave')
        if w is None: layer(B, M, ex=.90)
        else:
            w = float(w); fr = mix(-300, 1.2 * (s.VH + 1440), lin(t, w, w + 3.3) ** 1.15); layer(A, M, ex=.88)
            with within(W=np.array([[1 / z, 0, C[0] - 720], [0, 1 / z, C[1] - s.VH / 2], [0, 0, 1.]])): fx.shells(B, fr); fx.foam(fr, b * s.spb, 1 - ss(t, w + 2.6, w + 3.6))
        zz = z; W = np.array([[1 / zz, 0, C[0] - 720], [0, 1 / zz, C[1] - s.VH / 2], [0, 0, 1.]])
        with within(W=W):
            for p in x.get('photos', []):
                q = lin(t, p['at'] - .55, p['at'])
                if p.get('disc'):
                    e = out(t, p['at'], p['at'] + 1.5) if p['at'] > 0 else 1; X, Y = p['pos']; d = -1 if X < .5 else 1; r = float(p.get('h', .28)) * 720; fx.vinyl(tex(s.path(p['id'])), mix(d * 1250, (X - .5) * 1440, e), (Y - .5) * s.VH + (1 - e) * 160, r, d * (1 - e) * 420 + 3 * math.sin(b * 2 + X * 9)) if e > 0 else None
                elif q > 0 and not p.get('hero'): X, Y = p['pos']; fx.fall(s.pol(p['id'], p.get('label')), (X - .5) * 1440, (Y - .5) * s.VH, float(p.get('h', .28)) * 1440, float(p.get('rot', -6)), q, t - p['at'])
        for p in x.get('photos', []):
            if p.get('hero'): s.hero(p, t)
        s.words(i, b)
    def pol(s, id, lb=None): return tex(f'相:{id}:{lb}', lambda: fx.polaroid(imread(s.path(id)), lb, s.P.get('hand')))
    def hero(s, p, t):           # 主照片飞到眼前停住，再落到沙上
        t0 = p['at']; t1 = t0 + .6; t2 = t1 + float(p.get('hold', 2.2)); t3 = t2 + .6
        if t < t0: return
        T = s.pol(p['id'], p.get('label')); i = out(t, t0, t1, 2.6); d = lin(t, t2, t3) ** 1.8; a = t - t3; L = (1 - d) + (.045 * math.exp(-a * 7) * abs(math.sin(a * 13)) if a > 0 else 0); X, Y = p.get('pos', [.5, .8]); h0 = float(p.get('h', .34)) * 1440; big = min(s.VH * .86, 1300 * T.height / T.width); h = lmix(h0, big, L); fx.dark(.38 * i * (1 - d)); fx.card(T, mix((X - .5) * 1440, 0, 1 - d) + (1 - i) * 160, mix((Y - .5) * s.VH, 0, 1 - d) + (1 - i) * 2150, h * (1 + .045 * lin(t, t1, t2)), -20 * (1 - i) + 14 * math.sin(d * math.pi), 16 * (1 - i), mix(-1.5, float(p.get('rot', 3)), d) + (1 - i) * 16, min(1.2, .04 + L * .8), .90)
    # ── 组合 ──
    def pic(s, i, b, **k):
        """第 i 个镜头在 b 这一刻的整张画面，正在转场就连同后面的一起画"""
        if i < len(s.C):
            c = s.C[i]
            if b >= c.t1: return s.pic(i + 1, b)
            if b >= c.t0 and c.n > 0: return (c.my['fn'](s, i, b, (b - c.t0) / c.n, c) if c.my else getattr(s, 'c_' + c.type)(i, b, (b - c.t0) / c.n, c))
        s.shot(i, b, **k)
    def scene(s, b):
        i = next((c.i for c in s.C if b < c.t1), len(s.S) - 1); s.pic(i, b)
        for c in s.C: s.sky_stars(c, b)
        for g in kit.TOPS: g(s, b)
    # ── 转场 ──
    def hole(s, i, b, u, c):     # 冲进圆里：机位和洞的位置
        (cx, cy), (rx, ry) = s.anchor(i, 'out'); C, z0 = s.rest(i, b); q = s.S[i].get('mask'); diag = math.hypot(720, s.VH / 2); z1 = max(z0 * 1.6, diag / min(rx, ry) * 1.03 if not q else max(720 / rx, s.VH / 2 / ry) * 1.12); e = .16 * u + .84 * io(u, 0, 1, float(c.get('snap', 2.))); z = lmix(z0, z1, e); p0 = np.array([(cx - C[0]) * z0, (cy - C[1]) * z0]); g = z1 / z0; f = p0 * g / (g - 1); p = f + (p0 - f) * z / z0; return e, z, z1, p, (cx - p[0] / z, cy - p[1] / z), (rx * z, ry * z)
    def c_tunnel(s, i, b, u, c):
        e, z, z1, p, C, R = s.hole(i, b, u, c); a = z / z1; rr = float(c.get('turn', 0)); t_ = math.radians(abs(rr) * (1 - e) ** 1.3); cv = max((R[0] * math.cos(t_) + R[1] * math.sin(t_)) / 720, (R[1] * math.cos(t_) + R[0] * math.sin(t_)) / (s.VH / 2)); a = mix(max(a, cv / (1 + cv ** 4) ** .25), 1, ss(e, .55, 1)); v = ss(e, .10, .42); mk = s.S[i].get('mask'); grow = c.get('rise')
        if mk:                    # 不是圆的洞（舷窗、门）：里面先画，外框盖上去
            cl = ss(e, .02, .16) * (1 - ss(e, .20, .44))
            if e > .16:
                with within(W=sim((p[0] * a * .5, p[1] * a * .5), max(a, mix(.86, 1, e)), rr * (1 - e))): s.pic(i + 1, b)
            else: s.shot(i, b, (C, z))
            if cl > 0: shade('wcl', 'float n=fbm(vec2(s.x*.0016+t*2.6,s.y*.0030+t*.25)),n2=fbm(vec2(s.x*.005+t*5.,s.y*.008)); o=vec4(mix(vec3(.42,.47,.55),vec3(.80,.83,.86),n2),smoothstep(1.02-1.15*k,1.32-1.15*k,n*.8+n2*.35));', t=b * s.spb, k=cl)
            if e > .02: P, A = s.img(s.S[i]); layer(P, A @ J(C, z), mask=s.aux(mk), inv=True, ex=.92, tint=s.gain.get(i, (1, 1, 1)))
            return
        s.shot(i, b, (C, z)); k = v if not grow else 1.
        if v > 0:
            dy = (1 - out(v, 0, 1, 2.2)) * R[1] * 2 if grow else 0; D = (p[0], p[1], R[0] * k, R[1] * k); W = sim((p[0], p[1] + dy), max(a, .02) * (1 if not grow else mix(.9, 1, v)), rr * (1 - e) ** 1.3)
            shade('hol', 'float d=length((s-c)/r); o=vec4(0.,0.,0.,a*smoothstep(1.12,.98,d));', c=(p[0], p[1]), r=(D[2], D[3]), a=.55 * (1 - ss(e, .6, .95)) * (0. if c.get('match') else 1.))
            T = grab(lambda: s.pic(i + 1, b))
            if c.get('match'):   # 洞就是下一张里那个圆（田野上长出一口锅），撑满了再把四周放出来
                Pb, Rb = s.on(i + 1, b, 'in'); q = ss(e, .60, 1); g = lmix(R[0] / Rb[0], 1, q); P = (mix(p[0], Pb[0], q), mix(p[1], Pb[1], q)); th = rr * (1 - e) ** 1.3; tt = math.radians(th); W = sim((P[0] - g * (Pb[0] * math.cos(tt) - Pb[1] * math.sin(tt)), P[1] - g * (Pb[0] * math.sin(tt) + Pb[1] * math.cos(tt))), g, th); o = inn(e, .72, 1, 1.4); D = (P[0], P[1], lmix(Rb[0] * g * k, 2200, o), lmix(Rb[1] * g * k, 2200, o))
            s.inside(T, W, D, .55 * (1 - ss(e, .5, .95)), b)
    def inside(s, T, W, D, sh=0., b=0., soft=1.5):   # 把一张画好的画面放进椭圆里，边上压一圈影子
        shade('ins', 'float d=length((s-c)/r); float w=fwidth(d)*sf; float a=smoothstep(1.+w,1.-w,d); if(a<.002) discard; vec2 q=vec2(dot(w0,vec3(s,1.)),dot(w1,vec3(s,1.))); vec2 uv=U(q); vec2 e=vec2(q.x/1440.+.5,.5-q.y/VH); o=vec4(textureGrad(TB,uv,dFdx(e),dFdy(e)).rgb*(1.-sh*smoothstep(.80,1.,d)),a);', TB=T, c=(D[0], D[1]), r=(max(D[2], .5), max(D[3], .5)), w0=W[0], w1=W[1], sh=sh, sf=soft)
    def c_lens(s, i, b, u, c):   # 眼睛凑到镜筒上：四周黑下来，圆里先看清，再冲进去
        p0, r0 = s.on(i, b, 'out'); q = io(u, 0, .38, 2.4); o = inn(u, .62, 1, 2.); hb = (5 * math.sin(b * 1.1), 4 * math.sin(b * 1.4 + 2)); C, z = s.rest(i, b); g = lmix(1, 1.9, io(u, 0, .38, 2)); ac = s.anchor(i, 'out')[0]; f = (p0[0] * (1 - q), p0[1] * (1 - q)); s.shot(i, b, ((ac[0] - f[0] / (z * g), ac[1] - f[1] / (z * g)), z * g)); r = lmix(lmix(max(r0), .45 * 1440, q), math.hypot(720, s.VH / 2) * 1.35, o) * (1 + .02 * math.sin(b * 6) * (1 - o)); k = ss(u, .03, .22); T = grab(lambda: s.pic(i + 1, b)); x, y = f[0] + hb[0] * (1 - o), f[1] + hb[1] * (1 - o); fx.dark(ss(u, .06, .30))
        shade('lns', 'float d=length(s-c); float ca=smoothstep(.72,1.02,d/r); vec3 B=@TB(s-h),0.).rgb; o=vec4(B*(1.-ca*.75),k*smoothstep(r+8.,r-6.,d));', TB=T, c=(x, y), h=(hb[0] * 2 * (1 - o), hb[1] * 2 * (1 - o)), r=r, k=k)
    def c_vortex(s, i, b, u, c): # 整个画面卷进圆里，圆里吐出下一张
        c0, r0 = s.on(i, b, 'out'); r0 = max(r0); q = lin(u, 0, 1); w = io(u, .2, 1, 2); p = (c0[0] * (1 - w), c0[1] * (1 - w)); R = lmix(r0, math.hypot(720, s.VH / 2) * 1.5, inn(u, .13, 1, 1.5)); A = grab(lambda: s.shot(i, b)); B = grab(lambda: s.pic(i + 1, b))
        shade('vtx', '''vec2 d=s-c; float r=length(d),a=atan(d.y,d.x),rr=r/R; float tw=q*q*7.*exp(-r/900.)+q*q*3.*exp(-r/260.); float a1=a+tw,r1=r*(1.+2.2*q*q)+q*q*q*500.; vec3 A=vec3(0.); for(int i=0;i<8;i++){ float j=(float(i)-3.5)*.024*q; A+=@TA(c0+vec2(cos(a1+j),sin(a1+j))*r1*(1.+j*.5)),q*1.5).rgb; } A/=8.; A*=1.-.55*q*exp(-max(r-R,0.)/(160.+R*.4));
         float w=1.-p2; float a2=a-w*w*5.*(1.-.6*rr),r2=r/mix(.35,1.,p2); vec3 B=@TB(vec2(cos(a2),sin(a2))*r2+c*(1.-p2)),0.).rgb; float ed=R*(1.+.05*sin(a*5.+q*20.)*w+.03*sin(a*11.-q*31.)*w); o=vec4(mix(A,B,smoothstep(ed+3.,ed-3.,r)*e),1.);''', TA=A, TB=B, c=p, c0=c0, R=R, q=q, p2=ss(u, .17, .97), e=ss(u, .13, .30)); fx.ring(p, R, 1., b * s.spb, 1 - ss(u, .75, 1))
    def c_circle(s, i, b, u, c): # 圆对圆。order=in：圆里先换；order=out：外面先换，圆里最后化开
        (ca, ra), (cb, rb) = s.anchor(i, 'out'), s.anchor(i + 1, 'in'); Pa, Ra = s.on(i, b, 'out'); Pb, Rb = s.on(i + 1, b, 'in'); outf = c.get('order', 'in') == 'out'; rm = max(math.sqrt(math.sqrt(Ra[0] * Ra[1] * Rb[0] * Rb[1])), 1440 * (.33 if outf else .27)); Rm = (rm, rm) if outf else (rm * math.sqrt(math.sqrt(Ra[0] / Ra[1] * Rb[0] / Rb[1])), rm / math.sqrt(math.sqrt(Ra[0] / Ra[1] * Rb[0] / Rb[1]))); Pm = (0., 0.) if outf else (clip((Pa[0] + Pb[0]) / 2, -130, 130), clip((Pa[1] + Pb[1]) / 2, -s.VH * .1, s.VH * .1)); h = .46; e = io(u, 0, h, 2.2) if u < h else 0
        if u < h: P = (mix(Pa[0], Pm[0], e), mix(Pa[1], Pm[1], e)); R = (lmix(Ra[0], Rm[0], e), lmix(Ra[1], Rm[1], e))
        else: e = io(u, h, 1, 2.2); P = (mix(Pm[0], Pb[0], e), mix(Pm[1], Pb[1], e)); R = (lmix(Rm[0], Rb[0], e), lmix(Rm[1], Rb[1], e))
        def fit(j, cc, rr, side):      # 把第 j 张的圆放到 P、R 上；圆变小时不跟着缩，免得露边
            w, h_ = s.size(j); g = (R[0] / rr[0], R[1] / rr[1]); n = max((P[0] + 720) / max(cc[0], 1), (720 - P[0]) / max(w - cc[0], 1)), max((P[1] + s.VH / 2) / max(cc[1], 1), (s.VH / 2 - P[1]) / max(h_ - cc[1], 1)); k = min(max(1, n[0] / g[0], n[1] / g[1]), 1.6); return np.array([[1 / g[0] / k, 0, cc[0] - P[0] / g[0] / k], [0, 1 / g[1] / k, cc[1] - P[1] / g[1] / k], [0, 0, 1.]])
        def lay(j, M):
            C, z = s.rest(j, b); W = np.linalg.inv(J(C, z)) @ M
            with within(W=W): s.pic(j, b) if j > i else s.shot(j, b)
        A, B = lambda: lay(i, fit(i, ca, ra, 0)), lambda: lay(i + 1, fit(i + 1, cb, rb, 1)); far = math.hypot(720 + abs(P[0]), s.VH / 2 + abs(P[1])) / min(R)
        if outf:
            k = ss(u, .30, .72); A()
            if k > 0:
                T = grab(B); op = mix(.75, far * 1.4, k ** 1.5); shade('spr', 'float e=length((s-c)/r); float n=(fbm(s*.006)-.5)*.35; o=vec4(@TB(s),0.).rgb,(e<1.?dn:smoothstep(op+.05,op-.22,e+n*min(1.,(e-1.)*4.))));', TB=T, c=P, r=R, op=op, dn=ss(u, .70, 1.))
        else:
            k = ss(u, .10, .42) if u < .56 else mix(1, far, inn(u, .56, 1, 1.7)); T = grab(B); A(); s.inside(T, np.eye(3), (P[0], P[1], R[0] * k, R[1] * k), .35 * (1 - ss(u, .5, .7)), soft=1.5 if u < .56 else 5)
        if c.get('ring'): fx.ring(P, R[0], 1., b * s.spb, ss(u, .12, .42) * (1 - ss(u, .72, 1.)), R[1] / R[0])
    def c_wall(s, i, b, u, c):   # 镜头后退：圆是墙上的一个洞，绕着的东西各落进一个洞，再翻过去露出墙上原来的
        x = s.S[i + 1]; w, h = s.dim(x['id']); b0 = x['hole']; hc = ((b0[0] + b0[2]) / 2 * w, (b0[1] + b0[3]) / 2 * h); hr = ((b0[2] - b0[0]) / 2 * w, (b0[3] - b0[1]) / 2 * h); Pa, Ra = s.now_on(i, b); C1, z1 = s.cam(i + 1, b); z0 = Ra[0] / hr[0]; e = io(u, .02, .50, 2.1); Z = lmix(z0, z1, e); P = (mix(Pa[0], (hc[0] - C1[0]) * z1, e), mix(Pa[1], (hc[1] - C1[1]) * z1, e)); C = (hc[0] - P[0] / Z, hc[1] - P[1] / Z); s.shot(i + 1, b, (C, Z)); r = (hr[0] * Z, hr[1] * Z); n = len(x.get('holes', [])); fl = 1 - inn(u, .60, .72, 1.6)
        if fl > .03:
            g = r[0] / Ra[0]; ry = mix(Ra[1] * g, r[1], ss(u, .04, .26)); gy = ry / Ra[1]; ir = lmix(1700, 1, ss(u, 0, .12)); s._hold = True; T = grab(lambda: s.bare(i, b)); s.inside(T, np.array([[1 / g, 0, Pa[0] - P[0] / g], [0, 1 / gy / fl, Pa[1] - P[1] / gy / fl], [0, 0, 1.]]), (P[0], P[1], max(r[0], ir), max(ry * fl, ir)), .5 * ss(u, .1, .3))
        if s.S[i].get('orbit'):
            L = s.S[i]['orbit']['items']; O = s.orb(i, b); H = [((v[0] + v[2]) / 2 * w, (v[1] + v[3]) / 2 * h, (v[2] - v[0]) / 2 * w) for v in x.get('holes', [])]; J_ = s.slots(i, c, H, hc)
            for z, k, X, Y, R, rt in O:
                if k not in J_: continue
                j = J_[k]; q = H[j]; p = ((q[0] - C[0]) * Z, (q[1] - C[1]) * Z); v = io(u, .03 + .008 * j, .42 + .012 * j, 2); f = 1 - inn(u, .50 + .03 * j, .60 + .03 * j, 1.6); s.item(L[k], mix(X, p[0], v), mix(Y, p[1], v), lmix(R, q[2] * Z, v), rt * (1 - v), f, .3 * (1 - v))
    def bare(s, i, b): x = s.S[i]; o = x.pop('orbit', None); s.shot(i, b); x.update(orbit=o) if o else None
    def slots(s, i, c, H, hc):   # 每样东西落到离它最近的方位，不交叉
        if not hasattr(c, 'J'):
            A = sorted((math.atan2(o[3], o[2]), o[1]) for o in s.orb(i, c.t0 + .1 * c.n)); B = sorted((math.atan2(q[1] - hc[1], q[0] - hc[0]), j) for j, q in enumerate(H)); n = len(B); c.J = {}
            if n and A: m = min(len(A), n); best = min(range(n), key=lambda k: sum(abs((A[a][0] - B[(a + k) % n][0] + math.pi) % math.tau - math.pi) for a in range(m))); c.J = {A[a][1]: B[(a + best) % n][1] for a in range(m)}
        return c.J
    def same(s, i): a, b = s.S[i].get('front'), s.S[i + 1].get('front'); return a if a and b and a['id'] == b['id'] else None
    def c_twist(s, i, b, u, c):  # 拧成一团再拧开。两个镜头写同一个 front，主体就不动
        f = s.same(i); qa = lin(u, 0, .68) ** 2; qb = (1 - lin(u, .32, 1)) ** 2; x = ss(u, .34, .66); F = 'vec2 d=s-vec2(20.,60.); float r=length(d),a=atan(d.y,d.x); a+=g*q*(6.5*exp(-r/700.)+1.2); r*=1.-.45*q; vec3 c=vec3(0.); for(int i=0;i<16;i++){ float j=(float(i)-7.5)*.026*q; c+=@TA(vec2(20.,60.)+r*vec2(cos(a+j),sin(a+j))),0.).rgb; } o=vec4(c/16.,al);'
        if x < 1: shade('twl', F, TA=grab(lambda: s.shot(i, b, front=not f)), q=qa, g=1., al=1.)
        if x > 0: shade('twl', F, TA=grab(lambda: s.shot(i + 1, b, front=not f)), q=qb, g=-1., al=x)
        if f: s.s_front(f, b)
    def c_doors(s, i, b, u, c):  # 从中间拉开
        d = 760 * io(u, 0, 1, 2.6); s.pic(i + 1, b); T = grab(lambda: s.shot(i, b)); shade('dor', 'float g=sign(s.x); if(abs(s.x)<d) discard; o=vec4(@TA(vec2(s.x-g*d,s.y)),0.).rgb*(1.-.7*exp(-(abs(s.x)-d)/26.)*step(4.,d)),1.);', TA=T, d=d)
    def c_push(s, i, b, u, c): s._slide(i, b, io(u, 0, 1, 2.6), c)
    def _slide(s, i, b, e, c):
        a = math.radians(float(c.get('angle', 0))); v = (math.cos(a), math.sin(a)); L = abs(v[0]) * 1440 + abs(v[1]) * s.VH; T = grab(lambda: s.shot(i, b)); B = grab(lambda: s.pic(i + 1, b)); shade('sld', 'float x=dot(s,v)-L*(.5-e); o=vec4(x<0.?@TA(s+v*L*e),0.).rgb:@TB(s-v*L*(1.-e)),0.).rgb,1.); o.rgb+=(vec3(.93,.90,.84)-o.rgb)*step(abs(x),4.)*ln;', TA=T, TB=B, v=v, L=L, e=e, ln=float(c.type == 'push' and (e < .02 or e > .98)))
    def c_whip(s, i, b, u, c): s._slide(i, b, u ** 3 * 4 if u < .5 else 1 - (1 - u) ** 3 * 4, c)
    def c_birds(s, i, b, u, c):  # 地面一震，鸽子炸开；翅膀糊住镜头，或钻进一只鸟的身体里，就到了下一处
        t = b - c.t0; inside = c.get('style', 'wing') == 'inside'; k = math.exp(-t * 5.5) * math.cos(t * 24) * ss(t, 0, .13) if t > 0 and c.get('hit', True) and not inside else 0; q = c.get('from', [.5, .88]); pu = io(u, .45, .86, 1.25); X = mix(-1900, 2650, pu); A = grab(lambda: s.shot(i, b)); wing = not inside
        shade('stm2', 'vec2 q=s*(1.-.022*abs(k))+vec2(0.,30.*k); o=vec4(@TA(q),0.).rgb,1.);', TA=A, k=k)
        if wing and pu > 0: shade('wmx', 'o=vec4(@TB(s),0.).rgb,smoothstep(X+40.,X-40.,s.x+.34*s.y));', TB=grab(lambda: s.pic(i + 1, b)), X=X)
        if wing and pu < .6: fx.dust(((q[0] - .5) * 1440, (q[1] - .5) * s.VH), t * 1.0)
        if inside: fx.dark(.42 * ss(u, .25, .6))
        fx.flock(b * s.spb, lin(u, .02, 1.0), 30 if wing else 12, i * 7)
        if wing and 0 < pu < 1: fx.wing(X)
        if inside and u > .1: fx.bird_in(lambda: s.pic(i + 1, b), lin(u, .1, .97), b)
    def c_water(s, i, b, u, c):  # 水漫过镜头 → 水下 → 一个气泡胀大，变成下一张里的圆（太阳）
        t = b * s.spb; h = s.VH / 2; sk = bool(s.S[i + 1].get('sun')); C, R = s.on(i + 1, b, 'in') if not sk else (s.sunpos(i + 1, b)[:2]); R = R if sk else max(R); v = ss(u, .84, 1.) if sk else 0
        if u < .5:
            with within(W=sim((0, -330 * ss(u, 0, .34)), 1)): s.shot(i, b)
        fx.water(mix(h + 90, -h - 290, io(u, 0, .40, 2)), t)
        if u > .16:
            for k in range(30): g = .5 + rnd(k + 2) * 1.1; y = h + 140 - ((u - .10) * c.n * 620 * g + rnd(k) * 1500) % (s.VH + 380); fx.bub(((rnd(k + 20) - .5) * 1500 + 26 * math.sin(b * 3 + k), y - ss(u, .6, .95) * 300), 7 + 30 * rnd(k + 4) ** 3, .55 * (1 - ss(u, .82, .95)) * ss(u, .16, .25))
        if v > 0: fx.wash(lambda: s.pic(i + 1, b), v)
        if u > .20:
            q = out(u, .20, .84, 1.4); m = io(u, .20, .84, 2); p = (mix(120, C[0], m) + 18 * math.sin(b * 4) * (1 - ss(u, .6, .84)), mix(h + 90, C[1], q)); r = lmix(46, R, inn(u, .22, .84, 1.7)); kk = ss(u, .66, .84)
            if sk: fx.sun(p, r, kk)
            else:                 # 下一张没有太阳：气泡里直接是下一张，再从圆边铺开
                o = inn(u, .84, 1, 1.6); T = grab(lambda: s.pic(i + 1, b)); fx.sun(p, r, 0., 1 - ss(u, .45, .7)); s.inside(T, np.eye(3) if u > .84 else sim((p[0] - C[0] * r / R, p[1] - C[1] * r / R), r / R), (p[0], p[1], mix(r, 2400, o), mix(r, 2400, o)), .4 * (1 - o)) if u > .45 else None; fx.bub(p, mix(r, 2400, o), .8 * (1 - ss(u, .8, .9)))
    def c_sink(s, i, b, u, c):   # 前一张整片沉下去，后面的亮出来
        has = bool(s.S[i].get('sky')); s.pic(i + 1, b); y = inn(u, .08, 1, 1.8) * (s.VH + 160)
        if has: fx.wash(lambda: s.shot(i, b), 1 - ss(u, 0, .34), 'mixs')
        if has and s.S[i].get('sun'):
            with within(W=sim((0, y), 1)): s.s_sun(i, b, None, 1)
        with within(W=sim((0, y), 1)): s.shot(i, b, sky=not has) if not has else s.fore(i, b)
        if has and s.S[i].get('sun', {}).get('clouds'): s.clouds(i, b, y * .6)
    def fore(s, i, b): x = s.S[i]; p, A = s.img(x); layer(p, A @ J(*s.cam(i, b)), mask=s.aux(x['sky']), inv=True, ex=.92, tint=s.gain.get(i, (1, 1, 1)), edge=True)
    def c_passby(s, i, b, u, c): # 近处一个虚的东西扫过，边缘就是切口
        g = c.get('angle', 0); d = -1 if g == 180 else 1; w = float(c.get('width', .5)) * 1440; x = mix(720 + w * .75 + 40, -760 - w * .75, io(u, 0, 1, 1.8)) * d; L, R = ((lambda: s.shot(i, b)), (lambda: s.pic(i + 1, b))); L, R = (L, R) if d > 0 else (R, L)
        for D, q in ((L, (-9e4, x)), (R, (x, 9e4))):
            T = grab(D); shade('hlf', 'o=vec4(@TA(s),0.).rgb,step(a,s.x)*step(s.x,b));', TA=T, a=q[0], b=q[1])
        if c.get('id'):
            W, H = s.dim(c.get('id')); v = c.get('box', [0, 0, 1, 1]); z = max(w / ((v[2] - v[0]) * W), s.VH / ((v[3] - v[1]) * H))
            with within(clip=(x - w / 2, x + w / 2, -9e4, 9e4)): layer(s.path(c.get('id')), J(((v[0] + v[2]) / 2 * W - x / z, (v[1] + v[3]) / 2 * H), z), ex=.38, tint=(1.05, .88, .88), blur=14.)
        else: shade('pil', 'float q=(s.x-x)/w*2.; o=vec4(vec3(.030,.028,.030)*(1.2+q*.5+.6*ns(vec2(s.x*.03,2.))),step(abs(q),1.));', x=x, w=w)
        shade('ped', 'float a=smoothstep(30.,0.,abs(s.x-x+w))+smoothstep(30.,0.,abs(s.x-x-w)); o=vec4(.02,.008,.008,a*.85);', x=x, w=w / 2)
    def mpos(s, c, b):           # 月亮贴着下一张的圆外圈滚过去
        C, R = s.on(c.i + 1, max(b, c.T), 'in'); r = float(c.get('r', .115)) * 1440; a = mix(58, -86, io(b, c.t0, c.t1, 1.7)) + 7 * (1 - out(b, c.t0 - 2, c.t0 - .2)); d = inn(b, c.t1, c.t1 + 1.35, 1.7); g = math.radians(a); return (C[0] + (R[0] + r - 20) * math.sin(g) - 60 * d, C[1] - (R[1] + r - 20) * math.cos(g) + 900 * d), r, -(a - 58) * 2.6
    def c_moon(s, i, b, u, c):   # 滚到哪，灯亮到哪
        p, r, ro = s.mpos(c, b); X = mix(p[0] + 60, p[0] - 420, ss(u, .62, .98)); m = lambda: fx.moon(p, r, ro); A = grab(lambda: s.shot(i, b, mid=m)); j = i + 1
        def B(): s.shot(j, b, mid=m); C, R = s.on(j, b, 'in'); fx.lights(C, R[0], R[1], b * s.spb, 1., X) if s.S[j].get('lights') else None
        shade('rol', 'float q=X+(fbm(vec2(s.y*.004,t))-.5)*110.; float k=smoothstep(q-70.,q+70.,s.x); float e=exp(-pow((s.x-q)/90.,2.)); o=vec4(mix(@TA(s),0.).rgb,@TB(s),0.).rgb,k)+vec3(.55,.72,1.)*e*.045*g,1.);', TA=A, TB=grab(B), X=X, t=b * s.spb, g=ss(u, 0, .1) * (1 - ss(u, .9, 1.)))
    def c_scan(s, i, b, u, c):   # 一道光斜着扫过去（同一个地方的白天 / 晚上）
        e = mix(-1500, 1500, io(u, 0, 1, 1.3)); a = math.radians(float(c.get('angle', 0))); shade('swp', 'float x=dot(s,v)-.45*dot(s,vec2(-v.y,v.x))+(fbm(s*.0022)-.5)*500.; float k=smoothstep(e,e-650.,x*.9); float w=k*(1.-k)*4.; o=vec4(mix(@TA(s),0.).rgb,@TB(s),0.).rgb,k)*(1.+w*vec3(.30,.10,-.10)),1.);', TA=grab(lambda: s.shot(i, b)), TB=grab(lambda: s.pic(i + 1, b)), e=e, v=(math.cos(a), math.sin(a)))
    def c_shutter(s, i, b, u, c):
        (s.shot(i, b) if u < .38 else s.pic(i + 1, b)); f = math.hypot(720, s.VH / 2) * 1.2; R = lmix(f, 3, inn(u, 0, .34, 1.5)) if u < .34 else -3 if u < .42 else lmix(40, f, inn(u, .42, 1, 1.25)); fx.iris((0, 0), R, .4 + 1.1 * lin(u, 0, .34) - 1.1 * lin(u, .42, 1))
    def c_line(s, i, b, u, c):   # 线对线，从线上向两边展开
        def g(j, side): a = s.S[j].get(side) or s.S[j]['anchor']; w, h = s.dim(s.S[j]['id']); C, z = s.cam(j, b); q = (a['x'] * w, a['y'] * h); return q, ((q[0] - C[0]) * z, (q[1] - C[1]) * z), z, float(a.get('angle', 0))
        (qa, Pa, za, aa), (qb, Pb, zb, ab) = g(i, 'out'), g(i + 1, 'in'); e = ss(u); P = (mix(Pa[0], Pb[0], e), mix(Pa[1], Pb[1], e)); an = mix(aa, ab, e); x = 1 + .10 * math.sin(math.pi * u)
        def M(j, q, z, a): w, h = s.dim(s.S[j]['id']); n = max((P[0] + 720) / max(q[0], 1), (720 - P[0]) / max(w - q[0], 1), (P[1] + s.VH / 2) / max(q[1], 1), (s.VH / 2 - P[1]) / max(h - q[1], 1)); return J(q, max(z * x, min(n, z * 1.9))) @ sim(P, 1, an - a)
        s.shot(i, b, M=M(i, qa, za, aa)); T = grab(lambda: s.shot(i + 1, b, M=M(i + 1, qb, zb, ab))); t = math.radians(an); shade('lin', 'float d=abs((s.y-pt.y)*n.x-(s.x-pt.x)*n.y); o=vec4(@TB(s),0.).rgb,smoothstep(k+14.,k-14.,d));', TB=T, pt=P, n=(math.cos(t), math.sin(t)), k=ss(u, .08, 1.) ** 1.4 * s.VH * 1.15 - 20)
    # ── 星星：从夜里弹出来，落到沙滩上 ──
    def sky_stars(s, c, b):
        if not c.get('stars'): return
        t0, f0 = c.t0 - 1.9, c.t0 + .62 * c.n; ST = [(-60, -.39, 215), (-560, -.42, 95), (330, -.42, 120), (600, -.44, 75), (-600, -.26, 120), (500, -.29, 135), (-480, -.11, 80), (610, -.10, 95), (-630, .02, 110), (480, .03, 80)]; F = {0: (256, -.40), 4: (-586, -.20), 5: (590, .22)}
        for i, (x, y, z) in enumerate(ST):
            a = t0 + (0 if i == 0 else .15 + rnd(i + 31) * .95); k = back(b, a, a + .5, 2.4); y *= s.VH
            if k <= 0: continue
            r = (rnd(i) - .5) * 40 + 8 * math.sin(b * 2 + i * 2); f1 = f0 + .09 * (i % 7); q = lin(b, f1, f1 + 1.05); f = q ** 1.7; bl = 0
            if i in F: x, y = mix(x, F[i][0], f), mix(y, F[i][1] * s.VH, f) - math.sin(f * math.pi) * 160; z = mix(z, 75, f); r += f * 300; k *= 1 - ss(b, f1 + 1.05, f1 + 1.4); bl = math.exp(-((b - f1 - 1.08) / .13) ** 2)
            else: y += 1900 * f * (1 if i % 2 else 1.15); r += f * 200; k *= 1 - ss(q, .8, 1.)
            fx.star((x, y + 6 * math.sin(b * 2 + i) * (1 - q)), z * k, r, 1., .22 * min(1, k) + .8 * bl)
    # ── 一帧 ──
    HOT = dict(whip=34, push=34, twist=22, birds=26, vortex=20, tunnel=14, wall=16, lens=14, circle=14, water=12, sink=18, passby=24, shutter=16, doors=16, moon=12, scan=6, line=8, cut=1)
    def frame(s, f, q=1.):
        b = (f + .5) / s.fps / s.spb; s.now = b; c = [k for k in s.C if k.n and k.t0 <= b < k.t1]; n = max([k.my['blur'] if k.my else s.HOT[k.type] for k in c] or [5]); sub = float(s.P.get('look', 1)); return gl.frame(s.scene, b, .55 / s.fps / s.spb, max(1, round(n * q)), look=sub, vg=.42 * sub, fx=mix(1, .98, sub))
