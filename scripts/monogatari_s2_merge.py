#!/usr/bin/env python3
"""
Monogatari Series S2 Chapter Merger
=====================================
Merges the five sub-chapters of Monogatari Series Second Season
(物语系列 第二季合集) into a single folder with sequential numbering
in broadcast order.

Broadcast order (2013):
  S02E01-05: 猫物語(白) Tsubasa Tiger      (5 episodes)
  S02E06:    猫物語(白) 总集篇              (Recap)
  S02E07-10: 傾物語 Kabukimonogatari       (4 episodes)
  S02E11:    傾物語 总集篇                  (Recap)
  S02E12-15: 囮物語 Otorimonogatari        (4 episodes)
  S02E16:    囮物語 总集篇                  (Recap)
  S02E17-20: 鬼物語 Onimonogatari          (4 episodes)
  S02E21-26: 恋物語 Koimonogatari          (6 episodes)

Total: 26 episodes (23 main + 3 recap)

Usage:
  # Dry run (preview)
  python monogatari_s2_merge.py /vol1/1000/Anime --dry-run

  # Execute
  python monogatari_s2_merge.py /vol1/1000/Anime

Output format:
  物语系列 S2 - S02E01 猫物语(白).mkv
  物语系列 S2 - S02E06 猫物语(白) 总集篇.mkv
  物语系列 S2 - S02E10 倾物语.mkv
  ...
"""

import os
import re
import sys
import argparse
import shutil

# ── Chapter definitions: (name, normal_ep_count, recap_number) ──
# recap_number refers to the per-chapter recap identifier (e.g., Recap 01)
# None means this chapter has no recap episode.

CHAPTERS = [
    ('猫物语(白)', 5, 1),    # 01-05 + Recap 01
    ('倾物语',     4, 2),    # 01-04 + Recap 02
    ('囮物语',     4, 3),    # 01-04 + Recap 03
    ('鬼物语',     4, None), # 01-04, no recap
    ('恋物语',     6, None), # 01-06, no recap
]

OLD_DIR_NAME = '物语系列 第二季合集'
NEW_DIR_NAME = '物语系列 S2'


def merge(anime_dir, dry_run=True):
    """Merge Monogatari S2 sub-chapters into one sequentially-numbered folder.

    Args:
      anime_dir: Path to the parent Anime directory
      dry_run:   If True, only preview without executing

    Returns:
      Number of files moved
    """
    old_dir = os.path.join(anime_dir, OLD_DIR_NAME)
    new_dir = os.path.join(anime_dir, NEW_DIR_NAME)

    if not os.path.isdir(old_dir):
        print(f'错误: 源目录不存在: {old_dir}')
        return 0

    if dry_run:
        print(f'[DRY RUN] 源: {old_dir}')
        print(f'[DRY RUN] 目标: {new_dir}')
        print()

    if not dry_run:
        os.makedirs(new_dir, exist_ok=True)

    absolute_ep = 0
    moved = 0

    for chapter_name, normal_count, recap_num in CHAPTERS:
        src_dir = os.path.join(old_dir, f'物语系列 {chapter_name}')

        if not os.path.isdir(src_dir):
            print(f'  ⚠️ 子目录不存在，跳过: {src_dir}')
            continue

        all_files = sorted(f for f in os.listdir(src_dir)
                           if os.path.isfile(os.path.join(src_dir, f)))

        normal_files = {}
        recap_files = []

        for fname in all_files:
            # Recap detection
            if re.search(r'Recap\s*0?(\d+)', fname):
                recap_files.append(fname)
                continue

            # Normal episode: extract number
            ep_match = re.search(r'\b0?(\d+)\b', fname)
            if ep_match:
                ep_num = int(ep_match.group(1))
                if ep_num <= normal_count:
                    normal_files.setdefault(ep_num, []).append(fname)

        # ── Process normal episodes ──
        for ep_num in sorted(normal_files.keys()):
            absolute_ep += 1
            for fname in sorted(normal_files[ep_num]):
                ext = os.path.splitext(fname)[1]
                new_name = (f'{NEW_DIR_NAME} - '
                            f'S02E{absolute_ep:02d} {chapter_name}{ext}')
                _do_move(src_dir, new_dir, fname, new_name, dry_run)
                moved += 1

        # ── Process recap (as last episode of chapter) ──
        if recap_num is not None and recap_files:
            absolute_ep += 1
            for fname in sorted(recap_files):
                ext = os.path.splitext(fname)[1]
                new_name = (f'{NEW_DIR_NAME} - '
                            f'S02E{absolute_ep:02d} {chapter_name} 总集篇{ext}')
                _do_move(src_dir, new_dir, fname, new_name, dry_run)
                moved += 1

    # ── Cleanup ──
    if not dry_run:
        for chapter_name, _, _ in CHAPTERS:
            src_dir = os.path.join(old_dir, f'物语系列 {chapter_name}')
            if os.path.isdir(src_dir) and not os.listdir(src_dir):
                os.rmdir(src_dir)
        if os.path.isdir(old_dir) and not os.listdir(old_dir):
            os.rmdir(old_dir)

    return moved


def _do_move(src_dir, dst_dir, fname, new_name, dry_run):
    """Execute or preview a single file move."""
    src = os.path.join(src_dir, fname)
    dst = os.path.join(dst_dir, new_name)

    if dry_run:
        print(f'  {fname}')
        print(f'  → {new_name}')
    else:
        if os.path.exists(dst):
            print(f'  ❌ 目标已存在: {dst}')
            return
        shutil.move(src, dst)


# ── CLI ──

def main():
    parser = argparse.ArgumentParser(
        description='Merge Monogatari Series S2 sub-chapters into '
                    'broadcast-order sequential numbering.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python monogatari_s2_merge.py /vol1/1000/Anime --dry-run
  python monogatari_s2_merge.py /vol1/1000/Anime
""")
    parser.add_argument('anime_dir', help='Path to Anime directory')
    parser.add_argument('--dry-run', action='store_true',
                        help='Preview without executing')
    args = parser.parse_args()

    if not os.path.isdir(args.anime_dir):
        print(f'错误: 目录不存在: {args.anime_dir}')
        sys.exit(1)

    moved = merge(args.anime_dir, dry_run=args.dry_run)
    mode = 'DRY RUN 预览' if args.dry_run else '执行'
    print(f'\n{mode}完成: 共 {moved} 个文件')


if __name__ == '__main__':
    main()
