#!/usr/bin/env python3
"""Make one lullaby video: compose, render audio, draw a picture, build the mp4,
and optionally upload it (private by default).

Examples
  python make_episode.py --minutes 2            quick test, nothing uploaded
  python make_episode.py                        a full episode, nothing uploaded
  python make_episode.py --upload               full episode, uploaded as private
"""
import argparse
import csv
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from lullaby import compose, meta, synth, visual


def run_ffmpeg(args):
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed. On a Mac: brew install ffmpeg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--minutes", type=int, help="length in minutes (default: 30, 45 or 60, picked by the seed)")
    p.add_argument("--seed", type=int, help="same seed gives the same episode")
    p.add_argument("--style", choices=compose.STYLES, help="instrument (default: picked by the seed)")
    p.add_argument("--bpm", type=int, help="tempo, 44 to 80 (default: picked by the seed)")
    p.add_argument("--out", default="output", help="folder for finished episodes")
    p.add_argument("--upload", action="store_true", help="upload to YouTube after building")
    p.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    p.add_argument("--keep-audio", action="store_true", help="keep the WAV file next to the video")
    args = p.parse_args()

    seed = args.seed or int(datetime.now().strftime("%y%m%d%H%M"))
    rng = random.Random(seed)
    style = args.style or rng.choice(compose.STYLES)
    bpm = args.bpm or rng.randint(52, 68)
    minutes = args.minutes or rng.choice([30, 45, 60])

    out = Path(args.out) / f"{seed}-{style}"
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()

    print(f"1/4 Composing {minutes} min of {style} at {bpm} BPM (seed {seed})")
    events, info = compose.compose(seed, minutes, bpm, style)
    real_minutes = max(1, round(info["total_seconds"] / 60))

    print("2/4 Rendering audio")
    wav = out / "audio.wav"
    with tempfile.TemporaryDirectory() as tmp:
        qa = synth.render(events, info["total_seconds"], wav, tmp, seed)
    (out / "levels.json").write_text(json.dumps(qa, indent=2))
    print(f"  median level {qa['median_level_dbfs']} dBFS, biggest jump {qa['biggest_jump_db']} dB")
    for w in qa["warnings"]:
        print(f"  WARNING: {w}")

    print("3/4 Drawing the picture and building the video")
    bg = out / "background.png"
    visual.make_background(seed, bg)
    thumb = out / "thumbnail.jpg"
    run_ffmpeg(["-i", str(bg), "-vf", "scale=1280:720", "-q:v", "3", str(thumb)])
    video = out / "video.mp4"
    run_ffmpeg([
        "-loop", "1", "-framerate", "5", "-i", str(bg), "-i", str(wav),
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "5",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(video),
    ])
    if not args.keep_audio:
        wav.unlink()

    print("4/4 Writing the title and description")
    info_meta = meta.build(info, real_minutes, datetime.now().strftime("%Y-%m-%d"))
    (out / "metadata.json").write_text(json.dumps(info_meta, indent=2))
    print(f"  {info_meta['title']}")

    video_id = ""
    if args.upload:
        from lullaby import upload
        print(f"Uploading as {args.privacy} ...")
        video_id = upload.upload(video, info_meta, thumb, args.privacy)
        print(f"Done. Review it here: https://studio.youtube.com/video/{video_id}/edit")
    else:
        print("Not uploaded. Add --upload to send it to your channel.")

    log = Path(args.out) / "episodes.csv"
    new = not log.exists()
    with open(log, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "seed", "style", "bpm", "minutes", "title", "video_id"])
        w.writerow([datetime.now().isoformat(timespec="minutes"), seed, style, bpm, real_minutes,
                    info_meta["title"], video_id])

    print(f"\nFinished in {int(time.time() - started)} s. Files are in {out}")


if __name__ == "__main__":
    main()
