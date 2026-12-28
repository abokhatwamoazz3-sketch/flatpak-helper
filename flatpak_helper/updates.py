"""fph updates: what each pending update changes, version to version.

Answers flatpak/flatpak#3685. flatpak lists what will update, but not the
version you have and the version you will get. fph asks flatpak twice per
installation and kind (`flatpak list` for what is installed,
`flatpak remote-ls --updates` for what is waiting) and pairs the rows by
(id, arch, branch). Nothing is installed or changed.
"""

from .runner import installations
from .tables import looks_like_ref_id, rows

COLUMNS = "application,arch,branch,version,name"
KINDS = [("app", "--app", "Apps"), ("runtime", "--runtime", "Runtimes")]
UNKNOWN = "unknown"


class Update:
    def __init__(self, app, arch, branch, name, installation, kind, old, new, installed):
        self.app = app
        self.arch = arch
        self.branch = branch
        self.name = name or app
        self.installation = installation
        self.kind = kind
        self.old = old or UNKNOWN
        self.new = new or UNKNOWN
        self.installed = installed

    @property
    def note(self):
        if not self.installed:
            return "installed version not found"
        if self.old != UNKNOWN and self.old == self.new:
            return "same version, new build"
        return ""


def _table(ctx, args):
    rc, out, err = ctx.flatpak(*args)
    if rc != 0:
        return None, (err.strip() or "flatpak exited with code %d" % rc)
    keyed = {}
    for app, arch, branch, version, name in rows(out, 5):
        if looks_like_ref_id(app):
            keyed[(app, arch, branch)] = (version, name)
    return keyed, None


def collect(ctx):
    """Return (updates, problems). problems are short strings to show."""
    updates, problems = [], []
    for inst, flag in installations():
        for kind, kflag, _title in KINDS:
            pending, err = _table(ctx, ["remote-ls", flag, "--updates", kflag, "--columns=" + COLUMNS])
            if pending is None:
                problems.append("%s %ss: could not check (%s)" % (inst, kind, err.splitlines()[0]))
                continue
            if not pending:
                continue
            have, err = _table(ctx, ["list", flag, kflag, "--columns=" + COLUMNS])
            if have is None:
                have = {}
                problems.append("%s %ss: could not read installed versions (%s)" % (inst, kind, err.splitlines()[0]))
            for key in sorted(pending):
                new, name = pending[key]
                old, old_name = have.get(key, ("", ""))
                updates.append(Update(key[0], key[1], key[2], name or old_name, inst, kind,
                                      old, new, key in have))
    return updates, problems


def render(ctx, updates, problems):
    if not updates:
        ctx.say("No updates waiting." if not problems else "No updates found.")
    for kind, _flag, title in KINDS:
        group = [u for u in updates if u.kind == kind]
        if not group:
            continue
        ctx.say("%s (%d)" % (title, len(group)))
        width = max(len(u.name) for u in group)
        for u in group:
            line = "  %-*s  %s -> %s" % (width, u.name, u.old, u.new)
            extra = [u.installation]
            if u.branch:
                extra.append("branch " + u.branch)
            if u.note:
                extra.append(u.note)
            ctx.say(line + "   (" + ", ".join(extra) + ")")
        ctx.say()
    if any(u.old == UNKNOWN or u.new == UNKNOWN for u in updates):
        ctx.say('"unknown" means the app or runtime does not publish a version number.')
    for p in problems:
        ctx.say("Note: " + p)
    if updates:
        ctx.say("Nothing was changed. Run `flatpak update` to install these.")


def cmd_updates(ctx, args):
    updates, problems = collect(ctx)
    render(ctx, updates, problems)
    return 0
