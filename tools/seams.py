#!/usr/bin/env python3
"""Check every joint of a clip assembled from several takes — as one picture.

A single cut from a podcast has no joints: `cut.py` takes one continuous window.
A reel assembled from phone takes has many, and each joint can break in ways the
transcript does not show: a word chopped in half, a click, a jump in loudness, a
visible jump in the picture, two phrases glued with no breath between them.
Listening to every joint one by one takes long; looking at a sheet takes a minute.

One row per joint: the frame just before and just after it, the waveform around it
with a red line at the joint, and the words around it (from a transcript of the
ASSEMBLED clip, `transcribe.py --words`). A red row means a word runs across the
joint, the pause there is too long, or two words touch with no gap.

Joint times come either from the pieces the clip was concatenated from (`--parts`,
their durations add up) or are given directly (`--at`).

Usage:
    python seams.py --src reel.mp4 --parts p1.mp4 p2.mp4 p3.mp4 --timing reel.json --out seams
    python seams.py --src reel.mp4 --at 12.4 25.06 --out seams
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def load_words(timing: Path) -> list:
    data = json.loads(timing.read_text(encoding="utf-8"))
    words = [(float(w["start"]), float(w["end"]), (w.get("word") or "").strip())
             for seg in data.get("segments", []) for w in (seg.get("words") or [])]
    if not words:
        sys.exit(f"{timing}: no word timings — transcribe the assembled clip with --words")
    return sorted(words)


def font_file():
    """drawtext без явного шрифта на Windows падает внутри fontconfig — ищем сами."""
    for p in (os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
              "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.isfile(p):
            return p.replace("\\", "/").replace(":", "\\:")
    return None


def ff_path(p) -> str:
    return os.path.abspath(p).replace("\\", "/").replace(":", "\\:")


def judge(T: float, words: list, max_pause: float, win: float):
    """Слова вокруг стыка и замечания к нему."""
    near = [w for w in words if w[1] > T - win and w[0] < T + win]
    # across = sticks out by 0.1 s on both sides: GigaAM word ends are emission moments,
    # 0.04–0.05 s late, so a sentence-final word "crosses" every tight joint otherwise
    cross = [w for w in near if w[0] < T - 0.1 and w[1] > T + 0.1]
    before = [w for w in near if w[1] <= T + 0.1 and w not in cross]
    after = [w for w in near if w[0] >= T - 0.1 and w not in cross and w not in before]
    flags = []
    if cross:
        flags.append("word across the joint: " + " ".join(w[2] for w in cross))
    elif before and after:
        gap = after[0][0] - before[-1][1]
        if gap > max_pause:
            flags.append(f"pause {gap:.1f}s")
        elif gap < 0.05:
            flags.append("no gap between words")
    text = (" ".join(w[2] for w in before) + (" [" + " ".join(w[2] for w in cross) + "]" if cross else "")
            + " | " + " ".join(w[2] for w in after))
    return flags, text


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", required=True, type=Path, help="the assembled clip")
    p.add_argument("--parts", nargs="+", type=Path, help="files it was concatenated from, in order")
    p.add_argument("--at", nargs="+", type=float, help="joint times in the clip, seconds")
    p.add_argument("--timing", type=Path, help="transcribe.py --words of the ASSEMBLED clip")
    p.add_argument("--out", required=True, type=Path, help="folder for the sheets")
    p.add_argument("--win", type=float, default=1.5, help="waveform ± seconds around a joint")
    p.add_argument("--max-pause", type=float, default=1.5)
    p.add_argument("--per-sheet", type=int, default=6)
    args = p.parse_args()
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found in PATH")

    total = duration(args.src)
    if args.parts:
        joints, t = [], 0.0
        for part in args.parts[:-1]:
            t += duration(part)
            joints.append(t)
        expected = t + duration(args.parts[-1])
        if abs(expected - total) > 1.0:
            sys.exit(f"parts add up to {expected:.1f}s but the clip is {total:.1f}s — "
                     f"not the files it was assembled from, or pass the joints with --at")
    elif args.at:
        joints = sorted(args.at)
    else:
        sys.exit("give --parts or --at")
    words = load_words(args.timing) if args.timing else []
    if words:
        tdur = float(json.loads(args.timing.read_text(encoding="utf-8")).get("duration") or 0)
        if tdur and abs(tdur - total) > 1.0:
            sys.exit(f"transcript is {tdur:.1f}s but the clip is {total:.1f}s — it belongs to "
                     f"another version; transcribe the assembled file again")
    font = font_file()
    W, WH = 960, 140
    tmp = Path(tempfile.mkdtemp(prefix="reels_seams_"))
    rows, problems = [], []
    try:
        for k, T in enumerate(joints, 1):
            flags, text = judge(T, words, args.max_pause, args.win) if words else ([], "")
            if flags:
                problems.append((k, T, flags))
            fb, fa, wave = tmp / f"{k:03d}_b.png", tmp / f"{k:03d}_a.png", tmp / f"{k:03d}_w.png"
            for path, at in ((fb, max(0.0, T - 0.2)), (fa, min(total - 0.05, T + 0.05))):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(args.src),
                                "-frames:v", "1", "-vf", f"scale={W // 2}:-2", str(path)], check=True)
            a, b = max(0.0, T - args.win), min(total, T + args.win)
            mark = int((T - a) / (b - a) * W)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}",
                            "-i", str(args.src), "-filter_complex",
                            f"[0:a]aformat=channel_layouts=mono,showwavespic=s={W}x{WH}:colors=0xDDDDDD,"
                            f"drawbox=x={mark - 1}:y=0:w=3:h={WH}:color=red@1:t=fill",
                            "-frames:v", "1", str(wave)], check=True)
            m, s = divmod(T, 60)
            lines = [f"{k:02d}  {int(m):02d}:{s:05.2f}  {'!! ' + '; '.join(flags) if flags else 'ok'}",
                     text[-110:] if words else "(no --timing: words not checked)"]
            graph = (f"[0:v][1:v]hstack=2[f];[f][2:v]vstack=2,pad=iw:ih+64:0:0:color=0x202020,"
                     f"drawbox=x=0:y=ih-64:w=iw:h=64:color={'0x8B1A1A' if flags else '0x202020'}@1:t=fill")
            # по строке на drawtext: перевод строки внутри textfile ffmpeg 9 не рисует
            for li, (line, y) in enumerate(zip(lines, ("h-58", "h-30"))):
                tf = tmp / f"{k:03d}_{li}.txt"
                tf.write_text(line, encoding="utf-8")
                if font:
                    graph += (f",drawtext=fontfile='{font}':textfile='{ff_path(tf)}':x=10:y={y}:"
                              f"fontsize=20:fontcolor=white")
            row = tmp / f"row_{k:03d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fb), "-i", str(fa), "-i", str(wave),
                            "-filter_complex", graph, str(row)], check=True)
            rows.append(row)
        args.out.mkdir(parents=True, exist_ok=True)
        for j in range(0, len(rows), args.per_sheet):
            chunk = rows[j:j + args.per_sheet]
            out = args.out / f"seams_{j // args.per_sheet + 1:02d}.png"
            inputs = sum((["-i", str(r)] for r in chunk), [])
            stack = (f"{''.join(f'[{i}:v]' for i in range(len(chunk)))}vstack={len(chunk)}"
                     if len(chunk) > 1 else "null")
            subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", stack, str(out)],
                           check=True)
            print(f"  {out}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for k, T, flags in problems:
        print(f"  joint {k:02d}  {T:7.2f}s  " + "; ".join(flags))
    print(f"\n{len(joints)} joints, {len(problems)} flagged. Look at every row: no step in the "
          f"waveform, no jump between the two frames.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
