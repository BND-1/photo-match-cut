# 自己写效果

表里没有你要的，就写一个。片子里最让人记住的那一下，往往是只有这批照片才会有的，值得自己写。

在 `plan.json` 旁边新建 `my_fx.py`，计划里写 `"fx": "my_fx.py"`。别改技能自带的脚本。

## 四种口子

```python
from kit import *

@cut('撕开', beats=1.4, sound='whip')          # 计划里：{"type": "撕开", "rough": 60}
def tear(f, i, b, u, c):                        # u 从 0 到 1
    A = grab(lambda: f.shot(i, b))              # 前一张，画到纸上
    f.pic(i + 1, b)                             # 后一张垫在底下
    k = io(u, 0, 1, 2.4)
    shade('tear', '''float e=(fbm(vec2(s.y*.006,3.))-.5)*rough*4.+(ns(vec2(s.y*.06,1.))-.5)*rough;
      float g=s.x<e?-1.:1.; vec2 q=s; q.x-=g*k*900.; q.y-=k*k*160.*g;
      float e2=(fbm(vec2(q.y*.006,3.))-.5)*rough*4.+(ns(vec2(q.y*.06,1.))-.5)*rough;
      float d=(q.x-e2)*g; if(d<0.) discard;
      vec3 col=mix(vec3(.86,.84,.80),@TA(q),0.).rgb,step(9.+14.*ns(q*.05),d+(1.-step(.001,k))*99.)); o=vec4(col,1.);''',
      TA=A, k=k, rough=float(c.get('rough', 60)))

@shot('纯色')                                   # {"kind": "纯色", "rgb": [.8,.2,.1], "beats": 2}
def plain(f, i, b):
    r = f.S[i].get('rgb', [.1, .1, .1]); shade('pln', 'o=vec4(c,1.);', c=tuple(r))

@over('心跳')                                   # 镜头里写 "心跳": {"at": [.5, .4]}
def beat(f, i, b, v):                           # f.pin 把照片上的点换成画面位置，会跟着镜头走
    x, y = f.pin(i, b, *v['at']); q = b % 1
    shade('hbt', 'float d=abs(length(s-m)-r); o=vec4(1.,.95,.85,a*smoothstep(7.,3.,d));', m=(x, y), r=60 + 260 * q, a=(1 - q) ** 2)

@top                                            # 贯穿全片，压在最上面
def thread(f, b):
    shade('thd', 'float y=60.*sin(s.x*.006+t); float d=abs(s.y-VH*.42-y); o=vec4(.75,.05,.04,smoothstep(5.,3.,d)*step((s.x+720.)/1440.,k));', t=b * .5, k=lin(b, 0, f.beats))
```
这几个只是示范写法，别直接拿来当你的创意。

## 手边有什么

**坐标**：画面宽 1440，高 `f.VH`，原点正中，y 向下。时间都是拍。画面只能由 `b` 决定（不要用随机数和上一帧的状态），随机用 `rnd(编号)`。

| 写法 | 做什么 |
|---|---|
| `f.shot(i, b)` | 画第 i 个镜头。转场里前一张用它 |
| `f.pic(i, b)` | 同上，但它要是正在往下一个转，也一起画。转场里后一张用它 |
| `T = grab(lambda: ...)` | 画到另一张纸上，得到一张贴图 |
| `with within(W=sim((x, y), 大小, 角度)): ...` | 里面画的整体移动、缩放、旋转。`clip=(左,右,上,下)` 裁切，`al` 变淡 |
| `layer(f.path('009'), J((原图x, 原图y), 倍数), mask=f.aux('m/009_cut_m.png'), al=1, ex=.9, edge=True)` | 贴一张图，`J` 说的是把原图哪一点放在正中、放大几倍；后面 `@ sim(...)` 再挪位置 |
| `f.img({'id': '009'})` | 返回（图的路径, 坐标矩阵 A），`layer(p, A @ J(...))`；镜头自己是视频时用 `f.img(f.S[i])` 才会动 |
| `f.on(i, b, 'anchor')` | 圆现在在画面哪儿：圆心、半径 |
| `f.pin(i, b, x, y)` | 照片上一点现在在画面哪儿 |
| `f.P`、`f.S[i]`、`f.C[i]` | 整份计划、第 i 个镜头、第 i 个转场（`t0` `t1` 是起止拍） |
| `f.cam(i, b)` | 照片镜头这时的机位：对准原图哪一点、放大几倍 |
| `f.T[i]`、`f.beats`、`f.spb` | 第 i 个镜头从第几拍开始、全片几拍、一拍几秒 |
| `shade('唯一的名字', '着色器', 参数=值)` | 自己画像素。GLSL 里 `s` 是坐标，写 `o=vec4(线性颜色, 透明度)`；`@TA(坐标),0.)` 取 `grab` 来的整张画面；普通照片用 `tex(路径)` 当参数，在着色器里写 `texture(TA, 0到1的坐标)`；有 `h1 ns fbm` 噪声；加 `add=True` 是发光叠加。同一个名字只编译一次，内容不同要换名字；参数名不能用 `s p o S0 VW VH GW GC GA`，也别和你在里面声明的变量重名 |
| `doodle('star', x, y, 高, 现在, 开始, 结束)` | 手绘图案；第一个参数也可以是自己的折线，`arc`、`spiral` 帮你画弧和螺旋 |
| `fx.ring / puff / steam / bub / star / dust / card / write / lights …` | 现成的小东西，参数看 `scripts/fx.py` |
| `lin ss io inn out back mix lmix rnd` | 缓动，看 `scripts/ease.py` |

没有照片的镜头（`kind` 自己写、不写 `id`）也能写 `anchor`，外框按画面比例算，照样能接 `circle`、`tunnel`。

**声音**：`sound='doors'` 借现成转场的；计划里也能给任何转场换：`{"type":"push","sound":"twist"}`。自己配就给一个函数：
```python
def rip(s, at):                                 # at(0.3) 是转场进行到三成的时刻
    s.add(s.band(.5, 1500, 9000) * np.linspace(1, 0, int(.5 * s.SR))[:, None], at(.1), .3); s.hit(at(.8), .3)
```
镜头里、叠层里的声音不挂在转场上，用 `@sounds` 写，时间都是全片的拍数：
```python
@sounds
def extra(f, s):
    for k in range(4): s.tick(f.T[2] + k, .3, 1200)      # 第 3 个镜头开始，一拍响一下
```
还有 `s.air(从, 到, 音量, 低频, 高频)` 呼啸、`s.hit` 落点、`s.tick(时刻, 音量, 频率)`、`s.dip(时刻)` 让音乐让一下。

## 写的时候
- 先出静帧，每次只看这一个：`render.py work plan.json --stills --only 3`。
- 转场 `u=0` 必须和前一张一模一样，`u=1` 必须和后一张一模一样，不然会跳一下。
- 蒙版是灰度图，文件名要以 `_m.png` 结尾。计划里转场写 `lead`（默认 .5）可以让它早点或晚点压过交界。
- 照片里的东西可以当角色：抠出来拆成头、身子、腿几层，分别转动，就能走、啄、喊。
- 要像真东西：有遮挡、影子、轻重、惯性，动作有起因。只是换个形状擦过去，不如用现成的。
