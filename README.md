# flatpak-helper (`fph`)

Small fixes for four long-standing Flatpak requests, in one command-line tool.
Python 3.9+, standard library only. Every change it makes can be undone with
one command, and it never touches files it did not create.

| Command | What it does | Flatpak request |
|---|---|---|
| `fph updates` | Shows `App  1.2.3 -> 1.3.0` for each pending update, before you update | [#3685](https://github.com/flatpak/flatpak/issues/3685) |
| `fph args set/show/clear` | Permanent launch options for an app's menu entry | [#2913](https://github.com/flatpak/flatpak/issues/2913) |
| `fph gl [--remove]` | Lists old NVIDIA GL runtimes that `uninstall --unused` leaves, removes only the old ones | [#2718](https://github.com/flatpak/flatpak/issues/2718) |
| `fph alias add/list/remove/all` | Type `editor` instead of `flatpak run org.example.Editor` | [#4109](https://github.com/flatpak/flatpak/issues/4109) |
| `fph doctor` | Read-only summary of all four | |

## Install

```sh
pipx install git+https://github.com/abokhatwamoazz3-sketch/flatpak-helper
# or, from a clone
pipx install .
# or without installing
python3 -m flatpak_helper --help
```

## What it looks like

The examples below use made-up apps (`org.example.*`).

### Version changes before you update

```
$ fph updates
Apps (2)
  Example Editor  1.2.3 -> 1.3.0   (user, branch stable)
  Example Paint   unknown -> unknown   (user, branch stable)

Runtimes (1)
  Example Platform  24.08.4 -> 24.08.5   (system, branch 24.08)

"unknown" means the app or runtime does not publish a version number.
Nothing was changed. Run `flatpak update` to install these.
```

fph runs `flatpak remote-ls --updates` and `flatpak list` for the user and
system installations, apps and runtimes, and pairs them by id, arch and
branch. It installs nothing. Apps that ship no version number show
`unknown`; an update with the same version number is marked
`same version, new build`.

### Permanent launch options

```
$ fph args set org.example.Editor -- --ozone-platform=wayland
Wrote /home/you/.local/share/applications/org.example.Editor.desktop
Menu launches of org.example.Editor now add: --ozone-platform=wayland
Terminal `flatpak run org.example.Editor` is not affected. Undo: fph args clear org.example.Editor

$ fph args show
org.example.Editor  --ozone-platform=wayland

$ fph args clear org.example.Editor
Removed /home/you/.local/share/applications/org.example.Editor.desktop. org.example.Editor starts with its normal options again.
```

How it works: Flatpak exports a `.desktop` file to
`~/.local/share/flatpak/exports/share/applications` or
`/var/lib/flatpak/exports/share/applications`. A file with the same name in
`~/.local/share/applications` takes priority, so fph copies the export there
and adds your options to every `Exec=` line, right after the app id and
before `@@u %U @@`:

```
Exec=/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=editor --file-forwarding org.example.Editor --ozone-platform=wayland @@u %U @@
```

Limits, honestly:

- Only launches from the app menu, dock or desktop use it. `flatpak run` in a
  terminal does not (use an alias for that, or `flatpak run app --option`).
- If the app is `DBusActivatable`, some desktops start it over D-Bus and skip
  `Exec=`; fph warns you when that is the case.
- When the app updates its own menu entry, your copy keeps the old one.
  `fph args show` says when that happened and prints the command to refresh.
- Options with spaces or `%` are quoted the way the Desktop Entry spec asks.

### Old NVIDIA GL runtimes

```
$ fph gl
Running NVIDIA driver: 550.54.14
Flatpak 1.14.6

  STATE       RUNTIME                                          BRANCH  WHERE   SIZE
  not NVIDIA  org.freedesktop.Platform.GL.default              24.08   system  411.0 MB
  old         org.freedesktop.Platform.GL.nvidia-535-104-05    1.4     system  332.1 MB
  old         org.freedesktop.Platform.GL32.nvidia-535-104-05  1.4     system  301.0 MB
  current     org.freedesktop.Platform.GL.nvidia-550-54-14     1.4     system  355.2 MB
  current     org.freedesktop.Platform.GL32.nvidia-550-54-14   1.4     system  320.8 MB

2 old NVIDIA runtime(s). Remove them with: fph gl --remove
Flatpak keeps them in case you go back to that driver. `flatpak update` prunes them
since flatpak 1.15.7; `flatpak uninstall --unused` does not.

$ fph gl --remove
These will be uninstalled:
  org.freedesktop.Platform.GL.nvidia-535-104-05//1.4 (system, 332.1 MB)
  org.freedesktop.Platform.GL32.nvidia-535-104-05//1.4 (system, 301.0 MB)
Remove 2 runtime(s)? [y/N] y
Removed org.freedesktop.Platform.GL.nvidia-535-104-05//1.4
Removed org.freedesktop.Platform.GL32.nvidia-535-104-05//1.4
To put one back:
  flatpak install --system flathub org.freedesktop.Platform.GL.nvidia-535-104-05//1.4
  flatpak install --system flathub org.freedesktop.Platform.GL32.nvidia-535-104-05//1.4
```

Why Flatpak keeps them: the NVIDIA user-space driver inside the runtime must
match the kernel module exactly. After a driver or kernel downgrade, the old
runtime is needed again, and many apps do not mark the 32-bit one as
prunable. Since flatpak 1.15.7, `flatpak update` removes runtimes for drivers
you no longer run; `flatpak uninstall --unused` still keeps them, and older
flatpak versions never remove them. Each one can take a few hundred MB.

fph reads the running driver from `/sys/module/nvidia/version` (or
`nvidia-smi`). It only removes NVIDIA runtimes that do not match it, and asks
first (`-y` skips the question). It never removes the current driver's
runtime or a non-NVIDIA GL extension unless you name it:
`fph gl --remove org.freedesktop.Platform.GL.default`. With no NVIDIA driver
detected it refuses to guess.

### Plain commands

```
$ fph alias add org.example.Editor
Added editor -> flatpak run org.example.Editor
Undo: fph alias remove editor

$ fph alias add org.example.Vim
Not added: 'vim' is already a command on your PATH (/usr/bin/vim).
Pick another name: fph alias add org.example.Vim <name>
```

The alias is a three-line script in `~/.local/bin`:

```sh
#!/bin/sh
# Created by flatpak-helper (fph). Remove with: fph alias remove editor
# fph-app: org.example.Editor
exec flatpak run org.example.Editor "$@"
```

The default name is the last part of the app id, lowercased. fph refuses
names that are already a command on your `PATH`, files it did not create, and
names with anything other than `a-z 0-9 . _ -`. `fph alias all --dry-run`
shows what an alias for every installed app would look like; drop
`--dry-run` to create them. If `~/.local/bin` is not on your `PATH`, fph
tells you the line to add.

### Summary

```
$ fph doctor
Flatpak 1.14.6

Updates:       2 app(s), 1 runtime(s) waiting  -> fph updates
Launch opts:   1 app(s)
NVIDIA GL:     4 installed, 2 old (driver 550.54.14)  -> fph gl --remove
Aliases:       1 in /home/you/.local/bin

Nothing was changed.
```

## Undo

| You ran | Undo |
|---|---|
| `fph args set APP -- ...` | `fph args clear APP` |
| `fph alias add APP [NAME]` | `fph alias remove NAME` |
| `fph gl --remove` | the `flatpak install ...` lines it prints |

fph marks every file it writes with a first-line comment
`# Created by flatpak-helper (fph).` and only lists or removes marked files.

## How it was tested

- Unit tests (`python3 -m unittest discover -s tests -t .`) run against a fake
  flatpak and a throwaway home folder; no flatpak needed.
- `tests/smoke_local_repo.sh` runs fph against real flatpak with a made-up app
  built into a local repository (no network).
- CI also installs a small app from Flathub and runs fph against it.

## License

MIT. Not affiliated with the Flatpak project.
