#!/usr/bin/env python3
"""第 1 步：把素材文件夹整理成带编号的联系表。原始文件只读不改。
用法：python scan.py <素材文件夹> -o <工作目录>"""
import sys; sys.dont_write_bytecode = True
import argparse, json, os
import cv2, numpy as np
from PIL import Image, ImageOps
from common import *
try:
    import pillow_heif; pillow_heif.register_heif_opener()
except ImportError: pass

def dhash(a):
    g = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    return (g[:, 1:] > g[:, :-1]).ravel()

def circles(a):
    """粗找圆，返回外框 [左,上,右,下]。只当提示，以看图为准"""
    k = 480 / max(a.shape[:2]); g = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (5, 5), 0)
    h, w = g.shape; c = cv2.HoughCircles(g, cv2.HOUGH_GRADIENT_ALT, 1.5, 40, param1=200, param2=.80, minRadius=int(.08 * min(h, w)), maxRadius=int(.6 * min(h, w)))
    return [] if c is None else [[round(float(v), 3) for v in ((x - r) / w, (y - r) / h, (x + r) / w, (y + r) / h)] for x, y, r in c.reshape(-1, c.shape[-1])[:3, :3]]

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument('src'); ap.add_argument('-o', '--out', default='work'); ap.add_argument('--max-side', type=int, default=2600); a = ap.parse_args()
    need_ffmpeg(); src = os.path.abspath(a.src); out = os.path.abspath(a.out)
    if not os.path.isdir(src): die(f'没有这个文件夹：{src}')
    files = sorted(os.path.join(d, f) for d, ds, fs in os.walk(src) if not os.path.join(d, '').startswith(os.path.join(out, '')) for f in fs if not f.startswith('.') and os.path.splitext(f)[1].lower() in IMG | VID)
    if not files: die('文件夹里没有照片或视频')
    os.makedirs(os.path.join(out, 'media'), exist_ok=True); M, H, bad = [], [], []
    for f in files:
        i = f'{len(M) + 1:03d}'; p = os.path.join(out, 'media', i + '.jpg'); m = dict(id=i, file=os.path.relpath(f, src), src=f)
        try:
            if os.path.splitext(f)[1].lower() in VID:
                d = float(run('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f)); m.update(kind='video', seconds=round(d, 2))
                run('ffmpeg', '-v', 'error', '-y', '-ss', d / 2, '-i', f, '-frames:v', 1, '-q:v', 2, p)
            else:
                m['kind'] = 'photo'; im = ImageOps.exif_transpose(Image.open(f)).convert('RGB'); im.thumbnail((a.max_side,) * 2, Image.LANCZOS); im.save(p, quality=94)
            im = imread(p)
        except Exception as e: bad.append((f, str(e)[:80])); continue
        h = dhash(im); m.update(w=im.shape[1], h=im.shape[0], circles=circles(im))
        same = [x['id'] for x, y in zip(M, H) if (h != y).sum() <= 6]
        if same: m['similar_to'] = same[0]
        M.append(m); H.append(h)
    if not M: die('一个能读的文件都没有')
    json.dump(M, open(os.path.join(out, 'media.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    C, R, S = 5, 4, 300; n = 0
    for k in range(0, len(M), C * R):
        g = M[k:k + C * R]; o = np.full((-(-len(g) // C) * (S + 34), C * S, 3), 24, 'u1')
        for j, m in enumerate(g):
            t = imread(os.path.join(out, 'media', m['id'] + '.jpg')); z = (S - 8) / max(t.shape[:2]); t = cv2.resize(t, None, fx=z, fy=z, interpolation=cv2.INTER_AREA); y, x = j // C * (S + 34), j % C * S
            o[y + 34:y + 34 + t.shape[0], x + 4:x + 4 + t.shape[1]] = t
            cv2.putText(o, m['id'] + (f" video {m['seconds']}s" if m['kind'] == 'video' else '') + (f" ~{m['similar_to']}" if 'similar_to' in m else ''), (x + 6, y + 25), cv2.FONT_HERSHEY_SIMPLEX, .72, (80, 230, 255), 2, cv2.LINE_AA)
        n += 1; imwrite(os.path.join(out, f'sheet_{n:02d}.jpg'), o)
    print(f'{len(M)} 个素材（{sum(m["kind"] == "video" for m in M)} 段视频），联系表 {n} 张：{out}/sheet_*.jpg')
    for f, e in bad: print('读不了，已跳过：', f, e)
if __name__ == '__main__': main()
