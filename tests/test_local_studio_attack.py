"""Synthetic media only. Craft and Resolve are always the repository's stand-ins."""
import os
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.fakepc import Done
from tests.test_studio import Studio


class Registration(Studio):
    def test_temporary_source_swap(self):
        src = self.inputs / "a.mp4"
        original = src.read_bytes()

        def export(args, cwd):
            if "export" in args:
                self.pc.video(src, tag="WRONG")
                self.pc._film(args, cwd)
                src.write_bytes(original)
                return Done()

        self.pc.before["film"] = export
        r = self.cut()
        if r["ok"]:
            self.assertEqual(json.loads(self.result(r).read_text())["tag"], "A+B")

    def test_truncated_after_decode(self):
        def truncate(args, cwd):
            self.pc._ffmpeg(args, cwd)
            (cwd / "review.mp4").write_bytes(b"")
            return Done()

        self.pc.before["ffmpeg"] = truncate
        self.assertFalse(self.cut()["ok"], "zero-byte review registered as finished")

    def test_old_result_without_size(self):
        r = self.cut()
        record = self.record(r["job"])
        old = json.loads(record.read_text())
        old.pop("sha256")
        record.write_text(json.dumps(old))
        self.result(r, "receipt.json").write_text("{")  # old size record is unreadable
        self.result(r).write_bytes(b"")
        self.assertFalse(self.bridge.studio_result(r["job"])["ok"])

    def test_swap_before_launch(self):
        prior = self.cut()
        launch = self.pc.studio

        def after_selection(*args):
            self.pc.video(self.result(prior), n=192, tag="OTHER TAKE")
            return launch(*args)

        with patch.object(self.pc, "studio", after_selection):
            result = self.bridge.studio_cut(prior["asset_ids"])
        self.assertFalse(result["ok"], "changed registered take was used by the next cut")

    def test_stale_edit_list(self):
        source = self.cut()
        edit = self.resolve.prepare(source["asset_ids"][0], [[96, 192]])
        self.pc.video(self.result(source), n=48, tag="SHORTER")
        self.assertFalse(self.bridge.studio_result(edit["job"])["ok"],
                         "the entire selected range is now beyond the proxy")

    def test_damaged_board_pdf(self):
        self.pc.picture(self.inputs / "still.png")
        board = self.bridge.studio_board("input:still.png")
        self.assertTrue(board["ok"])
        self.result(board, "board.pdf").write_bytes(b"")
        self.assertFalse(self.bridge.studio_result(board["job"])["ok"])

    def test_missing_board_picture(self):
        self.pc.picture(self.inputs / "red.png", color=(255, 0, 0))

        def wrong_page(args, cwd):
            self.pc.picture(cwd / "page.png", (960, 540), color=(0, 0, 255))
            return Done()

        self.pc.before["pdf"] = wrong_page
        self.assertFalse(self.bridge.studio_board("input:red.png")["ok"])


FF, PROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
# Without a named font, drawtext crashes on Windows.
FONT = r"fontfile=C\\:/Windows/Fonts/arial.ttf:" if os.name == "nt" else ""


@unittest.skipUnless(FF and PROBE, "requires existing FFmpeg and FFprobe; no installation")
class Playback(Studio):
    """Only the synthetic output goes through real FFmpeg, never a user's media."""
    def setUp(self):
        super().setUp()
        self.movie = self.pc.root / "synthetic.mp4"

        def probe(args, cwd):
            if Path(args[-1]).parent != self.inputs:
                return Done(subprocess.check_output([PROBE, *args]))

        def render(args, cwd):
            if "export" in args or "render" in args:
                shutil.copyfile(self.movie, cwd / ("review.mp4" if "export" in args else "title.mp4"))
                return Done()

        self.pc.before.update(film=render, effect=render, ffprobe=probe,
                              ffmpeg=lambda args, cwd: Done(subprocess.check_output([FF, *args])))

    def make(self, *options):
        subprocess.run([FF, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=640x360:r=24:d=4", "-c:v", "libx264", "-bf", "0",
                        *options, self.movie], check=True)

    def test_hidden_first_second(self):
        self.make()
        trimmed = self.pc.root / "trimmed.mp4"
        subprocess.run([FF, "-nostdin", "-v", "error", "-ss", "1", "-i", self.movie,
                        "-c", "copy", trimmed], check=True)
        self.movie = trimmed
        data = subprocess.check_output([PROBE, "-v", "error", "-count_frames", "-show_streams",
                                        "-of", "json", trimmed])
        stream = json.loads(data)["streams"][0]
        self.assertEqual((stream["nb_frames"], stream["nb_read_frames"]), ("96", "72"))
        self.assertFalse(self.cut("a")["ok"], "only 72 of 96 pictures play")

    def test_uneven_frame_times(self):
        self.make("-vf", "settb=1/48,setpts='2*N+2*eq(N,12)'", "-fps_mode", "passthrough",
                  "-enc_time_base", "1:48", "-video_track_timescale", "48000")
        data = subprocess.check_output([PROBE, "-v", "error", "-show_entries", "packet=duration",
                                        "-of", "json", self.movie])
        self.assertEqual(max(p["duration"] for p in json.loads(data)["packets"]), 4000)
        self.assertFalse(self.cut("a")["ok"], "a double-length frame passed as constant 24 fps")

    def test_one_frame_title(self):
        self.make("-vf", "drawtext=" + FONT + "text=MOON:fontsize=36:fontcolor=white:x=200:y=140:enable=not(n)")
        self.assertFalse(self.bridge.studio_title("MOON")["ok"], "95 blank frames after the first")
