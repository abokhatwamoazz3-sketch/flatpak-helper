**What this changes**

**Why it helps** (Flatpak issue link, or a real case before/after)

**Checklist**
- [ ] Tests pass (`python3 -m unittest discover -s tests -t .`)
- [ ] New writes or removals have an undo path and a test for it
- [ ] fph still refuses to touch files it did not create
- [ ] Output says what changed and how to undo it
- [ ] README updated (if a command or output changed)
- [ ] Tried with real flatpak: distribution and version, or "not tried"
