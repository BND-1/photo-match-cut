#!/usr/bin/env python3
"""声音。单独运行可以测一首歌的速度：python sound.py 音乐文件"""
import subprocess, sys, wave
from types import SimpleNamespace
import numpy as np
SR = 44100
def read(p, sr=SR, ch=2): return np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', str(ch), '-ar', str(sr), '-f', 'f32le', '-'], capture_output=True, check=True).stdout, 'f4').reshape(-1, ch).astype('f8')
def tempo(p):
    """返回 (bpm, 第一拍在第几秒)。靠鼓点的强弱算，慢歌可能差一倍"""
    x = read(p, 11025, 1)[:11025 * 90, 0]; h = 128; n = (len(x) - 1024) // h
    if n < 400: raise SystemExit('音乐太短，测不了')
    S = np.log1p(30 * np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, 1024)[::h][:n] * np.hanning(1024), axis=1))); o = np.maximum(np.diff(S, axis=0), 0).sum(1); o = np.maximum(o - np.convolve(o, np.ones(60) / 60, 'same'), 0); fr = 11025 / h; t = np.arange(len(o)) / fr
    F = lambda b: abs((o * np.exp(-2j * np.pi * b / 60 * t)).sum()); B = np.arange(70, 180, .1)
    b = B[np.argmax([(F(b) + F(2 * b)) * np.exp(-.5 * (np.log2(b / 122) / .75) ** 2) for b in B])]      # 一起看半拍，免得被切分节奏带偏
    p = 60 / b; g = np.arange(0, p, .005); hit = [np.interp(np.arange(x, t[-1], p), t, np.convolve(o, np.hanning(9), 'same')).mean() for x in g]
    return round(float(b), 1), round(float((g[int(np.argmax(hit))] + 512 / 11025) % p), 3)
def band(n, lo, hi, rng):
    f = np.fft.rfft(rng.standard_normal((n, 2)), axis=0); q = np.fft.rfftfreq(n, 1 / SR)[:, None]; f *= 1 / np.sqrt(1 + (lo / np.maximum(q, 1)) ** 4) / np.sqrt(1 + (q / hi) ** 4); y = np.fft.irfft(f, n, axis=0); return y / (np.abs(y).max() + 1e-9)
