#!/usr/bin/env python3
"""
Anime File Renamer — Scheme A (Emby/Jellyfin Standard)
========================================================
Renames anime media files to standard format:
  TV:     {FolderName} - S{Season}E{Episode}.{lang}{ext}
  Movie:  {FolderName} - {MovieLabel}.{lang}{ext}
  SP/OVA: {FolderName} - S{Season}SP{Number}.{lang}{ext}

Features:
  - Auto-detects season number from folder names (e.g., "进击的巨人 S1" → S01)
  - Parses 15+ episode numbering formats (Chinese, Japanese, Western)
  - Distinguishes TV series from movies/OVAs
  - Handles multi-movie folders (EVA, Heaven's Feel)
  - Detects and preserves subtitle language suffixes
  - Collision detection — skips conflicting files instead of overwriting
  - Supports merging Monogatari-series-style multi-chapter folders
  - Dry-run mode for preview before execution
  - Skips specified RSS-managed folders

Author: Claude Code + SunXT
Date:   2026-05-30
"""

import os
import re
import sys
import argparse
from collections import defaultdict

# ═══════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════

# Folders to skip (e.g., RSS-managed ongoing series)
SKIP_FOLDERS = {
    '一脸嫌弃表情的妹子给你看胖次R',
    '上伊那牡丹，醉姿如百合',
    '主播女孩重度依赖',
    '婚姻剧毒',
    '尖帽子的魔法工房',
    '库兹马唱歌的话家里哆啰啰',
    '木头风纪委员和迷你裙JK的故',
    '石纪元 科学与未来',
    '黄泉的使者',
    '新番',
    '里番',
}

# Keywords that identify a folder as containing movies
MOVIE_KEYWORDS = [
    '剧场版', 'Movie', 'MOVIE', '电影', '天之杯', '消失',
    '红辣椒', '辉夜姬', '蓦然回首', '天气之子', '你的名字', '千年女优',
    '利兹与青鸟', '东京教父', '未麻的部屋', '百米', '处女朋克', '叛逆的物语',
    '秒速5厘米', '凉宫春日的消失', '咒术回战 0', '电锯人 蕾塞篇',
]

MEDIA_EXTENSIONS = {'.mkv', '.mp4', '.avi', '.ass', '.srt', '.ssa', '.nfo', '.mka'}
SKIP_EXTENSIONS = {'.ttf', '.otf', '.txt', '.7z', '.zip', '.rar'}


# ═══════════════════════════════════════════════════════════
# EPISODE NUMBER EXTRACTION
# ═══════════════════════════════════════════════════════════

def extract_season(folder_name):
    """Extract season number from folder name.

    Algorithm:
      1. Match ' S1' / ' S01' at end of folder name → season N
      2. Fallback: season 1

    Returns: (base_name, season_number)
    """
    m = re.search(r'\s+S0*(\d+)\s*$', folder_name)
    if m:
        return folder_name[:m.start()].strip(), int(m.group(1))
    return folder_name, 1


def extract_lang_suffix(filename):
    """Extract subtitle language suffix from filename.

    Detects patterns like .chs, .cht, .sc, .tc, .jpn, .chs&jpn, .scjp, etc.

    Returns: language code string or None
    """
    name = os.path.splitext(filename)[0]
    for pat in ['chs&jpn', 'cht&jpn', 'chs&jap', 'cht&jap',
                'chs_jpn', 'cht_jpn', 'chs_jap', 'cht_jap',
                'scjp', 'tcjp', 'jptc',
                'chs', 'cht', 'sc', 'tc', 'jpn', 'jap', 'eng', 'gb', 'big5']:
        m = re.search(r'\.(' + pat + r')$', name.lower())
        if m:
            return m.group(1)
    return None


