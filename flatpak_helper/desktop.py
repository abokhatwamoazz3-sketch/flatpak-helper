"""fph args: permanent launch options for a Flatpak app.

Answers flatpak/flatpak#2913. Flatpak has no setting for "always start this
app with these options". Desktop menus start apps from .desktop files, and a
file in ~/.local/share/applications wins over the one Flatpak exports. So fph
copies the exported file there, adds the options to every Exec line, and marks
the copy so `fph args clear` can remove it (and only it) later.

This only changes launches from the app menu, dock and desktop. `flatpak run`
in a terminal is not affected.
"""

import hashlib
import json
import re
import shlex

from .context import MARK

_SAFE_ARG = re.compile(r"^[A-Za-z0-9_@+,./:=-]+$")
ARGS_TAG = "# fph-args: "
SOURCE_TAG = "# fph-source: "
SHA_TAG = "# fph-source-sha256: "


class ArgsError(Exception):
    pass


# --- finding files -----------------------------------------------------------

def find_export(ctx, app):
    """The .desktop file Flatpak exported for `app`, user install first."""
    for folder in (ctx.user_exports, ctx.system_exports):
        path = folder / (app + ".desktop")
        if path.is_file():
            return path
    return None


def override_path(ctx, app):
    return ctx.override_dir / (app + ".desktop")


def is_ours(path):
    try:
        with open(str(path), encoding="utf-8", errors="replace") as fh:
            return fh.readline().startswith(MARK)
    except OSError:
        return False


