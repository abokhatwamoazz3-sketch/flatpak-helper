"""fph alias: plain commands for Flatpak apps.

Answers flatpak/flatpak#4109. Instead of `flatpak run org.example.Editor`,
type `editor`. fph writes a tiny script to ~/.local/bin that runs
`exec flatpak run <app> "$@"`. It never overwrites a file it did not make,
and never uses a name that is already a command on your PATH.
"""

import os
import re
import shutil

from .context import MARK
from .runner import installations
from .tables import looks_like_ref_id, rows

SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
APP_TAG = "# fph-app: "
APP_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*(\.[A-Za-z_][A-Za-z0-9_-]*){2,}$")


def default_name(app):
    return app.rsplit(".", 1)[-1].lower()


def script(app, name):
    return "#!/bin/sh\n%s Remove with: fph alias remove %s\n%s%s\nexec flatpak run %s \"$@\"\n" % (
        MARK, name, APP_TAG, app, app)


def read_alias(path):
    """The app id if `path` is an fph alias, else None."""
    try:
        with open(str(path), encoding="utf-8", errors="replace") as fh:
            head = [fh.readline() for _ in range(3)]
    except (OSError, UnicodeDecodeError):
        return None
    if len(head) < 3 or not head[1].startswith(MARK) or not head[2].startswith(APP_TAG):
        return None
    return head[2][len(APP_TAG):].strip()


def on_path(ctx):
    target = os.path.normpath(str(ctx.bin_dir))
    return any(os.path.normpath(p) == target for p in ctx.path_env.split(os.pathsep) if p)


def check_name(ctx, name, app):
    """None if `name` can be used for `app`, else the reason it cannot."""
    if not SAFE_NAME.match(name):
        return "'%s' is not a safe command name (use lowercase letters, digits, '.', '_' or '-')" % name
    path = ctx.bin_dir / name
    if path.exists() or path.is_symlink():
        owner = read_alias(path)
        if owner is None:
            return "%s already exists and was not made by fph" % path
        if owner != app:
            return "'%s' is already an fph alias for %s" % (name, owner)
    other = shutil.which(name, path=ctx.path_env)
    if other and os.path.realpath(other) != os.path.realpath(str(path)):
        return "'%s' is already a command on your PATH (%s)" % (name, other)
    return None


def installed_apps(ctx):
    apps = []
    for _inst, flag in installations():
        rc, out, _err = ctx.flatpak("list", flag, "--app", "--columns=application")
        if rc != 0:
            continue
        for (app,) in rows(out, 1):
            if looks_like_ref_id(app) and app not in apps:
                apps.append(app)
    return apps


def _write(ctx, name, app):
    path = ctx.bin_dir / name
    ctx.bin_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + name + ".fph-tmp")
    tmp.write_text(script(app, name), encoding="utf-8")
    os.chmod(str(tmp), 0o755)
    tmp.replace(path)
    return path


def path_warning(ctx):
    if not on_path(ctx):
        ctx.say("Note: %s is not on your PATH, so the command will not be found yet." % ctx.bin_dir)
        ctx.say('Add this to ~/.profile and log in again: export PATH="$HOME/.local/bin:$PATH"')


def cmd_add(ctx, app, name=None):
    if not APP_ID.match(app):
        ctx.say("'%s' does not look like a Flatpak app id (like org.example.Editor)." % app)
        return 1
    name = name or default_name(app)
    rc, _out, err = ctx.flatpak("info", app)
    if rc == 127:
        ctx.say(err.strip())
        return 1
    if rc != 0:
        ctx.say("%s is not installed. Check the id with `flatpak list --app`." % app)
        return 1
    problem = check_name(ctx, name, app)
    if problem:
        ctx.say("Not added: " + problem + ".")
        ctx.say("Pick another name: fph alias add %s <name>" % app)
        return 1
    existed = (ctx.bin_dir / name).exists()
    path = _write(ctx, name, app)
    ctx.say("%s %s -> flatpak run %s" % ("Kept" if existed else "Added", name, app))
    ctx.say("Undo: fph alias remove %s" % name)
    path_warning(ctx)
    return 0


def aliases(ctx):
    found = []
    if ctx.bin_dir.is_dir():
        for path in sorted(ctx.bin_dir.iterdir()):
            app = read_alias(path) if path.is_file() else None
            if app:
                found.append((path.name, app))
    return found


def cmd_list(ctx):
    found = aliases(ctx)
    if not found:
        ctx.say("No aliases made by fph.")
    else:
        w = max(len(n) for n, _ in found)
        for name, app in found:
            ctx.say("  %-*s  -> flatpak run %s" % (w, name, app))
    path_warning(ctx)
    return 0


def cmd_remove(ctx, name):
    path = ctx.bin_dir / name
    if not path.exists():
        ctx.say("No alias called %s." % name)
        return 1
    app = read_alias(path)
    if app is None:
        ctx.say("%s was not made by fph. Not removing it." % path)
        return 1
    path.unlink()
    ctx.say("Removed %s (was flatpak run %s)." % (name, app))
    return 0


def cmd_all(ctx, dry_run=False):
    apps = installed_apps(ctx)
    if not apps:
        ctx.say("No Flatpak apps installed (or flatpak could not be read).")
        return 0
    taken = {}
    added = 0
    for app in apps:
        name = default_name(app)
        problem = check_name(ctx, name, app)
        if not problem and name in taken:
            problem = "'%s' is already used for %s in this run" % (name, taken[name])
        if problem:
            ctx.say("  %-9s %-28s %s" % ("skip", app, problem))
            continue
        taken[name] = app
        if (ctx.bin_dir / name).exists():
            ctx.say("  %-9s %-28s %s" % ("have", app, name))
            continue
        if not dry_run:
            _write(ctx, name, app)
        added += 1
        ctx.say("  %-9s %-28s %s" % ("would add" if dry_run else "add", app, name))
    ctx.say("%d alias(es) %s. Undo any with: fph alias remove <name>" % (added, "would be added" if dry_run else "added"))
    path_warning(ctx)
    return 0