def extract_version_marker(fname):
    """Detect version markers for collision avoidance.

    When two different source files map to the same destination name,
    this function extracts distinguishing markers like:
      - Director's Cut → 'DC'
      - [Remix] → 'Remix'
      - Movie Part 1/2 → 'Part1' / 'Part2'
      - AVC-8bit vs HEVC-10bit codec variants
      - CHS vs CHT subtitle variants
      - NC ver / -muxed suffixes

    Returns: version string or None
    """
    name = os.path.splitext(fname)[0]
    # Curly + straight quotes for Director's Cut
    if "Director" in name and "Cut" in name:
        return 'DC'
    if '[Remix]' in name:
        return 'Remix'
    # Codec variants
    m = re.search(r'\[(AVC-8bit|HEVC-10bit)', name)
    if m: return m.group(1)
    # Subtitle variants
    m = re.search(r'\[(CHS|CHT|CHS&CHT)\]', name)
    if m: return m.group(1)
    # Movie Part numbering
    m = re.search(r'(?:Movie|Part)\s*(\d+)', name)
    if m: return f'Part{m.group(1)}'
    m = re.search(r'Movie\s+(I{1,3})\b', name)
    if m: return m.group(1)
    # NC version / muxed
    if 'NC ver' in name: return 'NCver'
    if '-muxed' in name: return 'muxed'
    # S00 (OVA) vs S01 (TV)
    m = re.search(r'S0*(\d+)E', name)
    if m and m.group(1) == '0': return 'OVA'
    # #20A / #20B sub-numbering
    m = re.search(r'#(\d+)([A-Z])', name)
    if m: return f'{m.group(1)}{m.group(2)}'
    # Special markers
    if 'S2-OVA' in name: return 'OVA'
    if 'ray MV' in name: return 'rayMV'
    if '[KITA]' in name: return 'KITA'
    # Codec in brackets
    m = re.search(r'\[(x264|x265)', name)
    if m: return m.group(1)
    return None


def extract_inuniverse_show(fname):
    """Detect Shirobako in-universe OVA show names.

    Shirobako includes two fictional anime within the show:
      - '第三飞行少女队' (Daisan Hikou Shoujotai)
      - 'Exodus!'
    These share episode numbers with the main series and need disambiguation.

    Returns: ('inuniverse', ova_number, display_name) or None
    """
    name = os.path.splitext(fname)[0]
    if 'Daisan Hikou Shoujotai' in name:
        m = re.search(r'\(([^)]*(?:Musani|Original)[^)]*)\)', name)
        ver = f" ({m.group(1).replace('Staff Credit Ver.', '').strip()})" if m else ''
        return ('inuniverse', 1, f'第三飞行少女队{ver}')
    if 'Exodus!' in name:
        m = re.search(r'\(([^)]*(?:Musani|Original)[^)]*)\)', name)
        ver = f" ({m.group(1).replace('Staff Credit Ver.', '').strip()})" if m else ''
        return ('inuniverse', 2, f'Exodus!{ver}')
    return None


