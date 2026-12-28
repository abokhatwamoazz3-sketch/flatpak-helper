import unittest

from flatpak_helper import desktop
from flatpak_helper.cli import main
from tests.fakes import EDITOR_DESKTOP, Sandbox

APP = "org.example.Editor"


class QuoteArgTest(unittest.TestCase):
    def test_plain_args_stay_plain(self):
        self.assertEqual(desktop.quote_arg("--ozone-platform=wayland"), "--ozone-platform=wayland")

    def test_percent_is_doubled_so_it_is_not_a_field_code(self):
        self.assertEqual(desktop.quote_arg("--zoom=150%"), '"--zoom=150%%"')

    def test_spaces_and_specials_are_quoted_and_escaped(self):
        # quote level: \$  then file string level doubles the backslash: \\$
        self.assertEqual(desktop.quote_arg("a b$c"), '"a b\\\\$c"')
        self.assertEqual(desktop.quote_arg('say "hi"'), '"say \\\\"hi\\\\""')

    def test_empty_arg(self):
        self.assertEqual(desktop.quote_arg(""), '""')


class ExecRewriteTest(unittest.TestCase):
    def test_args_go_after_app_id_and_before_field_codes(self):
        value = "/usr/bin/flatpak run --branch=stable --file-forwarding org.example.Editor @@u %U @@"
        got = desktop.add_args_to_exec(value, APP, ["--a", "--b=1"])
        self.assertEqual(got, "/usr/bin/flatpak run --branch=stable --file-forwarding org.example.Editor --a --b=1 @@u %U @@")

    def test_field_code_F_kept_at_end(self):
        got = desktop.add_args_to_exec("flatpak run org.example.Editor %F", APP, ["--x"])
        self.assertTrue(got.endswith("org.example.Editor --x %F"))

    def test_quoted_tokens_with_spaces_do_not_confuse_the_scan(self):
        value = 'flatpak run "--command=my editor" org.example.Editor %U'
        got = desktop.add_args_to_exec(value, APP, ["--x"])
        self.assertEqual(got, 'flatpak run "--command=my editor" org.example.Editor --x %U')

    def test_app_id_before_run_is_not_used(self):
        value = "env org.example.Editor=1 flatpak run org.example.Editor"
        got = desktop.add_args_to_exec(value, APP, ["--x"])
        self.assertEqual(got, "env org.example.Editor=1 flatpak run org.example.Editor --x")

    def test_exec_not_running_the_app_is_refused(self):
        with self.assertRaises(desktop.ArgsError):
            desktop.add_args_to_exec("/usr/bin/other-thing %U", APP, ["--x"])

    def test_every_exec_line_is_rewritten_including_actions(self):
        out = desktop.rewrite(EDITOR_DESKTOP, APP, ["--safe-mode"])
        execs = [l for l in out.splitlines() if l.startswith("Exec=")]
        self.assertEqual(len(execs), 2)
        self.assertTrue(all("org.example.Editor --safe-mode" in l for l in execs))
        self.assertIn("--safe-mode @@u %U @@", execs[0])
        self.assertTrue(execs[1].endswith("org.example.Editor --safe-mode --new-window"))

    def test_no_exec_line(self):
        with self.assertRaises(desktop.ArgsError):
            desktop.rewrite("[Desktop Entry]\nName=x\n", APP, ["--x"])


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()

    def tearDown(self):
        self.sb.cleanup()

    def test_user_export_wins_over_system(self):
        self.sb.export(APP, EDITOR_DESKTOP, system=True)
        user = self.sb.export(APP, EDITOR_DESKTOP)
        self.assertEqual(desktop.find_export(self.sb.ctx, APP), user)

    def test_system_export_found(self):
        system = self.sb.export(APP, EDITOR_DESKTOP, system=True)
        self.assertEqual(desktop.find_export(self.sb.ctx, APP), system)

    def test_missing(self):
        self.assertIsNone(desktop.find_export(self.sb.ctx, APP))
        self.assertEqual(main(["args", "set", APP, "--", "--x"], self.sb.ctx), 1)
        self.assertIn("No exported .desktop file", self.sb.text)


