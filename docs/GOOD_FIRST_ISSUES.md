# Good first issues

Small, self-contained tasks. Each one needs a test.

1. **`fph args set --refresh-all`**: re-copy every stale override from its
   current export, keeping the stored options (`desktop.status` already finds
   stale ones).
2. **`fph updates --json`**: print the pairs as JSON for scripts.
3. **Show download size in `fph updates`**: add the `download-size` column
   from `flatpak remote-ls` and print it next to each update.
4. **`fph gl` for other vendors' versioned GL extensions**: check whether any
   other GL extension uses versioned names and handle it like NVIDIA, or
   document that none do.
5. **Shell completion**: a bash completion file listing installed app ids for
   `fph args set` and `fph alias add`.
6. **`fph alias add --name-from-desktop`**: use the app's `Name=` from its
   desktop file (lowercased, spaces to `-`) as the alias name.
7. **Translate the README** into another language you know.