def extract_ep_number(fname):
    """Master episode number extractor.

    Tries 20+ patterns in priority order to extract episode numbers
    from wildly different anime filename conventions.

    Supported formats (in order of precedence):
      1.  .S2-OVA.                          → OVA special
      2.  .S2-01.中日双语                    → 辉夜大小姐 S2
      3.  .01.中日双语                        → 辉夜大小姐 S1
      4.  [88-90(label)]                     → merged movie range
      5.  TV26END                            → EVA final episode
      6.  [03v2] / [12v2]                    → versioned episodes
      7.  [06.5] / [11.5]                    → half/special episodes
      8.  [01(description)]                  → Shirobako in-universe
      9.  [00]                               → prologue episode
      10. [Sunny Day] / [Named SP]           → named specials
      11. Sanitarybox                        → Panty & Stocking OVA
      12. [SP]                               → special marker
      13. BDBOX_SPxx                         → BD box specials
      14. OADxx / OVAxx                      → OAD/OVA
      15. SPxx                               → special number
      16. 番外編 / 番外                       → bonus episode
      17. The Movie / 合体劇場版              → embedded movie
      18. Director's Cut                     → alternate version
      19. SxxExx                             → standard season/episode
      20. [01] / [02]                        → square brackets
      21. " - 01"                            → dash prefix (ANi style)
      22. EP01                               → EP prefix
      23. TV01                               → TV prefix (EVA style)
      24. 第01話 / 第01话                     → Japanese/Chinese ep
      25. " 01 "                             → space-number-space
      26. #01                                → hash prefix
      27. Layer 01                           → Serial Experiments Lain
      28. SxxSPxx                            → season SP
      29. [MOVIE] / [Movie]                  → movie tag
      30. Shoushitsu+Haruhi/Suzumiya         → Haruhi movie

    Returns: (type, value, extra_info) or None
      type: 'ep' | 'ep_sp' | 'sp' | 'named_sp' | 'ova' | 'ova_special'
            | 'range' | 'bdsp' | 'inuniverse' | 'movie_in_tv'
            | 'compilation_movie' | 'dc'
    """
    name = os.path.splitext(fname)[0]

    # ── Special cases (high priority) ──

    inu = extract_inuniverse_show(fname)
    if inu: return inu

    # .S2-OVA.
    if re.search(r'\.S\d+-OVA\.', name):
        return ('ova_special', 0, 'OVA')

    # .S2-01 format (辉夜大小姐 S2)
    m = re.search(r'\.S0*(\d+)-0*(\d+)\.', name)
    if m: return ('ep', int(m.group(2)), None)

    # .01.中日双语 (辉夜大小姐 S1)
    m = re.search(r'\.(\d{2})\.中日双语', name)
    if m: return ('ep', int(m.group(1)), None)

    # [88-90(label)] merged movie range
    m = re.search(r'\[(\d+)-(\d+)\(([^)]+)\)\]', name)
    if m:
        return ('range', int(m.group(1)),
                {'end': int(m.group(2)), 'label': m.group(3)})

    # TV26END
    m = re.search(r'\bTV0*(\d+)END\b', name)
    if m: return ('ep', int(m.group(1)), None)

    # [03v2] versioned
    m = re.search(r'\[0*(\d+)v\d+\]', name)
    if m: return ('ep', int(m.group(1)), None)

    # [06.5] half episode
    m = re.search(r'\[0*(\d+\.\d+)\]', name)
    if m: return ('ep_sp', float(m.group(1)), None)

    # [01(description)] Shirobako in-universe
    m = re.search(r'\[0*(\d{2})\([^)]*\)\]', name)
    if m: return ('ep', int(m.group(1)), None)

    # [00] prologue
    m = re.search(r'\[0*(0{1,2})\](?!\d)', name)
    if m: return ('ep', 0, None)

    # [Sunny Day] / [Named Special]
    m = re.search(r'\[([A-Z][^\]]*(?:Day|Special|OVA|Movie|SP)[^\]]*)\]',
                  name, re.IGNORECASE)
    if m: return ('named_sp', 0, m.group(1))

    # Sanitarybox
    if 'Sanitarybox' in name:
        return ('named_sp', 0, 'Sanitarybox')

    # [SP]
    if '[SP]' in name: return ('sp', 0, 'SP')

    # BDBOX_SPxx
    m = re.search(r'BDBOX_SP0*(\d+)\]', name)
    if m: return ('bdsp', int(m.group(1)), None)

    # OAD / OVA
    m = re.search(r'OAD0*(\d+)', name)
    if m: return ('ova', int(m.group(1)), None)
    m = re.search(r'OVA0*(\d+)', name)
    if m: return ('ova', int(m.group(1)), None)

    # SPxx
    m = re.search(r'SP0*(\d+)', name)
    if m: return ('sp', int(m.group(1)), None)

    # 番外編
    if '番外編' in name or '番外' in name:
        return ('sp', 0, '番外編')

    # Embedded movie
    if 'The Movie' in name:
        return ('movie_in_tv', 0, 'Movie')
    if '合体劇場版' in name:
        return ('compilation_movie', 0, '合体劇場版')
    if "Director" in name and "Cut" in name:
        return ('dc', 0, "Director's Cut")

    # ── Standard patterns ──

    # SxxExx
    m = re.search(r'S\d+E0*(\d+)\b', name, re.IGNORECASE)
    if m: return ('ep', int(m.group(1)), None)

    # [01] square brackets (most common anime format)
    m = re.search(r'\[(\d{2,3})\]', name)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200: return ('ep', num, None)

    # " - 01" dash prefix (ANi style)
    m = re.search(r'\s+-\s+0*(\d+)', name)
    if m:
        num = int(m.group(1))
        if 0 <= num <= 200: return ('ep', num, None)

    # EP01
    m = re.search(r'\bEP0*(\d+)\b', name)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200: return ('ep', num, None)

    # TV01 (EVA style)
    m = re.search(r'\bTV0*(\d+)\b(?!END)', name)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200: return ('ep', num, None)

    # 第01話/话
    m = re.search(r'第0*(\d+)\s*[話话]', name)
    if m: return ('ep', int(m.group(1)), None)

    # " 01 " standalone number (Clannad style)
    m = re.search(r'\s0*(\d{2})\s', name)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200: return ('ep', num, None)

    # #01 hash prefix (日本动画博览会)
    m = re.search(r'#0*(\d+)', name)
    if m:
        num = int(m.group(1))
        if 1 <= num <= 200: return ('ep', num, None)

    # Layer 01 (Serial Experiments Lain)
    m = re.search(r'Layer\s+0*(\d+)', name, re.IGNORECASE)
    if m: return ('ep', int(m.group(1)), None)

    # SxxSPxx
    m = re.search(r'S\d+SP0*(\d+)', name, re.IGNORECASE)
    if m: return ('sp', int(m.group(1)), None)

    # Movie tag in filename
    if re.search(r'\[MOVIE\]|\[Movie\]|\[movie\]', name):
        return ('movie_in_tv', 0, 'Movie')

    # Haruhi disappearance in 2009 folder
    if 'Shoushitsu' in name and ('Haruhi' in name or 'Suzumiya' in name):
        return ('movie_in_tv', 0, '消失')

    return None


