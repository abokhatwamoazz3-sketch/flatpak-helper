"""fph gl: old NVIDIA GL runtimes that `flatpak uninstall --unused` keeps.

Answers flatpak/flatpak#2718. Each NVIDIA driver version gets its own pair of
runtimes (org.freedesktop.Platform.GL.nvidia-X-Y-Z and GL32...). Flatpak keeps
old ones on purpose: the user-space driver must match the kernel module, and
after a kernel or driver downgrade the old one is needed again. Since flatpak
1.15.7 `flatpak update` prunes them, but `flatpak uninstall --unused` still
does not, and older flatpak versions never do.

fph lists them with sizes, marks the one matching the running driver, and
removes only the others after you confirm. It never removes the current
driver's runtime or a non-NVIDIA GL extension unless you name it.
"""

import re

from .runner import installations
from .tables import rows

GL_PREFIXES = ("org.freedesktop.Platform.GL.", "org.freedesktop.Platform.GL32.")
NV = re.compile(r"^org\.freedesktop\.Platform\.GL(32)?\.nvidia-(\d+(?:-\d+)*)$")


def driver_slug(version):
    """'535.104.05' -> '535-104-05' (the runtime name form)."""
    if not version:
        return None
    return version.strip().replace(".", "-")


class GlRuntime:
    def __init__(self, ref_id, arch, branch, size, installation, current_slug, origin=""):
        self.id = ref_id
        self.arch = arch
        self.branch = branch
        self.size = size or "?"
        self.installation = installation
        self.origin = origin or "flathub"
        m = NV.match(ref_id)
        self.nvidia = bool(m)
        self.slug = m.group(2) if m else None
        if not self.nvidia:
            self.state = "not NVIDIA"
        elif current_slug is None:
            self.state = "unknown"
        elif self.slug == current_slug:
            self.state = "current"
        else:
            self.state = "old"

    @property
    def ref(self):
        return "%s//%s" % (self.id, self.branch) if self.branch else self.id

    @property
    def driver(self):
        return self.slug.replace("-", ".") if self.slug else ""


def collect(ctx, current_slug):
    found, problems = [], []
    for inst, flag in installations():
        rc, out, err = ctx.flatpak("list", flag, "--runtime", "--columns=application,arch,branch,origin,size")
        if rc != 0:
            problems.append("%s: %s" % (inst, (err.strip() or "flatpak list failed").splitlines()[0]))
            continue
        for ref_id, arch, branch, origin, size in rows(out, 5):
            if ref_id.startswith(GL_PREFIXES):
                found.append(GlRuntime(ref_id, arch, branch, size, inst, current_slug, origin))
    return found, problems


def show(ctx, found, driver):
    rc, out, _ = ctx.flatpak("--version")
    ctx.say("Running NVIDIA driver: %s" % (driver or "not detected"))
    if rc == 0 and out.strip():
        ctx.say(out.strip())
    if not found:
        ctx.say("No GL runtimes installed.")
        return
    ctx.say()
    table = [("STATE", "RUNTIME", "BRANCH", "WHERE", "SIZE")]
    table += [(r.state, r.id, r.branch, r.installation, r.size) for r in found]
    widths = [max(len(row[i]) for row in table) for i in range(4)]
    for row in table:
        ctx.say("  " + "  ".join(c.ljust(w) for c, w in zip(row[:4], widths)) + "  " + row[4])
    old = [r for r in found if r.state == "old"]
    ctx.say()
    if old:
        ctx.say("%d old NVIDIA runtime(s). Remove them with: fph gl --remove" % len(old))
        ctx.say("Flatpak keeps them in case you go back to that driver. `flatpak update` prunes them")
        ctx.say("since flatpak 1.15.7; `flatpak uninstall --unused` does not.")
    elif driver:
        ctx.say("Nothing old to remove.")
    if not driver and any(r.nvidia for r in found):
        ctx.say("No NVIDIA driver detected, so fph cannot tell old from current.")
        ctx.say("Name the ones to remove: fph gl --remove <runtime id> ...")


def cmd_gl(ctx, remove=False, names=None, yes=False):
    names = names or []
    driver = ctx.nvidia_version()
    found, problems = collect(ctx, driver_slug(driver))
    for p in problems:
        ctx.say("Note: could not read %s" % p)
    if not remove:
        show(ctx, found, driver)
        return 0

    if names:
        targets = [r for r in found if r.id in names or r.ref in names]
        missing = [n for n in names if not any(n in (r.id, r.ref) for r in found)]
        for n in missing:
            ctx.say("Not an installed GL runtime: %s" % n)
        if missing:
            return 1
    else:
        if not driver:
            ctx.say("No NVIDIA driver detected, so fph will not guess which runtimes are old.")
            ctx.say("Run `fph gl` to see them, then name the ones to remove.")
            return 1
        targets = [r for r in found if r.state == "old"]
    if not targets:
        ctx.say("Nothing to remove.")
        return 0

    ctx.say("These will be uninstalled:")
    for r in targets:
        note = ""
        if r.state == "current":
            note = "   <- matches your running driver"
        elif not r.nvidia:
            note = "   <- not an NVIDIA runtime"
        ctx.say("  %s (%s, %s)%s" % (r.ref, r.installation, r.size, note))
    if not yes and not ctx.confirm("Remove %d runtime(s)?" % len(targets)):
        ctx.say("Nothing removed.")
        return 1
    failed, removed = 0, []
    for r in targets:
        rc, _out, err = ctx.flatpak("uninstall", "--" + r.installation, "--noninteractive", r.ref)
        if rc == 0:
            removed.append(r)
            ctx.say("Removed %s" % r.ref)
        else:
            failed += 1
            ctx.say("Could not remove %s: %s" % (r.ref, (err.strip() or "flatpak error").splitlines()[0]))
    if removed:
        ctx.say("To put one back:")
        for r in removed:
            ctx.say("  flatpak install --%s %s %s" % (r.installation, r.origin, r.ref))
    return 1 if failed else 0
