import json, os, shutil, subprocess, sys
import cv2, numpy as np
IMG = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.tif', '.tiff', '.bmp'}
VID = {'.mp4', '.mov', '.m4v', '.avi', '.mkv', '.webm'}

def die(msg): print('错误：' + msg, file=sys.stderr); sys.exit(2)
def need_ffmpeg():
    for t in ('ffmpeg', 'ffprobe'):
        if not shutil.which(t): die(f'找不到 {t}，请先安装 ffmpeg')
def run(*a, **k): return subprocess.run([str(x) for x in a], check=True, capture_output=True, **k).stdout
def imread(p):   # cv2.imread 在 Windows 上读不了中文路径
    a = cv2.imdecode(np.fromfile(p, 'u1'), cv2.IMREAD_COLOR)
    return a if a is not None else die(f'读不了图片 {p}')
def imwrite(p, a, q=92): cv2.imencode(os.path.splitext(p)[1], a, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tofile(p)
def load(work):
    p = os.path.join(work, 'media.json')
    if not os.path.exists(p): die(f'{p} 不存在，先运行 scan.py')
    return {m['id']: m for m in json.load(open(p, encoding='utf-8'))}