# ═══════════════════════════════════════════════════════════
# FOLDER TYPE DETECTION
# ═══════════════════════════════════════════════════════════

def detect_folder_type(folder_name, media_files):
    """Detect whether a folder contains a TV series or movie(s).

    Algorithm:
      1. Check folder name against MOVIE_KEYWORDS → movie
      2. If ≤ 10 files and none have episode numbers → movie (heuristic)
      3. Otherwise → TV series

    Returns: 'movie' or 'tv'
    """
    if any(kw in folder_name for kw in MOVIE_KEYWORDS):
        return 'movie'
    if len(media_files) <= 10:
        has_ep = any(extract_ep_number(f) for f in media_files)
        if not has_ep:
            return 'movie'
    return 'tv'


def extract_movie_label(fname):
    """Extract distinguishing label for movies in multi-movie folders.

    Handles:
      - EVA: '1.11 序', '2.22 破', '3.33 Q', etc.
      - Heaven's Feel: '第1章 presage flower', etc.
      - Movie I/II/III numbering
      - Movie 01/02 numbering

    Returns: label string or None
    """
    name = os.path.splitext(fname)[0]

    # EVA: X.XX：XX format
    m = re.search(r'(\d\.\d+)[：:]([^\s\]]+)', name)
    if m: return f"{m.group(1)} {m.group(2)}"

    # Heaven's Feel: I.presage flower, II.lost butterfly, III.Spring Song
    m = re.search(r"Heaven'?s?\s*Feel\s+(I{1,3}|[IV]+)\.([^\]\[]+)", name)
    if m:
        roman_to_num = {'I': 1, 'II': 2, 'III': 3, 'IV': 4}
        roman = m.group(1).upper()
        num = roman_to_num.get(roman, 0) or sum(
            roman_to_num.get(c, 0) for c in roman)
        return f"第{num}章 {m.group(2).strip()}"

    # Unicode Roman numerals: Ⅱ
    m = re.search(r"Heaven'?s?\s*Feel\s+([^\s\.]+)", name)
    if m:
        label = m.group(1)
        roman_map = {'Ⅰ': 1, 'Ⅱ': 2, 'Ⅲ': 3, 'Ⅳ': 4}
        if label in roman_map: return f"第{roman_map[label]}章"
        return label

    # Sanitarybox
    if 'Sanitarybox' in name: return 'Sanitarybox'

    # Movie I/II/III
    m = re.search(r'Movie\s+(I{1,3})', name)
    if m: return f'Movie {m.group(1)}'

    # Movie 01/02
    m = re.search(r'Movie\s+(\d+)', name)
    if m: return f'Movie {m.group(1)}'

    return None


