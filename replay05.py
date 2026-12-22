"""Read-only JSON replay CLI for ORBIT 05.1."""
import argparse
import json
from pathlib import Path

from receipts import SCHEMA_VERSION, normalize_legacy, replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--legacy", action="store_true", help="Inventory old trial audit; never authorize actions")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))
    if args.legacy:
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            parser.error("legacy audit must contain an events list")
        result = normalize_legacy(data, args.input.stem)
    elif isinstance(data, dict) and data.get("schema_version") == SCHEMA_VERSION and isinstance(data.get("events"), list):
        result = replay(data["events"])
    else:
        parser.error("expected {schema_version: 1, events: [...]}")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
