# Anime Renamer

将混乱的动漫文件名标准化为 Emby/Jellyfin/Plex 兼容的标准化格式。

## 功能

- 🎯 **20+ 种命名格式识别**：自动解析中日英各类字幕组、压制组的文件名
- 🎬 **智能分类**：自动区分 TV 系列、剧场版、OVA/SP
- 🔢 **季数检测**：从文件夹名自动提取季数（如 `进击的巨人 S1` → S01）
- 🌐 **字幕语言保留**：`.chs` `.cht` `.scjp` 等语言后缀完整保留
- ⚠️ **冲突检测**：同名文件自动跳过，绝不覆盖
- 👁️ **试运行模式**：`--dry-run` 预览全部改动再执行
- 📡 **RSS 排除**：跳过 qBittorrent RSS 管理的连载新番
- 🔗 **物语系列合并**：第二季多篇章按播出顺序合并标注

## 格式规范 (Scheme A)

```
TV:      {文件夹名} - S{季}E{集}.{语言后缀}{扩展名}
剧场版:  {文件夹名} - {电影标签}.{语言后缀}{扩展名}
OVA/SP:  {文件夹名} - S{季}SP{编号}.{语言后缀}{扩展名}
```

### 示例

```
进击的巨人 S1 - S01E01.chs.ass
进击的巨人 S1 - S01E01.cht.ass
进击的巨人 S1 - S01E01.mkv
孤独摇滚 - S01E01.mkv
Fate Stay Night 天之杯 - 第1章 presage flower.mp4
EVA 新世纪福音战士 剧场版 序・破・Q・终 - 1.11 序.mkv
白箱 - S01OVA01 第三飞行少女队 (Musani).mkv
物语系列 S2 - S02E06 猫物语(白) 总集篇.mkv
```

## 快速开始

```bash
# 1. 试运行（预览所有改动，不执行）
python scripts/anime_renamer.py /vol1/1000/Anime --dry-run

# 2. 确认无误后执行
python scripts/anime_renamer.py /vol1/1000/Anime

# 3. 清理误判的编码标签
python scripts/anime_renamer.py /vol1/1000/Anime --cleanup-markers

# 4. 合并物语系列第二季（独立脚本）
python scripts/monogatari_s2_merge.py /vol1/1000/Anime --dry-run
python scripts/monogatari_s2_merge.py /vol1/1000/Anime
```

## 算法

### 集号解析优先级

脚本按以下顺序尝试 20+ 种命名模式，匹配后立即返回：

| 优先级 | 格式 | 示例来源 |
|--------|------|----------|
| 1 | `.S2-OVA.` | 辉夜大小姐 OVA |
| 2 | `.S2-01.中日双语` | 辉夜大小姐 S2 |
| 3 | `.01.中日双语` | 辉夜大小姐 S1 |
| 4 | `[88-90(label)]` | 进击的巨人 完结篇 |
| 5 | `TV26END` | EVA 最终话 |
| 6 | `[03v2]` | 版本号标记 |
| 7 | `[06.5]` | 半集/SP |
| 8 | `[01(desc)]` | 白箱 剧中OVA |
| 9 | `[00]` | 序章/第0话 |
| 10 | `[Sunny Day]` | 命名SP |
| 11 | `Sanitarybox` | 吊带袜天使OVA |
| 12 | `[SP]` | SP标记 |
| 13 | `BDBOX_SP01` | BD-Box SP |
| 14 | `OAD01` / `OVA01` | OAD/OVA |
| 15 | `SP01` | 特典编号 |
| 16 | `番外編` | 日语番外 |
| 17 | `The Movie` | 嵌入电影 |
| 18 | `Director's Cut` | 导演剪辑版 |
| 19 | `S01E01` | 标准季集格式 |
| 20 | `[01]` | 方括号集号（最常见） |
| 21 | ` - 01` | Dash前缀（ANi风格） |
| 22 | `EP01` | EP前缀 |
| 23 | `TV01` | TV前缀（EVA风格） |
| 24 | `第01話` | 日语话数 |
| 25 | `" 01 "` | 空格分隔（Clannad风格） |
| 26 | `#01` | 井号前缀（日本动画博览会） |
| 27 | `Layer 01` | 玲音风格 |

