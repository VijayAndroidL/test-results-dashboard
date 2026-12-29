"""Write the made-up sample workbook to data/sample_infotainment.xlsx.

Run from the repository root: python scripts/make_sample.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard.data import to_excel, workbook_sheets
from dashboard.sample import generate


def main() -> None:
    path = Path("data") / "sample_infotainment.xlsx"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(to_excel(workbook_sheets(generate())))
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
