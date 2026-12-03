#!/usr/bin/env python3
"""The lullaby agent. Each run it decides what to make, makes it, uploads it, and tidies up.

What it decides on its own
  - Instrument: the one used least in recent episodes, never the same twice in a row.
  - Length: 30, 45 or 60 minutes.
  - Tempo, key, picture, title: new every time (through the episode seed).
  - Whether to run at all: it stops if the weekly limit is already reached.

What it does afterwards
  - Writes a line in output/agent.log.
  - Deletes the big video files of older uploaded episodes to save disk space.

Examples
  python agent.py                  make one episode, do not upload (safe test)
  python agent.py --upload         make one episode and upload it as private
  python agent.py --upload --privacy public     upload and publish (see README first)
"""
import argparse
import csv
import random
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STYLES = ["musicbox", "bells", "harp", "piano"]


def read_log(out):
    path = out / "episodes.csv"
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def log(out, text):
    out.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now().isoformat(timespec='seconds')}  {text}"
    print(line, flush=True)
    with open(out / "agent.log", "a") as f:
        f.write(line + "\n")


def pick_style(rows, rng):
    recent = [r["style"] for r in rows[-6:]]
    last = recent[-1] if recent else None
    counts = {s: recent.count(s) for s in STYLES}
    candidates = [s for s in STYLES if s != last]
    least = min(counts[s] for s in candidates)
    return rng.choice([s for s in candidates if counts[s] == least])


def episodes_this_week(rows):
    cutoff = datetime.now() - timedelta(days=7)
    n = 0
    for r in rows:
        try:
            if datetime.fromisoformat(r["date"]) >= cutoff:
                n += 1
        except (KeyError, ValueError):
            pass
    return n


def tidy(out, rows, keep):
    """Remove the large files of older episodes that were uploaded. Keeps metadata."""
    uploaded = [r for r in rows if r.get("video_id")]
    for r in uploaded[:-keep] if keep > 0 else uploaded:
        folder = out / f"{r['seed']}-{r['style']}"
        for name in ("video.mp4", "background.png", "audio.wav"):
            p = folder / name
            if p.exists():
                p.unlink()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--upload", action="store_true", help="upload to YouTube (default: only make the episode)")
    p.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    p.add_argument("--max-per-week", type=int, default=14, help="stop if this many episodes were made in the last 7 days")
    p.add_argument("--keep", type=int, default=3, help="keep the video files of this many uploaded episodes")
    p.add_argument("--minutes", type=int, help="fixed length instead of 30, 45 or 60")
    p.add_argument("--out", default="output")
    args = p.parse_args()

    out = Path(args.out)
    rows = read_log(out)

    n = episodes_this_week(rows)
    if n >= args.max_per_week:
        log(out, f"Skipped: {n} episodes in the last 7 days (limit {args.max_per_week}).")
        return 0

    rng = random.Random()
    style = pick_style(rows, rng)
    minutes = args.minutes or rng.choice([30, 45, 60])
    bpm = rng.randint(52, 68)
    seed = int(datetime.now().strftime("%y%m%d%H%M"))

    log(out, f"Starting: {minutes} min of {style} at {bpm} BPM, seed {seed}, "
             f"{'upload as ' + args.privacy if args.upload else 'no upload'}.")
    cmd = [sys.executable, str(ROOT / "make_episode.py"), "--minutes", str(minutes), "--style", style,
           "--bpm", str(bpm), "--seed", str(seed), "--out", str(out)]
    if args.upload:
        cmd += ["--upload", "--privacy", args.privacy]

    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        log(out, f"FAILED with code {result.returncode}. Nothing was uploaded. Run it again to retry.")
        return result.returncode

    rows = read_log(out)
    last = rows[-1] if rows else {}
    log(out, f"Done: {last.get('title', '')}  video_id={last.get('video_id') or '(not uploaded)'}")
    tidy(out, rows, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
