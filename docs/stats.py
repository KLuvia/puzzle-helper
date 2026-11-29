import csv, collections, itertools, io, os

MAP = {
    # L0 元层
    "源码": ("L0", "源码与页面结构"), "站内搜索": ("L0", "源码与页面结构"),
    "网络档案馆": ("L0", "源码与页面结构"),
    # L1 文本密码
    "凯撒": ("L1", "凯撒/位移"), "Atbash": ("L1", "Atbash/镜像"),
    "替换": ("L1", "单表替换"), "混沌密码": ("L1", "Chaocipher"),
    "虚无密码": ("L1", "Nihilist/方阵"), "猪圈密码": ("L1", "猪圈/图形替换"),
    "四角号码": ("L1", "汉字编码"), "换位": ("L1", "换位/栅栏"),
    "倒读": ("L1", "换位/栅栏"), "书码": ("L1", "书码/文献索引"),
    "数谜": ("L1", "逻辑谜题"), "填字": ("L1", "逻辑谜题"),
    "索书号": ("L1", "书码/文献索引"), "书号": ("L1", "书码/文献索引"),
    # L2 编码
    "摩斯": ("L2", "摩斯电码"), "Base64": ("L2", "Base 系列"),
    "二进制": ("L2", "二进制/电传码"), "电传码": ("L2", "二进制/电传码"),
    "盲文": ("L2", "盲文/触觉码"), "如尼": ("L2", "自造/古文字"),
    "人造文字": ("L2", "自造/古文字"), "手机九键": ("L2", "键盘类编码"),
    "零宽字符": ("L2", "零宽/不可见字符"), "密码": ("L2", "明文口令"),
    "文本隐写": ("L2", "文本隐写"), "隐藏文本": ("L2", "文本隐写"),
    # L3 结构
    "网格": ("L3", "网格/坐标提取"), "首尾字母": ("L3", "首尾字/藏头"),
    "藏头": ("L3", "首尾字/藏头"), "分布式碎片": ("L3", "碎片分发/拼合"),
    "元谜题": ("L3", "元谜题/meta"), "星图": ("L3", "网格/坐标提取"),
    "路径规划": ("L3", "网格/坐标提取"), "规则怪谈": ("L3", "规则/约束推理"),
    # L4 感官
    "频域": ("L4", "图像频域"), "音频频谱": ("L4", "音频频谱/声谱"),
    "音频": ("L4", "音频内容"), "音频倒放": ("L4", "音频倒放"),
    "叠图": ("L4", "图像叠加/比对"), "水印": ("L4", "图像叠加/比对"),
    "视觉错位": ("L4", "视觉错位"), "色号": ("L4", "颜色/色阶"),
    "LSB": ("L4", "图像位级隐写"), "文件拼接": ("L4", "文件拼接/polyglot"),
    "视频帧": ("L4", "视频帧/时间码"), "亮度": ("L4", "图像亮度/曝拉"),
    "图片旋转": ("L4", "图像几何变换"), "图片": ("L4", "图像叠加/比对"),
    "图片替换": ("L4", "图像叠加/比对"), "SSTV": ("L4", "SSTV 图像传输"),
    "视频": ("L4", "视频帧/时间码"),
    # L5 现实/界面
    "URL路径": ("L5", "URL 路径/域名"), "虚拟网站": ("L5", "URL 路径/域名"),
    "社交账号": ("L5", "社交账号/人设"), "论坛": ("L5", "社交账号/人设"),
    "BBS": ("L5", "社交账号/人设"), "社群潜伏": ("L5", "社交账号/人设"),
    "线下实体": ("L5", "线下实体/地点"), "线下地点": ("L5", "线下实体/地点"),
    "软盘": ("L5", "线下实体/地点"), "电话": ("L5", "电话/语音"),
    "邮件": ("L5", "邮件"), "坐标": ("L5", "地理坐标"),
    "二维码": ("L5", "二维码"), "游戏内交互": ("L5", "游戏内交互"),
    "隐藏音符": ("L5", "游戏内交互"), "陀螺仪": ("L5", "游戏内交互"),
    "试玩版": ("L5", "游戏内交互"), "H5": ("L5", "H5/网页活动"),
    # L6 密码学
    "加密算法": ("L6", "对称/非对称加密"), "异或": ("L6", "XOR"),
    "XOR": ("L6", "XOR"), "密码学": ("L6", "对称/非对称加密"),
    "质数": ("L6", "数论/质数"),
}

rows = []
_here = os.path.dirname(os.path.abspath(__file__))
with io.open(os.path.join(_here, "arg_records.tsv"), encoding="utf-8") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        row["tags"] = [t.strip() for t in row["tags"].split(";") if t.strip()]
        rows.append(row)

N = len(rows)
unmapped = {t for r in rows for t in r["tags"]} - set(MAP)
print("未映射标签:", unmapped or "无")
print("样本总数:", N)

layer = collections.Counter()
tech = collections.Counter()
layers_of = {}
for r in rows:
    ls, ts = set(), set()
    for t in set(r["tags"]):
        L, T = MAP[t]
        ls.add(L); ts.add(T)
    layers_of[r["name"]] = ls
    for L in ls: layer[L] += 1
    for T in ts: tech[T] += 1

print("\n=== 七层覆盖率（占 56 条） ===")
for L, c in sorted(layer.items()):
    print("%-3s %2d  %5.1f%%  %s" % (L, c, c/N*100, "█"*int(c/N*50)))

print("\n=== 合并后技法频次 ===")
for t, c in tech.most_common():
    print("%-18s %2d  %5.1f%%" % (t, c, c/N*100))

print("\n=== 每条平均覆盖层数 ===")
print(round(sum(len(v) for v in layers_of.values())/N, 2))

print("\n=== 按年代 ===")
def dec(y): return "%d0s" % (int(y)//10*10)
for k, c in sorted(collections.Counter(dec(r["year"]) for r in rows).items()):
    print("%-6s %d" % (k, c))

print("\n=== 按类型 ===")
for k, c in collections.Counter(r["kind"] for r in rows).most_common():
    print("%-8s %d" % (k, c))

print("\n=== 高复杂度案例（层数≥5） ===")
for n, v in sorted(layers_of.items(), key=lambda x: -len(x[1]))[:12]:
    print("%-24s %d 层 %s" % (n, len(v), "".join(sorted(v))))