### 文件夹类型检测

1. **关键词匹配**：文件夹名包含 `剧场版/Movie/电影/天之杯/消失...` → 电影
2. **启发式判断**：≤10个文件且全部无集号 → 电影
3. **默认**：TV 系列

### 季号提取

正则 `\s+S0*(\d+)\s*$` 从文件夹名末尾提取季号，如 `进击的巨人 S4` → S04。无标记默认 S01。

### 冲突避免

当两个源文件映射到相同目标名时：
1. 尝试从文件名提取版本标记（`Director's Cut` → `.DC`，`[Remix]` → `.Remix`）
2. 提取编码差异（`[AVC-8bit]` / `[HEVC-10bit]`）
3. 提取字幕变体（`[CHS]` / `[CHT]`）
4. 若仍无法区分 → **跳过，保留原名**（绝不覆盖）

### 物语系列 S2 播出顺序

```
S02E01-05: 猫物語(白) Tsubasa Tiger
S02E06:    猫物語(白) Recap → 总集篇
S02E07-10: 傾物語 Mayoi Jiangshi
S02E11:    傾物語 Recap → 总集篇
S02E12-15: 囮物語 Nadeko Medusa
S02E16:    囮物語 Recap → 总集篇
S02E17-20: 鬼物語 Shinobu Time
S02E21-26: 恋物語 Hitagi End
```

## 依赖

- Python 3.6+
- 无外部依赖（仅标准库）

## 项目结构

```
anime-renamer/
├── SKILL.md                         # Claude Code Skill 定义
├── README.md                        # 本文件
└── scripts/
    ├── anime_renamer.py             # 主脚本：通用 Scheme A 重命名
    └── monogatari_s2_merge.py       # 独立脚本：物语系列第二季合并
```

## 独立脚本说明

### `monogatari_s2_merge.py` — 物语系列第二季合并

物语系列第二季的特殊性在于：5 个篇章（猫白/倾/囮/鬼/恋）各自以独立子目录
存放，需要按播出顺序合并到一个文件夹，并为每个文件标注所属篇章。

此脚本不依赖主程序，可独立运行：

```bash
python scripts/monogatari_s2_merge.py /path/to/Anime --dry-run
python scripts/monogatari_s2_merge.py /path/to/Anime
```

**工作原理**：

1. 读取 `物语系列 第二季合集/` 下的 5 个子目录
2. 识别每个篇章的正片和总集篇（Recap 文件）
3. 按播出顺序连续编号（S02E01-S02E26）
4. 正片格式：`物语系列 S2 - S02E01 猫物语(白).mkv`
5. 总集篇额外标注：`物语系列 S2 - S02E06 猫物语(白) 总集篇.mkv`
6. 清理空的旧子目录

**为什么独立？** 物语系列的篇章合并是一个**数据库重构**操作（子目录→单目录，
重新编号），与通用的"提取集号→重命名"逻辑完全不同。将其分离可以：
- 保持主脚本的简洁性（只处理通用情况）
- 允许在合并后单独运行主脚本做二次标准化
- 其他类似需求（如 Fate 系列合并）可以参照此脚本编写

**扩展：添加新的系列合并**

如需处理其他按篇章分割的系列，可复制此脚本并修改以下常量：

```python
CHAPTERS = [
    ('篇章名1', 正片集数, recap编号或None),
    ('篇章名2', 正片集数, recap编号或None),
    ...
]

OLD_DIR_NAME = '源文件夹名'
NEW_DIR_NAME = '目标文件夹名'
```

## 注意事项

1. **务必先 dry-run**：脚本会修改数百个文件名，错误难以撤销
2. **排除 RSS 文件夹**：qBittorrent 做种中的文件重命名后种子会失效
3. **字幕随视频一起重命名**：同名 `.ass` 字幕与 `.mkv` 视频同步
4. **字体包不处理**：`.7z` `.zip` `.rar` 保持原名
5. **`.nfo` 元数据文件会重命名**：与对应视频保持同名
6. **空文件夹跳过**

## License

MIT
