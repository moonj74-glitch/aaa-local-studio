"""Results are what they say they are, bad input is named, and status agrees with the disk. See fakepc.py."""

import json
import subprocess
import pathlib
import re
import unittest
from unittest import mock

from tests.fakepc import PC, Done


class Studio(unittest.TestCase):
    def setUp(self):
        self.pc = PC()
        self.addCleanup(self.pc.close)
        self.inputs = self.pc.phone / "Inputs"
        for tag in "ab":
            self.pc.video(self.inputs / f"{tag}.mp4", tag=tag.upper())
        self.bridge = self.pc.load("Phone/bridge.py")
        self.resolve = self.pc.load("resolve_cli.py")

    def cut(self, *names):
        r = self.bridge.studio_cut([f"input:{n}.mp4" for n in names or "ab"])
        return r

    def result(self, r, name="review.mp4"):
        return self.pc.home / r["job"] / name

    def record(self, job):
        return self.pc.phone / "Results" / f"{job}.json"

    def tree(self):
        return {str(p.relative_to(self.pc.home)): p.read_bytes() for p in self.pc.home.rglob("*") if p.is_file()}


class StillWorks(Studio):
    def test_status_title_board_cut_and_handoff(self):
        s = self.bridge.studio_status()
        self.assertEqual((s["ok"], s["missing"]), (True, []))
        t = self.bridge.studio_title("Moon")
        self.assertEqual((t["ok"], t["picture"]), (True, [640, 360, "24", 96]))
        self.pc.picture(self.inputs / "p.png")
        self.assertTrue(self.bridge.studio_board("input:p.png")["ok"])
        c = self.cut()
        self.assertEqual(json.loads(self.result(c).read_text())["tag"], "A+B")
        self.assertEqual(self.bridge.studio_result(c["job"]), c)
        again = self.bridge.studio_cut(c["asset_ids"] + ["input:a.mp4"])
        self.assertEqual(json.loads(self.result(again).read_text())["tag"], "A+B+A")
        e = self.resolve.prepare(c["asset_ids"][0], [[0, 48], [96, 144]])
        self.assertEqual((e["frames"], e["fps"]), (96, 24))
        self.assertTrue(self.bridge.studio_result(e["job"])["ok"])
        self.assertEqual(self.resolve.prepare(c["asset_ids"][0], [[0, 48], [96, 144]]), e)

    def test_held_work_stays_held_and_starts_nothing(self):
        before = self.tree()
        for r in (self.bridge.studio_demo(), self.bridge.studio_motion("smooth", "input:a.mp4"),
                  self.bridge.studio_motion("camera", "input:a.mp4"), self.bridge.studio_storyboard([]), self.bridge.studio_perform("x")):
            self.assertFalse(r["ok"])
        self.assertEqual((self.pc.calls, self.tree()), ([], before))

    def test_align_needs_an_earlier_smooth_result(self):
        c = self.cut()
        with self.assertRaisesRegex(ValueError, "previous RIFE result"):
            self.bridge.studio_motion("align", c["asset_ids"][0])


