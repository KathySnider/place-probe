
import re
import difflib
from pathlib import Path

DRY_RUN = False

changes = {
    "test_fmi_annual.py": "FMI_CACHE",
    "test_smi_archives.py": "SMHI_STATION_CACHE",
    "test_smhi_annual.py": "SMHI_STATION_CACHE, SMHI_GRID_CACHE",
}

for path in Path(".").glob("test_thredds*.py"):
    changes[path.name] = "NGCD_CACHE"

replacements = [
    (
        r"""Path\(__file__\)\.resolve\(\)\.parent\s*/\s*['"]ngcd_cache['"]""",
        "NGCD_CACHE",
    ),
    (
        r"""Path\(__file__\)\.resolve\(\)\.parent\s*/\s*['"]fmi_cache['"]""",
        "FMI_CACHE",
    ),
    (
        r"""(?:ROOT|Path\(__file__\)\.resolve\(\)\.parent)\s*/\s*['"]smhi_cache['"]""",
        "SMHI_STATION_CACHE",
    ),
    (
        r"""ROOT\s*/\s*['"]smhi_grid_cache['"]""",
        "SMHI_GRID_CACHE",
    ),
]

pending = []

for filename, imports in sorted(changes.items()):
    path = Path(filename)
    original = path.read_text(encoding="utf-8")
    updated = original
    count = 0

    for pattern, replacement in replacements:
        updated, n = re.subn(pattern, replacement, updated)
        count += n

    if count == 0:
        print(f"SKIPPED: {filename} (no cache path)")
        continue

    match = re.search(
        r"^(?:CACHE|STATION_CACHE)\s*=",
        updated,
        re.MULTILINE,
    )

    if not match:
        raise RuntimeError(f"Cannot find cache definition: {filename}")

    bootstrap = (
        "import sys\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n"
        f"from common.paths import {imports}\n\n"
    )

    updated = (
        updated[:match.start()]
        + bootstrap
        + updated[match.start():]
    )

    compile(updated, filename, "exec")
    pending.append((path, updated))

    print("".join(difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=filename,
        tofile=filename + " (updated)",
    )))

if not DRY_RUN:
    for path, updated in pending:
        path.write_text(updated, encoding="utf-8")

print(f"{len(pending)} files {'would be' if DRY_RUN else 'were'} updated.")
