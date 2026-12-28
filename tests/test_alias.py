import os
import unittest

from flatpak_helper import alias
from flatpak_helper.cli import main
from tests.fakes import FakeRunner, Sandbox, tsv

APP = "org.example.Editor"


def runner(installed=(APP,), user_list=(), system_list=()):
    r = FakeRunner()
    for app in installed:
        r.set(["info", app], "Ref: app/%s/x86_64/stable\n" % app)
    r.set(["list", "--user", "--app", "--columns=application"], tsv(*[(a,) for a in user_list]))
    r.set(["list", "--system", "--app", "--columns=application"], tsv(*[(a,) for a in system_list]))
    return r


class NameTest(unittest.TestCase):
    def test_default_name_is_last_part_lowercased(self):
        self.assertEqual(alias.default_name("org.example.ImageViewer"), "imageviewer")
        self.assertEqual(alias.default_name("io.github.someone.Tool_Two"), "tool_two")

    def test_unsafe_names_are_refused(self):
        sb = Sandbox()
        for bad in ("../evil", "a/b", "-rf", "Has Space", "", "UPPER", ".hidden", "x;y"):
            self.assertIsNotNone(alias.check_name(sb.ctx, bad, APP), bad)
        self.assertIsNone(alias.check_name(sb.ctx, "editor-2.0_x", APP))
        sb.cleanup()


class AliasTest(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(runner=runner())
        self.ctx = self.sb.ctx
        self.path = self.ctx.bin_dir / "editor"

    def tearDown(self):
        self.sb.cleanup()

    def test_add_writes_an_executable_wrapper_then_remove_undoes_it(self):
        self.assertEqual(main(["alias", "add", APP], self.ctx), 0)
        self.assertEqual(self.path.read_text().splitlines()[-1], 'exec flatpak run org.example.Editor "$@"')
        self.assertTrue(self.path.read_text().startswith("#!/bin/sh\n"))
        self.assertTrue(os.access(str(self.path), os.X_OK))
        self.assertEqual(main(["alias", "remove", "editor"], self.ctx), 0)
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.ctx.bin_dir.iterdir()), [])

    def test_custom_name(self):
        self.assertEqual(main(["alias", "add", APP, "ed"], self.ctx), 0)
        self.assertTrue((self.ctx.bin_dir / "ed").exists())

    def test_not_installed_is_refused(self):
        self.assertEqual(main(["alias", "add", "org.example.Missing"], self.ctx), 1)
        self.assertFalse(self.ctx.bin_dir.exists())

    def test_not_an_app_id(self):
        self.assertEqual(main(["alias", "add", "editor"], self.ctx), 1)

    def test_refuses_name_already_on_path(self):
        found = self.sb.command_on_path("editor")
        self.assertEqual(main(["alias", "add", APP], self.ctx), 1)
        self.assertIn("already a command on your PATH (%s)" % found, self.sb.text)
        self.assertFalse(self.path.exists())

    def test_refuses_to_overwrite_a_file_it_did_not_make(self):
        self.ctx.bin_dir.mkdir(parents=True)
        self.path.write_text("#!/bin/sh\necho mine\n")
        self.assertEqual(main(["alias", "add", APP], self.ctx), 1)
        self.assertEqual(self.path.read_text(), "#!/bin/sh\necho mine\n")

    def test_refuses_name_used_by_another_fph_alias(self):
        self.sb.runner.set(["info", "org.other.Editor"], "ok")
        main(["alias", "add", APP], self.ctx)
        self.assertEqual(main(["alias", "add", "org.other.Editor"], self.ctx), 1)
        self.assertIn("already an fph alias for org.example.Editor", self.sb.text)

    def test_adding_the_same_alias_again_is_fine(self):
        main(["alias", "add", APP], self.ctx)
        self.assertEqual(main(["alias", "add", APP], self.ctx), 0)

    def test_remove_refuses_files_it_did_not_make(self):
        self.ctx.bin_dir.mkdir(parents=True)
        self.path.write_text("#!/bin/sh\necho mine\n")
        self.assertEqual(main(["alias", "remove", "editor"], self.ctx), 1)
        self.assertTrue(self.path.exists())

    def test_remove_missing(self):
        self.assertEqual(main(["alias", "remove", "editor"], self.ctx), 1)

    def test_list_shows_only_fph_aliases(self):
        main(["alias", "add", APP], self.ctx)
        (self.ctx.bin_dir / "mine").write_text("#!/bin/sh\n")
        main(["alias", "list"], self.ctx)
        self.assertIn("editor  -> flatpak run org.example.Editor", self.sb.text)
        self.assertNotIn("mine", self.sb.text)

    def test_path_warning_when_bin_dir_not_on_path(self):
        self.ctx.path_env = str(self.sb.usr_bin)
        main(["alias", "add", APP], self.ctx)
        self.assertIn("is not on your PATH", self.sb.text)

    def test_no_path_warning_when_on_path(self):
        main(["alias", "add", APP], self.ctx)
        self.assertNotIn("not on your PATH", self.sb.text)


class AliasAllTest(unittest.TestCase):
    def test_all_skips_collisions_and_duplicates(self):
        apps = ["org.example.Editor", "org.example.Paint", "org.example.Ls", "org.other.Paint"]
        sb = Sandbox(runner=runner(user_list=apps[:2], system_list=apps[1:]))
        sb.command_on_path("ls")
        self.assertEqual(main(["alias", "all"], sb.ctx), 0)
        names = sorted(p.name for p in sb.ctx.bin_dir.iterdir())
        self.assertEqual(names, ["editor", "paint"])
        self.assertIn("already a command on your PATH", sb.text)
        self.assertIn("org.other.Paint              'paint' is already an fph alias for org.example.Paint", sb.text)
        self.assertIn("2 alias(es) added", sb.text)
        sb.cleanup()

    def test_dry_run_writes_nothing(self):
        sb = Sandbox(runner=runner(user_list=[APP]))
        main(["alias", "all", "--dry-run"], sb.ctx)
        self.assertFalse(sb.ctx.bin_dir.exists())
        self.assertIn("would add", sb.text)
        sb.cleanup()

    def test_dry_run_catches_two_apps_wanting_one_name(self):
        sb = Sandbox(runner=runner(user_list=["org.example.Paint", "org.other.Paint"]))
        main(["alias", "all", "--dry-run"], sb.ctx)
        self.assertIn("'paint' is already used for org.example.Paint in this run", sb.text)
        sb.cleanup()


if __name__ == "__main__":
    unittest.main()