class SameResult(Studio):
    def test_a_changed_or_removed_result_is_not_passed_on(self):
        for damage in (lambda f: self.pc.video(f, tag="A+X", n=192), lambda f: self.pc.video(f, tag="other", n=500), lambda f: f.unlink()):
            c = self.cut()
            asset = c["asset_ids"][0]
            damage(self.result(c))
            with self.assertRaisesRegex(ValueError, "changed or removed"):
                self.bridge.studio_cut([asset, "input:a.mp4"])
            with self.assertRaises((ValueError, OSError)):
                self.resolve.prepare(asset, [[0, 10]])
            r = self.bridge.studio_result(c["job"])
            self.assertEqual((r["ok"], r["changed_or_missing"]), (False, ["review.mp4"]))

    def test_same_size_swap_is_caught(self):
        c = self.cut()
        f = self.result(c)
        size = f.stat().st_size
        f.write_text(f.read_text().replace("A+B", "X+Y"))
        self.assertEqual(f.stat().st_size, size)
        self.assertFalse(self.bridge.studio_result(c["job"])["ok"])
        with self.assertRaisesRegex(ValueError, "no longer matches the record of its job"):
            self.resolve.prepare(c["asset_ids"][0], [[0, 10]])

    def test_editing_a_project_file_does_not_spoil_the_video(self):
        c = self.cut()
        self.result(c, "edit.fcproj").write_text("edited by hand, and longer than it was before " * 9)
        self.assertTrue(self.bridge.studio_result(c["job"])["ok"])

    def test_a_lost_or_strange_fingerprint_is_not_trusted(self):
        """Found by Claude Fable and GPT, 2027-01-01: the record lost its fingerprint and a swapped film of the same size passed."""
        for change in ("record lost", "record differs", "receipt lost one"):
            with self.subTest(change):
                made = self.cut()
                record, proof = self.record(made["job"]), self.result(made, "receipt.json")
                info, own = json.loads(record.read_text()), json.loads(proof.read_text())
                if change == "record lost":
                    info.pop("sha256")
                    record.write_text(json.dumps(info))
                    self.assertTrue(self.bridge.studio_result(made["job"])["ok"], "the untouched film still passes")
                elif change == "record differs":
                    info["sha256"] = {key: "0" * 64 for key in info["sha256"]}
                else:
                    info.pop("sha256")
                    own["sha256"].pop("review.mp4")
                record.write_text(json.dumps(info))
                proof.write_text(json.dumps(own))
                film = self.result(made)
                if change != "record differs":
                    film.write_text(film.read_text().replace("A+B", "X+Y"))
                self.assertFalse(self.bridge.studio_result(made["job"])["ok"])
                with self.assertRaisesRegex(ValueError, "no longer matches the record of its job"):
                    self.resolve.prepare(made["asset_ids"][0], [[0, 10]])

    def test_older_accepted_results_keep_working(self):
        c = self.cut()
        for f, drop in ((self.record(c["job"]), ("sha256", "sources")), (self.result(c, "receipt.json"), ("sha256", "sources"))):
            d = json.loads(f.read_text())
            f.write_text(json.dumps({k: v for k, v in d.items() if k not in drop}))
        self.assertTrue(self.bridge.studio_result(c["job"])["ok"])
        self.assertTrue(self.resolve.prepare(c["asset_ids"][0], [[0, 10]])["ok"])
        self.pc.video(self.result(c), tag="a different length")
        self.assertFalse(self.bridge.studio_result(c["job"])["ok"])
        with self.assertRaisesRegex(ValueError, "no longer matches the record of its job"):
            self.resolve.prepare(c["asset_ids"][0], [[0, 11]])
        bare = self.pc.home / "job-old00001"
        bare.mkdir()
        self.record("job-old00001").write_text(json.dumps({"job": "job-old00001", "ok": True}))
        self.assertTrue(self.bridge.studio_result("job-old00001")["ok"])

    def test_a_clip_swapped_during_the_job_is_refused(self):
        kept_out = []

        def swap(args, cwd):
            if "import" in args:
                try:
                    self.pc.video(self.inputs / "a.mp4", tag="SWAPPED")
                except PermissionError:
                    kept_out.append(True)

        self.pc.before["film"] = swap
        r = self.cut()
        if kept_out:  # Windows holds the clip, so the job is made from the right one
            self.assertTrue(r["ok"])
            return
        self.assertFalse(r["ok"])
        self.assertIn("a.mp4 changed while the job was running", r["message"])
        self.assertFalse(self.record(r["job"]).exists())

    def test_the_record_names_the_exact_clips(self):
        r = self.cut("b", "a")
        self.assertEqual([s["name"] for s in r["sources"]], ["b.mp4", "a.mp4"])
        self.assertTrue(all(re.fullmatch("[0-9a-f]{64}", s["sha256"]) for s in r["sources"]))

    def test_a_result_altered_before_it_is_recorded_is_refused(self):
        real = self.pc.studio

        def meddled(*a):
            code, text = real(*a)
            f = self.pc.home / json.loads(text)["folder"].split("/")[-1].split("\\")[-1] / "review.mp4"
            f.write_text(f.read_text().replace("A+B", "X+Y"))
            return code, text

        with mock.patch.object(self.pc, "studio", meddled), self.assertRaisesRegex(RuntimeError, "verification failed"):
            self.cut()

    def test_two_results_with_one_label_both_keep_their_names(self):
        self.pc.before["film"] = lambda a, cwd: self.pc.picture(cwd / "review.png") and None if "export" in a else None
        r = self.cut()
        self.assertEqual(sorted(r["assets"].values()), ["review.mp4", "review.png"])
        for i in r["asset_ids"]:
            self.bridge.asset(i, {".mp4", ".png"})
        self.assertEqual(len(r["asset_ids"]), 2)

    def test_a_program_that_makes_the_wrong_length_is_refused(self):
        self.pc.before["film"] = lambda a, cwd: self.pc.video(cwd / "review.mp4", n=191) and Done() if "export" in a else None
        r = self.cut()
        self.assertFalse(r["ok"])
        self.assertIn("Unexpected video properties", r["message"])


