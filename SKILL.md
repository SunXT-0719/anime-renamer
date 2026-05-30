---
name: anime-renamer
description: |
  Standardize anime media filenames to Emby/Jellyfin/Plex-compatible format.
  Use this skill whenever the user wants to rename anime files, organize anime
  collections, standardize naming conventions, clean up messy fansub filenames,
  or prepare an anime library for media server scraping. Triggers on mentions
  of anime + rename/reorganize/cleanup/standardize, fansub naming, media server
  preparation, or episode numbering issues.
---

# Anime Renamer

Standardize anime media files to the **Scheme A** format compatible with
Emby, Jellyfin, and Plex media servers.

## Format specification

```
TV:      {FolderName} - S{Season}E{Episode}.{lang}{ext}
Movie:   {FolderName} - {MovieLabel}.{lang}{ext}
OVA/SP:  {FolderName} - S{Season}SP{Number}.{lang}{ext}
```

**Language suffixes**: `.chs`, `.cht`, `.sc`, `.tc`, `.jpn`, `.chs&jpn`,
`.scjp`, `.tcjp`, etc. If no language tag, omit.

**Movie labels** for multi-movie folders:
- EVA: `1.11 序`, `2.22 破`, `3.33 Q`, `4.44 终`
- Heaven's Feel: `第1章 presage flower`, `第3章 Spring Song`
- Generic: `Movie I`, `Movie 1`, `Part2`

## Workflow

### Phase 1: Survey the directory

Before renaming, always survey first:
```bash
python scripts/anime_renamer.py /path/to/Anime --dry-run
```

This prints all planned changes without executing them. Review the output
carefully — note any `⚠️ 冲突` (collision) warnings.

### Phase 2: Identify RSS/managed folders

If the user has qBittorrent or similar auto-downloading new episodes, those
folders should be **skipped**. Read the RSS download rules from:
```
/var/apps/qBittorrent/target/qBittorrent_conf/config/rss/download_rules.json
```
Look for `savePath` values → those are the RSS-managed folders. Pass them to
`--skip` or edit `SKIP_FOLDERS` in the script.

### Phase 3: Execute

After confirming the dry-run output:
```bash
python scripts/anime_renamer.py /path/to/Anime
```

### Phase 4: Fix false markers (if needed)

If a previous run added codec labels (`.x265`, `.HEVC-10bit`, `.AVC-8bit`)
that shouldn't be there:
```bash
python scripts/anime_renamer.py /path/to/Anime --cleanup-markers
```

### Special: Monogatari Series S2 merge

The Monogatari Series Second Season is typically stored as separate
sub-chapters under `物语系列 第二季合集/`. Use the **separate** merge script
(`scripts/monogatari_s2_merge.py`) to combine them in broadcast order.
This is a special-case tool not bundled into the main renamer — run it
before the standard rename pass:

```bash
# Step 1: Merge chapters
python scripts/monogatari_s2_merge.py /path/to/Anime --dry-run
python scripts/monogatari_s2_merge.py /path/to/Anime

# Step 2: Then run the standard renamer
python scripts/anime_renamer.py /path/to/Anime --dry-run
python scripts/anime_renamer.py /path/to/Anime
```

**Broadcast order mapping (26 episodes):**

| Episodes | Chapter | Notes |
|----------|---------|-------|
| S02E01-05 | 猫物语(白) | 正片, includes Recap at E06 |
| S02E06 | 猫物语(白) 总集篇 | Recap |
| S02E07-10 | 倾物语 | 正片 |
| S02E11 | 倾物语 总集篇 | Recap |
| S02E12-15 | 囮物语 | 正片 |
| S02E16 | 囮物语 总集篇 | Recap |
| S02E17-20 | 鬼物语 | 正片 |
| S02E21-26 | 恋物语 | 正片 |

## Episode number detection

The script handles **20+ naming conventions** including:

| Pattern | Example | Source |
|---------|---------|--------|
| `[01]` | `[VCB-Studio] Title [01][Ma10p_1080p].mkv` | VCB, most fansub |
| ` - 01` | `[ANi] Title - 01 [1080P][Baha].mp4` | ANi, Baha |
| `EP01` | `Title EP01.mkv` | Western releases |
| `TV01` | `EVA TV01.mkv` | EVA style |
| `第01話` | `Title 第01話.mkv` | Japanese raw |
| ` 01 ` | `Clannad 01 [BD...].mkv` | Space-delimited |
| `S01E01` | `Title.S01E01.1080p.mkv` | Scene standard |
| `#01` | `#01 Title [BD...].mkv` | Animator Expo |
| `.01.` | `Title.01.中日双语.mp4` | 云光字幕组 |
| `.S2-01.` | `Title.S2-01.中日双语.mp4` | 辉夜大小姐 S2 |
| `Layer 01` | `Layer 01 Title.mkv` | Lain style |
| `[03v2]` | `Title [03v2].mkv` | Versioned |
| `[06.5]` | `Title [06.5].mkv` | Half episodes |
| `TV26END` | `Title TV26END.mkv` | Final episode |
| `[88-90()]` | `Title [88-90(完结篇)].mkv` | Merged movies |

## Collision avoidance

When two source files would produce the same destination name, the script
detects version markers to disambiguate:
- **Director's Cut** → appends `.DC`
- **[Remix]** → appends `.Remix`
- **CHS/CHT variants** → preserved with language suffix
- **Movie 01/02** → extracted as label

Files that can't be safely disambiguated are **skipped** (original name kept)
rather than overwritten.

## Folder type detection

- **Movie folders**: detected by keywords (`剧场版`, `Movie`, etc.) or
  heuristic (≤10 files, none have episode numbers)
- **TV folders**: everything else
- **Special cases**: 白箱 in-universe OVAs (第三飞行少女队, Exodus!)

## Season detection

Season numbers are extracted from folder names:
- `进击的巨人 S1` → Season 1
- `ARIA S2` → Season 2
- `Clannad After Story` → Season 1 (no explicit marker)

## Prerequisites

- Python 3.6+
- No external dependencies (stdlib only)

## Important notes

1. **Always dry-run first** — the script touches hundreds of files, mistakes
   are costly to undo
2. **Exclude RSS-managed folders** — qBittorrent will lose track of renamed
   seeding files
3. **Subtitle `.ass` files rename alongside their `.mkv`** — both get the
   same episode label, differentiated by language suffix
4. **Font archives (`.7z`, `.zip`, `.rar`) are never renamed**
5. **`.nfo` metadata files are renamed** alongside their video
6. **Empty folders are skipped** without error
