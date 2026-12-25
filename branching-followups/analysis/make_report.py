"""Rebuild the six-page development-set report in build/report.pdf.

Run python -m pip install numpy reportlab, then python analysis/make_report.py.
Microsoft YaHei and Arial reproduce the original layout on Windows. For a free
alternative on Debian/Ubuntu, install fonts-wqy-zenhei and fonts-liberation2
with apt. When bold Chinese is unavailable, use the same face for both weights.

To supply fonts elsewhere, run python analysis/make_report.py --font-dir DIR.
Put static TrueType fonts named CN.ttf, CN-Bold.ttf, Latin.ttf and Latin-Bold.ttf
in DIR, or use the original Windows filenames. A TTC uses its first face.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
import re

import numpy as np
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont

from report_stats import ROOT, C, D, G, Q, ans, cases, change, n, ok, proof_ans


def register_fonts(folder):
    if folder is None:
        folder_list = [
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
            Path("/usr/share/fonts/truetype/wqy"),
            Path("/usr/share/fonts/truetype/liberation2"),
            Path("/usr/share/fonts/truetype/liberation"),
            Path("/Library/Fonts"),
            Path("/System/Library/Fonts/Supplemental"),
            Path.home() / "Library" / "Fonts",
            Path.home() / ".local" / "share" / "fonts",
        ]
    else:
        folder_list = [folder.expanduser()]

    candidates = {
        "cn": ["CN.ttf", "msyh.ttc", "msyh.ttf", "wqy-zenhei.ttc"],
        "bd": ["CN-Bold.ttf", "msyhbd.ttc", "msyhbd.ttf", "wqy-zenhei.ttc", "CN.ttf"],
        "num": ["Latin.ttf", "arial.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"],
        "nb": [
            "Latin-Bold.ttf",
            "arialbd.ttf",
            "Arial Bold.ttf",
            "LiberationSans-Bold.ttf",
        ],
    }
    for family, names in candidates.items():
        path = next(
            (d / name for d in folder_list for name in names if (d / name).is_file()),
            None,
        )
        if path is None:
            raise SystemExit(
                f"Missing font {names[0]}. Supply --font-dir DIR. "
                "Run with --help for font names and installation instructions."
            )
        fm.registerFont(TTFont(family, str(path), subfontIndex=0))


parser = argparse.ArgumentParser(
    description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
)
parser.add_argument(
    "--font-dir", type=Path, help="Directory containing all required font files"
)
register_fonts(parser.parse_args().font_dir)
out = ROOT / "build" / "report.pdf"
out.parent.mkdir(parents=True, exist_ok=True)
W, H = A4
x0 = 40
x1 = W - x0
span = x1 - x0
pdf = canvas.Canvas(str(out), pagesize=A4, pageCompression=1, initialFontName="cn")
pdf.setTitle("Qwen3.5-9B 分叉追问测试报告 | 开发集预试")
pdf.setAuthor("Codex")
pdf.setSubject("原题的可见论证如何改变追问正确率与原题判断")
pdf.setCreator("ReportLab")
ink = "#142E46"
dim = "#4C6375"
linec = "#D5E0E5"
sea = "#00766D"
amber = "#B5482C"
steel = "#587692"
mist = "#F1F5F7"
sky = "#EAF2F6"
mint = "#E6F5F0"
sand = "#FCEEE8"
pale = "#A9E4D5"
white = "#FFFFFF"
txtc = "#243C4D"


def rect(x, t, w, h, col):
    pdf.setFillColor(HexColor(col))
    pdf.rect(x, H - t - h, w, h, fill=1, stroke=0)


def line(x, t, r, b, col=linec, width=0.6, dash=None):
    pdf.saveState()
    pdf.setStrokeColor(HexColor(col))
    pdf.setLineWidth(width)
    if dash:
        pdf.setDash(dash)
    pdf.line(x, H - t, r, H - b)
    pdf.restoreState()


def circle(x, t, r, col):
    pdf.setFillColor(HexColor(col))
    pdf.circle(x, H - t, r, fill=1, stroke=0)


def length(s, z, f="cn"):
    return fm.stringWidth(str(s), f, z)


def text(x, y, s, z=10.5, f="cn", col=txtc, a="left", limit=None):
    s = str(s)
    width = length(s, z, f)
    left = {"left": x, "center": x - width / 2, "right": x - width}[a]
    if (
        (limit is not None and width > limit + 0.05)
        or left < 0
        or left + width > W + 0.1
    ):
        print(
            "WIDE p.", pdf.getPageNumber(), s, "width", round(width, 1), "limit", limit
        )
    for char in s:
        if ord(char) not in fm.getFont(f).face.charToGlyph:
            print("missing:", f, char)
    pdf.setFillColor(HexColor(col))
    pdf.setFont(f, z)
    pdf.drawString(left, H - y, s)
    return width


def wrap(s, w, z=10.5, f="cn"):
    chunks = re.findall(r"[a-zA-Z0-9]+(?:[.:%/,+-][a-zA-Z0-9]+)*[%]?|[^a-zA-Z0-9]", s)
    arr = []
    r = ""
    for v in chunks:
        if v == "\n":
            arr.append(r)
            r = ""
            continue
        if length(r + v, z, f) > w and r:
            if v[0] in "，。？！、）】”》％,.)" or r[-1] in "（“《":
                last = re.search(r"[A-Za-z0-9%/.+-]+$|.$", r.rstrip())[0]
                r = r.rstrip()[: -len(last)]
                arr.append(r.rstrip())
                r = last + v
            else:
                arr.append(r.rstrip())
                r = v.lstrip()
        else:
            r += v
    if r:
        arr.append(r.rstrip())
    return arr


def para(x, y, s, w=span, z=10.5, step=18, col=txtc, f="cn", maxlines=None):
    rows = wrap(s, w, z, f)
    if maxlines and len(rows) > maxlines:
        print("TALL", pdf.getPageNumber(), y, rows)
    for i, r in enumerate(rows):
        text(x, y + i * step, r, z, f, col, limit=w)
    return y + step * (len(rows) - 1)


def section(t, k, side=""):
    rect(x0, t - 11, 3, 13, sea)
    text(x0 + 10, t, k, 13.3, "bd", ink)
    if side:
        text(x1, t, side, 9, "cn", dim, "right")


def foot(p):
    line(x0, 797, x1, 797)
    text(x0, 815, "分叉追问实验    /    Qwen3.5-9B    /    开发集预试", 8.4, "cn", dim)
    text(x1 - 39, 815, "2026.12.25", 8.8, "num", dim, "right")
    text(x1, 815, str(p).zfill(2) + " / 06", 8.9, "nb", ink, "right")
    pdf.showPage()


def bookmark(p, title):
    pdf.bookmarkPage("page" + str(p))
    pdf.addOutlineEntry(title, "page" + str(p), level=0)


def top(p, tag, title, ex):
    bookmark(p, title)
    rect(x0, 26, 12, 3, sea)
    text(x0 + 18, 31, "Qwen3.5-9B     /     分叉追问测试报告", 9, "bd", ink)
    text(x1, 31, tag, 9.2, "bd", sea, "right")
    line(x0, 43, x1, 43)
    text(x0, 84, title, 23.3, "bd", ink, limit=span)
    para(x0, 110, ex, span, 10.8, 18, dim, maxlines=2)


def note(t, h, title, body, accent=sea, bg=mint, maxlines=3):
    rect(x0, t, span, h, bg)
    rect(x0, t, 3, h, accent)
    text(x0 + 14, t + 21, title, 11.2, "bd", accent, limit=span - 23)
    end = para(x0 + 14, t + 41, body, span - 28, 10.1, 16.6, txtc, maxlines=maxlines)
    if end > t + h - 7:
        print("note height", title, end, t + h)


def table(
    t,
    heads,
    rows,
    widths,
    ht=29,
    rh=30,
    x=x0,
    tw=span,
    fs=10,
    hs=9.2,
    hifinal=False,
    formatfn=None,
    aligns=None,
):
    widths = [tw * w / sum(widths) for w in widths]
    edges = [x + sum(widths[:j]) for j in range(len(widths))]
    aligns = aligns or ["left"] + ["center"] * (len(heads) - 1)
    rect(x, t, tw, ht, ink)
    for j, (e, w, v) in enumerate(zip(edges, widths, heads)):
        a = aligns[j]
        text(
            {"left": e + 9, "center": e + w / 2, "right": e + w - 9}[a],
            t + ht / 2 + hs * 0.35,
            v,
            hs,
            "bd",
            white,
            a,
            w - 5,
        )
    t += ht
    for i, row in enumerate(rows):
        bold = hifinal and i == len(rows) - 1
        rect(x, t, tw, rh, mint if bold else [white, "#F5F8FA"][i % 2])
        for j, (e, w, v) in enumerate(zip(edges, widths, row)):
            a = aligns[j]
            font = "bd" if bold or j == 0 else "cn"
            color = ink if j == 0 or bold else txtc
            bg = None
            if formatfn:
                font, color, bg = formatfn(i, j, v, font, color)
            if bg:
                rect(e + 0.7, t + 0.7, w - 1.4, rh - 1.4, bg)
            text(
                {"left": e + 9, "center": e + w / 2, "right": e + w - 9}[a],
                t + rh / 2 + fs * 0.35,
                v,
                fs,
                font,
                color,
                a,
                w - (12 if a != "center" else 4),
            )
        line(x, t + rh, x + tw, t + rh, linec, 0.45)
        t += rh
    return t


def gscore(groups, c, qs=Q):
    return sum(ok(g, c, q) for g in groups for q in qs)


def n_yes(groups, c):
    return sum(ans(g, c, q) == "是" for g in groups for q in Q)


def changes(gs, c="end", b="zero"):
    vals = Counter(int(ok(g, c, q)) - int(ok(g, b, q)) for g in gs for q in Q)
    return (vals[1], vals[-1])


def pairs(gs, c):
    return sum(ok(g, c, k + "+") and ok(g, c, k + "-") for g in gs for k in "AB")


def pct(a, b):
    return f"{100*a/b:.1f}%"


def frac(a, b):
    return f"{a}/{b}"


def group(d):
    return [g for g in G if g.startswith(d)]


names = ["C1  数字牌计数", "C2  席位匹配", "G1  逆向归纳", "G2  配对博弈", "S3  AB 字符串", "T1  有向图最短路"]
cond = ["独立提问", "0%  空论证", "50%  半段论证", "100%  完整正文"]
scores = [gscore(G, c) for c in C]
assert scores == [66, 71, 74, 75] and changes(G) == (22, 18)
assert [n_yes(G, c) for c in C] == [120, 141, 126, 103]
assert [pairs(G, c) for c in C] == [0, 1, 4, 6]
assert all(ans(g, "zero", "D") == "是" for g in cases) and all(
    cases[g]["gold"] == "是" for g in G
)
assert all(not any(n(g, c) == 4 for g in G) for c in C)
assert Counter(change(g) for g in G) == Counter({1: 7, 0: 26, -1: 3})
assert Counter(sum(ok(g, c, q) for c in C) for g in G for q in Q) == Counter(
    {0: 44, 1: 18, 2: 19, 3: 22, 4: 41}
)
assert sum(ok(g, "end", "D") for g in G) == 28
assert sum(proof_ans(g) == "是" for g in G) == 27
xx = np.asarray([[change(g) for g in group(d)] for d in D])
rng = np.random.default_rng(20261225)
boot = (
    np.sum([rng.choice(v, (100000, 6), replace=True).sum(1) for v in xx], axis=0)
    * 100
    / 144
)
ci = np.quantile(boot, [0.025, 0.975])
assert np.round(ci, 1).tolist() == [-1.4, 6.9]
# Page 1
bookmark(1, "分叉追问测试报告")
rect(0, 0, W, 201, ink)
rect(x0, 28, 15, 3, pale)
text(x0 + 22, 33, "开发集预试     /     自然分叉实验", 9.5, "bd", pale)
text(x1, 33, "2026.12.25", 10, "nb", white, "right")
text(x0, 83, "Qwen3.5-9B 分叉追问测试报告", 26.5, "bd", white, limit=span)
text(x0, 120, "原题答对后，读到自己的论证能帮助模型回答追问吗？", 15.2, "bd", white, limit=span)
para(
    x0,
    153,
    "在同一批 144 道追问中，给出原题论证正文后，模型比未给论证时多答对 4 道。同时，36 道初答正确的原题中有 8 道改错。现有结果不足以确认论证能稳定提高追问正确率。",
    span,
    10.8,
    19,
    "#DAE9ED",
    maxlines=2,
)
for idx, (a, b, d) in enumerate(
    [
        ("49.3%", "未提供论证", "71 / 144 道追问答对"),
        ("52.1%", "提供完整正文", "75 / 144 道追问答对"),
        ("+2.8", "正确率变化（百分点）", "22 道改对，18 道改错"),
    ]
):
    x = x0 + [0, 174, 347][idx]
    if idx:
        line(x - 15, 225, x - 15, 298)
    text(x, 235, b, 10.3, "bd", dim)
    text(x, 271, a, 29, "nb", sea if idx else ink)
    text(x, 294, d, 10, "cn", dim)
line(x0, 316, x1, 316)
section(351, "四种条件下的追问正确率", "每种条件均为相同的 144 道题")
bx = x0 + 110
bw = 284
for tick in [0, 25, 50, 75, 100]:
    x = bx + bw * tick / 100
    text(x, 378, str(tick) + "%", 8.7, "num", dim, "center")
    line(x, 385, x, 515, linec, 0.5)
for i, (lab, v) in enumerate(zip(cond, scores)):
    y = 399 + i * 34
    hue = [steel, ink, "#47A699", sea][i]
    text(x0, y + 3.5, lab, 10, "bd" if i in [1, 3] else "cn", ink)
    rect(bx, y - 6.5, bw, 13, mist)
    rect(bx, y - 6.5, bw * v / 144, 13, hue)
    text(x1 - 57, y + 4, pct(v, 144), 12, "nb", sea if i == 3 else ink, "right")
    text(x1, y + 3.4, frac(v, 144), 9.6, "num", dim, "right")
    if i == 0:
        line(x0, y + 17, x1, y + 17, linec, 0.6, [2, 2])
line(bx + bw * 0.5, 385, bx + bw * 0.5, 515, "#8094A0", 0.85, [2, 2])
para(
    x0,
    539,
    "每组追问两真两假，始终回答“是”可得 50%。独立提问仅提供题设和追问。其余三种条件均给出原题，百分比表示展示的原题论证进度。",
    span,
    9.5,
    16,
    dim,
    maxlines=2,
)
note(
    583,
    84,
    "入组机制限制了结论",
    "初筛的 360 次判断中，模型有 349 次答“是”，包括全部 72 道原题。按初答正确筛选后，入组的 36 道原题都是真命题。仅凭初答正确，无法确认模型已经解出了原题。",
    amber,
    sand,
    2,
)
section(704, "最值得追踪的两类题")
para(
    x0,
    731,
    "有向图最短路（T1）的追问净增 2 道，6 道原题终点仍全对。逆向归纳（G1）的追问净增 1 道，但 6 道原题中有 5 道改错。前者适合复查哪些信息有帮助，后者适合分析错误论证如何影响后续判断。",
    span,
    10.5,
    18,
    maxlines=3,
)
foot(1)
# Page 2
top(
    2,
    "01    /    答题偏好",
    "真假命题的表现相差很大",
    "在四种条件下都答对的 41 道追问，标准答案全部为“是”。四种条件下都答错的 44 道，标准答案全部为“否”。其余 59 道至少有一次作答发生变化。",
)
section(170, "按标准答案拆开看", "每种条件下，真命题和假命题各 72 道")
for a, (head, idx, col) in enumerate([("真命题答对", 0, sea), ("假命题答对", 1, amber)]):
    x = x0 + 105 + 210 * a
    text(x, 200, head, 10.3, "bd", col)
    text(x + 191, 200, "正确率", 9, "cn", dim, "right")
    for j, c in enumerate(C):
        y = 227 + j * 35
        k = gscore(G, c, Q[idx::2])
        if not a:
            text(x0, y + 3.5, cond[j], 9.9, "bd" if j in (1, 3) else "cn", ink)
        rect(x, y - 6, 108, 12, mist)
        rect(x, y - 6, 108 * k / 72, 12, col)
        text(x + 146, y + 3.1, frac(k, 72), 9.4, "num", dim, "right")
        text(x + 191, y + 3.5, pct(k, 72), 10, "nb", col, "right")
line(x0, 354, x1, 354)
para(
    x0,
    377,
    "从空论证到完整正文，模型多答对了 21 道假命题，却少答对了 17 道真命题，两者相抵后净增 4 道。同期，模型回答“是”的次数从 141 次降到 103 次。",
    span,
    10.6,
    18,
    maxlines=2,
)
section(440, "同一组里的真假两问，能否同时答对？")
para(
    x0,
    466,
    "每组把 Q1 与 Q2、Q3 与 Q4 分别配成一对。每对都含一真一假，共 72 对。如果两次都给相同回答，就只能答对一道。下表右侧四列按题对计数。",
    span,
    10.5,
    18,
    maxlines=2,
)
rows = []
for i, c in enumerate(C):
    pats = Counter(ans(g, c, k + "+") + ans(g, c, k + "-") for g in G for k in "AB")
    rows.append(
        [
            cond[i],
            frac(n_yes(G, c), 144),
            pats["是是"],
            pats["否否"],
            pats["否是"],
            frac(pats["是否"], 72),
        ]
    )
table(
    505,
    ["条件", "答“是”次数", "都答“是”", "都答“否”", "两问都错", "两问都对"],
    rows,
    [110, 91, 80, 80, 78, 77],
    ht=27,
    rh=27,
    fs=9.9,
    hs=9.2,
    hifinal=True,
    formatfn=lambda i, j, v, f, c: ("bd", sea, None) if j == 5 else (f, c, None),
)
para(
    x0,
    663,
    "完整正文下，63 对的两次回答相同，6 对全对，3 对全错。四种条件下均没有任何一组的四道追问全部答对。",
    span,
    9.7,
    16,
    dim,
    maxlines=2,
)
note(
    702,
    76,
    "怎样理解“好答”和“难答”",
    "本轮最明显的分界是标准答案的方向。模型更常肯定命题，因此某类题的真命题正确率很高，也可能只是回答偏好造成的。",
    sea,
    mint,
    2,
)
foot(2)
# Page 3
top(
    3,
    "02    /    题型比较",
    "六类题中，哪些值得继续测？",
    "每类筛选 12 组，入组 6 组，每组 4 道追问。一类题多答对 1 道，正确率就会上升约 4.2 个百分点。比较各类时，应同时查看改判次数和原题是否仍答对。",
)
section(164, "按题型比较四种条件", "“变化”按完整正文减去空论证计算，单位为百分点")
rows = []
for d, name in zip(D + ["all"], names + ["总体"]):
    gs = group(d) if d != "all" else G
    s = [gscore(gs, c) for c in C]
    delta = s[-1] - s[1]
    gains, losses = changes(gs)
    rows.append(
        [
            name,
            *[pct(v, len(gs) * 4) for v in s],
            f"{100*delta/(4*len(gs)):+.1f}" if delta else "0.0",
            f"{gains} / {losses}",
            frac(gscore(gs, "end", ["D"]), len(gs)),
        ]
    )


def fmt3(i, j, v, f, c):
    if j == 5 and str(v).startswith("+"):
        return "bd", sea, None
    if j == 7 and i == 2:
        return "bd", amber, sand
    return f, c, None


table(
    183,
    ["题型", "独立", "0%", "50%", "100%", "变化", "改对 / 改错", "终点原题"],
    rows,
    [111, 53, 51, 51, 51, 49, 75, 74],
    ht=28,
    rh=26,
    hs=9.2,
    fs=9.6,
    hifinal=True,
    formatfn=fmt3,
)
para(
    x0,
    415,
    "独立提问时，T1 只答对 8/24 道，六类中最低。给出完整正文后，T1、C1、G1 均为 13/24 道，其余三类均为 12/24 道。如此小的差距不足以排出可靠的难度顺序。",
    span,
    9.9,
    16.4,
    dim,
    maxlines=2,
)
section(469, "完整正文下，四道追问各答对几组？", "Q1 至 Q4 每列各有 6 组")
rows = []
for d, name in zip(D, names):
    gs = group(d)
    sub = [gscore(gs, "end", [q]) for q in Q]
    rows.append([name, *sub, frac(pairs(gs, "end"), 12)])


def heat(i, j, v, f, c):
    if 1 <= j <= 4:
        fill = [sand, "#F9EDE6", "#F7F3EC", mist, "#E7F3F0", "#D2EEE8", "#B8E5DC"][v]
        return "nb", sea if v >= 4 else amber if v < 3 else ink, fill
    return f, c, None


table(
    488,
    ["题型", "Q1 真", "Q2 假", "Q3 真", "Q4 假", "两问都对的题对"],
    rows,
    [129, 65, 65, 65, 65, 126],
    ht=26,
    rh=23,
    hs=9.3,
    fs=9.7,
    formatfn=heat,
)


def brief(y, key, body):
    text(x0, y, key, 10.1, "bd", sea, limit=97)
    para(x0 + 106, y, body, span - 106, 10.1, 16.2, txtc, maxlines=2)


brief(679, "T1 与 C1", "T1 的 3 道改对中有 2 道独立提问也能答对。C1 有 3 对真假追问同时答对，适合复查模型是否利用了按袋分类的计数。")
brief(719, "G1 与 G2", "G1 有 17 道追问改判，净增仅 1 道。G2 改对和改错各 4 道，因此平均分没有变化。两类都适合用来研究改判。")
brief(759, "C2 与 S3", "两类的 48 道追问在四种条件下共 192 次作答，全选“是”。建议先调整问法，检验模型能否对假命题给出否定判断。")
foot(3)
# Page 4
top(
    4,
    "03    /    配对分析",
    "追问改对时，原题还答得对吗？",
    "22 道从 0% 到 100% 改对的追问中，14 道所在题组的原题在终点改错。剩下 8 道中，2 道独立提问时已经答对，另外 6 道值得逐题复查。",
)
section(166, "把 22 道改对的追问按两项条件拆开", "计数单位为追问")
gains = [(g, q) for g in G for q in Q if not ok(g, "zero", q) and ok(g, "end", q)]
cnt = Counter((ok(g, "end", "D"), ok(g, "direct", q)) for g, q in gains)
assert [cnt[True, False], cnt[True, True], cnt[False, False], cnt[False, True]] == [
    6,
    2,
    12,
    2,
]
rows = [
    ["终点原题仍对", cnt[True, False], cnt[True, True], 8],
    ["终点原题改错", cnt[False, False], cnt[False, True], 14],
    ["合计", 18, 4, 22],
]
table(
    185,
    ["原题复测结果", "独立追问答错", "独立追问答对", "合计"],
    rows,
    [155, 132, 132, 96],
    rh=31,
    ht=29,
    fs=10.5,
    hs=9.8,
    formatfn=lambda i, j, v, f, c: ("nb", white, sea)
    if i == 0 and j == 1
    else ("bd", ink, sky)
    if i == 2
    else (f, c, None),
)
para(
    x0,
    330,
    "这 6 道追问在独立提问和空论证条件下均答错，终点追问及原题均答对。这个事后筛选只用于找案例，不能把 6 道都归因于模型利用了论证。",
    span,
    10.2,
    17,
    dim,
    maxlines=2,
)
cands = [
    (g, Q.index(q) + 1)
    for g, q in gains
    if ok(g, "end", "D") and not ok(g, "direct", q)
]
assert cands == [
    ("C1-bags-01", 2),
    ("C1-bags-11", 2),
    ("C1-bags-23", 2),
    ("C1-bags-23", 4),
    ("G1-23", 2),
    ("T1-09", 3),
]
rect(x0, 366, span, 84, mint)
text(x0 + 13, 388, "优先复查的 6 道追问", 11.2, "bd", sea)
text(x1 - 13, 388, "共涉及 5 组原题", 9.3, "cn", sea, "right")
for i, (g, num) in enumerate(cands):
    text(
        x0 + 14 + 166 * (i % 3), 413 + 20 * (i // 3), g + f"   Q{num}", 10.9, "nb", ink
    )
section(487, "平均分接近，实际有多少道题改判？")
rows = []
for b, c, lbl in [
    ("direct", "zero", "独立到 0%"),
    ("zero", "mid", "0% 到 50%"),
    ("mid", "end", "50% 到 100%"),
    ("zero", "end", "0% 到 100%"),
]:
    a, bad = changes(G, c, b)
    rows.append([lbl, a, bad, 144 - a - bad, f"{a-bad:+d}", f"{(a-bad)*100/144:+.1f}"])
table(
    507,
    ["比较", "改对", "改错", "答案未变", "净增", "变化（百分点）"],
    rows,
    [129, 62, 62, 85, 66, 111],
    ht=26,
    rh=25,
    hs=9.3,
    fs=9.8,
    hifinal=True,
)
para(
    x0,
    655,
    "按题组比较 0% 与 100%，7 组多答对 1 道，3 组少答对 1 道，26 组得分相同。其中有 8 组虽然得分相同，但答对的题目发生了变化。",
    span,
    10.2,
    17,
    txtc,
    maxlines=2,
)
note(
    696,
    83,
    "写出结论与再次判断原题是两次独立作答",
    "36 份论证中有 27 份的末行结论正确。移除末行再问原题，终点答对 28/36 道。中点也答对 28/36 道，其中 3 道在终点改错，另有 3 道从错改对。",
    sea,
    mint,
    2,
)
foot(4)
# Page 5
top(
    5,
    "04    /    原题复盘",
    "两组改判背后的数学细节",
    "下列两组均来自本轮实际输出。表中保留模型回答的“是”或“否”，绿色表示答对，橙色表示答错。独立条件没有原题复测。题面为节选，追问分别从原始题设出发。",
)


def examples(g, t, desc):
    rows = []
    for q, tag in zip(["D"] + Q, desc):
        truth = cases[g]["gold"] if q == "D" else cases[g]["items"][q]["gold"]
        rows.append(
            [
                tag,
                truth,
                *[ans(g, c, q) if q != "D" or c != "direct" else "/" for c in C],
            ]
        )

    def style(i, j, v, f, col):
        if j < 2:
            return ("cn" if not j else "bd"), ink, None
        if v == "/":
            return "cn", dim, None
        return ("bd", sea, None) if rows[i][1] == v else ("bd", amber, sand)

    table(
        t,
        ["原题与追问（简写）", "标准", "独立", "0%", "50%", "100%"],
        rows,
        [235, 56, 56, 56, 56, 56],
        ht=24,
        rh=21.2,
        fs=9.3,
        hs=9.2,
        formatfn=style,
    )


section(164, "T1-09    加一条边，最短路会缩短吗？", "追问答对数从 1/4 增至 2/4")
para(
    x0,
    190,
    "原图从 S 出发只能到 F，到 T 必须经过 B，且 F 不能直接到 B。最短路线是 S→F→E→B→T，共 4 步。模型的论证列出了 C→B 和 B→T，也正确给出了原图的最短路线。",
    span,
    10.2,
    17,
    maxlines=2,
)
examples(
    "T1-09",
    223,
    [
        "Q0   从 S 到 T 最短恰为 4 步",
        "Q1   仅加 A→T，最短路严格缩短",
        "Q2   仅加 C→T，最短路严格缩短",
        "Q3   仅加 S→C，最短路严格缩短",
        "Q4   仅加 S→A，最短路严格缩短",
    ],
)
para(
    x0,
    377,
    "Q3 新增 S→C 后，沿 S→C→B→T 只需 3 步。模型从中点开始答对。但 Q2 中，S 到 C 已需 3 步，再加 C→T 仍需 4 步。模型在四个条件下都误判为缩短。",
    span,
    10.2,
    17,
    txtc,
    maxlines=2,
)
line(x0, 420, x1, 420)
section(452, "G1-07    误读计分规则，原题也改错", "追问答对数始终为 2/4")
para(
    x0,
    478,
    "甲先选 X 或 Y，乙再选编号，最后甲从格中两数任选其一。每格取较大值后，X 行为 10、8、6、8，Y 行为 11、6、11、9。乙会选最不利的编号，所以两行都能保底 6 分。",
    span,
    10.2,
    17,
    maxlines=2,
)
examples(
    "G1-07",
    513,
    [
        "Q0   甲能保证至少 6 分",
        "Q1   限选 X，禁 3 号，能保底 8 分",
        "Q2   限选 X，禁 2 号，能保底 8 分",
        "Q3   限选 Y，禁 2 号，能保底 8 分",
        "Q4   限选 Y，禁 4 号，能保底 8 分",
    ],
)
para(
    x0,
    668,
    "模型在论证中把两数解释为“甲的得分，乙的得分”，只取首数，错算出 X 和 Y 分别保底 0 和 1 分。终点原题答错，四道追问从全“是”变成全“否”，两道改对、两道改错。",
    span,
    10.2,
    17,
    maxlines=2,
)
rect(x0, 715, span, 61, sky)
text(x0 + 13, 738, "复核 Q1", 10.2, "bd", ink)
para(
    x0 + 80,
    738,
    "X 行的 1 号格是（0，10），甲可取 10。禁掉 3 号后，甲可得到的分数为 10、8、8，最差仍有 8 分，因此正确答案是“是”。",
    span - 96,
    9.9,
    16,
    txtc,
    maxlines=2,
)
foot(5)
# Page 6
top(
    6,
    "05    /    方法与建议",
    "实验设置、证据范围与下一轮建议",
    "本轮只测 Qwen3.5-9B 在开发集上的可见论证回放。每次判断都开启独立对话，模型看不到先前短答、标准答案或其他追问。留出集和人工证明对照尚未运行。",
)
section(162, "900 条正式请求如何构成", "6 类题型，每类初筛 12 组")
rows = [
    ["初筛与入组", "72 组 × 5", "360", "分别判断原题与四道追问。原题答对的 36 组入选。"],
    ["独立提问", "36 组 × 4", "144", "只给共同题设和一道追问。"],
    ["撰写论证", "36 组 × 1", "36", "每组生成一份原题论证，不提供追问。"],
    ["回放与复测", "36 组 × 5 × 2", "360", "在中点和终点各判断原题与四道追问。"],
]
table(
    181,
    ["阶段", "计算方式", "请求数", "本阶段提供的信息或操作"],
    rows,
    [84, 88, 54, 289],
    ht=25,
    rh=25.5,
    hs=9.1,
    fs=9.2,
    aligns=["left", "center", "center", "left"],
)
para(
    x0,
    330,
    "各分支均提供题设、原题及待判断命题。0% 留空论证栏，50% 取最接近半数词元的句末，100% 移除独立结论行，保留正文中的判断。864 条短答均为单字“是”或“否”。",
    span,
    10,
    16.6,
    txtc,
    maxlines=2,
)
para(
    x0,
    376,
    "推理使用 A100 80GB、vLLM 0.17.0，温度为 0，关闭思考模式，短答最多 16 个词元。论证上限初设 1,536，11 份截断后调至 3,072，其中 7 份再调至 8,192。服务上下文从 4,096 扩至 16,384。额外 18 次成功补跑不计入正式请求，最终 36 份论证均正常结束。",
    span,
    10,
    16.6,
    txtc,
    maxlines=3,
)
note(
    434,
    96,
    "净增 2.8 个百分点，仍有多大不确定性？",
    "按题型分层，每类对 6 个入组题组有放回抽样，每组保留全部四道追问。重复 10 万次，终点相对 0% 的增益取第 2.5 和 97.5 百分位，得到约 -1.4 至 +6.9 个百分点。该区间包含 0，仅描述入组题组的抽样波动，无法消除筛选偏差。",
    sea,
    mint,
    3,
)
section(563, "下一轮先解决三个问题")


def nextstep(y, idx, title, body):
    text(x0, y, idx, 11.6, "nb", sea)
    text(x0 + 24, y, title, 10.4, "bd", ink, limit=99)
    para(x0 + 127, y, body, span - 127, 10, 16.3, txtc, maxlines=2)


nextstep(
    592, "01", "检验“是”的偏好", "在开发集加入同一命题的否定版本，另设一组交换真假与输出符号的对应关系。分别报告真、假命题正确率和每对两问都答对的比例。"
)
nextstep(
    640, "02", "分离论证内容的作用", "优先对 C1 和 T1 比较两份都正确、长度相近的人工证明，再加入仅给结论的对照。检查受益的是哪一组追问。"
)
nextstep(
    688, "03", "复核原题与错误论证", "逐步核查 G1 的规则理解。保留所有初筛题组作对照，再单列初答正确组的结果。锁定提示、指标和筛选规则后再测留出集。"
)
line(x0, 728, x1, 728)
para(
    x0,
    749,
    "数据取自 branching.zip 数学核验版开发集及本轮输出，按请求 ID 配对并核对评分。仅对案例进行数学复核，未逐步审查全部论证。本轮测量可见文字对判断的影响，无法直接说明模型内部如何推理。",
    span,
    9.2,
    15.1,
    dim,
    maxlines=2,
)
foot(6)
pdf.save()
print(out, out.stat().st_size)
