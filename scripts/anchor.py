#!/usr/bin/env python3
"""第 2 步：量准一张图里的圆或线，并画出来核对。坐标都是 0–1 的比例：横的除以图宽，竖的除以图高。
看网格：  python anchor.py work 003
核对圆：  python anchor.py work 003 --circle 左 上 右 下 --snap    （圆 / 椭圆的外框；--snap 自动贴到附近的圆边）
核对线：  python anchor.py work 003 --line 0.5 0.62 --angle -2
视频加 --at 秒数，看那一秒的画面"""
import sys; sys.dont_write_bytecode = True
import argparse, itertools, json, os
import cv2, numpy as np
from common import *

def snap(a, box):
    """把椭圆外框的四条边各自在 ±8% 以内微调，贴到最清楚的那圈边上。返回新外框和提升倍数"""
    h, w = a.shape[:2]; k = 700 / w; g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (0, 0), 1.6).astype('f4'); H, W = g.shape
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1); t = np.linspace(0, 2 * np.pi, 180, endpoint=False); c, s = np.cos(t), np.sin(t); b0 = np.array(box, 'f8') * [W, H, W, H]; size = np.array([b0[2] - b0[0], b0[3] - b0[1]] * 2)
    def score(b):
        rx, ry = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2; X, Y = b[0] + rx + rx * c, b[1] + ry + ry * s; ok = (X >= 1) & (Y >= 1) & (X < W - 2) & (Y < H - 2)
        if ok.sum() < 60: return 0.
        nx, ny = c[ok] / rx, s[ok] / ry; n = np.hypot(nx, ny); xi, yi = X[ok].astype(int), Y[ok].astype(int); return float(np.minimum(np.abs(gx[yi, xi] * nx + gy[yi, xi] * ny) / n, 160).mean() * (1 - 1.2 * np.abs((b - b0) / size).mean()))
    best, v = b0.copy(), score(b0); s0 = max(v, 1e-6)
    for st in (.02, .008, .003):
        c0 = best.copy()
        for d in itertools.product((-2, -1, 0, 1, 2), repeat=4):
            q = c0 + np.array(d) * st * size
            if np.abs((q - b0) / size).max() <= .08 and (z := score(q)) > v: best, v = q, z
    return [round(float(x), 3) for x in best / [W, H, W, H]], v / s0

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('work'); ap.add_argument('id'); ap.add_argument('--circle', nargs=4, type=float, metavar=('左', '上', '右', '下')); ap.add_argument('--snap', action='store_true')
    ap.add_argument('--line', nargs=2, type=float, metavar=('X', 'Y')); ap.add_argument('--angle', type=float, default=0); ap.add_argument('--at', type=float); a = ap.parse_args()
    M = load(a.work); m = M.get(a.id) or die(f'没有编号 {a.id}'); p = os.path.join(a.work, 'media', a.id + '.jpg')
    if a.at is not None and m['kind'] == 'video': need_ffmpeg(); p = os.path.join(a.work, 'at.jpg'); run('ffmpeg', '-v', 'error', '-y', '-ss', a.at, '-i', m['src'], '-frames:v', 1, '-q:v', 2, p)
    im = imread(p)
    if a.circle:
        g = 1.
        if a.circle[2] <= a.circle[0] or a.circle[3] <= a.circle[1]: die('外框顺序是 左 上 右 下')
        c0 = a.circle
        if a.snap: a.circle, g = snap(im, a.circle)
        print(json.dumps(dict(type='circle', box=a.circle)), f'边缘强度 ×{g:.2f}' if a.snap else '')
        if a.snap and (mv := [f'{n} {(q - p) * 100:+.1f}%' for n, p, q in zip('左上右下', c0, a.circle) if abs(q - p) > .02]): print('这几条边挪得多，很可能贴到了旁边的东西上，看图确认，不对就去掉 --snap：' + '，'.join(mv))
    z = 1000 / max(im.shape[:2]); o = cv2.resize(im, None, fx=z, fy=z, interpolation=cv2.INTER_AREA); h, w = o.shape[:2]
    for i in range(1, 10):
        cv2.line(o, (w * i // 10, 0), (w * i // 10, h), (255, 255, 255), 1); cv2.line(o, (0, h * i // 10), (w, h * i // 10), (255, 255, 255), 1)
        for q in ((w * i // 10 + 3, 16), (3, h * i // 10 - 4)): cv2.putText(o, f'.{i}', q, 0, .5, (0, 0, 0), 3, cv2.LINE_AA); cv2.putText(o, f'.{i}', q, 0, .5, (80, 230, 255), 1, cv2.LINE_AA)
    if a.circle: l, t, r, b = np.array(a.circle) * [w, h, w, h]; c = (round((l + r) / 2), round((t + b) / 2)); cv2.ellipse(o, c, (round((r - l) / 2), round((b - t) / 2)), 0, 0, 360, (60, 60, 255), 3, cv2.LINE_AA); cv2.drawMarker(o, c, (60, 60, 255), 0, 24, 3)
    if a.line: x, y = a.line[0] * w, a.line[1] * h; d = np.tan(np.radians(a.angle)); cv2.line(o, (0, round(y - x * d)), (w, round(y + (w - x) * d)), (60, 60, 255), 3, cv2.LINE_AA)
    q = os.path.join(a.work, f'anchor_{a.id}.jpg'); imwrite(q, o); print(q)
if __name__ == '__main__': main()
