# -*- coding: utf-8 -*-
"""程序化闪电纹(仿午夜领主盔甲上的真实分叉闪电)。
主干 = 递归中点位移(分形锯齿)，沿途随机长出分叉，分叉再分叉；
每条通道画成「粗细渐变 + 随机抖动」的填充多边形，外加两层更宽的半透明多边形当辉光
(不用模糊滤镜：最终会预渲染成位图，滤镜也不会进主题)。
"""
import math
import random
import re

SVG = 'xmlns="http://www.w3.org/2000/svg"'


def _jag(rng, a, b, rough, depth):
    pts = [a, b]
    length = math.dist(a, b)
    disp = rough * length
    for _ in range(depth):
        new = [pts[0]]
        for p, q in zip(pts, pts[1:]):
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            dx, dy = q[0] - p[0], q[1] - p[1]
            n = math.hypot(dx, dy) or 1
            off = max(-2.2, min(2.2, rng.gauss(0, 1))) * disp
            new += [(mx - dy / n * off, my + dx / n * off), q]
        pts = new
        disp *= 0.52
    return pts


def _ribbon(rng, pts, w0, w1, jitter=0.22):
    """沿折线生成两侧偏移的多边形；宽度从 w0 渐变到 w1，末端收成尖"""
    n = len(pts)
    left, right = [], []
    for i, p in enumerate(pts):
        t = i / (n - 1)
        w = (w0 + (w1 - w0) * t ** 0.7) * (1 + rng.uniform(-jitter, jitter))
        if i == n - 1:
            w = w1 * 0.25
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        m = math.hypot(dx, dy) or 1
        nx, ny = -dy / m, dx / m
        left.append((p[0] + nx * w / 2, p[1] + ny * w / 2))
        right.append((p[0] - nx * w / 2, p[1] - ny * w / 2))
    poly = left + right[::-1]
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in poly) + "Z"


def _channel(rng, a, b, w0, w1, depth, gen, out, branch_p, meta=None, bolt=0, parent=None, at=0):
    """meta 给了就按 out 的顺序记 (第几道闪电, 父通道下标, 从父通道第几个点分出来)，流光按它排先后；不消耗随机数"""
    pts = _jag(rng, a, b, 0.16 if gen == 0 else 0.2, depth)
    me = len(out)
    out.append((pts, w0, w1, gen))
    if meta is not None:
        meta.append((bolt, parent, at))
    if gen >= 2:
        return
    total = math.dist(a, b)
    n = len(pts)
    for i in range(2, n - 3):
        if rng.random() > branch_p:
            continue
        t = i / (n - 1)
        p, q = pts[i], pts[i + 1]
        ang = math.atan2(q[1] - p[1], q[0] - p[0]) + rng.choice((-1, 1)) * math.radians(rng.uniform(18, 52))
        ln = total * (1 - t) * rng.uniform(0.25, 0.6) * (0.75 ** gen)
        if ln < 14:
            continue
        end = (p[0] + math.cos(ang) * ln, p[1] + math.sin(ang) * ln)
        wl = w0 + (w1 - w0) * t
        _channel(rng, p, end, wl * rng.uniform(0.38, 0.58), w1 * 0.4, max(3, depth - 2), gen + 1, out,
                 branch_p * 0.5, meta, bolt, me, i)


def _channels(width, height, seed, bolts, meta=None):
    """所有通道(主干 + 分叉)，返回 (随机数发生器, [(折线点, 起宽, 末宽, 代)])；发生器接着给 _ribbon 用，保证闪电纹和以前一模一样"""
    rng = random.Random(seed)
    if bolts is None:
        bolts = [((0.72, 0.10), (0.22, 1.03), 3.6),
                 ((1.05, 0.50), (0.80, 1.03), 2.3)]
    chans = []
    for k, ((ax, ay), (bx, by), w) in enumerate(bolts):
        _channel(rng, (ax * width, ay * height), (bx * width, by * height), w, w * 0.3, 7, 0, chans, 0.075, meta, k)
    return rng, chans


