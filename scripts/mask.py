#!/usr/bin/env python3
"""抠图。结果放在 work/m/，每次都打开它报的预览图看一眼。
天空：      python mask.py work 012 sky                              → plan 里写 "sky": "m/012_sky_m.png"
主体：      python mask.py work 030 cut --box 左 上 右 下  [in:.4,.5 out:.8,.9 …]             → "front": {"id":"030","mask":"m/030_cut_m.png"}
            多抠了就在那里点 out:x,y，少抠了点 in:x,y，可以点很多个；尾巴、腿这类细处写 in:x,y,.006 点小一点
不圆的洞：  python mask.py work 007 poly .2,.1 .8,.1 .8,.6 .2,.6      → "mask": "m/007_poly_m.png"（舷窗、门）
擦掉东西：  python mask.py work 009 erase --box 左 上 右 下           → 生成新素材编号（比如擦掉钟的指针），原图不动"""
import sys; sys.dont_write_bytecode = True
import argparse, json, os
import cv2, numpy as np
from common import *
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('work'); ap.add_argument('id'); ap.add_argument('how', choices=['sky', 'cut', 'poly', 'erase']); ap.add_argument('pts', nargs='*'); ap.add_argument('--box', type=float, nargs=4); a = ap.parse_args()
    M = load(a.work); a.id in M or die(f'没有编号 {a.id}'); im = imread(os.path.join(a.work, 'media', a.id + '.jpg')); H, W = im.shape[:2]; d = os.path.join(a.work, 'm'); os.makedirs(d, exist_ok=True); k = 900 / max(H, W); s = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); h, w = s.shape[:2]
    if a.how == 'poly':
        if len(a.pts) < 3: die('至少要三个点，写成 x,y')
        m = np.zeros((H, W), 'u1'); cv2.fillPoly(m, [np.array([[float(v) * n for v, n in zip(p.split(','), (W, H))] for p in a.pts], 'i4')], 255, cv2.LINE_AA)
    elif a.how == 'erase':
        a.box or a.pts or die('要写 --box 或几个点'); m = np.zeros((h, w), 'u1')
        if a.pts: cv2.fillPoly(m, [np.array([[float(v) * n for v, n in zip(p.split(','), (w, h))] for p in a.pts], 'i4')], 255)
        else: b = a.box; m[int(b[1] * h):int(b[3] * h), int(b[0] * w):int(b[2] * w)] = 255
        f = cv2.resize(cv2.inpaint(s, m, 5, cv2.INPAINT_TELEA), (W, H), interpolation=cv2.INTER_CUBIC); q = cv2.GaussianBlur(cv2.resize(m, (W, H)), (0, 0), 3)[..., None] / 255.; o = (im * (1 - q) + f * q).astype('u1'); i = f'{len(M) + 1:03d}'; imwrite(os.path.join(a.work, 'media', i + '.jpg'), o, 95); L = list(M.values()) + [dict(M[a.id], id=i, file=M[a.id]['file'] + '（擦过）', kind='photo')]; json.dump(L, open(os.path.join(a.work, 'media.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print(f'新素材编号 {i}：{a.work}/media/{i}.jpg'); return
    else:
        g = np.full((h, w), cv2.GC_PR_BGD, 'u1'); hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV); gr = cv2.GaussianBlur(cv2.cvtColor(s, 6), (0, 0), 1.2); ed = np.hypot(cv2.Sobel(gr, 5, 1, 0), cv2.Sobel(gr, 5, 0, 1))
        if a.how == 'sky':        # 从上沿往下漫，碰到边就停，再细修
            o = np.zeros((h + 2, w + 2), 'u1'); o[1:-1, 1:-1] = cv2.dilate((ed > 60).astype('u1'), np.ones((3, 3)))
            for x in range(2, w, 12):
                if not o[2, x + 1]: cv2.floodFill(s.copy(), o, (x, 1), 0, (6,) * 3, (6,) * 3, cv2.FLOODFILL_MASK_ONLY | (255 << 8) | 4)
            f = o[1:-1, 1:-1] == 255
            if f.mean() < .02: die('从上沿找不到天空')
            f = cv2.morphologyEx(f.astype('u1'), cv2.MORPH_CLOSE, np.ones((7, 7))) > 0; g[:] = cv2.GC_PR_BGD; g[f] = cv2.GC_PR_FGD; g[cv2.erode(f.astype('u1'), np.ones((9, 9))) > 0] = cv2.GC_FGD; g[int(np.nonzero(f.any(1))[0].max() + .04 * h):] = cv2.GC_BGD
        else: a.box or die('cut 要写 --box'); b = a.box; g[:] = cv2.GC_BGD; x0, y0, x1, y1 = int(b[0] * w), int(b[1] * h), int(b[2] * w), int(b[3] * h); g[max(y0, 0):y1, max(x0, 0):x1] = cv2.GC_PR_FGD
        for p in a.pts:
            if a.how == 'poly' or ':' not in p: continue
            t, q = p.split(':'); q = [float(v) for v in q.split(',')]; cv2.circle(g, (int(q[0] * w), int(q[1] * h)), max(1, int((q[2] if len(q) > 2 else .022) * max(h, w))), cv2.GC_FGD if t == 'in' else cv2.GC_BGD, -1)
        cv2.grabCut(s, g, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK); m = ((g == 1) | (g == 3)).astype('u1') * 255
        if a.how == 'cut':        # 只留最大的一块，填洞
            n, l, st, _ = cv2.connectedComponentsWithStats(m); m = (l == 1 + st[1:, 4].argmax()).astype('u1') * 255 if n > 1 else m; m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9)))
        m = cv2.GaussianBlur(cv2.resize(m, (W, H), interpolation=cv2.INTER_CUBIC), (0, 0), max(1, .8 / k))
    p = os.path.join(d, f'{a.id}_{a.how}_m.png'); cv2.imencode('.png', m)[1].tofile(p); q = cv2.resize(m, (w, h))[..., None] / 255.; v = os.path.join(d, f'{a.id}_{a.how}_看.jpg'); imwrite(v, (s * (.35 + .65 * q) + np.array([190, 40, 200]) * .35 * (1 - q)).clip(0, 255).astype('u1')); print(f'{p}\n预览：{v}（亮的是选中的，紫的是没选中的）')
if __name__ == '__main__': main()
