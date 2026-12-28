import contextlib
import io
import unittest

from flatpak_helper import gl
from flatpak_helper.cli import main
from tests.fakes import FakeRunner, Sandbox, tsv

COLS = "--columns=application,arch,branch,origin,size"
NV = "org.freedesktop.Platform.GL.nvidia-"
NV32 = "org.freedesktop.Platform.GL32.nvidia-"


def runner(user=(), system=()):
    r = FakeRunner()
    r.set(["list", "--user", "--runtime", COLS], tsv(*user))
    r.set(["list", "--system", "--runtime", COLS], tsv(*system))
    return r


SYSTEM = [
    (NV + "535-104-05", "x86_64", "1.4", "flathub", "332.1 MB"),
    (NV32 + "535-104-05", "x86_64", "1.4", "flathub", "301.0 MB"),
    (NV + "550-54-14", "x86_64", "1.4", "flathub", "355.2 MB"),
    (NV32 + "550-54-14", "x86_64", "1.4", "flathub", "320.8 MB"),
    ("org.freedesktop.Platform.GL.default", "x86_64", "24.08", "flathub", "411.0 MB"),
    ("org.example.Platform", "x86_64", "24.08", "flathub", "250.0 MB"),
]


class SlugTest(unittest.TestCase):
    def test_driver_slug(self):
        self.assertEqual(gl.driver_slug("535.104.05"), "535-104-05")
        self.assertEqual(gl.driver_slug(" 550.54.14\n"), "550-54-14")
        self.assertIsNone(gl.driver_slug(None))

    def test_state(self):
        self.assertEqual(gl.GlRuntime(NV + "535-104-05", "x86_64", "1.4", "", "system", "550-54-14").state, "old")
        self.assertEqual(gl.GlRuntime(NV32 + "550-54-14", "x86_64", "1.4", "", "system", "550-54-14").state, "current")
        self.assertEqual(gl.GlRuntime("org.freedesktop.Platform.GL.default", "x86_64", "24.08", "", "system", "550-54-14").state, "not NVIDIA")
        self.assertEqual(gl.GlRuntime(NV + "535-104-05", "x86_64", "1.4", "", "system", None).state, "unknown")

    def test_prefix_lookalike_is_not_matched_as_nvidia(self):
        # nvidia-550-54-14 must not count as current for driver 550-54-1
        self.assertEqual(gl.GlRuntime(NV + "550-54-14", "x86_64", "1.4", "", "system", "550-54-1").state, "old")


class GlCommandTest(unittest.TestCase):
    def make(self, driver="550.54.14", answers=("y",)):
        self.r = runner(system=SYSTEM)
        self.sb = Sandbox(runner=self.r, driver=driver, answers=answers)
        return self.sb

    def tearDown(self):
        self.sb.cleanup()

    def uninstalls(self):
        return [c for c in self.r.calls if c[0] == "uninstall"]

    def test_list_marks_old_and_current_and_changes_nothing(self):
        sb = self.make()
        self.assertEqual(main(["gl"], sb.ctx), 0)
        out = sb.text
        self.assertIn("Running NVIDIA driver: 550.54.14", out)
        self.assertIn("Flatpak 1.14.6", out)
        self.assertRegex(out, r"old\s+org\.freedesktop\.Platform\.GL\.nvidia-535-104-05")
        self.assertRegex(out, r"current\s+org\.freedesktop\.Platform\.GL32\.nvidia-550-54-14")
        self.assertIn("not NVIDIA", out)
        self.assertNotIn("org.example.Platform", out)
        self.assertIn("2 old NVIDIA runtime(s)", out)
        self.assertEqual(self.uninstalls(), [])

    def test_failed_uninstall_is_reported_and_exit_code_is_1(self):
        sb = self.make()
        # the fake answers rc 1 for any uninstall it was not told about
        self.assertEqual(main(["gl", "--remove"], sb.ctx), 1)
        self.assertEqual(len(sb.asked), 1)
        self.assertIn("Could not remove " + NV + "535-104-05//1.4", sb.text)
        self.assertNotIn("To put one back", sb.text)

    def test_remove_calls_flatpak_uninstall_for_old_only(self):
        sb = self.make()
        for ref in (NV + "535-104-05//1.4", NV32 + "535-104-05//1.4"):
            self.r.set(["uninstall", "--system", "--noninteractive", ref], "")
        self.assertEqual(main(["gl", "--remove"], sb.ctx), 0)
        self.assertEqual(self.uninstalls(), [
            ("uninstall", "--system", "--noninteractive", NV + "535-104-05//1.4"),
            ("uninstall", "--system", "--noninteractive", NV32 + "535-104-05//1.4"),
        ])
        self.assertIn("flatpak install --system flathub " + NV + "535-104-05//1.4", sb.text)

    def test_saying_no_removes_nothing(self):
        sb = self.make(answers=("n",))
        self.assertEqual(main(["gl", "--remove"], sb.ctx), 1)
        self.assertEqual(self.uninstalls(), [])
        self.assertIn("Nothing removed.", sb.text)

    def test_no_driver_refuses_to_guess(self):
        sb = self.make(driver=None)
        self.assertEqual(main(["gl", "--remove"], sb.ctx), 1)
        self.assertEqual(self.uninstalls(), [])
        self.assertEqual(sb.asked, [])

    def test_named_current_runtime_can_be_removed_with_a_warning(self):
        sb = self.make()
        ref = NV + "550-54-14//1.4"
        self.r.set(["uninstall", "--system", "--noninteractive", ref], "")
        self.assertEqual(main(["gl", "--remove", NV + "550-54-14"], sb.ctx), 0)
        self.assertIn("matches your running driver", sb.text)
        self.assertEqual(self.uninstalls(), [("uninstall", "--system", "--noninteractive", ref)])

    def test_unknown_name_is_refused(self):
        sb = self.make()
        self.assertEqual(main(["gl", "--remove", "org.example.Nope"], sb.ctx), 1)
        self.assertEqual(self.uninstalls(), [])

    def test_names_without_remove_is_usage_error(self):
        sb = self.make()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["gl", NV + "535-104-05"], sb.ctx)

    def test_nothing_old(self):
        self.r = runner(system=[SYSTEM[2], SYSTEM[3]])
        self.sb = Sandbox(runner=self.r, driver="550.54.14")
        self.assertEqual(main(["gl", "--remove"], self.sb.ctx), 0)
        self.assertIn("Nothing to remove.", self.sb.text)


if __name__ == "__main__":
    unittest.main()
