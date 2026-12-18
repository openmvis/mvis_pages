"""Rolling-shutter readout clip for the homepage 360° camera band (Insta360 X6, front lens).

  python site/scripts/render_readout_video.py <scene_dir> [--frame 27]

<scene_dir> is the hero's exported scene of take 028 (30 Hz bag, s 31-46, as recorded since 2026-12-17, earlier blurred; openmvis-internal
results/community_sensors/demos/insta360-x6/home/scene_A, private). Frames <frame> and <frame>+1 of cam0 are the
previous and the new frame; board corners and tags come from the detections of the new frame, the readout
(14.565 ms) and time offset from the scene's meta.json (the solve), the camera rotation from imu/imu0.csv. Writes site/public/media/home/x6_readout.mp4 (800 px) and
x6_readout.jpg (the finished frame, also the reduced-motion still).
Needs an ffmpeg with libx264 (H.264 plays everywhere; VP9 came out larger); FFMPEG=/usr/bin/ffmpeg picks one other than the first on PATH.
"""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import _lib
from mvis_site import readout_video as R

OUT = _lib.REPO / "site/public/media/home"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", type=Path)
    ap.add_argument("--frame", type=int, default=27, help="index of the previous frame (pair 27/28: board at the left edge, ~100 px motion)")
    a = ap.parse_args()
    meta = json.loads((a.scene / "meta.json").read_text())
    cam = next(c for c in meta["sensors"] if c["name"] == "cam0")
    det = {int(d["idx"]): d for d in json.loads((a.scene / "detections.json").read_text())["cam0"]}
    old, new = (np.asarray(Image.open(a.scene / det[i]["file"]).convert("L")) for i in (a.frame, a.frame + 1))
    d1 = det[a.frame + 1]
    uv = np.asarray(d1["uv_det"], float).reshape(-1, 2)
    imu = np.loadtxt(a.scene / "imu/imu0.csv", delimiter=",", skiprows=1)
    # the frame's rows are captured over [t_cam + td, t_cam + td + readout] on the IMU clock
    deg = R.degrees_per_readout(imu[:, 0], imu[:, 1:4], float(d1["t_cam"]) + cam["td"], cam["readout"])
    board = R.Board(uv=uv, tags=R.tag_centres(d1["ids"], uv), deg_per_readout=deg)
    tm = R.Timing(readout_ms=cam["readout"] * 1000)
    h = old.shape[0]
    t0, t1 = (R.row_time_ms(v, h, tm.readout_ms) for v in (uv[:, 1].min(), uv[:, 1].max()))
    print(f"readout {tm.readout_ms:.3f} ms; board rows {uv[:, 1].min():.0f}-{uv[:, 1].max():.0f} of {h}: {t0:.1f}-{t1:.1f} ms; "
          f"{len(board.tags)} tags; camera turns {deg:.2f} deg per readout; {tm.n_frames} frames, slowed {tm.slowdown:.0f}x")
    OUT.mkdir(parents=True, exist_ok=True)
    size = 800     # one file: 87 kB, sharp on 2x screens at the ~330 px the panel gets
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(tm.n_frames):
            R.render_frame(old, new, k, tm, board, size).save(f"{tmp}/{k:04d}.png")
        Image.open(f"{tmp}/{tm.n_frames - 1:04d}.png").convert("RGB").save(OUT / "x6_readout.jpg", quality=85)
        subprocess.run([os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-y", "-framerate", str(tm.fps), "-i", f"{tmp}/%04d.png",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", "-preset", "slow", "-movflags", "+faststart",
                        "-an", str(OUT / "x6_readout.mp4")], check=True)
    for f in sorted(OUT.glob("x6_readout*")):
        print(f"{f.name}: {f.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