# ═══════════════════════════════════════════════════════════
# EPISODE LABEL GENERATION
# ═══════════════════════════════════════════════════════════

def make_episode_label(result, season):
    """Convert parsed episode info into a human-readable label.

    Args:
      result: tuple from extract_ep_number()
      season: season number (int)

    Returns: label string (e.g., 'S01E05', 'S02SP03', 'Movie 消失')
    """
    eptype = result[0]

    if eptype == 'ep':
        return f'S{season:02d}E{result[1]:02d}'
    if eptype == 'ep_sp':
        return f'S{season:02d}SP{int(result[1]):02d}'
    if eptype == 'sp':
        extra = result[2] if len(result) > 2 and result[2] else 'SP'
        n = result[1]
        return f'S{season:02d}SP{n:02d}' if n > 0 else f'S{season:02d}SP {extra}'
    if eptype == 'named_sp':
        extra = result[2] if len(result) > 2 and result[2] else 'SP'
        return f'S{season:02d}SP {extra}'
    if eptype == 'ova_special':
        return f'S{season:02d}OVA'
    if eptype == 'range':
        info = result[2]
        return f'S{season:02d}E{result[1]:02d}-{info["end"]:02d} {info["label"]}'
    if eptype == 'ova':
        return f'S{season:02d}OVA{result[1]:02d}'
    if eptype == 'bdsp':
        return f'S{season:02d}SP{result[1]:02d}'
    if eptype == 'inuniverse':
        return f'S{season:02d}OVA{result[1]:02d} {result[2]}'
    if eptype == 'movie_in_tv':
        extra = result[2] if len(result) > 2 else 'Movie'
        return f'Movie {extra}'
    if eptype == 'compilation_movie':
        return '合体劇場版'
    if eptype == 'dc':
        return "Director's Cut"
    return f'S{season:02d}E{result[1]:02d}'


# ═══════════════════════════════════════════════════════════
# MAIN RENAMING LOGIC
# ═══════════════════════════════════════════════════════════

