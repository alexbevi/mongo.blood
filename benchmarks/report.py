"""Render the Markdown report and optionally refresh the README and homepage charts."""

import argparse
import json
from pathlib import Path
from statistics import median

CASES = {
    "find": "Read one document by its indexed ID.",
    "insert": "Insert one document and wait for acknowledgement.",
    "update": "Increment a counter in one document by ID.",
    "scan": "Read 256 documents in four batches of 64.",
    "ping": "Send a ping and wait for the server to reply.",
}


def report(data, site=False):
    runs = data["runs"]
    drivers = list(dict.fromkeys(run["driver"] for run in runs))
    cases = list(runs[0]["metrics"])
    expected = [(i, driver) for i in range(1, data["rounds"] + 1) for driver in drivers]
    if sorted((r["round"], r["driver"]) for r in runs) != sorted(expected):
        raise ValueError("Missing or duplicate runs")

    def samples(driver, case, field):
        return [r["metrics"][case][field] for r in runs if r["driver"] == driver]

    def throughput(driver, case):
        return median(samples(driver, case, "ops_s"))

    def table(cell):
        rows = [
            "| Driver | " + " | ".join(c.title() for c in cases) + " |",
            "|---|" + "---:|" * len(cases),
        ]
        for driver in drivers:
            rows.append(f"| {driver} | " + " | ".join(cell(driver, c) for c in cases) + " |")
        return "\n".join(rows)

    def section(title, rows):
        print(f"## {title}\n\n{rows}\n")

    def spread(driver, case):
        values = samples(driver, case, "ops_s")
        return f"{min(values):,.0f}–{max(values):,.0f}"

    print("# MongoDB driver results\n")
    print(f"{data['date'][:10]} · {data.get('cpu', data['host'])} · MongoDB {data['mongodb']}\n")
    print(f"mongo.blood {data['mongo_version']} with bson {data['bson_version']} and Blood {data['blood'].split()[1]}, "
          f"Rust `mongodb` {data['rust_driver']}, Go `mongo-driver` {data['go_driver'].split()[-1]}, "
          f"Node.js `mongodb` {data['node_driver']} and PyMongo {data['pymongo']}.\n")
    rounds = "one round" if data["rounds"] == 1 else f"the medians of {data['rounds']} rounds"
    print(f"These results show {rounds} with one operation at a time. "
          f"Each round measures {data['count']:,} operations per driver per case, "
          f"except for {data['scans']:,} scans. A scan reads all 256 documents in four batches.\n")
    for note in data.get("notes", []):
        print(note + "\n")
    rates = table(lambda d, c: f"{throughput(d, c):,.0f}")
    section("Operations per second", rates)
    if data["rounds"] > 1:
        section("Slowest to fastest round in operations per second", table(spread))
    section("Median latency in µs", table(lambda d, c: f"{median(samples(d, c, 'p50_us')):,.1f}"))
    section("99th percentile latency in µs", table(lambda d, c: f"{median(samples(d, c, 'p99_us')):,.1f}"))

    if site:
        if data["rounds"] != 5 or set(drivers) != {"mongo.blood", "Rust", "Go", "Node.js", "PyMongo"}:
            raise ValueError("Homepage charts require five complete rounds with all five drivers")
        charts = []
        for case, description in CASES.items():
            ranked = sorted(drivers, key=lambda d: throughput(d, case), reverse=True)
            best = throughput(ranked[0], case)
            charts.append({
                "operation": case,
                "description": description,
                "rows": [
                    {"driver": d, "value": f"{throughput(d, case):,.0f}",
                     "width": round(100 * throughput(d, case) / best, 1)}
                    for d in ranked
                ],
            })
        root = Path(__file__).resolve().parents[1]
        readme = root / "README.md"
        start, end = "<!-- benchmarks:start -->", "<!-- benchmarks:end -->"
        before, rest = readme.read_text().split(start)
        _, after = rest.split(end)
        summary = (
            f"Median **operations per second** across five rounds on {data.get('cpu', data['host'])}. "
            f"Each driver sent one operation at a time to a local MongoDB {data['mongodb']} server."
        )
        highlighted = rates.replace("| mongo.blood |", "| **mongo.blood** |")
        readme.write_text(f"{before}{start}\n\n{summary}\n\n{highlighted}\n\n{end}{after}")
        (root / "docs/_data/benchmarks.json").write_text(json.dumps(charts, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--site", action="store_true", help="refresh the README table and homepage charts")
    args = parser.parse_args()
    report(json.loads(args.results.read_text()), args.site)
