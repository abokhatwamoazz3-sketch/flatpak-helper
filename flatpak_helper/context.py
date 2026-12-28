"""Where things live, and the pieces tests can replace."""

import os
import subprocess
import sys
from pathlib import Path

from .runner import Runner

MARK = "# Created by flatpak-helper (fph)."


def read_nvidia_version():
    """The loaded NVIDIA kernel driver version, like '550.54.14', or None."""
    try:
        text = Path("/sys/module/nvidia/version").read_text().strip()
        if text:
            return text
    except OSError:
        pass
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            timeout=10,
        )
        first = proc.stdout.strip().splitlines()
        if proc.returncode == 0 and first:
            return first[0].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


class Context:
    def __init__(self, runner=None, home=None, data_home=None, system_exports=None,
                 path_env=None, nvidia_version=None, out=None, ask=None):
        self.runner = runner or Runner()
        self.home = Path(home) if home else Path.home()
        if data_home:
            self.data_home = Path(data_home)
        elif home:
            self.data_home = self.home / ".local" / "share"
        else:
            self.data_home = Path(os.environ.get("XDG_DATA_HOME") or self.home / ".local" / "share")
        self.system_exports = Path(system_exports) if system_exports else Path(
            "/var/lib/flatpak/exports/share/applications")
        self.path_env = os.environ.get("PATH", "") if path_env is None else path_env
        self.nvidia_version = nvidia_version or read_nvidia_version
        self.out = out or sys.stdout
        self.ask = ask or input

    @property
    def user_exports(self):
        return self.data_home / "flatpak" / "exports" / "share" / "applications"

    @property
    def override_dir(self):
        return self.data_home / "applications"

    @property
    def bin_dir(self):
        return self.home / ".local" / "bin"

    def flatpak(self, *args):
        return self.runner.run(list(args))

    def say(self, text=""):
        self.out.write(text + "\n")

    def confirm(self, question):
        try:
            answer = self.ask(question + " [y/N] ")
        except EOFError:
            return False
        return answer.strip().lower() in ("y", "yes")
