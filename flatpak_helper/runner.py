"""The one place that runs flatpak. Tests swap Runner for a fake."""

import os
import subprocess


class Runner:
    """Runs `flatpak <args>` and returns (returncode, stdout, stderr)."""

    def __init__(self, binary="flatpak"):
        self.binary = binary

    def run(self, args):
        env = dict(os.environ)
        # Plain tab-separated tables, no colours or column padding.
        env["FLATPAK_FANCY_OUTPUT"] = "0"
        try:
            proc = subprocess.run(
                [self.binary] + list(args),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                universal_newlines=True,
                env=env,
            )
        except FileNotFoundError:
            return 127, "", "flatpak is not installed (command not found)"
        return proc.returncode, proc.stdout, proc.stderr


def installations():
    """The two installations fph looks at, as (label, flag)."""
    return [("user", "--user"), ("system", "--system")]
