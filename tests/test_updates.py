import unittest

from flatpak_helper import updates
from flatpak_helper.cli import main
from flatpak_helper.tables import rows
from tests.fakes import FakeRunner, Sandbox, tsv

COLS = "--columns=" + updates.COLUMNS


def runner_with(user_apps=None, user_app_updates=None, user_rts=None, user_rt_updates=None,
                sys_apps=None, sys_app_updates=None, sys_rts=None, sys_rt_updates=None):
    r = FakeRunner()
    for flag, kflag, have, pending in [
        ("--user", "--app", user_apps, user_app_updates),
        ("--user", "--runtime", user_rts, user_rt_updates),
        ("--system", "--app", sys_apps, sys_app_updates),
        ("--system", "--runtime", sys_rts, sys_rt_updates),
    ]:
        r.set(["remote-ls", flag, "--updates", kflag, COLS], tsv(*(pending or [])))
        r.set(["list", flag, kflag, COLS], tsv(*(have or [])))
    return r


class TablesTest(unittest.TestCase):
    def test_tabs_keep_empty_cells(self):
        self.assertEqual(rows("a.b\tx86_64\t\tName\n", 4), [["a.b", "x86_64", "", "Name"]])

    def test_space_fallback_and_name_with_spaces(self):
        self.assertEqual(rows("org.a.B  x86_64  stable  1.0  My  App\n", 5),
                         [["org.a.B", "x86_64", "stable", "1.0", "My App"]])

    def test_short_rows_are_padded(self):
        self.assertEqual(rows("org.a.B\n", 3), [["org.a.B", "", ""]])


class PairingTest(unittest.TestCase):
    def test_versions_are_paired_by_id_arch_branch(self):
        r = runner_with(
            user_apps=[("org.example.Editor", "x86_64", "stable", "1.2.3", "Example Editor"),
                       ("org.example.Paint", "x86_64", "stable", "4.0", "Example Paint")],
            user_app_updates=[("org.example.Editor", "x86_64", "stable", "1.3.0", "Example Editor")],
        )
        sb = Sandbox(runner=r)
        ups, problems = updates.collect(sb.ctx)
        self.assertEqual(problems, [])
        self.assertEqual(len(ups), 1)
        self.assertEqual((ups[0].name, ups[0].old, ups[0].new), ("Example Editor", "1.2.3", "1.3.0"))
        sb.cleanup()

    def test_same_id_other_branch_is_not_paired(self):
        r = runner_with(
            user_rts=[("org.example.Platform", "x86_64", "23.08", "23.08.5", "Example Platform")],
            user_rt_updates=[("org.example.Platform", "x86_64", "24.08", "24.08.1", "Example Platform")],
        )
        sb = Sandbox(runner=r)
        ups, _ = updates.collect(sb.ctx)
        self.assertEqual(ups[0].old, "unknown")
        self.assertFalse(ups[0].installed)
        self.assertIn("installed version not found", ups[0].note)
        sb.cleanup()

    def test_missing_versions_say_unknown(self):
        r = runner_with(
            user_apps=[("org.example.Tool", "x86_64", "stable", "", "Example Tool")],
            user_app_updates=[("org.example.Tool", "x86_64", "stable", "", "Example Tool")],
        )
        sb = Sandbox(runner=r)
        self.assertEqual(main(["updates"], sb.ctx), 0)
        self.assertIn("Example Tool  unknown -> unknown", sb.text)
        self.assertIn('"unknown" means', sb.text)
        sb.cleanup()

    def test_same_version_is_called_a_new_build(self):
        r = runner_with(
            user_apps=[("org.example.Tool", "x86_64", "stable", "2.0", "Example Tool")],
            user_app_updates=[("org.example.Tool", "x86_64", "stable", "2.0", "Example Tool")],
        )
        sb = Sandbox(runner=r)
        main(["updates"], sb.ctx)
        self.assertIn("same version, new build", sb.text)
        sb.cleanup()

    def test_user_and_system_and_runtimes_are_shown_separately(self):
        r = runner_with(
            user_apps=[("org.example.Editor", "x86_64", "stable", "1.0", "Example Editor")],
            user_app_updates=[("org.example.Editor", "x86_64", "stable", "1.1", "Example Editor")],
            sys_rts=[("org.example.Platform", "x86_64", "24.08", "24.08.1", "Example Platform")],
            sys_rt_updates=[("org.example.Platform", "x86_64", "24.08", "24.08.2", "Example Platform")],
        )
        sb = Sandbox(runner=r)
        main(["updates"], sb.ctx)
        out = sb.text
        self.assertIn("Apps (1)", out)
        self.assertIn("Runtimes (1)", out)
        self.assertLess(out.index("Apps (1)"), out.index("Runtimes (1)"))
        self.assertIn("1.0 -> 1.1   (user, branch stable)", out)
        self.assertIn("24.08.1 -> 24.08.2   (system, branch 24.08)", out)
        sb.cleanup()

    def test_header_rows_are_skipped(self):
        r = runner_with(
            user_app_updates=[("Application ID", "Arch", "Branch", "Version", "Name"),
                              ("org.example.Editor", "x86_64", "stable", "1.1", "Example Editor")],
        )
        sb = Sandbox(runner=r)
        ups, _ = updates.collect(sb.ctx)
        self.assertEqual([u.app for u in ups], ["org.example.Editor"])
        sb.cleanup()

    def test_failed_check_is_reported_not_hidden(self):
        r = runner_with()
        r.set(["remote-ls", "--system", "--updates", "--app", COLS], "", rc=1,
              err="error: No remote refs found\n")
        sb = Sandbox(runner=r)
        main(["updates"], sb.ctx)
        self.assertIn("No updates found.", sb.text)
        self.assertIn("Note: system apps: could not check (error: No remote refs found)", sb.text)
        sb.cleanup()

    def test_nothing_waiting(self):
        sb = Sandbox(runner=runner_with())
        main(["updates"], sb.ctx)
        self.assertEqual(sb.text.strip(), "No updates waiting.")
        sb.cleanup()

    def test_no_flatpak(self):
        r = FakeRunner({("--version",): (127, "", "flatpak is not installed (command not found)")})
        sb = Sandbox(runner=r)
        self.assertEqual(main(["updates"], sb.ctx), 1)
        sb.cleanup()

    def test_updates_never_runs_a_changing_command(self):
        r = runner_with(user_app_updates=[("org.example.Editor", "x86_64", "stable", "1.1", "E")])
        sb = Sandbox(runner=r)
        main(["updates"], sb.ctx)
        self.assertTrue(all(c[0] in ("--version", "list", "remote-ls") for c in r.calls))
        sb.cleanup()


if __name__ == "__main__":
    unittest.main()
