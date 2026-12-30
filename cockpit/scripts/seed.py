"""Create the database, optionally with demo data.

python scripts/seed.py            create empty tables (keeps existing data)
python scripts/seed.py --demo     replace all data with fake demo data
python scripts/seed.py --template cockpit_template.xlsx   write the import template
"""

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import excel_io
from core.config import load_config
from core.db import make_engine
from core.services import load_demo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="replace all data with demo data")
    parser.add_argument("--db", type=Path, help="database file (default: from config.yaml)")
    parser.add_argument("--template", type=Path, help="write an empty import workbook here")
    args = parser.parse_args(argv)

    config = load_config()
    path = args.db or config.database_file()
    engine = make_engine(path)
    print(f"Database ready: {path}")
    if args.demo:
        results = load_demo(engine, config, "seed script", date.today())
        print("Demo data loaded: " + ", ".join(f"{t} {r.inserted}" for t, r in results.items()))
    if args.template:
        args.template.write_bytes(excel_io.template())
        print(f"Template written: {args.template}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