SIDEBAR_W, SIDEBAR_H = 560, 560
SIDEBAR_SEED = 13
SIDEBAR_BOLTS = [((0.90, -0.12), (0.73, 1.03), 1.8), ((1.06, 0.45), (0.93, 1.03), 1.6),
                 ((0.50, 0.30), (0.34, 1.03), 1.5)]
SIDEBAR_FADE_TOP, SIDEBAR_FADE_LEFT = 0.5, 0.4


def sidebar_storm(parts="all"):
    """文件列表底部用的闪电纹：CSS 里按固定像素尺寸贴面板右下角(不随面板缩放)。
    parts="bolts" 只要闪电本身、"haze" 只要底部那片蓝晕：打闪时闪电纹被遮罩切成沿闪电的一条条，
    整片蓝晕跟着被切成硬边的宽带、看着像重影(用户：亮的时候好糊)，所以两样分开出图，打闪时不画蓝晕。
    右缘贴面板边框，所以只有左侧和顶部需要在图内渐隐；画布比常见面板宽，面板拉宽也看不到切口。
    主干从图外上方伸进来、离右缘 60~150px(文件名多在左侧)，左半边一道细闪电只在宽面板露出。
    三道闪电起始粗细接近(1.8/1.6/1.5)，用户嫌右侧主干比左侧粗太多。"""
    return storm(width=SIDEBAR_W, height=SIDEBAR_H, seed=SIDEBAR_SEED, bolts=SIDEBAR_BOLTS,
                 fade_top=SIDEBAR_FADE_TOP, fade_left=SIDEBAR_FADE_LEFT, glow_cx=0.8, core="#d3def4", core_opacity=0.62,
                 parts=parts)


# 打闪：闪电纹平时完全看不见，每道闪电各自隔一阵打一次——从顶上沿主干、分叉一段段亮下来(前头一小段最亮)，主干到底后整道闪一下、先快后慢地暗下去。
# 做成闪电纹的遮罩(sidebar_flow)：看到的始终是原来那张闪电纹本身，亮度最多和常亮时一样、粗细渐变不变，不另外画线。
# 节奏照真实雷暴(用户：自然闪电不会很快地闪特别多下)：一次打闪要么只闪一下，要么隔约 0.2 秒同一道再补一闪(暗一些)——
# 真实闪电约一半有后续回击，很少连闪三下以上。打哪一道、什么时候打、怎么闪都按固定种子随机排成 FLOW_LOOP 秒一轮的时刻表
# (用户：三道轮流的顺序固定、有点死板)：间隔有长有短，偶尔两下接得很近；同一道两次至少隔 FLOW_SAME_GAP 秒(一次打闪约 1.6 秒)。
# SMIL 没有随机数，时刻表是构建时定死的，一轮够长就看不出重复
FLOW_LOOP = 300
# 动画全部是每秒 FLOW_FPS 级的跳变(calcMode="discrete")，打闪时刻、各段起点都对齐 1/FLOW_FPS 秒的网格：
# 值不变的帧浏览器不重画(实测连续动画 2 秒 90 帧 → 15 级跳变 32 帧)，打闪时每帧都要重画整张矢量图，帧数就是开销
# (用户：重新看一下性能——连续 60 帧时真机平均占一个核的约 13%)。先导一级一级往下跳，正是真实闪电的「梯级先导」
FLOW_FPS = 15
FLOW_SEED = 7
FLOW_SAME_GAP = 3.0
FLOW_WEIGHTS = (0.42, 0.28, 0.30)   # 三道闪电被抽中的权重，按 SIDEBAR_BOLTS 的顺序：0 主干(面板中间偏右)、1 贴右缘、2 左边


