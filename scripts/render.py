#!/usr/bin/env python3
"""第 4、5 步：按 plan.json 渲染。
先看转场静帧：python render.py work plan.json --stills            （--only 3 5 只出第 3、5 个转场）
看某几拍：    python render.py work plan.json --at 3.5 12 20.25
再出成片：    python render.py work plan.json -o 成片.mp4           （--draft 出半尺寸小样）"""
import sys; sys.dont_write_bytecode = True
import argparse, json, os, subprocess
import cv2, numpy as np
from common import *
import sound
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('work'); ap.add_argument('plan'); ap.add_argument('-o', '--out', default='out.mp4'); ap.add_argument('--stills', action='store_true'); ap.add_argument('--only', type=int, nargs='+'); ap.add_argument('--at', type=float, nargs='+'); ap.add_argument('--draft', action='store_true'); a = ap.parse_args(); need_ffmpeg()
    P = json.load(open(a.plan, encoding='utf-8')); base = os.path.dirname(os.path.abspath(a.plan)); mu = P.get('music'); mu = os.path.join(base, mu) if mu else None
    if mu and not os.path.exists(mu): die(f'找不到音乐 {mu}')
    if mu and not P.get('bpm'): die('用了音乐就要写 bpm，先运行 sound.py 音乐文件 测一下')
    P['_base'] = base
    from film import Film
    import kit
    if P.get('fx'): kit.open_fx(os.path.join(base, P['fx']))
    still = a.stills or a.at; F = Film(a.work, P, .5 if a.draft or still else 1.)
    for w in F.warn: print('注意：' + w)
    pic = lambda b: F.frame(min(max(int(b * F.spb * F.fps), 0), F.N - 1), .6)[..., ::-1]
    if a.at:
        for b in a.at: p = os.path.join(a.work, f'at_{b:g}.jpg'); imwrite(p, pic(b)); print(p)
        return
    if a.stills:
        rows = []
        for i, c in enumerate(F.C):
            if a.only and i + 1 not in a.only: continue
            n = c.n or .5; r = []
            for u in (-.10, .10, .25, .40, .50, .62, .75, .88, 1.06):
                b = c.t0 + u * n; im = cv2.resize(pic(b), (210, int(210 * F.H / F.W)), interpolation=cv2.INTER_AREA); im = np.vstack([np.full((22, im.shape[1], 3), 24, 'u1'), im]); cv2.putText(im, f'{i + 1} {c.type if c.type.isascii() else "my fx"} {u:.2f}', (5, 16), 0, .48, (80, 230, 255), 1, cv2.LINE_AA); r.append(im)
            rows.append(np.hstack(r))
        rows or die('--only 的编号不对')
        for k in range(0, len(rows), 4): p = os.path.join(a.work, f'cuts_{"only_" if a.only else ""}{k // 4 + 1:02d}.jpg'); imwrite(p, np.vstack(rows[k:k + 4])); print(p)
        return
    wav = os.path.join(a.work, 'mix.wav'); sound.build(wav, F, mu, float(P.get('music_start', 0)), P.get('sfx', True))
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{F.W}x{F.H}', '-r', str(F.fps), '-i', '-', '-i', wav, '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-threads', '4', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '256k', '-frames:v', str(F.N), '-t', f'{F.N / F.fps:.4f}', '-movflags', '+faststart', a.out], stdin=subprocess.PIPE)
    try:
        for f in range(F.N):
            p.stdin.write(F.frame(f, .5 if a.draft else 1.).tobytes())
            if f % F.fps == 0: sys.stderr.write(f'\r{f}/{F.N} 帧 '); sys.stderr.flush()
        p.stdin.close()
    except BrokenPipeError: pass
    if p.wait(): die('ffmpeg 编码失败')
    print(f'\r完成：{a.out}（{F.total:.1f} 秒，{F.W}×{F.H}）')
if __name__ == '__main__': main()