class BadInput(Studio):
    def test_one_odd_item_does_not_hide_the_good_clips(self):
        (self.inputs / "folder.png").mkdir()
        (self.inputs / "notes.txt").write_text("x")
        try:
            (self.inputs / "link.mp4").symlink_to(self.inputs / "a.mp4")
            odd = 3
        except OSError:  # Windows without the right to make links
            odd = 2
        a = self.bridge.studio_assets()
        self.assertEqual((sorted(a["inputs"]), a["inputs_not_usable"]), (["input:a.mp4", "input:b.mp4"], odd))
        self.assertTrue(self.cut()["ok"])
        for bad in ("input:folder.png", "input:link.mp4", "input:../bridge.py", "input:", "a.mp4", "job-zzzzzzzz:review", "x:y:z"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.bridge.asset(bad, {".mp4", ".png"})

    def test_windows_device_names_are_refused_on_every_python(self):
        import ntpath
        bad = ["CON.mp4", "con.mp4", "Prn.png", "aux.jpg", "NUL.mp4", "com1.mp4", "COM9.png", "lpt1.mp4", "LPT3.jpeg", "nul .mp4"]
        good = ["moon.png", "Console.mp4", "con1.mp4", "com10.mp4", "com0.mp4", "Auxiliary.png", "null.mp4", "a CON.mp4", "lpt.png", "Take 1_b-2.mp4"]
        other = ["CON", "con .mp4 ", "../a.mp4", "a.txt", ".mp4", "-a.mp4", "a:b.mp4", ""]

        def check():
            for n in bad + other:
                self.assertFalse(self.bridge.safe_name(n), n)
            for n in good:
                self.assertTrue(self.bridge.safe_name(n), n)

        check()
        if hasattr(ntpath, "isreserved"):  # the same answers from the list that older Pythons use
            newer = {n: ntpath.isreserved(n) for n in bad + good + ["CON", "COM\u00b9.mp4", "conin$.mp4", "a.", "a "]}
            with mock.patch.object(ntpath, "isreserved", create=True):
                del ntpath.isreserved
                check()
                self.assertEqual({n: self.bridge.reserved(n) for n in newer}, newer)

    def test_a_device_name_in_inputs_is_never_offered(self):
        try:
            self.pc.video(self.inputs / "con.mp4")
        except OSError:
            self.skipTest("this Windows will not even make the file")
        self.assertNotIn("input:con.mp4", self.bridge.studio_assets()["inputs"])
        with self.assertRaises(ValueError):
            self.bridge.asset("input:con.mp4", {".mp4"})

    def test_clips_without_a_frame_count_or_rate_are_named(self):
        self.pc.video(self.inputs / "k.mp4", no_count=1)
        self.pc.video(self.inputs / "z.mp4", fps="0/0")
        self.pc.video(self.inputs / "e.mp4", n=0)
        self.pc.video(self.inputs / "v.mp4", r="30/1")
        for name, words in (("k", "k.mp4 does not state its frame count"), ("z", "z.mp4 does not state a frame rate"),
                            ("e", "frame count"), ("v", "constant frame rate")):
            with self.subTest(name):
                self.assertIn(words, self.cut(name)["message"])

    def test_mismatched_silent_and_long_rules_hold(self):
        self.pc.video(self.inputs / "w.mp4", w=320)
        self.pc.video(self.inputs / "s.mp4", audio=1)
        self.pc.video(self.inputs / "l.mp4", n=24 * 121)
        for names in (("a", "w"), ("s",), ("l",)):
            with self.subTest(names):
                self.assertFalse(self.cut(*names)["ok"])
        for ids in ([], ["input:a.mp4"] * 2, ["input:a.mp4"] * 13):
            with self.assertRaises(ValueError):
                self.bridge.studio_cut(ids)

    def test_no_command_explains_itself(self):
        code, text = self.pc.studio()
        self.assertEqual(code, 1)
        self.assertIn("doctor | title TEXT", json.loads(text)["error"])

    def test_ranges(self):
        a = self.cut()["asset_ids"][0]
        for bad in ([], [[0, 0]], [[5, 4]], [[0, 193]], [[-1, 3]], [[0, 1.5]], [[True, 2]], [[0, 1, 2]], "x"):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.resolve.prepare(a, bad)


class Status(Studio):
    def test_a_missing_program_is_named(self):
        (self.pc.disk / "Program Files/ArtCraft/FilmCraft/filmcraft-cli.exe").unlink()
        s = self.bridge.studio_status()
        self.assertEqual((s["ok"], s["missing"], s["message"]), (False, ["film"], "Missing programs: film"))
        self.assertIn("Missing program: film", self.cut()["message"])

    def test_damaged_and_unknown_records(self):
        for text in ("{cut", "[]", "{}", '{"job": "job-aaaaaaaa", "ok": true, "assets": []}'):
            self.record("job-aaaaaaaa").write_text(text)
            with self.subTest(text), self.assertRaisesRegex(ValueError, "damaged"):
                self.bridge.studio_result("job-aaaaaaaa")
        with self.assertRaisesRegex(ValueError, "No completed job"):
            self.bridge.studio_result("job-bbbbbbbb")

    def test_messages_do_not_give_away_the_home_folder(self):
        for sep in ("/", "\\"):
            path = str(self.pc.root).replace("/", sep) + sep + "secret.mp4"
            self.pc.before["film"] = lambda a, cwd: Done(b"", 1, path.encode())
            message = self.cut()["message"]
            if sep == __import__("os").sep:
                self.assertIn("secret.mp4", message)
                self.assertNotIn(str(self.pc.root), message)

    def test_a_second_command_is_turned_away(self):
        self.pc.held = True
        r = self.cut()
        self.assertEqual((r["ok"], self.pc.calls), (False, []))

    def test_resolve_closing_meanwhile_is_not_reported_as_running(self):
        for f in ("Program Files/Blackmagic Design/DaVinci Resolve/Resolve.exe", "Program Files/Blackmagic Design/DaVinci Resolve/fusionscript.dll",
                  "ProgramData/Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules/DaVinciResolveScript.py"):
            p = self.pc.disk / f
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"stand-in")
        self.pc.running = ["Resolve.exe"]
        with mock.patch.object(self.pc, "run", lambda *a, **k: Done(b'{"connected": false, "reason": "Resolve closed"}\n')):
            r = self.pc.load("resolve_cli.py").probe()
        self.assertEqual((r["running"], r["connected"], r["reason"]), (False, False, "Resolve closed"))
        with mock.patch.object(self.pc, "run", lambda *a, **k: Done(b"", 1)):
            self.assertIn("No SDK response", self.pc.load("resolve_cli.py").probe()["reason"])


