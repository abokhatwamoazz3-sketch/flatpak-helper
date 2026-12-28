"""Command line: fph <command>."""

import argparse
import sys

from . import __version__, alias, desktop, doctor, gl, updates
from .context import Context

EPILOG = """examples:
  fph updates                                  what each pending update changes
  fph args set org.example.Editor -- --ozone-platform=wayland
  fph args show                                list them
  fph args clear org.example.Editor            undo
  fph gl                                       list NVIDIA GL runtimes
  fph gl --remove                              remove the old ones (asks first)
  fph alias add org.example.Editor             type `editor` instead
  fph alias all --dry-run                      an alias for every app (preview)
  fph alias remove editor                      undo
  fph doctor                                   read-only summary
"""


def build_parser():
    p = argparse.ArgumentParser(
        prog="fph",
        description="Small fixes for four long-standing Flatpak requests. Every change can be undone.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--version", action="version", version="fph " + __version__)
    sub = p.add_subparsers(dest="command", metavar="command")

    sub.add_parser("updates", help="show version changes of pending updates (changes nothing)")

    a = sub.add_parser("args", help="permanent launch options for an app's menu entry")
    asub = a.add_subparsers(dest="action", metavar="action")
    s = asub.add_parser("set", help="fph args set <app> -- <options...>")
    s.add_argument("app")
    asub.add_parser("show", help="list apps with launch options set by fph")
    c = asub.add_parser("clear", help="remove fph's launch options for an app")
    c.add_argument("app")

    g = sub.add_parser("gl", help="old NVIDIA GL runtimes that --unused leaves behind")
    g.add_argument("--remove", action="store_true", help="uninstall old ones (asks first)")
    g.add_argument("-y", "--yes", action="store_true", help="do not ask before removing")
    g.add_argument("names", nargs="*", help="with --remove: exact runtime ids or id//branch to remove")

    al = sub.add_parser("alias", help="plain commands for apps in ~/.local/bin")
    alsub = al.add_subparsers(dest="action", metavar="action")
    ad = alsub.add_parser("add", help="fph alias add <app> [name]")
    ad.add_argument("app")
    ad.add_argument("name", nargs="?")
    alsub.add_parser("list", help="list aliases made by fph")
    rm = alsub.add_parser("remove", help="fph alias remove <name>")
    rm.add_argument("name")
    al_all = alsub.add_parser("all", help="add an alias for every installed app")
    al_all.add_argument("--dry-run", action="store_true", help="only show what would be added")

    sub.add_parser("doctor", help="read-only summary of all four")
    return p, {"args": a, "alias": al}


def main(argv=None, ctx=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    parser, groups = build_parser()
    ns = parser.parse_args(argv)
    if not ns.command:
        parser.print_help()
        return 2
    if extra and not (ns.command == "args" and getattr(ns, "action", None) == "set"):
        parser.error("options after -- are only used by `fph args set`")
    if ns.command in groups and not getattr(ns, "action", None):
        groups[ns.command].print_help()
        return 2
    if ns.command == "gl" and ns.names and not ns.remove:
        parser.error("runtime names are only used with --remove")
    ctx = ctx or Context()

    if ns.command == "updates":
        rc, _o, err = ctx.flatpak("--version")
        if rc != 0:
            ctx.say("flatpak: not found (%s)" % (err.strip() or "exit %d" % rc))
            return 1
        return updates.cmd_updates(ctx, ns)
    if ns.command == "args":
        if ns.action == "set":
            return desktop.cmd_set(ctx, ns.app, extra)
        if ns.action == "show":
            return desktop.cmd_show(ctx)
        return desktop.cmd_clear(ctx, ns.app)
    if ns.command == "gl":
        return gl.cmd_gl(ctx, remove=ns.remove, names=ns.names, yes=ns.yes)
    if ns.command == "alias":
        if ns.action == "add":
            return alias.cmd_add(ctx, ns.app, ns.name)
        if ns.action == "list":
            return alias.cmd_list(ctx)
        if ns.action == "remove":
            return alias.cmd_remove(ctx, ns.name)
        return alias.cmd_all(ctx, dry_run=ns.dry_run)
    return doctor.cmd_doctor(ctx)