def read_meta(path):
    meta = {"args": [], "source": "", "sha": ""}
    with open(str(path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.startswith("#"):
                break
            line = line.rstrip("\n")
            if line.startswith(ARGS_TAG):
                try:
                    meta["args"] = json.loads(line[len(ARGS_TAG):])
                except ValueError:
                    pass
            elif line.startswith(SOURCE_TAG):
                meta["source"] = line[len(SOURCE_TAG):]
            elif line.startswith(SHA_TAG):
                meta["sha"] = line[len(SHA_TAG):]
    return meta


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- Exec rewriting ----------------------------------------------------------

def quote_arg(arg):
    """Write one argument the way the Desktop Entry spec wants it in Exec=.

    Arguments with only safe characters go in as they are. Others are put in
    double quotes with ", `, $ and \\ escaped, then backslashes are doubled
    again for the string-value escaping of the file. % is always written %%
    so it is never read as a field code.
    """
    if not arg:
        return '""'
    if _SAFE_ARG.match(arg):
        return arg.replace("%", "%%")
    quoted = "".join("\\" + c if c in '"`$\\' else c for c in arg)
    quoted = quoted.replace("\\", "\\\\")
    return '"' + quoted.replace("%", "%%") + '"'


def _tokens(value):
    """Yield (start, end, text) for each argument in an Exec value.

    Spaces inside double quotes do not split; a backslash inside quotes
    keeps the next character. Quotes are kept in `text`.
    """
    i, n = 0, len(value)
    while i < n:
        while i < n and value[i] in " \t":
            i += 1
        if i >= n:
            break
        start = i
        in_quote = False
        while i < n and (in_quote or value[i] not in " \t"):
            if value[i] == "\\" and in_quote and i + 1 < n:
                i += 2
                continue
            if value[i] == '"':
                in_quote = not in_quote
            i += 1
        yield start, i, value[start:i]


def add_args_to_exec(value, app, args):
    """Insert `args` right after the app id in one Exec value.

    Flatpak exports look like
      /usr/bin/flatpak run --branch=stable --command=editor --file-forwarding org.example.Editor @@u %U @@
    so the options land after the app id and before @@u / %U / %F. Raises
    ArgsError when the value does not start the app through flatpak.
    """
    seen_run = False
    for start, end, text in _tokens(value):
        bare = text.strip('"')
        if bare == "run":
            seen_run = True
        elif seen_run and bare == app:
            extra = " ".join(quote_arg(a) for a in args)
            return value[:end] + " " + extra + value[end:]
    raise ArgsError("this Exec line does not run %s through flatpak: %s" % (app, value))


def rewrite(text, app, args):
    """Return the .desktop text with args added to every Exec line."""
    lines = text.splitlines(True)
    changed = 0
    out = []
    for line in lines:
        stripped = line.rstrip("\r\n")
        if re.match(r"^Exec\s*=", stripped):
            key, value = stripped.split("=", 1)
            new_value = add_args_to_exec(value.strip(), app, args)
            out.append(key.rstrip() + "=" + new_value + line[len(stripped):])
            changed += 1
        else:
            out.append(line)
    if not changed:
        raise ArgsError("no Exec line found")
    return "".join(out)


def header(app, args, source, digest):
    return "".join([
        "%s Remove with: fph args clear %s\n" % (MARK, app),
        ARGS_TAG + json.dumps(args) + "\n",
        SOURCE_TAG + str(source) + "\n",
        SHA_TAG + digest + "\n",
    ])


def dbus_activatable(text):
    return bool(re.search(r"^DBusActivatable\s*=\s*true\s*$", text, re.M | re.I))


# --- commands ----------------------------------------------------------------

def cmd_set(ctx, app, args):
    if not args:
        ctx.say("Give the options after --, for example: fph args set %s -- --ozone-platform=wayland" % app)
        return 2
    source = find_export(ctx, app)
    if source is None:
        ctx.say("No exported .desktop file for %s." % app)
        ctx.say("Looked in %s and %s." % (ctx.user_exports, ctx.system_exports))
        ctx.say("Check the id with `flatpak list --app`. Apps without a menu entry cannot get launch options this way.")
        return 1
    target = override_path(ctx, app)
    if target.exists() and not is_ours(target):
        ctx.say("%s already exists and was not made by fph. Not touching it." % target)
        ctx.say("Move or delete it yourself if you want fph to manage it.")
        return 1
    original = source.read_text(encoding="utf-8")
    try:
        body = rewrite(original, app, args)
    except ArgsError as exc:
        ctx.say("Cannot add options to %s: %s" % (source, exc))
        return 1
    replacing = target.exists()
    ctx.override_dir.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".fph-tmp")
    tmp.write_text(header(app, list(args), source, sha256(original)) + body, encoding="utf-8")
    tmp.replace(target)
    ctx.say("%s %s" % ("Updated" if replacing else "Wrote", target))
    ctx.say("Menu launches of %s now add: %s" % (app, " ".join(shlex.quote(a) for a in args)))
    ctx.say("Terminal `flatpak run %s` is not affected. Undo: fph args clear %s" % (app, app))
    if dbus_activatable(original):
        ctx.say("Warning: this app is DBusActivatable, so some desktops start it over D-Bus and skip Exec.")
        ctx.say("If the options do not apply from the menu, that is why.")
    return 0


def ours(ctx):
    found = []
    if ctx.override_dir.is_dir():
        for path in sorted(ctx.override_dir.glob("*.desktop")):
            if is_ours(path):
                found.append(path)
    return found


def status(ctx, path):
    """(args, state) where state is ok, stale or source-gone."""
    meta = read_meta(path)
    app = path.name[:-len(".desktop")]
    source = find_export(ctx, app)
    if source is None:
        return meta["args"], "source-gone"
    if sha256(source.read_text(encoding="utf-8")) != meta["sha"]:
        return meta["args"], "stale"
    return meta["args"], "ok"


def cmd_show(ctx):
    files = ours(ctx)
    if not files:
        ctx.say("No launch options set by fph.")
        return 0
    for path in files:
        app = path.name[:-len(".desktop")]
        args, state = status(ctx, path)
        line = "%s  %s" % (app, " ".join(shlex.quote(a) for a in args))
        if state == "stale":
            line += "   (the app's menu entry changed since; refresh: fph args set %s -- %s)" % (
                app, " ".join(shlex.quote(a) for a in args))
        elif state == "source-gone":
            line += "   (app seems uninstalled; `fph args clear %s` removes this)" % app
        ctx.say(line)
    ctx.say("Files are in %s" % ctx.override_dir)
    return 0


def cmd_clear(ctx, app):
    target = override_path(ctx, app)
    if not target.exists():
        ctx.say("No launch options set for %s." % app)
        return 0
    if not is_ours(target):
        ctx.say("%s was not made by fph. Not removing it." % target)
        return 1
    target.unlink()
    ctx.say("Removed %s. %s starts with its normal options again." % (target, app))
    return 0