def process_folder(folder_path, folder_name, dry_run=True):
    """Process a single anime folder: rename all files to standard format.

    Args:
      folder_path: absolute path to the folder
      folder_name: basename of the folder
      dry_run: if True, only print what would be done

    Returns:
      (renamed_count, skipped_count, collision_count)
    """
    # Collect media files (exclude fonts, archives, etc.)
    media_files = []
    for f in os.listdir(folder_path):
        fp = os.path.join(folder_path, f)
        if os.path.isfile(fp):
            ext = os.path.splitext(f)[1].lower()
            if ext in MEDIA_EXTENSIONS and ext not in SKIP_EXTENSIONS:
                media_files.append(f)

    if not media_files:
        return 0, 0, 0

    ftype = detect_folder_type(folder_name, media_files)
    base_name, season = extract_season(folder_name)

    renamed = 0
    skipped = 0
    collisions = 0
    dest_counter = defaultdict(list)  # new_name → [source_names]

    for fname in sorted(media_files):
        ext = os.path.splitext(fname)[1]
        lang = extract_lang_suffix(fname)
        ver = extract_version_marker(fname)

        # Build new name
        if ftype == 'movie':
            movie_label = extract_movie_label(fname)
            if movie_label:
                base = f'{folder_name} - {movie_label}'
            else:
                base = f'{folder_name}'
            if ver:
                base += f'.{ver}'
            new_name = f'{base}.{lang}{ext}' if lang else f'{base}{ext}'
        else:
            result = extract_ep_number(fname)
            if result is None:
                if not dry_run:
                    print(f'  ⚠️ 跳过 (无法解析): {fname}')
                skipped += 1
                continue

            ep_label = make_episode_label(result, season)
            base = f'{folder_name} - {ep_label}'
            if ver:
                base += f'.{ver}'
            new_name = f'{base}.{lang}{ext}' if lang else f'{base}{ext}'

        dest_counter[new_name].append(fname)

        if fname != new_name:
            if not dry_run:
                # Collision check
                if len(dest_counter[new_name]) > 1:
                    # Already has a file mapped here → resolve
                    other_ver = extract_version_marker(dest_counter[new_name][0])
                    if ver and not other_ver:
                        # Add version marker to disambiguate
                        base_no_ext = new_name[:-len(ext)]
                        new_name_v = f'{base_no_ext}.{ver}{ext}'
                        if new_name_v not in dest_counter:
                            new_name = new_name_v
                            dest_counter[new_name] = [fname]
                        else:
                            print(f'  ⚠️ 跳过 (冲突无法解决): {fname} → {new_name}')
                            collisions += 1
                            skipped += 1
                            continue
                    else:
                        print(f'  ⚠️ 跳过 (冲突): {fname} → {new_name}')
                        collisions += 1
                        skipped += 1
                        continue

                # Execute rename
                src = os.path.join(folder_path, fname)
                dst = os.path.join(folder_path, new_name)
                try:
                    if os.path.exists(dst):
                        print(f'  ❌ 目标已存在: {dst}')
                        skipped += 1
                        continue
                    os.rename(src, dst)
                    renamed += 1
                except Exception as e:
                    print(f'  ❌ 错误: {fname} → {new_name}: {e}')
                    skipped += 1
            else:
                renamed += 1

    return renamed, skipped, collisions


def process_all(anime_dir, skip_folders=None, dry_run=True):
    """Process all anime folders in a directory.

    Args:
      anime_dir: path to the Anime directory
      skip_folders: set of folder names to skip
      dry_run: if True, only preview changes

    Returns:
      (total_renamed, total_skipped, total_collisions)
    """
    if skip_folders is None:
        skip_folders = set()

    folders = sorted([
        d for d in os.listdir(anime_dir)
        if os.path.isdir(os.path.join(anime_dir, d)) and d not in skip_folders
    ])

    total_renamed = 0
    total_skipped = 0
    total_collisions = 0

    for folder in folders:
        folder_path = os.path.join(anime_dir, folder)
        r, s, c = process_folder(folder_path, folder, dry_run)
        if r or s:
            total_renamed += r
            total_skipped += s
            total_collisions += c
            if dry_run or r > 0:
                type_label = '🎬' if detect_folder_type(
                    folder,
                    [f for f in os.listdir(folder_path)
                     if os.path.isfile(os.path.join(folder_path, f))
                     and os.path.splitext(f)[1].lower() in MEDIA_EXTENSIONS]
                ) == 'movie' else '📺'
                print(f'{type_label} {folder}: {r} 重命名, {s} 跳过'
                      f'{f", {c} 冲突" if c else ""}')

    return total_renamed, total_skipped, total_collisions


# ═══════════════════════════════════════════════════════════
# MONOGATARI S2 MERGE (special case)
# ═══════════════════════════════════════════════════════════

MONOGATARI_S2_CHAPTERS = [
    ('猫物语(白)', 5, 1),   # 正片 01-05, Recap 01
    ('倾物语',     4, 2),   # 正片 01-04, Recap 02
    ('囮物语',     4, 3),   # 正片 01-04, Recap 03
    ('鬼物语',     4, None), # 正片 01-04, no recap
    ('恋物语',     6, None), # 正片 01-06, no recap
]


