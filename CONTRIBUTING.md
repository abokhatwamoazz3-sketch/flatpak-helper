# Contributing to flatpak-helper

The rule: **say exactly what changes, and make every change undoable.**
fph only removes files it created (first line `# Created by flatpak-helper (fph).`)
and only uninstalls runtimes the user confirmed.

## Layout

```
flatpak_helper/
  runner.py    the only place that runs flatpak (Runner.run(args) -> (rc, stdout, stderr))
  context.py   paths, PATH, NVIDIA driver reader, output and prompts; tests replace these
  tables.py    parsing flatpak's tab-separated tables
  updates.py   fph updates
  desktop.py   fph args (desktop file override, Exec rewriting)
  gl.py        fph gl
  alias.py     fph alias
  doctor.py    fph doctor
  cli.py       argparse
tests/
  fakes.py     FakeRunner (answers flatpak calls from a dict) and Sandbox (temp HOME)
  test_*.py    unit tests
  smoke_local_repo.sh  real flatpak, made-up app in a local repo, no network
```

## Running the tests

```sh
python3 -m unittest discover -s tests -t . -v      # no flatpak needed
sh tests/smoke_local_repo.sh                        # needs flatpak and gzip
```

## Rules

- Standard library only, Python 3.9+.
- Never call `subprocess` for flatpak outside `runner.py`; go through `ctx.flatpak(...)`.
- Read-only commands (`updates`, `gl` without `--remove`, `doctor`, `show`, `list`) must
  not run any flatpak command other than `--version`, `list`, `remote-ls` or `info`.
  The tests check this.
- Test data uses made-up ids (`org.example.*`) and never real personal data.
- Anything that writes or removes gets a test for its undo path and for refusing
  files fph did not create.
- Plain words in output. Say what was changed and how to undo it.
