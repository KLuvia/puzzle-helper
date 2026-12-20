#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
puzzle_tool.py -- puzzle-helper 的本地解谜工具箱

设计原则
  1. 只用标准库，装了 numpy / Pillow 才启用 FFT 与图像分析（缺库时给安装提示，不崩）。
  2. 每个子命令都能被 Agent 直接调用，输出既可人读也可 --json 机读。
  3. `detect` 是入口：给一段来路不明的文本，先判断"它属于哪一层"。

用法
  python puzzle_tool.py detect ".... . .-.. .-.. ---"
  python puzzle_tool.py caesar "Wkh txlfn eurzq ira"
  python puzzle_tool.py atbash "Lmob Xszlh zgyzhs"
  python puzzle_tool.py morse ".... . .-.. .-.. ---"
  python puzzle_tool.py rail "OOTUOYEVOLI"
  python puzzle_tool.py base "aGVsbG8="
  python puzzle_tool.py zw "text with invisible chars"
  python puzzle_tool.py freq "longenglishstring"
  python puzzle_tool.py grid "ABCDEFGHIJKLMNOP" --cols 4
  python puzzle_tool.py meta suspicious.png
  python puzzle_tool.py xor "wordA" "wordB"
  python puzzle_tool.py snapshot site.com --year 1999
  python puzzle_tool.py hashcheck "原文" --expect 3a7bd3e2
  python puzzle_tool.py seqgap "23,29,31,37,43,47,53,59"
  python puzzle_tool.py fft blackhole.png -o spectrum.png