def merge_monogatari_s2(anime_dir, dry_run=True):
    """Merge Monogatari Series Second Season sub-chapters into one folder.

    Broadcast order (2013):
      S02E01-05: 猫物語(白) Tsubasa Tiger
      S02E06:    猫物語(白) Recap → 总集篇
      S02E07-10: 傾物語 Mayoi Jiangshi
      S02E11:    傾物語 Recap → 总集篇
      S02E12-15: 囮物語 Nadeko Medusa
      S02E16:    囮物語 Recap → 总集篇
      S02E17-20: 鬼物語 Shinobu Time
      S02E21-26: 恋物語 Hitagi End

    Total: 26 episodes (23 main + 3 recap)

    Output format: 物语系列 S2 - S02E01 猫物语(白).mkv
    """
    old_dir = os.path.join(anime_dir, '物语系列 第二季合集')
    new_dir = os.path.join(anime_dir, '物语系列 S2')

    if not os.path.isdir(old_dir):
        print(f'源目录不存在: {old_dir}')
        return 0

    if dry_run:
        print(f'[DRY RUN] 将合并物语系列第二季 → {new_dir}')
        print(f'[DRY RUN] 源: {old_dir}')

    if not dry_run:
        os.makedirs(new_dir, exist_ok=True)

    absolute_ep = 0
    moved = 0

    for chapter_name, normal_count, recap_num in MONOGATARI_S2_CHAPTERS:
        src_dir = os.path.join(old_dir, f'物语系列 {chapter_name}')
        if not os.path.isdir(src_dir):
            print(f'  ⚠️ 目录不存在: {src_dir}')
            continue

        all_files = sorted(os.listdir(src_dir))
        normal_files = {}
        recap_files = []

        for fname in all_files:
            src_path = os.path.join(src_dir, fname)
            if not os.path.isfile(src_path):
                continue

            # Identify recap files
            if re.search(r'Recap\s*0?(\d+)', fname):
                recap_files.append(fname)
                continue

            # Identify normal episodes
            ep_match = re.search(r'\b0?(\d+)\b', fname)
            if ep_match:
                ep_num = int(ep_match.group(1))
                if ep_num <= normal_count:
                    normal_files.setdefault(ep_num, []).append(fname)
                    continue

        # Process normal episodes in order
        for ep_num in sorted(normal_files.keys()):
            absolute_ep += 1
            for fname in sorted(normal_files[ep_num]):
                ext = os.path.splitext(fname)[1]
                new_name = f'物语系列 S2 - S02E{absolute_ep:02d} {chapter_name}{ext}'
                if dry_run:
                    print(f'  EP{ep_num:02d} → S02E{absolute_ep:02d}: {new_name}')
                else:
                    src = os.path.join(src_dir, fname)
                    dst = os.path.join(new_dir, new_name)
                    os.rename(src, dst)
                moved += 1

        # Process recap as last episode of the chapter
        if recap_num is not None and recap_files:
            absolute_ep += 1
            for fname in sorted(recap_files):
                ext = os.path.splitext(fname)[1]
                new_name = f'物语系列 S2 - S02E{absolute_ep:02d} {chapter_name} 总集篇{ext}'
                if dry_run:
                    print(f'  Recap → S02E{absolute_ep:02d}: {new_name}')
                else:
                    src = os.path.join(src_dir, fname)
                    dst = os.path.join(new_dir, new_name)
                    os.rename(src, dst)
                moved += 1

    if not dry_run:
        # Clean up empty directories
        for chapter_name, _, _ in MONOGATARI_S2_CHAPTERS:
            src_dir = os.path.join(old_dir, f'物语系列 {chapter_name}')
            if os.path.isdir(src_dir) and not os.listdir(src_dir):
                os.rmdir(src_dir)
        if os.path.isdir(old_dir) and not os.listdir(old_dir):
            os.rmdir(old_dir)

    return moved


