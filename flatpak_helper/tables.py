"""Reading flatpak's tables."""

import re

_GAP = re.compile(r"\s{2,}")


def rows(text, ncols):
    """Split flatpak table output into rows of exactly `ncols` cells.

    flatpak prints tab-separated cells when its output is not a terminal.
    If a line has no tabs (an older or odd flatpak), fall back to splitting
    on runs of two or more spaces. Missing trailing cells become "".
    """
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if "\t" in line:
            cells = [c.strip() for c in line.split("\t")]
        else:
            cells = [c.strip() for c in _GAP.split(line.strip())]
        if len(cells) > ncols:
            # The last column is free text (the name); glue extra cells back.
            cells = cells[:ncols - 1] + [" ".join(cells[ncols - 1:])]
        cells += [""] * (ncols - len(cells))
        out.append(cells)
    return out


def looks_like_ref_id(value):
    """Real application and runtime ids always contain dots; headers do not."""
    return "." in value and " " not in value