def low(x, hz, k=3): f = np.fft.rfft(x, axis=0); q = np.fft.rfftfreq(len(x), 1 / SR)[:, None]; return np.fft.irfft(f / np.sqrt(1 + (q / hz) ** (2 * k)), len(x), axis=0)
def tone(fs, d): t = np.arange(int(d * SR)) / SR; return (sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k) for f, a, k in fs) * np.minimum(1, t * 400))[:, None] * [1., 1.]
def thud(d=.4, f=48, k=11): t = np.arange(int(d * SR)) / SR; return (np.sin(2 * np.pi * (f * t + 5 * (1 - np.exp(-t * 28)))) * np.exp(-t * k) * np.minimum(1, t * 900))[:, None] * [1., 1.]
def build(out, F, music, start, sfx):
    N = int(F.N / F.fps * SR) + SR // 10; X = np.zeros((N, 2)); D = np.zeros((N, 2)); rng = np.random.default_rng(7); sp = F.spb; tb = np.arange(N) / SR / sp; wet = np.zeros(N); duck = np.ones(N); pan = lambda x, p: x * [min(1, 1 - p), min(1, 1 + p)]
    def add(x, b, g, dry=False):   # b 用拍；dry 的声音不跟着闷进水里
        i = int(b * sp * SR); j = max(i, 0); x = x[j - i:][:max(0, N - j)]
        if len(x): (D if dry else X)[j:j + len(x)] += x * g
    def air(a, b, g, lo=200, hi=7000, p=(0, 0), k=2.2): n = max(int((b - a) * sp * SR), 200); u = np.linspace(0, 1, n)[:, None]; e = np.where(u < .82, (u / .82) ** k, ((1 - u) / .18) ** 1.5); q = p[0] + (p[1] - p[0]) * u; add(band(n, lo, hi, rng) * e * np.hstack([np.minimum(1, 1 - q), np.minimum(1, 1 + q)]), a, g)
    def hit(b, g=.42): add(thud(), b, g); add(band(int(.10 * SR), 900, 9000, rng) * np.exp(-np.linspace(0, 7, int(.10 * SR)))[:, None], b, g * .30)
    def tick(b, g=.16, f=1900, p=0.): add(pan(tone([(f, 1, 60), (f * 2.4, .5, 90)], .12), p), b, g)
    def dip(b, q=.5): nonlocal duck; duck = np.minimum(duck, np.interp(tb, [b - .5, b - .25, b - .03, b], [1, q, q, 1]))
    m = np.zeros((N, 2))
    if music: v = read(music)[int(start * SR):][:N]; m[:len(v)] = v * .16 / (np.sqrt((v ** 2).mean()) + 1e-9)
    if sfx:
        import kit; box = SimpleNamespace(add=add, air=air, hit=hit, tick=tick, dip=dip, tone=tone, thud=thud, pan=pan, band=lambda sec, lo, hi: band(int(sec * SR), lo, hi, rng), rng=rng, SR=SR)
        for g in kit.SOUNDS: g(F, box)
        for i, x in enumerate(F.S):
            T = float(F.T[i])
            if x.get('wave') is not None: n = int(3 * sp * SR); u = np.linspace(0, 1, n)[:, None]; add(band(n, 120, 6500, rng) * np.where(u < .4, (u / .4) ** 1.5, ((1 - u) / .6) ** 1.7), T + x['wave'], .22); [tick(T + x['wave'] + 1 + 2 * rng.random(), .03 + .03 * rng.random(), 2100 + 2600 * rng.random(), rng.uniform(-.6, .6)) for _ in range(26)]
            for k in range(len(x.get('orbit', {}).get('items', []))): O = x['orbit']; b = T + O.get('at', .5) + k * O.get('every', .4); add(pan(tone([(300 + 30 * k, 1, 22), (820 + 60 * k, .5, 40)], .25), .5 - k * .14), b + .1, .15)
            for q in x.get('swap', []): air(T + q['at'] - .15, T + q['at'] + .9, .22, 700, 9000, k=.6)
            for q in x.get('panels', [])[1:]: b = T + q.get('at', 0); air(b - .2, b + .4, .22, 400, 9000, (.8, -.3)); tick(b + .15, .22, 900)
            for q in x.get('photos', []): b = T + q['at'] + (.6 + q.get('hold', 2.2) + .6 if q.get('hero') else 0); tick(b, .30, 420); hit(b, .22)
            if x.get('clock'): a = F.C[i - 1].t0 if i else T; [tick(a + .3 + 1.6 * (k / 16) ** .72, .09 + .01 * k, 2600) for k in range(16)]
        for c in F.C:
            a, z, d, t = c.t0, c.t1, c.n, c.get('sound', c.my['sound'] if c.my else c.type)
            if t == 'cut': hit(c.T, .30); continue
            at = lambda u: a + u * d
            if t is None or t is False: continue
            if callable(t): t(box, at); continue
            if t in ('tunnel', 'lens', 'circle', 'vortex'):
                air(at(.25), at(.86 if t != 'circle' else .55), .30, 180, 7800); hit(at(.84 if t != 'circle' else .50), .50); dip(at(.84 if t != 'circle' else .50), .55)
                if c.get('ring'): add(tone([(880, 1, 2.2), (1318, .6, 2.6), (2637, .3, 4)], 1.2), at(.45), .06)
                if t == 'lens': tick(at(.05), .20, 700); hit(at(.36), .26)
            elif t == 'wall':
                air(at(.05), at(.40), .20, 200, 6000, k=1.2)
                for j in range(len(F.S[c.i + 1].get('holes', []))): add(thud(.18, 120, 26), at(.42 + .012 * j), .14); tick(at(.55 + .03 * j), .18, 1300 + 90 * j, -.6 + .17 * j)
            elif t == 'water':
                w = np.interp(tb, [at(.16), at(.27), at(.80), at(.86)], [0, 1, 1, 0]); wet = np.maximum(wet, w); air(at(0), at(.24), .30, 120, 4500); add(band(int(1.0 * SR), 60, 900, rng) * np.exp(-np.linspace(0, 6, int(SR)))[:, None], at(.21), .34); hit(at(.21), .45); rise = np.arange(int(.5 * d * sp * SR)) / SR; air(at(.55), at(.85), .30, 150, 7500); hit(at(.85), .40)
                for k in range(18): f = 480 + 900 * rng.random(); s_ = np.arange(int(.09 * SR)) / SR; add(pan((np.sin(2 * np.pi * (f * s_ + f * 3.2 * s_ * s_)) * np.exp(-s_ * 32) * np.minimum(1, s_ * 500))[:, None] * [1., 1.], rng.uniform(-.7, .7)), at(.22 + .58 * (k / 18) ** .9), .13, True)
            elif t == 'moon':
                n = int(d * sp * SR); u = np.linspace(0, 1, n)[:, None]; q = -.8 * np.cos(np.pi * u) * -1; add(band(n, 50, 300, rng) * np.sin(np.pi * u) * np.hstack([np.minimum(1, 1 + q), np.minimum(1, 1 - q)]), a, .30)
                for k in range(16): add(pan(tone([(1760 * 2 ** ([0, 2, 4, 7, 9][k % 5] / 12 + k // 5 * .33), 1, 16), (3520, .2, 40)], .3), .7 - .09 * k), at(.10 + .85 * k / 16), .045)
            elif t == 'birds':
                if c.get('hit', True) and c.get('style') != 'inside': hit(a, .55)
                for k in range(26): b = at(.03 + .8 * rng.random() ** 1.3); add(pan(band(int(.05 * SR), 300, 3800, rng) * np.hanning(int(.05 * SR))[:, None], rng.uniform(-.8, .8)), b, .20 * rng.uniform(.5, 1))
                air(at(.40), at(.78), .30, 250, 7000, (-.9, .9))
            elif t in ('whip', 'push', 'passby', 'scan'): air(a, at(.85), .34 if t != 'scan' else .18, 250, 8000, (.8, -.8)); hit(at(.62), .22) if t != 'scan' else None
            elif t == 'twist': air(a, at(.55), .28, 250, 7000, (-.8, .8)); air(at(.35), z, .26, 400, 8000, (.8, -.8)); hit(z, .30)
            elif t == 'doors': air(a, z, .24, 150, 4000); add(thud(.3, 90, 16), a, .25); add(thud(.3, 80, 18), z, .22)
            elif t == 'shutter': tick(at(.34), .40, 1500); tick(at(.44), .32, 1100)
            else: air(a, at(.8), .24, 180, 6000); hit(at(.8), .24)
            if c.get('stars'): [add(tone([(1174 * 2 ** (k * 2 / 12), 1, 9), (2348 * 2 ** (k * 2 / 12), .35, 14)], .45), a - 1.9 + .13 * k, .045) for k in range(8)]
    w = wet[:, None]; y = m * duck[:, None] + X
    if wet.any(): l = low(y, 330) * 1.7 + low(y, 900, 2) * .16; wob = 1 + .10 * np.sin(2 * np.pi * 3.1 * tb * sp)[:, None]; y = y * np.cos(w * np.pi / 2) + l * wob * np.sin(w * np.pi / 2)
    y += D
    if music: fi = np.linspace(1, 0, min(int(.35 * SR), N)) ** 1.3; e = int(F.N / F.fps * SR); y[e - len(fi):e] *= fi[:, None]; y[e:] = 0
    y = np.tanh(y * 1.45); y *= .80 / (np.abs(y).max() + 1e-9)
    with wave.open(out, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((y * 32767).astype('<i2').tobytes())
if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    b, t = tempo(sys.argv[1]); print(f'"bpm": {b}, "music_start": {t}   （慢歌可能差一倍，听着不对就乘 2 或除 2）')