# ═══════════════════════════════════════════════════════════
# CLEANUP: Remove false version markers added by overzealous
# detection (x265, HEVC-10bit, etc.)
# ═══════════════════════════════════════════════════════════

FALSE_MARKERS = ['.x265.', '.x264.', '.HEVC-10bit.', '.AVC-8bit.',
                 '.CHS.', '.CHT.', '.CHS&CHT.']


def cleanup_false_markers(anime_dir, dry_run=True):
    """Remove codec/subtitle markers that were incorrectly appended as
    version markers in a previous run."""
    count = 0
    for folder in sorted(os.listdir(anime_dir)):
        folder_path = os.path.join(anime_dir, folder)
        if not os.path.isdir(folder_path):
            continue
        for fname in sorted(os.listdir(folder_path)):
            fp = os.path.join(folder_path, fname)
            if not os.path.isfile(fp):
                continue
            new_name = fname
            for marker in FALSE_MARKERS:
                if marker in new_name:
                    new_name = new_name.replace(marker, '.')
                    new_name = new_name.replace('..', '.')
            if new_name != fname:
                if dry_run:
                    print(f'  {folder}/ {fname} → {new_name}')
                else:
                    os.rename(fp, os.path.join(folder_path, new_name))
                count += 1
    return count


# ═══════════════════════════════════════════════════════════
# CLI ENTRY POINT
# ═══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description='Anime File Renamer — Standardize anime media filenames '
                    'to Emby/Jellyfin-compatible format (Scheme A).',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  # Dry run (preview changes only)
  python anime_renamer.py /vol1/1000/Anime --dry-run

  # Execute renaming
  python anime_renamer.py /vol1/1000/Anime

  # Merge Monogatari S2 sub-chapters
  python anime_renamer.py /vol1/1000/Anime --merge-monogatari-s2

  # Clean up false version markers from a previous run
  python anime_renamer.py /vol1/1000/Anime --cleanup-markers
''')
    parser.add_argument('anime_dir', help='Path to Anime directory')
    parser.add_argument('--dry-run', action='store_true',
                        help='Preview changes without executing')
    parser.add_argument('--merge-monogatari-s2', action='store_true',
                        help='Merge Monogatari S2 sub-chapters')
    parser.add_argument('--cleanup-markers', action='store_true',
                        help='Remove false version markers')
    parser.add_argument('--skip', nargs='*', default=[],
                        help='Additional folders to skip')

    args = parser.parse_args()

    anime_dir = args.anime_dir
    if not os.path.isdir(anime_dir):
        print(f'错误: 目录不存在: {anime_dir}')
        sys.exit(1)

    skip_folders = SKIP_FOLDERS | set(args.skip)

    if args.merge_monogatari_s2:
        # Monogatari S2 special merge
        moved = merge_monogatari_s2(anime_dir, dry_run=args.dry_run)
        mode = 'DRY RUN' if args.dry_run else '执行'
        print(f'\n{mode}完成: {moved} 个文件')
        return

    if args.cleanup_markers:
        # Cleanup pass
        count = cleanup_false_markers(anime_dir, dry_run=args.dry_run)
        mode = 'DRY RUN' if args.dry_run else '执行'
        print(f'\n{mode}完成: {count} 个文件修复')
        return

    # Main renaming
    mode = 'DRY RUN — 仅预览' if args.dry_run else '执行重命名'
    print(f'{"="*60}')
    print(f'  Anime File Renamer — Scheme A')
    print(f'  目录: {anime_dir}')
    print(f'  模式: {mode}')
    print(f'  跳过: {len(skip_folders)} 个文件夹')
    print(f'{"="*60}')
    print()

    renamed, skipped, collisions = process_all(
        anime_dir, skip_folders=skip_folders, dry_run=args.dry_run
    )

    print()
    print(f'{"="*60}')
    print(f'  完成: {renamed} 重命名 | {skipped} 跳过 | {collisions} 冲突')
    print(f'{"="*60}')


if __name__ == '__main__':
    main()
