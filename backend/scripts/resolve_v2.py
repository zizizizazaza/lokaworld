"""Fetch due official observations. Writes one immutable first-capture file per matching run."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from evaluate_v2 import load_engine
from score_v2 import records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecasts", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Private directory for outcome JSON")
    parser.add_argument("--max-requests", type=int, default=24)
    args = parser.parse_args()
    if not 1 <= args.max_requests <= 100:
        parser.error("Expected 1 to 100 requests")
    load_engine()
    from app.services.v2_forecast import digest
    from app.services.v2_outcomes import collect
    from app.services.v2_scoring import evaluate
    rows = list(records(args.forecasts))
    evaluate(rows)
    args.output.mkdir(parents=True, exist_ok=True)

    def path(row):
        return args.output / (digest(row["run_id"]) + ".json")

    pending = [r for r in rows if not path(r).exists()]
    batch = collect(pending, budget=args.max_requests)
    evaluate(pending, batch["labels"])
    for label in batch["labels"]:
        with NamedTemporaryFile(dir=args.output, delete=False, mode="w", encoding="utf8") as f:
            tmp = Path(f.name)
            json.dump(label, f, allow_nan=False, indent=2)
        try:
            os.link(tmp, path(label))
        except FileExistsError:
            pass  # A concurrent collector published first.
        finally:
            tmp.unlink(missing_ok=True)
    labels = list(records({path(r) for r in rows if path(r).exists()}))
    print(json.dumps(dict(calls=batch["calls"], collection=batch["statuses"],
                          evaluation=evaluate(rows, labels)), allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
