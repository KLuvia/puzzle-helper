# 写在最前面：
`main` 分支只有一份初版 README，更新的版本都在其他分支里。使用时**先切到最新的 `ver*` 分支**再装。

# puzzle-helper

> 这是一个解谜助手 Skill，吃透了真实ARG等类型解谜案例。初版上线时拥有 56 条全网解密案例总结的经验，此后会每周定时更新，以当周全球解密社区更新的案例作为学习样本，将更新的版本放在新的branch里面，并附带一份当周解谜社区大事周报，不断更新迭代。给它一段看不懂的字符串、一张可疑的图、一个卡住的网页谜题，它不仅会告诉你"这是 XX 密码"，而且会给出**下一步该做什么**的建议。

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Skill](https://img.shields.io/badge/WorkBuddy-Skill-orange)
![Cases](https://img.shields.io/badge/cases-56-critical)

---

## 这是什么

`puzzle-helper` 是一个可安装的 Agent Skill，旨在帮助用户进行解谜，同时可以提供思路；覆盖 **ARG / 预热解谜 / Puzzle Hunt / CTF 密码题 / 隐写分析**等解谜类型。它由三部分组成：

| 部分 | 作用 |
|---|---|
| `SKILL.md` | 工作流与硬规则，Agent 加载后据此行事 |
| `references/` | 四份分层参考：定位法、69 种手法识别表、案例库、方法论 |
| `scripts/puzzle_tool.py` | 15 个子命令的本地工具箱，纯标准库，可直接跑 |

触发条件：类似"这串字符是什么意思""帮我解开这关""这个网页藏着什么"这样隐含解谜需求的语句，会自动激活这个skill。

---

## 作为解谜工具的先进性

我们对 56 条公开实录（1981–2026，含 Cicada 3301、Phigros 第九章、明日方舟 PV4、锈湖、Arcaea 7.0、P&KU、2009 贴吧五层密码等）做了结构化编码与频次统计：

```
L5 现实/界面   49  87.5%  ███████████████████████████████████████████
L4 感官        28  50.0%  █████████████████████████
L2 编码        20  35.7%  █████████████████
L0 元层        18  32.1%  ████████████████
L3 结构        13  23.2%  ███████████
L1 文本密码    12  21.4%  ██████████
L6 密码学      10  17.9%  ████████
```

- **只有 21.4% 的案例用到古典密码，但 87.5% 的卡点发生在"载体层"**——没想到答案是网址、没想到要翻源码、没想到要去线下。
- **URL 路径是第一公民**（55.4%）：解出的字符串直接拼到域名后面，404 就是没解对。
- **单案平均只走 2.68 层**：别默认"后面还有十层"，解出可读短语就该去验证了。

所以这个 Skill 的第一条规则不是"试什么密码"，而是**先问它为什么出现在这里**。

---

## 七层定位模型

拿到任何谜题，先定位它在第几层，比背算法表有用得多。

| 层 | 名称 | 典型手法 | 一句话判断 |
|---|---|---|---|
| L0 | 元层 | 源码注释、HTTP 头、文件名、EXIF、编辑历史 | 题面之外还有东西吗 |
| L1 | 文本密码 | 凯撒、Atbash、维吉尼亚、Chaocipher、Nihilist | 看起来像人话但不是 |
| L2 | 编码 | 摩斯、Base 系列、二进制、九键、零宽字符、SSTV | 字符集规整或奇怪 |
| L3 | 结构 | 栅栏、网格、藏头、碎片拼合、meta | 内容都对，顺序不对 |
| L4 | 感官 | 频域 FFT、LSB、亮度、频谱、倒放、单帧 | 图/音本身不对劲 |
| L5 | 现实/界面 | URL、源码、社交账号、电话、线下、游戏内交互 | 答案指向站外 |
| L6 | 密码学 | XOR、AES、PGP、质数运算 | 需要密钥或验证真伪 |

经验法则：**L0–L3 靠观察和耐心，L4 靠工具，L5 靠敢试，L6 靠背景。**

---

## 快速开始

> `main` 分支只有这份 README，**先切到最新的 `ver*` 分支**再装。

### 由于本skill由WorkBuddy辅助完成，于是支持原生直接安装到 WorkBuddy：

```bash
git clone git@github.com:KLuvia/puzzle-helper.git
cd puzzle-helper
git checkout $(git ls-remote --heads origin 'refs/heads/ver*' | sed 's#.*refs/heads/##' | sort | tail -1)
cp -r . ~/.workbuddy/skills/puzzle-helper
```

更适用的Windows版本安装：
Windows（Git Bash 同样可用；PowerShell 把最后一行换成 `Copy-Item -Recurse * "$env:USERPROFILE\.workbuddy\skills\puzzle-helper"`）：

```bash
git clone git@github.com:KLuvia/puzzle-helper.git
cd puzzle-helper
git checkout ver20261129        # 换成当前最新分支
cp -r . ~/.workbuddy/skills/puzzle-helper
```

重启会话后，`SKILL.md` 里的 description 会自动匹配解谜类请求。

### 方式二：只用脚本

不装 Skill 也能用工具箱：

```bash
git clone git@github.com:KLuvia/puzzle-helper.git
cd puzzle-helper
git checkout ver20261129        # 换成当前最新分支
python scripts/puzzle_tool.py detect ".... . .-.. .-.. ---"
```

只依赖 Python 3.8+。图像频域功能需要 `pip install numpy pillow`，未安装时会打印安装提示而不是报错。

---

## 用法

### 脚本命令

| 命令 | 用途 |
|---|---|
| `detect "..."` | **入口**：判断一段文本用了什么手法，输出候选 + 置信度 + 下一步 |
| `caesar "..."` | 凯撒全 26 位移爆破，按英文相似度排序 |
| `atbash "..."` | Atbash 镜像（注意：不是 ROT13） |
| `morse "..."` | 摩斯解码，容忍 `· • ∙ − – — _` 等多种写法 |
| `rail "..."` | 栅栏爆破，含「逐行拼接」「交替取样」两种变体 |
| `base "..."` | base64 / base64url / base32 / hex / binary 自动尝试 |
| `zw "..."` | 零宽字符扫描，同时试二进制与摩斯两种映射 |
| `freq "..."` | 频率分析与 IOC，判断单表还是多表 |
| `a1z26 "..."` | 数字 1–26 转字母 |
| `grid "..." --cols N` | 排成网格并逐列读 |
| `urlvar <域名/链接> <答案>` | 生成候选 URL 变体（大小写 / 尾斜杠 / 扩展名 / 替换或追加） |
| `xor "A" "B"` | 两串异或（Arcaea 式多层密钥骨架） |
| `brutexor -f file` | 单字节 XOR 爆破 |
| `meta file.png` | 文件体检：magic 偏移（找 polyglot）、zlib 流、strings、EXIF |
| `fft img.png -o spec.png` | 图像频域对数幅度谱 |
| `hide img.png -o recon.png` | 频域低通重建 |

所有子命令支持 `--json`（便于程序化处理）和 `-f FILE`（从文件读）。

### 一次真实输出

```console
$ python scripts/puzzle_tool.py detect "Wkh txlfn eurzq ira mxpsv ryhu wkh odcb grj"
输入长度 43 字符

候选（按可能性排序）：
  [1] 凯撒/位移（最佳 shift=23）  [L1]  置信度 中高
      依据：IOC=0.022、双字母命中 9%，位移后得分由 -2.1 升至 -0.2
      下一步：puzzle_tool.py caesar "Wkh txlfn eurzq ira mxpsv ryhu..."
  [2] 多表替换 / 自定义盘（维吉尼亚、Chaocipher）  [L1]  置信度 中
      依据：IOC=0.022 偏低且文本够长，单表频率分析无效
```

```console
$ python scripts/puzzle_tool.py detect "PSZLMYQEBJARTFCHNUGVKDOXIW"
  [1] 字母表排列 / 密码盘  [L1]  置信度 高
      依据：26 个字母各出现一次——这是「盘面」而不是密文（Chaocipher 右盘、关键词字母表）
```

最后一条是设计上的一个刻意取舍：**认出"这不是密文而是工具"**，比强行解码更有用。

---

## 目录结构

> `main` 分支只放这份 README。**所有 skill 文件与每周周报都在 `ver+yyyymmdd` 分支里**，切过去才能看到完整内容。

```
puzzle-helper/            （ver* 分支）
├── yyyy-mm-dd-weekly.md    # ⬅ 本周解谜大事记，就在根目录
├── SKILL.md                 # Skill 主入口：工作流、硬规则、脚本速查
├── references/
│   ├── layers.md            # 七层定位法 + 60 秒决策树 + 每层检查清单
│   ├── ciphers.md           # 69 种手法：识别特征 / 怎么解 / 什么坑
│   ├── cases.md             # 56 案例统计 + 5 条经典链条 + 完整索引
│   └── methodology.md       # 方法论 + 提示分层 + 回答规范
├── scripts/
│   └── puzzle_tool.py       # 本地工具箱（纯标准库）
└── docs/
    ├── ARG解谜算法与思路手册.md      # 以 Phigros 第九章为主线的技法拆解
    ├── ARG解谜实录研究_56案例.md     # 量化研究报告
    ├── arg_records.tsv              # 56 条结构化样本
    └── stats.py                     # 统计脚本（可复跑）
```

---

## 每周解谜大事记

这个 skill 会**自我学习、升级，每周一次更新**——每周日 14:00 扫描下列站点的过去七天更新，写成一份「解谜大事记」，同时把新手法回补进 skill 自身。

**查看方式：每次更新都在一条独立分支上，周报就在那条分支的主目录下，文件名是 `yyyy-mm-dd-weekly.md`。**

周报只讲解谜本身：哪个网站哪一天上了什么新谜题、值得复盘的是哪几个、本周出现了什么新手法。不写流水账，每条都带一句判断。

| 站点 | 定位 |
|---|---|
| [迷雾论坛](https://mistarg.cn) | 中文 ARG 主阵地 |
| [迷雾 Wiki](https://wiki.mistarg.cn) | 谜题档案与解法 |
| [ARG 编年史](https://chronicle.mistarg.cn) | 事件时间线 |
| [谜页集](https://miyeji.cn) | 独立网页解谜合集 |
| [Just Hunt](https://justhunt.cn) | 中文 Puzzle Hunt |
| [Unfiction](https://unfiction.com) | 英文 ARG 老牌论坛 |
| [Night Mind Index](https://nightmind.info) | 分析型 ARG 索引 |
| [Game Detectives Wiki](https://wiki.gamedetectives.net) | 结构化 ARG 数据库 |
| [r/ARG](https://reddit.com/r/ARG) · [r/UnresolvedMysteries](https://reddit.com/r/UnresolvedMysteries) · [r/puzzles](https://reddit.com/r/puzzles) | 社群一线情报 |

分支命名 `ver+yyyymmdd`，例：`ver20261129` → 里面就有 `2026-11-29-weekly.md`。

---

## 设计原则

1. **先问载体，再问密码。** 87.5% 的卡点在 L5，不在 L1。
2. **永远给下一步。** 只回"这是 XX 密码"等于没帮上忙。
3. **按成本排序试假设。** 拼 URL（1 秒）→ 查源码（10 秒）→ 试密码（1 分钟）→ 写脚本（10 分钟）。
4. **不确定就说概率。** "这条最像，因为……" 优于 "这就是 XX 密码"。
5. **解不出也要给东西。** 缺什么知识点、可粘贴的搜索词、替代路径，三样缺一不可。

---

## 已知边界

- **知识锁**：Chaocipher 不给双盘、Nihilist 不给方阵关键词，就是无解。这不是 bug，是这类题的固有设计。
- **猜谜成分**：部分设计提示不足，只能穷举。`detect` 只能缩小范围，不能保证唯一解。
- **时效性**：商业预热的页面会下线，案例库里的链接可能失效。
- **语言偏向**：评分函数针对英文优化，德/法/拉丁/日罗马字会误判，需要用 `freq` 人工确认。

欢迎通过 issue 补充案例或纠正错误。

---

## 贡献

- **补案例**：在 `docs/arg_records.tsv` 增加一行（作品 / 年份 / 类型 / 技法标签），跑 `python docs/stats.py` 验证统计。
- **补手法**：在 `references/ciphers.md` 对应层下加一行，必须包含**识别特征**这一列——这是最实用的部分。
- **报错**：如果 `detect` 判断错了，请把输入和期望输出一起提 issue。

---

## 许可

[MIT](LICENSE)

## 参考来源

- Phigros 第九章：[`Michaelwucoc/phi9`](https://github.com/Michaelwucoc/phi9)（技术复现）、[`LyCecilion/Phigros_Chapter_9_ARG`](https://github.com/LyCecilion/Phigros_Chapter_9_ARG)、林泊百科
- 明日方舟：[PRTS](https://prts.wiki)、[Arknights Wiki](https://arknights.wiki.gg/wiki/Arknights_ARG_1)
- Arcaea：[Arcaea Wiki](https://wiki.arcaea.cn)、[Arcaea ARGs](https://arcaea.miraheze.org/wiki/Arcaea_ARGs)
- Cicada 3301：[Uncovering Cicada](https://uncovering-cicada.fandom.com)
- 锈湖：[The White Door ARG 复盘](https://llunch4w.github.io/2021/06/08/WhiteDoor)、Steam 社区攻略
- 2009 贴吧五层密码：新浪 / 大众日报报道及原帖截图
- P&KU：[Puzzle and Key Universe](https://puzzle-and-key-universe.gitbook.io)

---

**2026-12-06 更新**：第 2 期《解谜大事记》与手法表扩充（74 条）已放到 `ver20261206` 分支——本周中文网页解谜集中上新，VIVANT 开到第 5 任务，CMU Meow Hunt 收官。

**2026-12-13 更新**：第 3 期《解谜大事记》与手法表扩充（79 条）、新增 `hashcheck` 子命令，已放到 `ver20261213` 分支——中文网页解谜三天上架 18 部，Epoch Modulation 与 COLD WIRE 把「时间」做成了机制。

**2026-12-20 更新**：第 4 期《解谜大事记》与手法表扩充（85 条）、新增 `seqgap` 子命令，已放到 `ver20261220` 分支——中文网页解谜一周上新 18 部，《燕云十六声》用假 404 与三语联系方式筛人。
