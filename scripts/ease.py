import math
def lin(b, a, c): return min(max((b - a) / (c - a), 0.), 1.) if c != a else float(b >= a)
def ss(b, a=0., c=1.): t = lin(b, a, c); return t * t * (3 - 2 * t)
def out(b, a, c, p=3.): return 1 - (1 - lin(b, a, c)) ** p
def inn(b, a, c, p=3.): return lin(b, a, c) ** p
def io(b, a, c, p=2.): t = lin(b, a, c); return .5 * (2 * t) ** p if t < .5 else 1 - .5 * (2 - 2 * t) ** p
def back(b, a, c, k=1.7): t = lin(b, a, c) - 1; return 1 + (k + 1) * t ** 3 + k * t * t if t > -1 else 0.
def mix(a, b, t): return a + (b - a) * t
def lmix(a, b, t): return math.exp(mix(math.log(max(a, 1e-6)), math.log(max(b, 1e-6)), t))
def rnd(i): x = math.sin(i * 127.1 + 311.7) * 43758.5453; return x - math.floor(x)
