"""自己写效果用的口子。在 plan.json 旁边放一个 .py，plan 里写 "fx": "文件名.py"，文件开头 from kit import *。
用法和能调用的东西见 references/custom.md"""
import importlib.util, math, os, sys
import cv2, numpy as np
import fx, gl
from doodle import doodle, arc, spiral
from ease import *
from fx import J, sim
from gl import grab, layer, shade, tex, within
from common import die, imread
CUTS, SHOTS, OVERS, TOPS, SOUNDS = {}, {}, {}, [], []
def cut(name, beats=1.5, need=(None, None), sound='其他', blur=16):
    """登记一个转场。函数收到 (f, i, b, u, c)：u 从 0 到 1，c.get('参数') 取计划里写的值。
    need 前后镜头要有什么（'circle' / 'line' / 'sky' / None）；sound 借哪个现成转场的声音，或自己写 def(s, at)，None 不出声；blur 运动模糊叠几次"""
    def w(fn): CUTS[name] = dict(fn=fn, beats=beats, need=tuple(need), sound=sound, blur=blur); return fn
    return w
def shot(name):
    """登记一种镜头，计划里写 "kind": name。函数收到 (f, i, b)，自己把整张画面画满"""
    def w(fn): SHOTS[name] = fn; return fn
    return w
def over(name):
    """登记一种叠在镜头上的东西，镜头里写 name: 参数。函数收到 (f, i, b, v)，v 是计划里写的参数"""
    def w(fn): OVERS[name] = fn; return fn
    return w
def top(fn):
    """从头到尾压在整条片子最上面的东西。函数收到 (f, b)"""
    TOPS.append(fn); return fn
def sounds(fn):
    """整条片子的音效，想在哪一拍响就在哪一拍响。函数收到 (f, s)"""
    SOUNDS.append(fn); return fn
def open_fx(p):
    if not os.path.exists(p): die(f'找不到自己写的效果文件 {p}')
    q = importlib.util.spec_from_file_location('my_fx', p); m = importlib.util.module_from_spec(q); sys.modules['my_fx'] = m; q.loader.exec_module(m)