class SetShowClearTest(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox()
        self.ctx = self.sb.ctx
        self.target = self.ctx.override_dir / (APP + ".desktop")

    def tearDown(self):
        self.sb.cleanup()

    def test_set_then_clear_restores_the_original_state(self):
        self.sb.export(APP, EDITOR_DESKTOP, system=True)
        self.assertFalse(self.target.exists())
        self.assertEqual(main(["args", "set", APP, "--", "--ozone-platform=wayland"], self.ctx), 0)
        text = self.target.read_text()
        self.assertTrue(text.startswith("# Created by flatpak-helper (fph)."))
        self.assertIn("org.example.Editor --ozone-platform=wayland @@u %U @@", text)
        self.assertEqual(main(["args", "clear", APP], self.ctx), 0)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.ctx.override_dir.iterdir()), [])

    def test_set_without_options_is_a_usage_error(self):
        self.sb.export(APP, EDITOR_DESKTOP)
        self.assertEqual(main(["args", "set", APP], self.ctx), 2)
        self.assertFalse(self.target.exists())

    def test_set_twice_replaces_args_instead_of_stacking(self):
        self.sb.export(APP, EDITOR_DESKTOP)
        main(["args", "set", APP, "--", "--one"], self.ctx)
        main(["args", "set", APP, "--", "--two"], self.ctx)
        text = self.target.read_text()
        self.assertNotIn("--one", text)
        self.assertIn("org.example.Editor --two @@u", text)

    def test_refuses_to_overwrite_a_file_it_did_not_make(self):
        self.sb.export(APP, EDITOR_DESKTOP)
        self.ctx.override_dir.mkdir(parents=True)
        self.target.write_text("[Desktop Entry]\nName=Mine\n")
        self.assertEqual(main(["args", "set", APP, "--", "--x"], self.ctx), 1)
        self.assertEqual(self.target.read_text(), "[Desktop Entry]\nName=Mine\n")

    def test_clear_refuses_a_file_it_did_not_make(self):
        self.ctx.override_dir.mkdir(parents=True)
        self.target.write_text("[Desktop Entry]\nName=Mine\n")
        self.assertEqual(main(["args", "clear", APP], self.ctx), 1)
        self.assertTrue(self.target.exists())

    def test_clear_when_nothing_set(self):
        self.assertEqual(main(["args", "clear", APP], self.ctx), 0)
        self.assertIn("No launch options set", self.sb.text)

    def test_show_lists_args_and_flags_stale_entries(self):
        export = self.sb.export(APP, EDITOR_DESKTOP)
        main(["args", "set", APP, "--", "--zoom=150%"], self.ctx)
        main(["args", "show"], self.ctx)
        self.assertIn("org.example.Editor  --zoom=150%", self.sb.text)
        self.assertNotIn("changed since", self.sb.text)
        export.write_text(EDITOR_DESKTOP.replace("Example Editor", "Example Editor 2"))
        main(["args", "show"], self.ctx)
        self.assertIn("changed since; refresh: fph args set org.example.Editor -- --zoom=150%", self.sb.text)

    def test_show_ignores_files_it_did_not_make(self):
        self.ctx.override_dir.mkdir(parents=True)
        (self.ctx.override_dir / "other.desktop").write_text("[Desktop Entry]\n")
        main(["args", "show"], self.ctx)
        self.assertIn("No launch options set by fph", self.sb.text)

    def test_dbus_activatable_warning(self):
        self.sb.export(APP, EDITOR_DESKTOP.replace("Type=Application", "Type=Application\nDBusActivatable=true"))
        main(["args", "set", APP, "--", "--x"], self.ctx)
        self.assertIn("DBusActivatable", self.sb.text)


if __name__ == "__main__":
    unittest.main()
