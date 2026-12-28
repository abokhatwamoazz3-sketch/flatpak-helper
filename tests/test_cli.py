import contextlib
import io
import os
import subprocess
import sys
import unittest
from pathlib import Path

from flatpak_helper.cli import main
from tests.fakes import EDITOR_DESKTOP, FakeRunner, Sandbox, tsv

ROOT = Path(__file__).resolve().parent.parent


class CliTest(unittest.TestCase):
    def test_module_runs_and_shows_help(self):
        proc = subprocess.run([sys.executable, "-m", "flatpak_helper", "--help"], cwd=str(ROOT),
                              stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0)
        for word in ("updates", "args", "gl", "alias", "doctor"):
            self.assertIn(word, proc.stdout)

    def test_no_command_prints_help(self):
        sb = Sandbox()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([], sb.ctx), 2)
        sb.cleanup()

    def test_extra_after_dashdash_only_for_args_set(self):
        sb = Sandbox()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["alias", "list", "--", "x"], sb.ctx)
        sb.cleanup()

    def test_doctor_is_read_only_and_summarises(self):
        r = FakeRunner()
        cols = "--columns=application,arch,branch,version,name"
        for flag in ("--user", "--system"):
            for k in ("--app", "--runtime"):
                r.set(["remote-ls", flag, "--updates", k, cols], "")
                r.set(["list", flag, k, cols], "")
            r.set(["list", flag, "--runtime", "--columns=application,arch,branch,origin,size"], "")
        r.set(["list", "--system", "--runtime", "--columns=application,arch,branch,origin,size"],
              tsv(("org.freedesktop.Platform.GL.nvidia-535-104-05", "x86_64", "1.4", "flathub", "332 MB")))
        r.set(["remote-ls", "--user", "--updates", "--app", cols],
              tsv(("org.example.Editor", "x86_64", "stable", "1.1", "Example Editor")))
        r.set(["info", "org.example.Editor"], "ok")
        sb = Sandbox(runner=r, driver="550.54.14")
        sb.export("org.example.Editor", EDITOR_DESKTOP)
        main(["args", "set", "org.example.Editor", "--", "--x"], sb.ctx)
        main(["alias", "add", "org.example.Editor"], sb.ctx)
        before = len(r.calls)
        snapshot = sorted(str(p) for p in sb.root.rglob("*"))
        sb.out.truncate(0)
        sb.out.seek(0)
        self.assertEqual(main(["doctor"], sb.ctx), 0)
        out = sb.text
        self.assertIn("Updates:       1 app(s), 0 runtime(s) waiting", out)
        self.assertIn("Launch opts:   1 app(s)", out)
        self.assertIn("NVIDIA GL:     1 installed, 1 old (driver 550.54.14)", out)
        self.assertIn("Aliases:       1 in", out)
        self.assertTrue(all(c[0] in ("--version", "list", "remote-ls") for c in r.calls[before:]))
        self.assertEqual(sorted(str(p) for p in sb.root.rglob("*")), snapshot)
        sb.cleanup()

    def test_doctor_without_flatpak(self):
        sb = Sandbox(runner=FakeRunner({("--version",): (127, "", "flatpak is not installed")}))
        self.assertEqual(main(["doctor"], sb.ctx), 1)
        sb.cleanup()


class DocsTest(unittest.TestCase):
    def test_no_personal_paths_or_ids_in_repo(self):
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix in (".py", ".md", ".toml", ".yml") and ".git" not in path.parts:
                text = path.read_text(encoding="utf-8")
                for bad in ("/home/" + "user", "/mnt/" + "project-files"):
                    self.assertNotIn(bad, text, str(path))


if __name__ == "__main__":
    unittest.main()
