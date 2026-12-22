"""Score frozen forecasts offline, without importing Flask or connecting to a database.

Input files can contain a JSON object, JSON array or JSON Lines. An example resolution is
{"run_id":"r1","spec_hash":"s","resolution_id":"first","status":"resolved","value":1,
 "unit":"probability","source":"survey","published_at":"2027-01-02T00:00:00Z",
 "retrieved_at":"2027-01-03T00:00:00Z"}.
Use the exact unit of the forecast. Rates are 0..100 and can carry successes and trials.
Binary probabilities are 0..1. Multiclass resolutions identify the winning option by ID.
"""
import argparse
import json
from pathlib import Path
import sys

# Only this standard-library module is needed. Avoid app initialization on analyst machines.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "services"))
from v2_scoring import evaluate


def _object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate JSON object key")
    return data


def records(paths):
    for path in paths:
        text = path.read_text(encoding="utf-8-sig")
        try:
            data = json.loads(text, object_pairs_hook=_object)
        except json.JSONDecodeError:
            for line in text.splitlines():
                if line.strip():
                    yield json.loads(line, object_pairs_hook=_object)
        else:
            yield from data if isinstance(data, list) else [data]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--forecasts", type=Path, nargs="+", required=True)
    parser.add_argument("--resolutions", type=Path, nargs="+", default=[])
    parser.add_argument("--as-of", help="Timezone-aware ISO cutoff (defaults to now)")
    args = parser.parse_args()
    try:
        result = evaluate(records(args.forecasts), records(args.resolutions), as_of=args.as_of)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