class Handoff(Studio):
    def stopped(self, asset, name):
        real = pathlib.Path.open

        def dying(path, *a, **k):
            if path.name == name or (name == "index" and path.parent.name == "Results" and "xb" in a):
                raise OSError("power cut")
            return real(path, *a, **k)

        with mock.patch.object(pathlib.Path, "open", dying), self.assertRaisesRegex(OSError, "power cut"):
            self.resolve.prepare(asset, [[0, 10]])

    def test_stopped_at_any_point_it_can_be_done_again(self):
        for name in ("timeline.edl", "receipt.json", "index"):
            with self.subTest(name):
                self.pc.video(self.inputs / "a.mp4", tag=name)
                asset = self.cut()["asset_ids"][0]
                self.stopped(asset, name)
                r = self.resolve.prepare(asset, [[0, 10]])
                self.assertTrue(self.bridge.studio_result(r["job"])["ok"])

    def test_a_half_job_from_the_older_version_is_kept_aside(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        folder = self.pc.home / r["job"]
        self.record(r["job"]).unlink()
        (folder / "receipt.json").unlink()
        self.assertTrue(self.resolve.prepare(asset, [[0, 10]])["ok"])
        self.assertTrue((self.pc.home / (r["job"] + "-incomplete-1") / "timeline.edl").is_file())

    def test_a_changed_finished_handoff_is_refused_and_left_alone(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        (self.pc.home / r["job"] / "timeline.edl").write_text("changed")
        before = self.tree()
        with self.assertRaisesRegex(ValueError, "conflicting handoff"):
            self.resolve.prepare(asset, [[0, 10]])
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.bridge.studio_result(r["job"])["changed_or_missing"], ["timeline.edl"])

    def test_a_handoff_whose_folder_was_tidied_away_is_made_again(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        folder = self.pc.home / r["job"]
        for f in folder.iterdir():
            f.unlink()
        folder.rmdir()
        self.assertEqual(self.resolve.prepare(asset, [[0, 10]])["job"], r["job"])
        self.assertTrue((folder / "timeline.edl").is_file())
        self.assertTrue(self.bridge.studio_result(r["job"])["ok"])

    def test_a_record_of_other_work_is_not_moved_when_its_folder_is_gone(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        folder = self.pc.home / r["job"]
        for f in folder.iterdir():
            f.unlink()
        folder.rmdir()
        other = json.dumps({**r, "ranges": [[1, 2]]}).encode()
        self.record(r["job"]).write_bytes(other)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.resolve.prepare(asset, [[0, 10]])
        self.assertEqual(self.record(r["job"]).read_bytes(), other)

    def test_a_half_written_record_is_made_again_from_the_finished_folder(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        for half in (b"", b'{"job": "jo', b"\xff"):
            self.record(r["job"]).write_bytes(half)
            self.assertEqual(self.resolve.prepare(asset, [[0, 10]]), r)
            self.assertEqual(json.loads(self.record(r["job"]).read_bytes()), r)

    def test_a_record_that_cannot_be_read_or_moved_is_named(self):
        asset = self.cut()["asset_ids"][0]
        r = self.resolve.prepare(asset, [[0, 10]])
        self.record(r["job"]).write_bytes(b"")

        def held(*_):
            raise PermissionError("in use")
        with mock.patch.dict(self.resolve.prepare.__globals__, aside=held), self.assertRaisesRegex(ValueError, "Incomplete or conflicting handoff " + r["job"]):
            self.resolve.prepare(asset, [[0, 10]])

    def test_the_connectors_own_message_pipe_is_never_handed_on(self):
        """A child that inherits it waits behind the connector's next message until the time runs out."""
        asset = self.cut()["asset_ids"][0]
        seen, run = [], self.pc.run
        self.pc.run = lambda cmd, **k: seen.append(k.get("stdin")) or run(cmd, **k)
        resolve = self.pc.load("resolve_cli.py")
        resolve.prepare(asset, [[0, 10]])
        for name in "Resolve.exe", "fusionscript.dll":
            p = self.pc.disk / "Program Files/Blackmagic Design/DaVinci Resolve" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"stand-in")
        p = self.pc.disk / "ProgramData/Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules/DaVinciResolveScript.py"
        p.parent.mkdir(parents=True)
        p.write_bytes(b"stand-in")
        self.pc.running = ["Resolve.exe"]
        resolve.probe()
        self.assertEqual(seen, [subprocess.DEVNULL] * 2)


if __name__ == "__main__":
    unittest.main()
