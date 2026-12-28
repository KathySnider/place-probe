import re
import difflib
from pathlib import Path

DRY_RUN = False

precip_modules = [
    "test_fmi_annual",
    "test_norway_prcp",
    "test_thredds",
    "test_thredds_norway",
    "test_thredds_mountains",
    "test_thredds_sweden",
]

pending = []

for path in sorted(Path(".").glob("*temp*.py")):
    if path.name == "temp_replace.py":
        continue

    original = path.read_text(encoding="utf-8")
    updated = original

    for module in precip_modules:
        updated = re.sub(
            rf"^from {module} import\b",
            f"from climate.precip.{module} import",
            updated,
            flags=re.MULTILINE,
        )

        updated = re.sub(
            rf"^import {module}\b",
            f"from climate.precip import {module}",
            updated,
            flags=re.MULTILINE,
        )

    # Sweden's shared reference CSV stays in precip for now.
    needs_csv = "CSV_PATH = Path(__file__).with_name(" in updated

    if needs_csv:
        updated = updated.replace(
            "CSV_PATH = Path(__file__).with_name(",
            "CSV_PATH = PRECIP_ROOT / (",
        )

    if updated == original:
        continue

    # Remove the bootstrap previously inserted near CACHE.
    updated = updated.replace(
        "import sys\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n",
        "",
    )

    # Put the bootstrap BEFORE the dependent imports.
    match = re.search(
        r"^(?:from|import) (?:climate\.precip|test_)",
        updated,
        flags=re.MULTILINE,
    )

    if not match:
        raise RuntimeError(f"Cannot locate imports in {path}")

    bootstrap = (
        "import sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n"
    )

    if needs_csv:
        bootstrap += "from common.paths import PRECIP_ROOT\n"

    updated = (
        updated[:match.start()]
        + bootstrap + "\n"
        + updated[match.start():]
    )

    compile(updated, path.name, "exec")
    pending.append((path, updated))

    print("".join(difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=path.name,
        tofile=path.name + " (updated)",
    )))

if not DRY_RUN:
    for path, updated in pending:
        path.write_text(updated, encoding="utf-8")

print(f"{len(pending)} files "
      f"{'would be' if DRY_RUN else 'were'} updated.")