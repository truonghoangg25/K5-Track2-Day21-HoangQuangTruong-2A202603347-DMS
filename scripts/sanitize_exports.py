"""Blank personal fields (<username>, <email>, <first_name>, <last_name>) inside CVAT export ZIPs (SUBMISSION.md
"Kiểm ZIP trước khi chuẩn hóa"). Task names, frames and labels are untouched.

Usage:  python scripts/sanitize_exports.py exports/before [exports/after ...]
The original ZIP is copied to work/zip_backup/<folder>/ (git-ignored) before it is rewritten. ZIPs that hold anything
other than annotations.xml (e.g. images) are reported and left alone.
"""
from __future__ import annotations

import re
import shutil
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FIELDS = ("username", "email", "first_name", "last_name")
PAT = re.compile(rf"<({'|'.join(FIELDS)})>[^<]*</\1>")


def sanitize(z: Path) -> str:
    with zipfile.ZipFile(z) as f:
        names = f.namelist()
        if names != ["annotations.xml"]:
            return f"SKIP {z}: unexpected members {names} (export annotations-only, no images)"
        xml = f.read("annotations.xml").decode("utf-8")
    new, n = PAT.subn(lambda m: f"<{m.group(1)}></{m.group(1)}>", xml)
    left = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", new)
    if n == 0 or new == xml:
        return f"ok   {z}: nothing to blank" + (f" (WARNING emails left: {left})" if left else "")
    backup = REPO / "work" / "zip_backup" / z.parent.name
    backup.mkdir(parents=True, exist_ok=True)
    if not (backup / z.name).exists():
        shutil.copy2(z, backup / z.name)
    tmp = z.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as f:
        f.writestr("annotations.xml", new)
    tmp.replace(z)
    return f"done {z}: blanked {n} field(s)" + (f" (WARNING emails left: {left})" if left else "")


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    for d in argv:
        for z in sorted(Path(d).glob("*.zip")):
            print(sanitize(z))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