所有子命令都支持 `-f FILE` 从文件读入，`--json` 输出结构化结果。
"""

import argparse
import base64
import binascii
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------- 统计评分

EN_FREQ = {
    "E": 12.70, "T": 9.06, "A": 8.17, "O": 7.51, "I": 6.97, "N": 6.75,
    "S": 6.33, "H": 6.09, "R": 5.99, "D": 4.25, "L": 4.03, "C": 2.78,
    "U": 2.76, "M": 2.41, "W": 2.36, "F": 2.23, "G": 2.02, "Y": 1.97,
    "P": 1.93, "B": 1.29, "V": 0.98, "K": 0.77, "J": 0.15, "X": 0.15,
    "Q": 0.10, "Z": 0.07,
}

COMMON_WORDS = set("""
THE AND ING YOU THAT OF TO IN IS IT FOR NOT WITH ARE THIS BE ON AS AT BUT BY
FROM OR HAVE AN THEY WHICH ONE ALL WAS WERE WHEN THERE CAN MORE IF WILL OUT
SO SAID WHAT UP ITS ABOUT INTO THAN THEM COULD ONLY OTHER NEW SOME THESE THEN
NOW LOOK MAKE LIKE TIME JUST KNOW TAKE PEOPLE GO BACK TURN WORLD HOME TRUE
I YOU HE SHE WE ME MY YOUR HIS HER OUR THEIR WHAT WHO HOW WHY ALL ANY
""".split())

# 常见 ARG / 解谜答案词，命中即强烈提示解对了
THEMATIC = set("""
SHADOW LIGHT WORLD MIRAGE CHAOS FOOL TRUTH LIE DOOR KEY HIDDEN SECRET
REMEMBER FORGET REALITY DREAM AWAKE GATE PATH MASTER ORACLE SIGNAL NOISE
""".split())


def letters_only(text):
    return [c for c in text.upper() if "A" <= c <= "Z"]


# 英语高频双字母组合，用于判别"这段字母到底像不像英文"
EN_BIGRAMS = set("""
TH HE IN ER AN RE ON AT EN ND TI ES OR TE OF ED IS IT AL AR ST TO NT NG SE
HA AS OU IO LE VE CO ME DE HI RI RO IC NE EA RA CE LI CH LL BE MA SI OM UR
CA EL TA LA NS IL DI FO TR OS AC EM IM OT SU CK PL SO AP UN QU
""".split())


def bigram_ratio(text):
    """英语双字母组合命中率。明文一般 ≥0.30，密文通常 <0.12。"""
    up = "".join(letters_only(text))
    if len(up) < 3:
        return 0.0
    bg = [up[i:i + 2] for i in range(len(up) - 1)]
    return sum(1 for b in bg if b in EN_BIGRAMS) / len(bg)


def score_english(text):
    """越高越像英文：双字母组合命中率 + 真实单词比例 - 字母分布偏离。"""
    letters = letters_only(text)
    if len(letters) < 3:
        return -99.0
    n = len(letters)
    cnt = Counter(letters)
    chi = 0.0
    for ch, pct in EN_FREQ.items():
        exp = pct / 100.0 * n
        obs = cnt.get(ch, 0)
        chi += (obs - exp) ** 2 / (exp + 1e-9)
    chi_per = chi / n

    words = re.findall(r"[A-Z]{2,}", text.upper())
    hit = sum(len(w) for w in words if w in COMMON_WORDS)
    thematic = sum(len(w) for w in words if w in THEMATIC)
    word_ratio = (hit + 2.5 * thematic) / n

    return 2.2 * bigram_ratio(text) + 2.0 * word_ratio - 0.45 * chi_per


def index_of_coincidence(text):
    """单表替换的 IOC 约 0.066；多表/随机化会明显偏低。"""
    letters = letters_only(text)
    n = len(letters)
    if n < 2:
        return 0.0
    cnt = Counter(letters)
    return sum(v * (v - 1) for v in cnt.values()) / (n * (n - 1))


def is_printable_ratio(data, thresh=0.85):
    if not data:
        return 0.0
    ok = sum(1 for b in data if 32 <= b < 127 or b in (9, 10, 13))
    return ok / len(data)


def preview(data, limit=120):
    try:
        s = data.decode("utf-8")
    except UnicodeDecodeError:
        s = data.decode("latin-1")
    s = s.replace("\r", " ").replace("\n", "\\n")
    return s[:limit] + ("..." if len(s) > limit else "")


# ---------------------------------------------------------------- 读取输入

def read_input(args, positional=True):
    if getattr(args, "file", None):
        with open(args.file, "rb") as f:
            raw = f.read()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1")
    if positional and getattr(args, "text", None) is not None:
        return args.text
    return sys.stdin.read()


# ---------------------------------------------------------------- 子命令

def cmd_detect(args):
    s = read_input(args)
    cands = analyse(s)
    if args.json:
        print(json.dumps({"length": len(s), "candidates": cands}, ensure_ascii=False, indent=2))
        return
    print(f"输入长度 {len(s)} 字符")
    if not s.strip():
        print("输入为空")
        return
    print("\n候选（按可能性排序）：")
    for i, c in enumerate(cands, 1):
        print(f"  [{i}] {c['name']}  [{c['layer']}]  置信度 {c['confidence']}")
        print(f"      依据：{c['reason']}")
        print(f"      下一步：{c['next']}")
    if not cands:
        print("  没有识别出已知模式——按 L0 元层处理：查源码、文件名、EXIF、上下文。")


def cmd_caesar(args):
    s = read_input(args)
    if args.shift is not None:
        print(decode_caesar(s, args.shift))
        return
    rows = []
    for n in range(26):
        d = decode_caesar(s, n)
        rows.append((score_english(d), n, d))
    rows.sort(reverse=True)
    if args.json:
        print(json.dumps([{"shift": n, "score": round(sc, 3), "text": d}
                          for sc, n, d in rows], ensure_ascii=False, indent=2))
        return
    print("位移 得分   解读")
    for sc, n, d in rows[: args.top]:
        print(f"{n:>4} {sc:>7.2f}  {d}")
    print("\n提示：负数位移（如 -7）= 正数位移 19；Atbash 不是位移，用 atbash 子命令。")


def decode_caesar(s, n):
    out = []
    for c in s:
        if "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 + n) % 26 + 65))
        elif "a" <= c <= "z":
            out.append(chr((ord(c) - 97 + n) % 26 + 97))
        else:
            out.append(c)
    return "".join(out)


def cmd_atbash(args):
    s = read_input(args)
    out = []
    for c in s:
        if "A" <= c <= "Z":
            out.append(chr(90 - (ord(c) - 65)))
        elif "a" <= c <= "z":
            out.append(chr(122 - (ord(c) - 97)))
        else:
            out.append(c)
    print("".join(out))


MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F",
    "--.": "G", "....": "H", "..": "I", ".---": "J", "-.-": "K", ".-..": "L",
    "--": "M", "-.": "N", "---": "O", ".--.": "P", "--.-": "Q", ".-.": "R",
    "...": "S", "-": "T", "..-": "U", "...-": "V", ".--": "W", "-..-": "X",
    "-.--": "Y", "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9",
    ".-.-.-": ".", "--..--": ",", "..--..": "?", ".----.": "'", "-.-.--": "!",
    "-..-.": "/", "-.--.": "(", "-.--.-": ")", ".-...": "&", "---...": ":",
    "-.-.-.": ";", "-...-": "=", ".-.-.": "+", "-....-": "-", "..--.-": "_",
    ".-..-.": '"', "...-..-": "$", ".--.-.": "@",
}


def normalize_morse(s):
    trans = {"·": ".", "•": ".", "∙": ".", "．": ".", "。": ".", "⋅": ".",
             "−": "-", "–": "-", "—": "-", "―": "-", "‐": "-", "－": "-", "_": "-"}
    for k, v in trans.items():
        s = s.replace(k, v)
    return s


def cmd_morse(args):
    s = normalize_morse(read_input(args))
    tokens = re.split(r"\s*[/|,;]\s*|\s{2,}|\n", s.strip())
    if len(tokens) == 1 and " " in s:
        tokens = s.split()
    decoded = []
    unknown = []
    for t in tokens:
        t = t.strip()
        if not t:
            continue
        if " " in t:
            decoded.append("".join(MORSE.get(x, "?") for x in t.split()))
            continue
        if t in MORSE:
            decoded.append(MORSE[t])
        else:
            # 逐符号当单字符摩斯再拼（如 ...-..- 无分隔）
            decoded.append("".join(MORSE.get(ch, "?") for ch in t))
            unknown.append(t)
    text = " ".join(decoded)
    if args.json:
        print(json.dumps({"text": text, "tokens": len(tokens),
                          "unparsed": unknown}, ensure_ascii=False, indent=2))
        return
    print(text)
    if unknown:
        print(f"\n注意：{len(unknown)} 组无法整体匹配（可能是无分隔的连写），已逐字符降级处理。")
        print("若结果是乱码：检查点划定义是否颠倒，或分隔符是否被当成数据。")


def cmd_rail(args):
    s = read_input(args)
    raw = s.replace(" ", "")
    rows = []
    hi = args.max_fence or 12
    hi = max(3, min(hi, len(raw) // 2 + 1))
    seen = set()
    for n in range(2, hi):
        for mode, label in (("concat", "行拼接"), ("interleave", "交替取样")):
            d = rail_decode(raw, n, mode)
            if d in seen:
                continue
            seen.add(d)
            rows.append((score_english(d), n, d, label))
    rows.sort(key=lambda r: (-r[0], r[1], r[3]))
    if args.json:
        print(json.dumps([{"fence": n, "mode": label, "score": round(sc, 3), "text": d}
                          for sc, n, d, label in rows], ensure_ascii=False, indent=2))
        return
    print("栅栏数 变体       得分   解读")
    for sc, n, d, label in rows[: args.top]:
        flag = "  <= " if sc > 0.4 else ""
        print(f"{n:>6} {label:<8} {sc:>7.2f}  {d}{flag}")
    print(f"\nIOC(原文) = {index_of_coincidence(raw):.4f}"
          f"（英文单表约 0.066；换位不改变字母集合，所以 IOC 不变）")


def rail_decode(s, n, mode="concat"):
    """栅栏还原，两种常见变体：

    concat    密文 = 逐行拼接（标准 rail fence）
    interleave 密文 = 按锯齿顺序交替取样（2009 贴吧那套「前6后5交错读」）
    """
    pattern = list(range(n)) + list(range(n - 2, 0, -1))
    L = len(s)
    if mode == "interleave":
        idxs = [[] for _ in range(n)]
        for i in range(L):
            idxs[pattern[i % len(pattern)]].append(i)
        return "".join(s[i] for r in range(n) for i in idxs[r])

    counts = [0] * n
    for i in range(L):
        counts[pattern[i % len(pattern)]] += 1
    rows, idx = [], 0
    for c in counts:
        rows.append(list(s[idx:idx + c]))
        idx += c
    ptr = [0] * n
    out = []
    for i in range(L):
        r = pattern[i % len(pattern)]
        out.append(rows[r][ptr[r]])
        ptr[r] += 1
    return "".join(out)


def cmd_base(args):
    s = read_input(args).strip().replace("\n", "").replace(" ", "")
    results = []
    candidates = []
    b64u = s.replace("-", "+").replace("_", "/")
    if re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", s + "=" * ((4 - len(s) % 4) % 4)) and len(s) >= 8:
        candidates.append(("base64", s))
    if b64u != s and re.fullmatch(r"[A-Za-z0-9\\-_]*={0,2}", s):
        candidates.append(("base64url", b64u))
    if re.fullmatch(r"[A-Z2-7]*={0,6}", s) and len(s) >= 8:
        candidates.append(("base32", s))
    if re.fullmatch(r"[0-9A-Fa-f]+", s) and len(s) % 2 == 0 and len(s) >= 8:
        candidates.append(("hex", s))
    if re.fullmatch(r"[01]+", s) and len(s) % 8 == 0:
        candidates.append(("binary", s))

    for name, payload in candidates:
        try:
            if name == "base64":
                data = base64.b64decode(payload + "=" * ((4 - len(payload) % 4) % 4), validate=False)
            elif name == "base64url":
                data = base64.urlsafe_b64decode(payload + "=" * ((4 - len(payload) % 4) % 4))
            elif name == "base32":
                data = base64.b32decode(payload + "=" * ((8 - len(payload) % 8) % 8))
            elif name == "hex":
                data = bytes.fromhex(payload)
            else:
                data = bytes(int(payload[i:i + 8], 2) for i in range(0, len(payload), 8))
        except Exception as e:  # noqa: BLE001
            results.append({"encoding": name, "error": str(e)})
            continue
        results.append({
            "encoding": name,
            "printable_ratio": round(is_printable_ratio(data), 3),
            "preview": preview(data),
            "hex_head": data[:24].hex(),
        })

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    if not results:
        print("没有匹配到 base64 / base32 / hex / binary 的结构。")
        print("检查：是否被二次包装（套了多层），或字符集被替换（如 0/O、1/l 混淆）。")
        return
    for r in results:
        if "error" in r:
            print(f"[{r['encoding']}] 解码失败：{r['error']}")
        else:
            print(f"[{r['encoding']}] 可打印率 {r['printable_ratio']}")
            print(f"    {r['preview']}")
            print(f"    hex: {r['hex_head']}")


ZW_MAP = {"\u200b": "0", "\u200c": "1", "\u200d": "|", "\ufeff": "|",
          "\u2060": "|", "\u00ad": "|", "\u180e": "|"}
ZW_NAMES = {"\u200b": "ZWSP", "\u200c": "ZWNJ", "\u200d": "ZWJ",
            "\ufeff": "BOM", "\u2060": "WJ", "\u00ad": "SHY", "\u180e": "MVS"}


def cmd_zw(args):
    s = read_input(args)
    found = [(i, ch) for i, ch in enumerate(s) if ch in ZW_MAP]
    if args.json:
        print(json.dumps({"count": len(found),
                          "breakdown": {ZW_NAMES.get(c, hex(ord(c))): n
                                        for c, n in Counter(c for _, c in found).items()},
                          "positions": [i for i, _ in found][:200]}, ensure_ascii=False, indent=2))
        return
    if not found:
        print("未发现零宽字符。")
        print("扩展排查：U+200B/C/D、U+FEFF、U+2060、U+00AD、U+180E，以及同形字"
              "（西里尔 а/е/о 伪装拉丁 a/e/o）、连字符 U+2010~2015。")
        return
    print(f"发现 {len(found)} 个隐藏字符，位于 {len(set(i for i, _ in found))} 个位置")
    for name, n in Counter(ZW_NAMES.get(c, hex(ord(c))) for _, c in found).items():
        print(f"  {name}: {n}")
    stream = "".join(ZW_MAP[c] for _, c in found)
    print(f"\n原始流：{stream[:160]}")

    # 尝试 1：B=0 / C=1 二进制
    bits = stream.replace("|", "")
    if set(bits) <= {"0", "1"} and len(bits) >= 8:
        for cut in (8,):
            usable = bits[: len(bits) // cut * cut]
            data = bytes(int(usable[i:i + cut], 2) for i in range(0, len(usable), cut))
            print(f"\n[尝试1] 按 {cut} 位二进制 → {preview(data)}")

    # 尝试 2：B=点 / C=划 / D=分隔 → 摩斯（只在确实出现分隔符时才有意义）
    if "|" in stream:
        groups = [g for g in stream.split("|") if g]
        if groups and set("".join(groups)) <= {"0", "1"}:
            morse_text = "".join(MORSE.get(g.replace("0", ".").replace("1", "-"), "?")
                                 for g in groups)
            print(f"[尝试2] B=点 C=划 D=分隔 → 摩斯 → {morse_text}")

    print("\n提示：两种映射都可能，用「解出来是否像英文/像 URL」来判断，不要只看第一行。")


def cmd_freq(args):
    s = read_input(args)
    letters = letters_only(s)
    if not letters:
        print("没有拉丁字母")
        return
    cnt = Counter(letters)
    n = len(letters)
    ioc = index_of_coincidence(s)
    if args.json:
        print(json.dumps({"n": n, "ioc": round(ioc, 4),
                          "freq": {k: round(v / n, 4) for k, v in cnt.most_common()}},
                         ensure_ascii=False, indent=2))
        return
    print(f"字母数 {n}  IOC = {ioc:.4f}  （英文单表≈0.066，维吉尼亚/多表≈0.038-0.048）")
    for ch, c in cnt.most_common(12):
        bar = "#" * int(c / n * 60)
        print(f"  {ch} {c:>4} {c/n:>6.1%} {bar}")
    if ioc > 0.060:
        print("\n判断：单表替换族（凯撒 / Atbash / 关键词替换 / 仿射），可用频率分析。")
    elif ioc > 0.050:
        print("\n判断：可能混有少量干扰字符，或文本较短（<200 字母时 IOC 不可靠）。")
    else:
        print("\n判断：多表或已被打散（维吉尼亚 / Chaocipher / 转置后仍应保持 IOC，故排除纯换位）。")
        print("换位密码不改变字母集合 → 如果 IOC 高但读不懂，优先试栅栏/列换位，而不是替换。")


def cmd_grid(args):
    s = read_input(args).replace("\n", "")
    cols = args.cols or int(math.ceil(math.sqrt(len(s))))
    print(f"{len(s)} 字符 / 每行 {cols} 列")
    for i in range(0, len(s), cols):
        print(s[i:i + cols])
    if args.rows:
        rows = args.rows
        print(f"\n按 {rows} 行逐列读：")
        grid = [s[i:i + cols] for i in range(0, len(s), cols)]
        out = []
        for c in range(cols):
            for r in range(len(grid)):
                if c < len(grid[r]):
                    out.append(grid[r][c])
        print("".join(out))


def cmd_meta(args):
    path = args.path
    data = open(path, "rb").read()
    info = {"file": os.path.abspath(path), "size": len(data), "magic": []}
    sigs = [
        (b"\x89PNG\r\n\x1a\n", "PNG"), (b"\xff\xd8\xff", "JPEG"),
        (b"GIF87a", "GIF87a"), (b"GIF89a", "GIF89a"), (b"RIFF", "RIFF(WAV/AVI/WebP)"),
        (b"PK\x03\x04", "ZIP/DOCX/APK"), (b"%PDF", "PDF"), (b"ID3", "MP3(ID3)"),
        (b"OggS", "OGG"), (b"fLaC", "FLAC"), (b"7z\xbc\xaf\x27\x1c", "7z"),
        (b"Rar!\x1a\x07", "RAR"), (b"\x1f\x8b", "GZIP"), (b"SQLite format 3", "SQLite"),
        (b"ELF", "ELF"), (b"MZ", "PE"), (b"BM", "BMP"), (b"ftyp", "MP4(ftyp)"),
    ]
    for sig, name in sigs:
        start = 0
        while True:
            i = data.find(sig, start)
            if i < 0:
                break
            info["magic"].append({"offset": i, "type": name})
            start = i + 1
            if len(info["magic"]) > 20:
                break

    # zlib 流粗探测
    zl = [m.start() for m in re.finditer(rb"\x78[\x01\x9c\xda]", data)][:8]
    info["zlib_candidates"] = zl

    # 可打印串
    strings = re.findall(rb"[\x20-\x7e]{6,}", data)
    info["strings"] = [s.decode("latin-1") for s in strings[:40]]

    # 图片额外信息
    if any(m["type"] in ("PNG", "JPEG", "GIF", "BMP") for m in info["magic"]):
        try:
            from PIL import Image
            im = Image.open(path)
            info["image"] = {"format": im.format, "size": im.size, "mode": im.mode}
            exif = getattr(im, "_getexif", lambda: None)()
            if exif:
                info["exif_tags"] = {str(k): str(v)[:80] for k, v in list(exif.items())[:25]}
        except Exception as e:  # noqa: BLE001
            info["image_error"] = f"{e}（pip install pillow 可启用）"

    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return

    print(f"文件 {info['file']}")
    print(f"大小 {info['size']} 字节")
    print("\n文件头出现位置：")
    for m in info["magic"]:
        tag = "  <== 疑似嵌套/拼接" if m["offset"] > 0 else ""
        print(f"  0x{m['offset']:08x}  {m['type']}{tag}")
    if len([m for m in info["magic"] if m["offset"] > 0]) > 0:
        print("  → 偏移非 0 的文件头是 polyglot（一张图里塞另一个文件）的典型特征。")
        print("    提取：dd if=file bs=1 skip=<offset> of=extracted.bin")
    if info["zlib_candidates"]:
        print(f"\nzlib 流候选偏移：{info['zlib_candidates']}")
    if "image" in info:
        print(f"\n图像 {info['image']['format']} {info['image']['size'][0]}x"
              f"{info['image']['size'][1]} {info['image']['mode']}")
        print("  → 尺寸本身可能是密码（宽高转 ASCII、比例对应网格行列数）。")
    if info.get("exif_tags"):
        print(f"EXIF 标签 {len(info['exif_tags'])} 个（见 --json）")
    print("\n可打印串（前 20）：")
    for s in info["strings"][:20]:
        print(f"  {s}")


def cmd_xor(args):
    a = args.a.encode()
    b = args.b.encode()
    if len(a) != len(b):
        print(f"长度不同（{len(a)} vs {len(b)}），按较短者截断。XOR 要求等长，"
              "否则先对齐或考虑用重复密钥。")
    n = min(len(a), len(b))
    out = bytes(x ^ y for x, y in zip(a[:n], b[:n]))
    res = {"hex": out.hex(), "printable_ratio": round(is_printable_ratio(out), 3),
           "preview": preview(out)}
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    print(f"hex      : {res['hex']}")
    print(f"可打印率 : {res['printable_ratio']}")
    print(f"预览     : {res['preview']}")
    print("\n若 hex 像 2f 2f 2f 或直接可读：说明它就是 URL 路径/明文（Arcaea 用法）。")
    print("自反律 A⊕B⊕B=A：拿同一密钥再异或一次可还原，多层密钥就靠这个串起来。")


def cmd_brutexor(args):
    data = read_input(args).encode("latin-1", "ignore")
    best = []
    for k in range(256):
        out = bytes(b ^ k for b in data)
        sc = score_english(out.decode("latin-1"))
        best.append((sc, k, out))
    best.sort(reverse=True)
    for sc, k, out in best[: args.top]:
        print(f"key=0x{k:02x} ({k:>3}) 得分 {sc:>7.2f}  {preview(out, 80)}")


def cmd_fft(args):
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        print("需要 numpy 与 Pillow：\n  pip install numpy pillow", file=sys.stderr)
        sys.exit(2)
    im = Image.open(args.image).convert(args.channel.upper())
    arr = np.asarray(im, dtype=float)
    if args.crop:
        x0, y0, x1, y1 = [int(v) for v in args.crop.split(",")]
        arr = arr[y0:y1, x0:x1]
    spec = np.fft.fftshift(np.fft.fft2(arr))
    mag = np.log1p(np.abs(spec))
    mag = (mag - mag.min()) / (mag.max() - mag.min() + 1e-9) * 255
    out = Image.fromarray(mag.astype("uint8"))
    scale = args.scale
    out = out.resize((out.width * scale, out.height * scale), Image.NEAREST)
    out.save(args.out)
    print(f"已输出对数幅度谱：{args.out}（{out.width}x{out.height}）")
    print("看法：文字/网格会在谱中心出现成组的亮点或十字；把 out 再放大、调对比度通常更清楚。")
    print("若谱面几乎全黑：图像太平滑，先做高通（减去模糊版）或换通道。")


def cmd_hide(args):
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        print("需要 numpy 与 Pillow：\n  pip install numpy pillow", file=sys.stderr)
        sys.exit(2)
    im = Image.open(args.image).convert("L")
    arr = np.asarray(im, dtype=float)
    spec = np.fft.fftshift(np.fft.fft2(arr))
    cx, cy = spec.shape[1] // 2, spec.shape[0] // 2
    r = args.radius
    mask = np.zeros_like(spec)
    mask[cy - r:cy + r, cx - r:cx + r] = 1
    spec = spec * mask
    recon = np.real(np.fft.ifft2(np.fft.ifftshift(spec)))
    recon = np.clip(recon, 0, 255)
    Image.fromarray(recon.astype("uint8")).save(args.out)
    print(f"已输出低通重建：{args.out}")
    print("低通保留结构，高通（1-mask）保留边缘/文字。两个方向都看一遍。")


# ---------------------------------------------------------------- 识别逻辑

def analyse(s):
    cands = []

    def add(name, layer, conf, reason, nxt):
        cands.append({"name": name, "layer": layer, "confidence": conf,
                      "reason": reason, "next": nxt})

    t = s.strip()
    if not t:
        return cands

    zw = [c for c in s if c in ZW_MAP]
    if zw:
        add("零宽字符隐写", "L2/L4", "高",
            f"含 {len(zw)} 个不可见字符（{', '.join(sorted({ZW_NAMES.get(c, '?') for c in zw}))}）",
            'puzzle_tool.py zw "<原文>"  → 同时试二进制与摩斯两种映射')

    core = normalize_morse(t)
    core_nospace = re.sub(r"\s+", "", core)
    if core_nospace and set(core_nospace) <= set(".-/|\\") and \
       "." in core_nospace and "-" in core_nospace:
        add("摩斯电码", "L2", "高",
            "仅由点/划与分隔符组成", 'puzzle_tool.py morse "..."')

    if re.fullmatch(r"[01\s]+", t) and len(re.sub(r"\s", "", t)) >= 8:
        add("二进制 / 五单位码", "L2", "中",
            "只含 0 和 1，长度规整", "puzzle_tool.py base（自动按 8 位切）")

    hexish = re.fullmatch(r"[0-9A-Fa-f\s]+", t)
    if hexish and re.search(r"[A-Fa-f]", t) and \
       len(re.sub(r"\s", "", t)) % 2 == 0 and len(re.sub(r"\s", "", t)) >= 8:
        add("十六进制", "L2", "中", "仅 0-9A-F（含字母）且长度为偶数", "puzzle_tool.py base")

    b64 = re.sub(r"\s", "", t)
    if re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", b64) and len(b64) % 4 == 0 and len(b64) >= 8 \
       and re.search(r"[A-Za-z]", b64) and re.search(r"[\d+/=]", b64):
        add("Base64", "L2", "中高",
            "字符集与长度都符合 Base64（结尾可能带 =）", "puzzle_tool.py base")

    if re.search(r"\d", t) and re.fullmatch(r"[\d\s,;.\-]+", t):
        nums = [int(x) for x in re.findall(r"\d+", t)]
        if nums:
            if all(11 <= n <= 120 for n in nums) and len(nums) >= 4 and \
               not all(str(n)[1:] in ("1", "2", "3", "4") for n in nums):
                add("Nihilist cipher", "L1", "高",
                    f"{len(nums)} 组两位数（11–120 区间），像 5×5 方阵坐标之和",
                    "需要密钥：密文 = 明文坐标 + 密钥坐标；先找 5×5 方阵关键词")
            if all(len(str(n)) == 2 and str(n)[1] in "1234" and 1 <= int(str(n)[0]) <= 9
                   for n in nums):
                add("手机九键 / 两位数编码", "L2", "高",
                    "两位一组，第二位 ≤ 4：典型的「键号+第几个字母」",
                    "第一位数=按键，第二位=该键上第几个字母")
            if all(len(str(n)) == 4 for n in nums):
                add("四角号码 / 四位编码", "L1", "中",
                    "四位数成组，可能是汉字四角号码或 Unicode 码点", "查四角号码表，或按 U+XXXX 解")
            if all(1 <= n <= 26 for n in nums) and len(nums) >= 5:
                add("A1Z26", "L2", "高", "数字均在 1–26", "逐个数映射回字母")
            if len(nums) >= 4 and len(set(nums)) == len(nums):
                _mm = _seqgap_matches(sorted(set(nums)))
                if _mm and _mm[0]["missing"] and _mm[0]["family"] != "arithmetic":
                    add("数列缺项（文件名/编号）", "L3", "中",
                        f"这组数属于「{_mm[0]['label']}」，范围内缺 {len(_mm[0]['missing'])} 项",
                        f'puzzle_tool.py seqgap "{",".join(map(str, nums))}"')
        add("日期/坐标/编号", "L3", "低",
            "纯数字也可能是 190410 这类日期（对应一张新闻照片）或经纬度",
            "先数位数，再查这个数字在现实里指什么")

    letters = letters_only(t)
    if len(letters) == 26 and len(set(letters)) == 26:
        add("字母表排列 / 密码盘", "L1", "高",
            "26 个字母各出现一次——这是「盘面」而不是密文（Chaocipher 右盘、关键词字母表）",
            "拿它当替换表/双盘之一去解另一段文本；Chaocipher 需要左右两盘")
    if letters and re.fullmatch(r"[A-Za-z\s'.,!?\-\"]+", t) and len(letters) >= 12:
        ioc = index_of_coincidence(t)
        br = bigram_ratio(t)
        plain_sc = score_english(t)
        if br >= 0.30 and plain_sc > 0.6:
            add("可能已是明文（先确认要不要解码）", "L0", "中高",
                f"双字母组合命中 {br:.0%}、英文匹配 {plain_sc:.1f}，本身就读得通",
                "先确认它就是答案；重心转向「它出现在哪」和前后文")
        best = max(((score_english(decode_caesar(t, n)), n) for n in range(26)))
        atb = "".join(chr(90 - (ord(c) - 65)) if "A" <= c <= "Z"
                      else chr(122 - (ord(c) - 97)) if "a" <= c <= "z" else c for c in t)
        atb_sc = score_english(atb)
        base_sc = score_english(t)
        if best[1] != 0 and best[0] > atb_sc and best[0] > base_sc + 1.0 and best[0] > -1.0:
            add(f"凯撒/位移（最佳 shift={best[1]}）", "L1", "高" if best[0] > 0.8 else "中高",
                f"IOC={ioc:.3f}、双字母命中 {br:.0%}，位移后得分由 {base_sc:.1f} 升至 {best[0]:.1f}",
                f'puzzle_tool.py caesar "{t[:30]}..."')
        if atb_sc > 0.2 and atb_sc > best[0]:
            add("Atbash（字母表镜像）", "L1", "中高",
                f"反向映射后得分 {atb_sc:.2f}（注意：Atbash 不是 ROT13）",
                'puzzle_tool.py atbash "..."')
        if len(letters) >= 30 and ioc < 0.050:
            add("多表替换 / 自定义盘（维吉尼亚、Chaocipher）", "L1", "中",
                f"IOC={ioc:.3f} 偏低且文本够长，单表频率分析无效",
                "先找密钥词（题面里的大写词、书名、人名）；Chaocipher 需要双盘初始排列")
        elif 0.055 < ioc < 0.075:
            add("单表替换 / 关键词替换", "L1", "中",
                f"IOC={ioc:.3f} 接近英文，字母集合未被改变",
                "用 quipqiup 或频率分析；也可能是换位（栅栏/列读）")
        if re.search(r"[A-Z]", t) and not re.search(r"[a-z]", t):
            add("藏头 / 首尾字母", "L3", "低",
                "全大写多词文本，可能是逐词取首字母或末字母",
                'puzzle_tool.py grid 或手动取每词首/末字母')

    if re.search(r"[^\x00-\x7F]", t) and not re.search(r"[\u4e00-\u9fff]", t):
        exotic = {c for c in t if ord(c) > 127 and not unicodedata.category(c).startswith("L")
                  or "\u16a0" <= c <= "\u16ff" or "\u1400" <= c <= "\u167f"}
        if exotic:
            names = [unicodedata.name(c, "?") for c in list(exotic)[:4]]
            add("自造文字 / 如尼 / 特殊字符集", "L2", "中",
                f"含非拉丁符号：{', '.join(names)}",
                "先找对照表（如 Gematria Primus）；Cicada 用质数序号映射")

    if re.search(r"[\u4e00-\u9fff]", t):
        add("中文文本 → 藏头/首尾/专名", "L3", "中",
            "含中文，优先看每句首字、每段末字、标点异常",
            "把每句首字连读；注意异体字、繁体、生僻字")
        add("四角号码 / 汉字编码", "L1", "低",
            "中文也可能被拆成数字或部首", "查四角号码、笔画数、Unicode 码位")

    if "%" in t and re.search(r"%[0-9A-Fa-f]{2}", t):
        add("URL 编码", "L2", "高", "含 %XX 转义序列", "unquote 一次；注意可能被编码两遍")
    if re.search(r"&#x?[0-9A-Fa-f]+;", t):
        add("HTML 实体", "L2", "高", "含 &#...; 实体", "按实体解码，再到源码里找隐藏 div")

    if not cands:
        add("未见明显编码特征", "L0", "低",
            "文本形态普通，问题更可能出在「它出现在哪」而不是「它是什么」",
            "查源码注释/文件名/EXIF/HTTP 头/复制行为；把答案当 URL 试")

    rank = {"高": 0, "中高": 1, "中": 2, "低": 3}
    cands.sort(key=lambda c: rank.get(c["confidence"], 9))
    return cands


# ---------------------------------------------------------------- 入口

def build_parser():
    p = argparse.ArgumentParser(
        description="puzzle-helper 解谜工具箱（先 detect，再按提示子命令）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_, with_file=True):
        sp = sub.add_parser(name, help=help_)
        if with_file:
            sp.add_argument("text", nargs="?", help="待处理文本（省略则读 stdin）")
            sp.add_argument("-f", "--file", help="从文件读入")
        sp.add_argument("--json", action="store_true", help="输出 JSON")
        sp.set_defaults(func=fn)
        return sp

    add("detect", cmd_detect, "判断一段文本用了什么手法（入口）")

    sp = add("caesar", cmd_caesar, "凯撒爆破，列出全部 26 种位移")
    sp.add_argument("-n", "--shift", type=int, help="只解指定位移")
    sp.add_argument("--top", type=int, default=8)

    add("atbash", cmd_atbash, "Atbash 镜像替换（A↔Z）")
    add("morse", cmd_morse, "摩斯解码（容忍多种点划与分隔写法）")

    sp = add("rail", cmd_rail, "栅栏/换位爆破")
    sp.add_argument("--max-fence", type=int, default=None)
    sp.add_argument("--top", type=int, default=8)

    add("base", cmd_base, "base64/32/hex/binary 自动尝试")
    add("zw", cmd_zw, "零宽字符扫描与两种解码")
    add("freq", cmd_freq, "频率分析与 IOC 判断")
    add("a1z26", cmd_a1z26, "数字 1–26 转字母")

    sp = add("grid", cmd_grid, "把字符串排成网格并逐列读")
    sp.add_argument("--cols", type=int)
    sp.add_argument("--rows", type=int)

    sp = add("xor", cmd_xor, "两个字符串异或", with_file=False)
    sp.add_argument("a")
    sp.add_argument("b")

    sp = add("brutexor", cmd_brutexor, "单字节 XOR 爆破")
    sp.add_argument("--top", type=int, default=6)

    sp = add("meta", cmd_meta, "文件结构体检：magic / polyglot / strings / EXIF", with_file=False)
    sp.add_argument("path")

    sp = add("fft", cmd_fft, "图像频域显影（需 numpy+Pillow）", with_file=False)
    sp.add_argument("image")
    sp.add_argument("-o", "--out", default="spectrum.png")
    sp.add_argument("--channel", default="L", choices=["L", "R", "G", "B", "A"])
    sp.add_argument("--crop", help="x0,y0,x1,y1")
    sp.add_argument("--scale", type=int, default=1)

    sp = add("hide", cmd_hide, "频域低通重建，看图像里藏的结构", with_file=False)
    sp.add_argument("image")
    sp.add_argument("-o", "--out", default="recon.png")
    sp.add_argument("--radius", type=int, default=30)

    sp = add("urlvar", cmd_urlvar, "生成候选 URL 变体（大小写/尾斜杠/扩展名/替换或追加）",
             with_file=False)
    sp.add_argument("base", help="原链接或域名，如 https://site.com/a/b 或 site.com")
    sp.add_argument("answer", help="解出的答案字符串")
    sp.add_argument("--mode", default="both", choices=["replace", "append", "both"],
                    help="replace=替换最后一段，append=追加一段，both=都生成")
    sp.add_argument("--no-ext", action="store_true", help="不生成扩展名变体")

    sp = add("snapshot", cmd_snapshot,
             "查网页历史快照（Wayback）：题面说「不存在/已删除」时先去时间维度找",
             with_file=False)
    sp.add_argument("url", help="要查的网址，可省略 https://")
    sp.add_argument("--year", help="只看某一年，写 1999 或 1999-2003")
    sp.add_argument("--limit", type=int, default=12)

    sp = add("hashcheck", cmd_hashcheck,
             "校验内容哈希承诺：先公布的 hash 是不是播出后这份原文的")
    sp.add_argument("--expect", help="对方公布的那串哈希（hex 或 base64，可只给前几位）")
    sp.add_argument("--algo", default=None,
                    choices=["md5", "sha1", "sha256", "sha512"],
                    help="只算某一种（默认四种都算）")

    sp = add("seqgap", cmd_seqgap,
             "数列补全：一组编号/文件名像质数、平方、2 的幂却缺一项时，找缺的那个",
             with_file=False)
    sp.add_argument("numbers", nargs="+",
                    help="已知数字，用空格或逗号分隔，如 23,29,31,37,43,47,53,59")

    return p


def _sieve(n):
    if n < 2:
        return []
    bs = bytearray(b"\x01") * (n + 1)
    bs[0:2] = b"\x00\x00"
    for i in range(2, int(n ** 0.5) + 1):
        if bs[i]:
            bs[i * i:n + 1:i] = b"\x00" * (((n - i * i) // i) + 1)
    return [i for i in range(n + 1) if bs[i]]


def _seqgap_matches(nums):
    """一组整数属于哪些常见数列，以及范围内缺了哪些项。"""
    lo, hi = nums[0], nums[-1]
    span = max(hi - lo, 10)
    limit = hi + max(100, span * 2)

    fams = []  # (id, 中文名, set_of_members_up_to_limit)
    primes = _sieve(max(limit, 100))
    fams.append(("primes", "质数", set(primes)))

    sq = {i * i for i in range(0, int(limit ** 0.5) + 2)}
    fams.append(("squares", "平方数", sq))

    cu = {i ** 3 for i in range(0, int(limit ** (1 / 3)) + 3)}
    fams.append(("cubes", "立方数", cu))

    fams.append(("pow2", "2 的幂", {2 ** i for i in range(0, limit.bit_length() + 1)}))

    tri = {i * (i + 1) // 2 for i in range(2, int((2 * limit) ** 0.5) + 4)}
    fams.append(("triangular", "三角数", tri))

    fib = {0, 1}
    a, b = 1, 2
    while b <= limit:
        fib.add(b)
        a, b = b, a + b
    fams.append(("fibonacci", "斐波那契数", fib))

    # 等差数列：用相邻差的最大公约数当步长（任意 3 个数都能套一个等差，标成低置信）
    diffs = [nums[i + 1] - nums[i] for i in range(len(nums) - 1)]
    step = 0
    for d in diffs:
        step = math.gcd(step, d)
    if len(nums) >= 3 and step > 1:
        ap = {n for n in range(lo - step * 3, hi + step * 4, step) if n >= 0}
        fams.append(("arithmetic", f"等差数列（步长 {step}）", ap))

    matches = []
    for fid, label, members in fams:
        if not all(n in members for n in nums):
            continue
        missing = sorted(m for m in members if lo < m < hi and m not in nums)
        expected = sorted(m for m in members if lo <= m <= hi)
        above = sorted(m for m in members if m > hi)
        below = sorted(m for m in members if m < lo)
        matches.append({
            "family": fid,
            "label": label,
            "missing": missing,
            "expected": expected,
            "next": above[0] if above else None,
            "prev": below[-1] if below else None,
        })
    # 有缺项的排前面；等差数列永远能套，放最后
    matches.sort(key=lambda m: (m["family"] == "arithmetic", 0 if m["missing"] else 1, len(m["missing"])))
    return matches


def cmd_seqgap(args):
    """编号/文件名常是某个数列的子集：缺的那一项就是答案或入口。

    燕云十六声用 8 位二进制素数当文件名，8 个文件里故意缺 41——把已知项写出来，
    看它属于哪条数列、范围内缺谁，比逐项盯二进制快得多。
    """
    raw = re.findall(r"\d+", " ".join(args.numbers))
    nums = sorted({int(x) for x in raw})
    if len(nums) < 2:
        print("# 至少给两个数字（逗号或空格分隔），例如 23,29,31,37,43,47,53,59")
        return
    matches = _seqgap_matches(nums)

    if args.json:
        print(json.dumps({"input": nums, "matches": matches}, ensure_ascii=False, indent=2))
        return

    print(f"# 输入 {len(nums)} 个数：{', '.join(map(str, nums))}")
    if not matches:
        print("# 没命中常见数列（质数 / 平方 / 立方 / 2 的幂 / 三角数 / 斐波那契 / 等差）。")
        print("# 下一步：确认它们是不是同一进制下的字符串、某个表里的序号，或补上前后项再看。")
        return
    for m in matches[:4]:
        tag = "  （低置信）" if m["family"] == "arithmetic" else ""
        if m["missing"]:
            miss = ", ".join(map(str, m["missing"]))
            print(f"\n[{m['label']}]{tag}  范围内缺 {len(m['missing'])} 项：{miss}")
            print("    完整应是：" + " ".join(map(str, m["expected"])))
            print(f"    前一项 {m['prev']} / 下一项 {m['next']}")
        else:
            print(f"\n[{m['label']}]{tag}  范围内连续，不缺项；下一项是 {m['next']}（前一项 {m['prev']}）")
    print("\n# 缺项代回文件名/编号所在的位置，再进下一层（常是题号、曲号或下一关入口）。")


def cmd_snapshot(args):
    """题面说「这页不存在 / 某年被删」时，别在现在的网站上死磕——去时间维度上找。

    走 Wayback 的 CDX 接口，只列 statuscode=200 的快照，按时间升序。
    需要联网；失败时给手查入口，不抛栈。
    """
    import urllib.error
    import urllib.parse
    import urllib.request

    raw = args.url.strip()
    url = raw if "://" in raw else "https://" + raw

    params = {
        "url": url,
        "output": "json",
        "filter": "statuscode:200",
        "collapse": "digest",
        "limit": str(max(1, args.limit)),
        "fl": "timestamp,original,statuscode",
    }
    if args.year:
        m = re.match(r"^(\d{4})(?:\s*[-–~]\s*(\d{4}))?$", str(args.year).strip())
        if not m:
            print("--year 只接受 1999 或 1999-2003 这种写法", file=sys.stderr)
            sys.exit(2)
        y1, y2 = m.group(1), m.group(2) or m.group(1)
        params["from"] = y1 + "0101"
        params["to"] = y2 + "1231"

    query = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(query, headers={"User-Agent": "puzzle-helper/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            rows = json.loads(resp.read().decode("utf-8", "replace") or "[]")
    except Exception as e:  # 网络/限流/解析，一律降级为手查
        msg = f"查询失败（{type(e).__name__}: {e}）"
        if args.json:
            print(json.dumps({"ok": False, "error": msg, "query": query}, ensure_ascii=False, indent=2))
        else:
            print(f"# {msg}")
            print("# 这一步需要联网。手查：https://web.archive.org/web/*/" + url)
            print("# 或直接把这条查询串粘到浏览器：")
            print(query)
        return

    snaps = []
    for row in rows[1:] if isinstance(rows, list) else []:
        if len(row) < 3:
            continue
        ts, orig, code = row[0], row[1], row[2]
        snaps.append({
            "timestamp": ts,
            "date": f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]} {ts[8:10]}:{ts[10:12]}",
            "status": code,
            "url": f"https://web.archive.org/web/{ts}/{orig}",
        })

    if args.json:
        print(json.dumps({"ok": True, "target": url, "count": len(snaps), "snapshots": snaps},
                         ensure_ascii=False, indent=2))
        return
    if not snaps:
        print("# 没有 200 状态的快照。放宽年份再试，或换 archive.today：https://archive.ph/newest/" + url)
        return
    print(f"# {len(snaps)} 个快照（时间升序，点开看当年的样子；对比不同年份 = 找「被改过」的地方）")
    for s in snaps:
        print(f"{s['date']}  {s['url']}")


def cmd_urlvar(args):
    """拼 URL 时最容易漏的三件事：大小写、尾斜杠、扩展名。这里一次性列全。"""
    from urllib.parse import urlsplit, urlunsplit

    base = args.base.strip()
    if "://" not in base:
        base = "https://" + base
    parts = urlsplit(base)
    root = f"{parts.scheme}://{parts.netloc}"
    segs = [s for s in parts.path.split("/") if s]
    ans = args.answer.strip().strip("/")

    def variants_word(w):
        out = [w, w.lower(), w.upper(), w.capitalize(), w.title()]
        return list(dict.fromkeys(out))

    def forms(path):
        res = []
        exts = [""] if args.no_ext else ["", ".html", ".htm", ".php", ".txt", ".json"]
        for e in exts:
            res.append(path + e)
            res.append(path + e + "/")
        return res

    cands = []
    paths = []
    if args.mode in ("replace", "both"):
        if segs:
            paths.append(segs[:-1])
        else:
            paths.append([])
    if args.mode in ("append", "both"):
        paths.append(segs)

    for head in paths:
        for w in variants_word(ans):
            p = "/" + "/".join(head + [w]) if (head + [w]) else "/"
            cands.extend(root + f for f in forms(p))

    cands = list(dict.fromkeys(cands))
    if args.json:
        print(json.dumps({"base": base, "answer": ans, "count": len(cands),
                          "urls": cands}, ensure_ascii=False, indent=2))
        return
    print(f"# {len(cands)} 个候选，从最可能的开始试（404 = 这条不对，200/302 = 进关）")
    for u in cands:
        print(u)


def cmd_hashcheck(args):
    """`commit-reveal` 式防伪：页面先公布「还没播出的内容」的哈希，播完再公布原文。

    这不是谜题，是凭证。把原文算一遍，和对方公布的串比前几位就够了：
    对上 = 作者没改稿；对不上 = 要么原文不对，要么公布的是另一个版本的文本
    （换行、空格、编码不同都会变，所以先把文本原样保存下来再算）。
    """
    import hashlib

    data = read_input(args).encode("utf-8")
    algos = [args.algo] if args.algo else ["md5", "sha1", "sha256", "sha512"]

    digests = {}
    for a in algos:
        h = hashlib.new(a, data)
        digests[a] = {
            "hex": h.hexdigest(),
            "b64": base64.b64encode(h.digest()).decode("ascii").rstrip("="),
        }

    expect = re.sub(r"[\s:\-]", "", (args.expect or "")).lower()
    matched = None
    if expect:
        for a, d in digests.items():
            for form in (d["hex"], d["b64"].lower()):
                if form.startswith(expect) or expect.startswith(form):
                    matched = a
                    break
            if matched:
                break

    if args.json:
        print(json.dumps({
            "bytes": len(data),
            "expect": expect or None,
            "matched_algo": matched,
            "digests": digests,
        }, ensure_ascii=False, indent=2))
        return

    print(f"# 输入 {len(data)} 字节（UTF-8；换行/空格不同结果就不同，先原样保存再算）")
    for a, d in digests.items():
        mark = "  <== 命中" if a == matched else ""
        print(f"{a:6}  {d['hex']}{mark}")
        print(f"        base64: {d['b64']}")
    if expect:
        if matched:
            print(f"\n# 对上 {matched}。判定：这份原文与公布承诺一致，作者没有事后改稿。")
        else:
            print("\n# 四种算法、两种编码都没对上。先核对三件事：")
            print("#   1. 原文是不是逐字节一致（末尾换行、全角空格、CRLF 都会变）")
            print("#   2. 公布的那串是不是被截断或转成大写/带分隔符（本命令已忽略 : - 空格）")
            print("#   3. 有没有可能公布的是另一个版本，或算法不是这四种（试 --algo）")
    else:
        print("\n# 没给 --expect：以上是这份原文的指纹，拿去和公布值比即可。")


def cmd_a1z26(args):
    s = read_input(args)
    out = []
    for tok in re.findall(r"\d+|[^\d]+", s):
        if tok.isdigit():
            n = int(tok)
            out.append(chr(64 + n) if 1 <= n <= 26 else f"[{tok}]")
        else:
            out.append(tok)
    print("".join(out))


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