def _schedule():
    """[[(这一轮里第几秒, "a" 单闪 / "b" 补一闪)] × 三道]"""
    rng = random.Random(FLOW_SEED)
    out = [[] for _ in FLOW_WEIGHTS]
    last = [-99.0] * len(FLOW_WEIGHTS)
    t = 3.0
    while t < FLOW_LOOP - 4:
        bolt = rng.choices(range(len(FLOW_WEIGHTS)), FLOW_WEIGHTS)[0]
        if t - last[bolt] < FLOW_SAME_GAP:
            bolt = min(range(len(FLOW_WEIGHTS)), key=lambda k: last[k])
        out[bolt].append((round(t * FLOW_FPS) / FLOW_FPS, "b" if rng.random() < 0.4 else "a"))   # 对齐跳变网格
        last[bolt] = t
        # 间隔：多数 4~10 秒，偶尔(15%)接连一下(1.2~2.5 秒)，偶尔(12%)停得久些(12~16 秒；用户：最长间隔太长)
        r = rng.random()
        t += rng.uniform(1.2, 2.5) if r < 0.15 else rng.uniform(12, 16) if r > 0.88 else rng.uniform(5, 11)
    return out


FLOW_STRIKES = _schedule()
# 打闪时某道闪电只留主干 + 长度不小于这个值的一级分叉(二级分叉都不要)：左边那道分叉太多，挪进窄面板后纠缠成一团
FLOW_TRIM = {2: 200}
# 打闪图拆两张：主闪电 + 右缘那道贴面板右缘(和闪电纹一样)，左边那道单独一张贴面板左缘——
# CSS 里往左挪 FLOW_LEFT_X(主干离左缘约 40px)，面板多宽它都在左边(只挪一张整图的话，宽面板里它会跑到中间、窄面板里主干被切)
FLOW_RIGHT_BOLTS, FLOW_LEFT_BOLTS = (0, 1), (2,)
FLOW_LEFT_X = 150
FLOW_SPEED = 1400          # 亮下来的速度(px/s)
FLOW_TRAIL = 0.5           # 先导亮过的部分保持多亮(1 = 常亮时的亮度)；比到底那一闪暗一截，真实闪电先导也远比回击暗
FLOW_TIP = round(FLOW_SPEED / FLOW_FPS)   # 跑在最前面那段全亮的长度 = 每一级新长出来的那段(px)
FLOW_MIN_TIP = 60          # 比这短的分叉不单独跑亮头
# 到底后整道闪(不透明度序列, 时间点, 总秒数)：约 25ms 亮到顶，先快后慢地暗下去(余辉)；b 在 0.22 秒处补一闪到 .75
FLOW_FLASH = {
    "a": ("0;1;.55;.28;.1;0", "0;.05;.2;.42;.7;1", 0.55),
    "b": ("0;1;.4;.22;.75;.38;.14;0", "0;.035;.15;.24;.28;.42;.66;1", 0.8),
}
FLOW_EPS, FLOW_Q = 0.3, 0.5   # 中线抽稀容差 / 坐标取整步长(px)
FLOW_EPS_RIB = 0.25        # 飘带两条边的抽稀容差(px)
# 到底那一闪时周围跟着亮(用户：氛围渐变也可以受闪电影响改变亮暗)：以每道闪电落点为中心的径向光 (半径 px, 最亮不透明度, 颜色)，
# 亮暗曲线和那一闪同一条(FLOW_FLASH)
FLOW_GLOW = (380, 0.3, "#9dbbe8")


def _length(pts):
    return sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))


def _rdp(pts, eps):
    """Ramer–Douglas–Peucker 抽稀"""
    if len(pts) < 3:
        return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]
    dx, dy = bx - ax, by - ay
    n = math.hypot(dx, dy) or 1
    dmax, k = 0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / n
        if d > dmax:
            dmax, k = d, i
    if dmax <= eps:
        return [pts[0], pts[-1]]
    return _rdp(pts[:k + 1], eps)[:-1] + _rdp(pts[k:], eps)


