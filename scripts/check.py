#!/usr/bin/env python3
"""第 5 步：检查成片。python check.py work plan.json 成片.mp4"""
import sys; sys.dont_write_bytecode = True
import json, os, sys
import cv2, numpy as np
from common import *
def main():
    if len(sys.argv) != 4: raise SystemExit(__doc__)
    work, plan, vid = sys.argv[1:]; need_ffmpeg(); P = json.load(open(plan, encoding='utf-8')); w, h = 180, 240
    x = np.frombuffer(run('ffmpeg', '-v', 'error', '-i', vid, '-vf', f'scale={w}:{h}', '-pix_fmt', 'bgr24', '-f', 'rawvideo', '-'), 'u1').reshape(-1, h, w, 3); fps = P.get('fps', 60); spb = 60 / float(P.get('bpm') or 120)
    T = np.cumsum([float(s['beats']) for s in P['shots']]); want = int(round(T[-1] * spb * fps)); d = np.abs(np.diff(x.astype('i2'), axis=0)).mean((1, 2, 3)); ok = True
    print(f'帧数 {len(x)}，应有 {want}'); ok &= abs(len(x) - want) <= 2
    hard = [T[i] * spb for i, c in enumerate(P['cuts']) if c['type'] == 'cut']
    for k in range(2, len(d) - 2):
        near = np.median(np.r_[d[max(0, k - 4):k], d[k + 1:k + 5]]); t = (k + 1) / fps
        if d[k] > 14 and d[k] > near * 4 and not any(abs(t - q) < 1.5 / fps for q in hard): print(f'  {t:.2f} 秒画面突然跳了一下，去看看'); ok = False
    dup = int((d < .02).sum()); print(f'完全静止的帧 {dup} 个' + ('，偏多，检查视频素材是不是不够长' if dup > len(x) * .05 else ''))
    lum = x.mean((1, 2, 3)); ok &= bool((lum > 8).all()); print('有黑帧' if (lum <= 8).any() else '没有黑帧')
    v = run('ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=codec_name', '-of', 'csv=p=0', vid).decode().strip(); print('有声音' if v else '没有声音'); ok &= bool(v)
    g = x[np.linspace(0, len(x) - 1, 40).astype(int)]; o = np.vstack([np.hstack(g[k:k + 8]) for k in range(0, 40, 8)]); p = os.path.join(work, 'final_sheet.jpg'); imwrite(p, o); print('联系表：' + p); print('通过（只查了技术问题，形状对没对齐要自己看静帧）' if ok else '有问题，见上'); sys.exit(0 if ok else 1)
if __name__ == '__main__': main()
