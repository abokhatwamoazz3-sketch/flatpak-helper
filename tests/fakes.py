"""A fake flatpak and a throwaway home folder. All data here is made up."""

import io
import os
import shutil
import tempfile
from pathlib import Path

from flatpak_helper.context import Context

FLATPAK_VERSION = "Flatpak 1.14.6\n"


class FakeRunner:
    """Answers flatpak calls from a dict keyed by the argument tuple.

    Unknown calls return rc 1 with "error: not faked" so a test notices.
    `calls` records every call in order.
    """

    def __init__(self, answers=None):
        self.answers = {("--version",): (0, FLATPAK_VERSION, "")}
        self.answers.update(answers or {})
        self.calls = []

    def set(self, args, out="", rc=0, err=""):
        self.answers[tuple(args)] = (rc, out, err)

    def run(self, args):
        self.calls.append(tuple(args))
        return self.answers.get(tuple(args), (1, "", "error: not faked: %s" % " ".join(args)))


def tsv(*rows):
    return "".join("\t".join(r) + "\n" for r in rows)


class Sandbox:
    """A temp HOME with user/system export folders and an empty PATH dir."""

    def __init__(self, runner=None, driver=None, answers=("y",)):
        self.root = Path(tempfile.mkdtemp(prefix="fph-test-"))
        self.home = self.root / "home"
        self.system = self.root / "system-exports"
        self.usr_bin = self.root / "usr-bin"
        for d in (self.home, self.system, self.usr_bin):
            d.mkdir(parents=True)
        self.runner = runner or FakeRunner()
        self.out = io.StringIO()
        self._answers = list(answers)
        self.asked = []
        self.ctx = Context(
            runner=self.runner,
            home=self.home,
            system_exports=self.system,
            path_env=os.pathsep.join([str(self.usr_bin), str(self.home / ".local" / "bin")]),
            nvidia_version=lambda: driver,
            out=self.out,
            ask=self._ask,
        )

    def _ask(self, question):
        self.asked.append(question)
        return self._answers.pop(0) if self._answers else "n"

    @property
    def text(self):
        return self.out.getvalue()

    def export(self, app, body, system=False):
        folder = self.system if system else self.ctx.user_exports
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (app + ".desktop")
        path.write_text(body, encoding="utf-8")
        return path

    def command_on_path(self, name):
        p = self.usr_bin / name
        p.write_text("#!/bin/sh\n")
        os.chmod(str(p), 0o755)
        return p

    def cleanup(self):
        shutil.rmtree(str(self.root), ignore_errors=True)


EDITOR_DESKTOP = """[Desktop Entry]
Name=Example Editor
Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=editor --file-forwarding org.example.Editor @@u %U @@
Icon=org.example.Editor
Type=Application
Actions=new-window;

[Desktop Action new-window]
Name=New Window
Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=editor org.example.Editor --new-window
"""
