import ast
import re
import difflib
from pathlib import Path

DRY_RUN = False

specs = {
    "../precip/test_chelsa_snowfall.py":
        ("CHELSA_CACHE", "chelsa_snow_inputs.csv"),
    "../precip/test_norway_prcp.py":
        ("CHELSA_CACHE", "norway_chelsa_prcp_cache.csv"),
    "../precip/test_fmi_elements.py":
        ("FMI_CACHE", "fmi_sample.xml"),
    "../precip/test_frost_elements.py":
        ("FROST_CACHE", "frost_elements.json"),
    "../precip/test_frost_nearby_stations.py":
        ("FROST_CACHE", "frost_nearby_stations.json"),
    "../precip/test_frost_snow_stations.py":
        ("FROST_CACHE", "frost_snow_stations.json"),
    "../precip/test_senorge_elements.py":
        ("SENORGE_CACHE", "senorge_elements.json"),
    "../precip/test_vedur_elements.py":
        ("IMO_CACHE", "vedur_elements.json"),
    "../precip/test_smhi_annual.py":
        ("SMHI_DERIVED_CACHE", None),
    "../precip/compare_precip_sweden.py":
        ("SMHI_DERIVED_CACHE", "smhi_daily_1984-1993_snd-pr-tas.csv"),
    "compare_temp_sweden.py":
        ("SMHI_DERIVED_CACHE", "smhi_daily_1984-1993_snd-pr-tas.csv"),
    "compare_temp_sweden_type1.py":
        ("SMHI_DERIVED_CACHE", "smhi_daily_1984-1993_snd-pr-tas.csv"),
}

pending = []

for filename, (constant, datafile) in specs.items():
    path = Path(filename)
    original = path.read_text(encoding="utf-8")
    updated = original

    if datafile is None:
        updated, count = re.subn(
            r"output = ROOT /",
            f"output = {constant} /",
            updated,
        )
        if count != 2:
            raise RuntimeError(f"Expected two output paths: {filename}")

    else:
        quoted = r"""['"]""" + re.escape(datafile) + r"""['"]"""
        replacement = f'{constant} / "{datafile}"'

        # Handle Path(__file__).with_name(...) or PRECIP_ROOT / (...).
        updated, count = re.subn(
            r"(?:Path\(__file__\)\.with_name|PRECIP_ROOT\s*/\s*)"
            r"\(\s*" + quoted + r"\s*\)",
            replacement,
            updated,
        )

        # Otherwise handle a filename passed directly to open().
        if count == 0:
            updated, count = re.subn(
                quoted,
                replacement,
                updated,
            )

        if count != 1:
            raise RuntimeError(
                f"Expected one path replacement in {filename}, got {count}"
            )

    # Extend an existing common.paths import when available.
    match = re.search(
        r"^from common\.paths import (.+)$",
        updated,
        re.MULTILINE,
    )

    if match:
        imports = [
            item.strip()
            for item in match.group(1).split(",")
            if item.strip() != "PRECIP_ROOT"
        ]

        if constant not in imports:
            imports.append(constant)

        updated = (
            updated[:match.start()]
            + "from common.paths import " + ", ".join(imports)
            + updated[match.end():]
        )

    else:
        # Insert after any module docstring or __future__ imports.
        tree = ast.parse(updated)
        body = list(tree.body)

        if ast.get_docstring(tree) is not None:
            body.pop(0)

        while (
            body
            and isinstance(body[0], ast.ImportFrom)
            and body[0].module == "__future__"
        ):
            body.pop(0)

        lines = updated.splitlines(keepends=True)
        index = body[0].lineno - 1 if body else len(lines)

        bootstrap = (
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))\n"
            f"from common.paths import {constant}\n\n"
        )

        lines.insert(index, bootstrap)
        updated = "".join(lines)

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

print(f"{len(pending)} files "
      f"{'would be' if DRY_RUN else 'were'} updated.")