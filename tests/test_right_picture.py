"""The finished file shows the chosen clips, in their order, the whole title and the chosen picture."""
import io
import json

from tests.fakepc import Done
from tests.test_studio import Studio


class RightPicture(Studio):
    def test_clips_in_the_wrong_order_are_refused(self):
        def swap(args, cwd):
            if "import" in args:
                i = args.index("import") + 1
                (cwd / "bins.fcproj").write_text(json.dumps(args[i:][::-1]))
                return Done()

        self.pc.before["film"] = swap
        r = self.cut()
        self.assertFalse(r["ok"])
        self.assertIn("in its place", json.dumps(r))

    def test_two_takes_that_look_alike_are_not_exchanged(self):
        def small(args, cwd):
            if "rawvideo" in args:
                from pathlib import Path
                f = json.loads(Path(args[args.index("-i") + 1]).read_text())
                return Done(b"".join(bytes([{"A": 100, "B": 108}[tag]]) * (32 * 18 * 3 * n)
                                     for tag, n in f.get("parts") or [[f["tag"], f["n"]]]))

        self.pc.before["ffmpeg"] = small
        self.assertTrue(self.cut()["ok"])
        self.pc.before["film"] = lambda args, cwd: (
            (cwd / "bins.fcproj").write_text(json.dumps(args[args.index("import") + 1:][::-1])) and Done()
            if "import" in args else None)
        self.assertFalse(self.cut()["ok"])

    def test_a_clip_turned_on_its_side_is_named(self):
        def turned(args, cwd):
            del self.pc.before["ffprobe"]
            data = json.loads(self.pc._ffprobe(args, cwd).stdout)
            self.pc.before["ffprobe"] = turned
            data["streams"][0]["side_data_list"] = [{"side_data_type": "Display Matrix", "rotation": self.turn}]
            return Done(json.dumps(data).encode())

        self.pc.before["ffprobe"] = turned
        for self.turn, good in ((-90, False), (90, False), (180, True), (0, True)):
            with self.subTest(turn=self.turn):
                self.assertEqual(self.cut()["ok"], good)

    def test_one_letter_is_not_the_title(self):
        def dot(args, cwd):
            if "image2pipe" in args:
                from PIL import Image
                im = Image.new("L", (640, 360), 20)
                im.paste(255, (310, 160, 330, 200))
                b = io.BytesIO()
                im.save(b, "PNG")
                return Done(b.getvalue())

        self.pc.before["ffmpeg"] = dot
        self.assertFalse(self.bridge.studio_title("WARRIOR")["ok"])
        self.assertTrue(self.bridge.studio_title("I")["ok"])

    def test_a_similar_storyboard_picture_is_refused(self):
        self.pc.picture(self.inputs / "red.png", color=(200, 30, 30))
        self.assertTrue(self.bridge.studio_board("input:red.png")["ok"])
        self.pc.before["pdf"] = lambda args, cwd: self.pc.picture(cwd / "page.png", (960, 540), color=(185, 40, 40)) and Done()
        self.assertFalse(self.bridge.studio_board("input:red.png")["ok"])
