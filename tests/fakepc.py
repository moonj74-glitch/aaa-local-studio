"""A pretend PC for the tests: the studio's own source, run against a throwaway folder tree and fake programs.

Nothing real is started and no media is made. A "video" here is a small text file of facts, such as
{"w": 640, "h": 360, "fps": "24/1", "n": 96}; the fake programs read and write those. The source is used as it
is, except that its fixed C: folders point into the throwaway tree (each swap is checked, so a changed source
can't slip past untested)."""

import contextlib
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def attributes(p):
    """Windows' file attributes; elsewhere a symbolic link stands in for a redirected folder."""
    info = Path(p).lstat()
    return getattr(info, "st_file_attributes", 1024 if stat.S_ISLNK(info.st_mode) else 0)


class Tool:
    """What mcp's FastMCP does for these tests: leave the functions as they are."""

    def __init__(self, *a, **k):
        pass

    def tool(self, **k):
        return lambda f: f

    def run(self, **k):
        raise AssertionError("the tests never start a server")


class Done:
    def __init__(self, stdout=b"", returncode=0, stderr=b""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr


class PC:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.disk = Path(self.tmp.name).resolve() / "C"
        self.root = self.disk / "Users/jason"
        self.home = self.root / "Creative Tools/AAA Local Studio 02"
        self.phone = self.home / "Phone"
        self.py = self.root / "WanGP/environments/1e98bb6cb4e24b9f94e9c658cb6a7208/Scripts/python.exe"
        for d in ("Inputs", "Results", "Checks"):
            (self.phone / d).mkdir(parents=True)
        for f in (self.py, self.home / "studio.py", self.phone / "bridge.py", self.home / "resolve_cli.py",
                  self.root / "scoop/apps/ffmpeg-shared/current/bin/ffprobe.exe"):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"stand-in")
        self.calls = []          # every fake program run: (name, arguments)
        self.before = {}         # program name -> function(args, cwd), called first; may raise or return Done
        self.running = []        # names of "running" programs
        self.install()

    def install(self):
        for s in "Ani Deck Effect Fig Film Light Pdf Photo Sound Vector".split():
            self._exe(f"ArtCraft/{s}Craft/{s.lower()}craft-cli.exe")
        for p in ("TextureCraft/texturecraft-cli.exe", "SolidCraft/solidcraft-cli.exe", "Craft Anything/craft-anything-cli.exe"):
            self._exe(p)
        (self.root / "scoop/apps/ffmpeg-shared/current/bin/ffmpeg.exe").write_bytes(b"stand-in")

    def _exe(self, rel):
        p = self.disk / "Program Files" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"stand-in")

    def close(self):
        self.tmp.cleanup()

    # ---- pretend media
    @staticmethod
    def video(path, w=640, h=360, fps="24/1", n=96, tag="", **more):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(w=w, h=h, fps=fps, n=n, tag=tag, **more)))
        return path

    def picture(self, path, size=(160, 90), color=(200, 30, 30)):
        from PIL import Image
        path.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGB", size, color)
        im.putpixel((1, 1), (0, 0, 0))
        im.save(path)
        return path

    # ---- the source
    def source(self, name):
        text = (REPO / name).read_text(encoding="utf-8")
        text, n = re.subn(r"C:/(?=Users/jason|Program Files|ProgramData)", self.disk.as_posix() + "/", text)
        assert n, "the fixed folders in " + name + " have changed; update the pretend PC"
        text = re.sub(r"\b(\w+)\.lstat\(\)\.st_file_attributes", r"attributes(\1)", text)
        return text.replace("p.drive!='C:'", "p.drive!=" + repr(self.root.drive))

    def load(self, name, main=False, argv=()):
        where = {"studio.py": self.home, "resolve_cli.py": self.home}.get(name, self.phone) / Path(name).name
        fake = types.ModuleType("subprocess")
        fake.__dict__.update(subprocess.__dict__)
        fake.CREATE_NO_WINDOW = 0
        fake.run = self.run
        fake.check_output = lambda cmd, **k: self.run(cmd, **k).stdout
        psutil = types.ModuleType("psutil")
        psutil.Error = OSError
        psutil.process_iter = lambda keys: [types.SimpleNamespace(info={"name": n}) for n in self.running]
        locks = types.ModuleType("msvcrt")
        locks.LK_NBLCK = 1
        locks.locking = self._lock
        fast, kinds = types.ModuleType("mcp.server.fastmcp"), types.ModuleType("mcp.types")
        fast.FastMCP, kinds.ToolAnnotations = Tool, dict
        mods = {"subprocess": fake, "psutil": psutil, "msvcrt": locks, "mcp": types.ModuleType("mcp"),
                "mcp.server": types.ModuleType("mcp.server"), "mcp.server.fastmcp": fast, "mcp.types": kinds}
        ns = {"__name__": "__main__" if main else "studio_source", "__file__": str(where), "attributes": attributes}
        old = {k: sys.modules.get(k) for k in mods}, sys.argv, sys.executable, os.getcwd(), dict(os.environ)
        sys.modules.update(mods)
        sys.argv, sys.executable = [str(where), *argv], str(self.py)
        try:
            exec(compile(self.source(name), name, "exec"), ns)
        finally:
            for k, v in old[0].items():
                sys.modules.pop(k) if v is None else sys.modules.__setitem__(k, v)
            sys.argv, sys.executable = old[1], old[2]
            os.chdir(old[3])
            os.environ.clear()
            os.environ.update(old[4])
        return types.SimpleNamespace(**ns) if not main else None

    held = False

    def _lock(self, fileno, mode, n):
        if self.held:
            raise OSError("held")

    def studio(self, *args):
        """Run studio.py as the bridge does. Returns (exit code, what it printed)."""
        out, code = io.StringIO(), 0
        with contextlib.redirect_stdout(out):
            try:
                self.load("studio.py", main=True, argv=args)
            except SystemExit as e:
                code = e.code or 0
        return code, out.getvalue()

    # ---- the pretend programs
    def run(self, cmd, cwd=None, **k):
        exe, args = Path(cmd[0]), [str(a) for a in cmd[1:]]
        name = exe.stem.replace("craft-cli", "")
        if exe == self.py:
            i = next(i for i, a in enumerate(args) if a.endswith(".py"))
            code, text = self.studio(*args[i + 1:])
            return Done(text.encode(), code)
        self.calls.append((name, args))
        if name in self.before:
            r = self.before[name](args, Path(cwd) if cwd else None)
            if r is not None:
                return r
        return getattr(self, "_" + name)(args, Path(cwd) if cwd else None) or Done()

    def _ffprobe(self, args, cwd):
        try:
            f = json.loads(Path(args[-1]).read_text())
            v = {"codec_type": "video", "width": f["w"], "height": f["h"], "r_frame_rate": f.get("r", f["fps"]),
                 "avg_frame_rate": f["fps"], "nb_frames": str(f["n"])}
        except Exception:
            return Done(b"", 1, b"Invalid data found")
        if f.get("no_count"):
            del v["nb_frames"]
        return Done(json.dumps({"streams": [v] + [{"codec_type": "audio"}] * f.get("audio", 0)}).encode())

    def _ffmpeg(self, args, cwd):
        src = Path(args[args.index("-i") + 1])
        if "rawvideo" in args:  # one flat colour for each clip, chosen by its tag
            f = json.loads(src.read_text())
            return Done(b"".join(hashlib.sha256(tag.encode()).digest()[:3] * (32 * 18) * n
                                 for tag, n in f.get("parts") or [[f["tag"], f["n"]]]))
        if "image2pipe" in args:
            from PIL import Image
            im = Image.new("L", (640, 360), 20)
            im.paste(255, (200, 150, 440, 210))
            b = io.BytesIO()
            im.save(b, "PNG")
            return Done(b.getvalue())
        if "tpad=stop=1:stop_mode=clone" in args:
            f = json.loads(src.read_text())
            self.video(Path(args[-1]), f["w"], f["h"], f["fps"], f["n"] + 1, f["tag"])

    def _effect(self, args, cwd):
        if "render" in args:
            self.video(cwd / "title.mp4", tag="title")
        else:
            (cwd / "title.ecproj").write_text("{}")

    def _film(self, args, cwd):
        if "import" in args:
            (cwd / "bins.fcproj").write_text(json.dumps(args[args.index("import") + 1:]))
        elif "exec" in args:
            (cwd / "edit.fcproj").write_text((cwd / "bins.fcproj").read_text())
        else:
            fs = [json.loads(Path(p).read_text()) for p in json.loads((cwd / "edit.fcproj").read_text())]
            self.video(cwd / "review.mp4", fs[0]["w"], fs[0]["h"], fs[0]["fps"], sum(f["n"] for f in fs),
                       "+".join(f["tag"] for f in fs), parts=[p for f in fs for p in f.get("parts") or [[f["tag"], f["n"]]]])

    def _deck(self, args, cwd):
        (cwd / ("board.deckcraft" if "run" in args else "board.pdf")).write_text("x")

    def _pdf(self, args, cwd):
        self.picture(cwd / "page.png", (960, 540))