def _num(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") if v % 1 else str(int(v))


def _path_d(pts):
    """取整后写成相对坐标(相对量从取整后的绝对坐标算，误差不累积)"""
    r = [(round(x / FLOW_Q) * FLOW_Q, round(y / FLOW_Q) * FLOW_Q) for x, y in _rdp(pts, FLOW_EPS)]
    d = f"M{_num(r[0][0])},{_num(r[0][1])}"
    for (x0, y0), (x1, y1) in zip(r, r[1:]):
        sy = _num(y1 - y0)
        d += f"l{_num(x1 - x0)}{'' if sy.startswith('-') else ','}{sy}"
    return d


def _ribbon_d(d):
    """_ribbon 出的飘带(左边一串点 + 右边倒序一串点)两条边各自抽稀、取整，写成相对坐标"""
    pts = [tuple(map(float, p.split(","))) for p in re.findall(r"-?[\d.]+,-?[\d.]+", d)]
    n = len(pts) // 2
    r = [(round(x / FLOW_Q) * FLOW_Q, round(y / FLOW_Q) * FLOW_Q)
         for x, y in _rdp(pts[:n], FLOW_EPS_RIB) + _rdp(pts[n:], FLOW_EPS_RIB)]
    d = f"M{_num(r[0][0])},{_num(r[0][1])}"
    for (x0, y0), (x1, y1) in zip(r, r[1:]):
        sy = _num(y1 - y0)
        d += f"l{_num(x1 - x0)}{'' if sy.startswith('-') else ','}{sy}"
    return d + "z"


def sidebar_flow(bolts=FLOW_RIGHT_BOLTS, trim=None):
    """「闪电动态」用的打闪图(CSS 背景，叠在蓝晕上，和闪电纹同画布同位置)，平时整张透明。
    每道闪电自己画：和 sidebar_storm 同一套飘带(同样的随机数顺序，形状、粗细渐变、颜色、透明度都一样，顶部渐隐改成渐变填充)，
    外面套一个只属于这道闪电的遮罩——遮罩里是沿通道中线的白色笔画：先导 = 虚线从头长到尾(stroke-dashoffset)，亮头 = 一小段虚线跑在最前，
    到底后整条笔画按 FLOW_FLASH 闪；落点附近的径向环境光跟着那一闪亮暗。各画各的，不会像共用一层遮罩时那样互相「借光」，
    bolts = 画哪几道(FLOW_RIGHT_BOLTS / FLOW_LEFT_BOLTS 各一张图，见上)。
    动画是 SVG 自己的 SMIL：一个 FLOW_LOOP 秒的 <set> 当一轮的钟(set 不需要逐帧更新)，每道闪电每种闪法一个空跑的计时动画，
    begin 列出这一轮里的各个时刻(loop.begin+N s)，其余动画都从计时动画的 begin 起算；每道闪电整组平时 display:none，
    打闪那一两秒才由 <set> 打开——两次打闪之间没有动画在跑，浏览器平时一帧都不出，打闪时也只画正在打的那一道。"""
    meta = []
    rng, chans = _channels(SIDEBAR_W, SIDEBAR_H, SIDEBAR_SEED, SIDEBAR_BOLTS, meta)
    ribs = []                                   # 和 storm() 一样的顺序生成三层飘带(消耗随机数)，形状才一模一样
    for pts, w0, w1, gen in chans:
        k = 1.0 if gen == 0 else 0.8
        ribs.append((_ribbon(rng, pts, w0 * 7 * k, w1 * 5, 0.1), _ribbon(rng, pts, w0 * 2.6, w1 * 2.2, 0.15), _ribbon(rng, pts, w0, w1)))
    lens = [_length(pts) for pts, *_ in chans]
    start = [0.0] * len(chans)                  # 先导进入这条通道的时刻(相对本道闪电的计时动画)
    for i, (bolt, parent, at) in enumerate(meta):
        if parent is not None:
            start[i] = start[parent] + _length(chans[parent][0][:at + 1]) / FLOW_SPEED
    # 分叉点在画布左右以外的分叉(连同它的子分叉)不点亮：它在面板里露出的那截和主干不相连(主干那段在面板外)，单独亮像悬空
    lit = [True] * len(chans)
    for i, (bolt, parent, at) in enumerate(meta):
        if parent is not None:
            x = chans[parent][0][at][0]
            x0 = FLOW_LEFT_X if bolt in FLOW_LEFT_BOLTS else 0      # 贴左缘那张：图里 FLOW_LEFT_X 以左在面板外
            lit[i] = lit[parent] and x0 <= x <= SIDEBAR_W
    for i, (pts, w0, w1, gen) in enumerate(chans):
        cut = (FLOW_TRIM if trim is None else trim).get(meta[i][0])
        if cut is not None and gen > 0 and (gen > 1 or lens[i] < cut):
            lit[i] = False
    # 三层飘带的颜色 / 透明度同 sidebar_storm；顶部渐隐(闪电纹里是遮罩)改成竖直渐变填充
    layers = (("#4f74b8", 0.07), ("#9dbbe8", 0.16), ("#d3def4", 0.62))
    defs = [f'<linearGradient id="q{j}" gradientUnits="userSpaceOnUse" x2="0" y2="{SIDEBAR_H}"><stop offset="0" stop-color="{c}" stop-opacity="0"/>'
            f'<stop offset="{SIDEBAR_FADE_TOP}" stop-color="{c}" stop-opacity="{o}"/></linearGradient>' for j, (c, o) in enumerate(layers)]
    clocks = [f'<set id="loop" attributeName="x" to="0" dur="{FLOW_LOOP}s" begin="0s;loop.end"/>']
    bolts_svg = []
    r_glow, peak, col = FLOW_GLOW
    step = 1 / FLOW_FPS

    def disc(f, n):
        """在 0..n 级上取样 f(第几级)，只留变化点，写成 discrete 动画的 values / keyTimes"""
        vals, keys, last = [], [], None
        for k in range(n + 1):
            v = f(k)
            if v != last:
                vals.append(v)
                keys.append(f"{k / n:.4f}".rstrip("0").rstrip(".") if k else "0")
                last = v
        return ";".join(vals), ";".join(keys)

    def flash_at(kind):
        """FLOW_FLASH 的折线在网格上取样，从最亮那一刻起取(闪电是一下子亮到顶的，起亮那 25ms 不要)"""
        vals, times, dur = FLOW_FLASH[kind]
        vs, ts = [float(x) for x in vals.split(";")], [float(x) * dur for x in times.split(";")]
        n = max(1, math.ceil((dur - ts[1]) * FLOW_FPS))

        def f(k):
            t = ts[1] + k * step
            for (t0, v0), (t1, v1) in zip(zip(ts, vs), zip(ts[1:], vs[1:])):
                if t <= t1:
                    return _num(round(v0 + (v1 - v0) * (t - t0) / (t1 - t0 or 1), 2))
            return "0"
        return disc(f, n) + (n * step,)

    for bolt, strikes in enumerate(FLOW_STRIKES):
        if not strikes or bolt not in bolts:
            continue
        kinds = sorted({k for _, k in strikes})
        for k in kinds:
            clocks.append(f'<animate id="{k}{bolt}" attributeName="width" from="0" to="0" dur=".05s" begin="'
                          + ";".join(f"loop.begin+{_num(t)}s" for t, kk in strikes if kk == k) + '"/>')

        def on(off=0.0, bolt=bolt, kinds=kinds):
            return ";".join(f"{k}{bolt}.begin" + (f"+{off:.2f}s" if off else "") for k in kinds)
        mine = [i for i, m in enumerate(meta) if m[0] == bolt and lit[i]]
        main = mine[0]
        hit = math.ceil((start[main] + lens[main] / FLOW_SPEED) * FLOW_FPS) * step     # 主干到底(对齐网格)
        n_lead = math.ceil(max(start[i] + (lens[i] + FLOW_TIP) / FLOW_SPEED for i in mine) * FLOW_FPS)
        lead, tips, flash, rib = [], [], [], ([], [], [])
        xs = [x for i in mine for x, _ in chans[i][0]]
        ys = [y for i in mine for _, y in chans[i][0]]
        for i in mine:
            pts, w0, w1, gen = chans[i]
            defs.append(f'<path id="c{i}" d="{_path_d(pts)}"/>')
            for j in range(3):
                rib[j].append(_ribbon_d(ribs[i][j]))
            sw = _num(round(w0 * 7 * (1.0 if gen == 0 else 0.8) * 1.1 + 4, 1))
            L = round(lens[i] + 1)
            # 先导：开打那一刻就藏好(dashoffset = 全长)，轮到自己时每一级往下长 FLOW_TIP
            lv = disc(lambda k: str(max(0, min(L, round(L - FLOW_SPEED * (k * step - start[i]))))), n_lead)
            lead.append(f'<use href="#c{i}" stroke-width="{sw}" stroke-dasharray="{L} 99999" stroke-dashoffset="{L}">'
                        f'<animate attributeName="stroke-dashoffset" calcMode="discrete" values="{lv[0]}" keyTimes="{lv[1]}" '
                        f'dur="{n_lead * step:.4f}s" begin="{on()}" fill="freeze"/></use>')
            if lens[i] >= FLOW_MIN_TIP:
                # 亮头：每一级新长出来的那一段全亮；还没轮到 / 已经过了都藏在线外
                def tip(k, i=i):
                    pos = FLOW_SPEED * (k * step - start[i])
                    return str(FLOW_TIP if pos <= 0 else -L if pos - FLOW_TIP >= lens[i] else round(FLOW_TIP - pos))
                tv = disc(tip, n_lead)
                tips.append(f'<use href="#c{i}" stroke-width="{sw}" stroke-dasharray="{FLOW_TIP} 99999" stroke-dashoffset="{FLOW_TIP}">'
                            f'<animate attributeName="stroke-dashoffset" calcMode="discrete" values="{tv[0]}" keyTimes="{tv[1]}" '
                            f'dur="{n_lead * step:.4f}s" begin="{on()}" fill="freeze"/></use>')
        flashes = {k: flash_at(k) for k in kinds}
        flash_anim = "".join(f'<animate attributeName="opacity" calcMode="discrete" values="{fv}" keyTimes="{fk}" dur="{fd:.4f}s" '
                             f'begin="{k}{bolt}.begin+{hit:.4f}s" fill="freeze"/>' for k, (fv, fk, fd) in flashes.items())
        # 这道闪电自己的遮罩，只开它自己的外框(离屏图越小越省)：先导和亮头一组(开打时亮起，主干到底那一刻交给整道闪那一组)
        pad = 24
        mx0, my0 = max(-pad, min(xs) - pad), max(-pad, min(ys) - pad)
        mx1, my1 = min(SIDEBAR_W + pad, max(xs) + pad), min(SIDEBAR_H + pad, max(ys) + pad)
        # 遮罩里只有先导和亮头：到底以后整道全亮，不用遮罩(那一段占打闪一半的帧，遮罩每帧都要画一张离屏图)
        defs.append(f'<mask id="k{bolt}" maskUnits="userSpaceOnUse" x="{mx0:.0f}" y="{my0:.0f}" width="{mx1 - mx0:.0f}" height="{my1 - my0:.0f}">'
                    f'<g fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round">'
                    f'<g stroke-opacity="{FLOW_TRAIL}">{"".join(lead)}</g>{"".join(tips)}</g></mask>')
        defs.extend(f'<path id="b{bolt}r{j}" d="{"".join(rib[j])}" fill="url(#q{j})"/>' for j in range(3))
        (_, _), (bx, by), _ = SIDEBAR_BOLTS[bolt]
        defs.append(f'<radialGradient id="r{bolt}" gradientUnits="userSpaceOnUse" cx="{bx * SIDEBAR_W:.0f}" cy="{min(by, 1) * SIDEBAR_H:.0f}" r="{r_glow}">'
                    f'<stop offset="0" stop-color="{col}" stop-opacity="{peak}"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></radialGradient>')
        active = max(n_lead * step, hit + max(fd for _, _, fd in flashes.values())) + step
        dx, tr = 0, ""
        bolts_svg.append(
            f'<g display="none"{tr}>'
            f'<set attributeName="display" to="inline" begin="{on()}" dur="{active:.4f}s"/>'
            # 环境光：落点为中心的径向光，和到底那一闪同起同落
            f'<g opacity="0"><rect x="{-dx - 10}" y="0" width="{SIDEBAR_W + dx + 20}" height="{SIDEBAR_H}" fill="url(#r{bolt})"/>{flash_anim}</g>'
            # 先导阶段：带遮罩的一组，到底那一刻收起
            f'<g mask="url(#k{bolt})" display="none"><set attributeName="display" to="inline" begin="{on()}" dur="{hit:.4f}s"/>'
            + "".join(f'<use href="#b{bolt}r{j}"/>' for j in range(3)) + '</g>'
            # 到底以后：同一组飘带不带遮罩，按 FLOW_FLASH 闪
            f'<g opacity="0">' + "".join(f'<use href="#b{bolt}r{j}"/>' for j in range(3)) + f'{flash_anim}</g></g>')
    return (f'<svg {SVG} width="{SIDEBAR_W}" height="{SIDEBAR_H}" viewBox="0 0 {SIDEBAR_W} {SIDEBAR_H}">'
            f'<defs>{"".join(defs)}</defs><rect width="0" height="0">{"".join(clocks)}</rect>{"".join(bolts_svg)}</svg>')


def storm(width=320, height=440, seed=8, core="#e9f1ff", glow1="#9dbbe8", glow2="#4f74b8",
          bolts=None, fade_top=0.42, core_opacity=0.82, fade_left=0.0, glow_cx=0.45, parts="all"):
    """返回一整张闪电纹 SVG(透明底，顶部渐隐；fade_left>0 时左侧也渐隐)。
    bolts: [(起点, 终点, 主干起始宽)]，起点 y 可以为负(从图外上方伸进来)，这样渐隐区里看不到闪电的「起点」。
    parts: "all" 全部 / "bolts" 只要闪电(辉光 + 芯) / "haze" 只要底部蓝晕"""
    rng, chans = _channels(width, height, seed, bolts)
    glow_a, glow_b, cores = [], [], []
    for pts, w0, w1, gen in chans:
        k = 1.0 if gen == 0 else 0.8
        glow_b.append(_ribbon(rng, pts, w0 * 7 * k, w1 * 5, 0.1))
        glow_a.append(_ribbon(rng, pts, w0 * 2.6, w1 * 2.2, 0.15))
        cores.append(_ribbon(rng, pts, w0, w1))
    left_def = left_open = left_close = ""
    if fade_left > 0:
        left_def = (f'<linearGradient id="fl" x1="0" y1="0" x2="1" y2="0">'
                    f'<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
                    f'<stop offset="{fade_left}" stop-color="#fff" stop-opacity="1"/></linearGradient>'
                    f'<mask id="ml"><rect width="100%" height="100%" fill="url(#fl)"/></mask>')
        left_open, left_close = '<g mask="url(#ml)">', "</g>"
    return (f'<svg {SVG} width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
            f'<defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            f'<stop offset="{fade_top}" stop-color="#fff" stop-opacity="1"/></linearGradient>'
            f'<mask id="m"><rect width="100%" height="100%" fill="url(#f)"/></mask>{left_def}'
            f'<radialGradient id="h" cx="{glow_cx}" cy="1" r=".75"><stop offset="0" stop-color="{glow2}" stop-opacity=".22"/>'
            f'<stop offset="1" stop-color="{glow2}" stop-opacity="0"/></radialGradient></defs>'
            f'<g mask="url(#m)">{left_open}'
            + ('<rect width="100%" height="100%" fill="url(#h)"/>' if parts in ("all", "haze") else "")
            + (f'<path d="{" ".join(glow_b)}" fill="{glow2}" fill-opacity=".07"/>'
               f'<path d="{" ".join(glow_a)}" fill="{glow1}" fill-opacity=".16"/>'
               f'<path d="{" ".join(cores)}" fill="{core}" fill-opacity="{core_opacity}"/>' if parts in ("all", "bolts") else "")
            + f'{left_close}</g></svg>')
