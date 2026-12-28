"""fph doctor: a read-only summary of all four. Changes nothing."""

from . import alias, desktop, gl, updates


def cmd_doctor(ctx):
    rc, out, err = ctx.flatpak("--version")
    if rc != 0:
        ctx.say("flatpak: not found (%s)" % (err.strip() or "exit %d" % rc))
        return 1
    ctx.say(out.strip())
    ctx.say()

    ups, problems = updates.collect(ctx)
    apps = sum(1 for u in ups if u.kind == "app")
    ctx.say("Updates:       %d app(s), %d runtime(s) waiting%s" % (
        apps, len(ups) - apps, "  -> fph updates" if ups else ""))
    if problems:
        ctx.say("               (%d check(s) failed, see fph updates)" % len(problems))

    files = desktop.ours(ctx)
    stale = sum(1 for f in files if desktop.status(ctx, f)[1] != "ok")
    ctx.say("Launch opts:   %d app(s)%s" % (
        len(files), ", %d need a refresh  -> fph args show" % stale if stale else ""))

    driver = ctx.nvidia_version()
    found, _ = gl.collect(ctx, gl.driver_slug(driver))
    nv = [r for r in found if r.nvidia]
    old = [r for r in nv if r.state == "old"]
    if not nv:
        ctx.say("NVIDIA GL:     none installed")
    elif not driver:
        ctx.say("NVIDIA GL:     %d installed, driver not detected  -> fph gl" % len(nv))
    else:
        ctx.say("NVIDIA GL:     %d installed, %d old (driver %s)%s" % (
            len(nv), len(old), driver, "  -> fph gl --remove" if old else ""))

    names = alias.aliases(ctx)
    ctx.say("Aliases:       %d in %s%s" % (
        len(names), ctx.bin_dir, "" if alias.on_path(ctx) else " (not on PATH)"))
    ctx.say()
    ctx.say("Nothing was changed.")
    return 0
