"""Run the clients one at a time against a private, temporary mongod."""

import argparse
import json
import math
import platform
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import tomllib
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pymongo

CLIENTS = {
    "mongo.blood": [".build/bench-blood"],
    "Rust": [".build/rust/release/mongo-bench"],
    "Go": [".build/bench-go"],
    "Node.js": ["node", ".build/node/main.mjs"],
    "PyMongo": [sys.executable, "pymongo_bench.py"],
}
CASES = ("ping", "find", "insert", "update", "scan")


@contextmanager
def server(binary):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    uri = f"mongodb://127.0.0.1:{port}/?directConnection=true&retryWrites=false&retryReads=false"
    with tempfile.TemporaryDirectory() as data:
        log = Path(data, "mongod.log")
        process = subprocess.Popen([
            binary, "--bind_ip", "127.0.0.1", "--port", str(port), "--dbpath", data,
            "--nounixsocket", "--logpath", str(log),
        ])
        try:
            with pymongo.MongoClient(uri, serverSelectionTimeoutMS=15000) as client:
                try:
                    status = client.admin.command("serverStatus")
                except pymongo.errors.PyMongoError:
                    if log.exists():
                        print(log.read_text()[-3000:], file=sys.stderr)
                    raise
                if status["pid"] != process.pid:
                    raise RuntimeError("Unexpected MongoDB process")
                yield client.bench, uri, status["version"]
        finally:
            process.terminate()
            process.wait()


def run_client(db, uri, driver, count, scans):
    db.rows.drop()
    db.writes.drop()
    db.create_collection("writes")
    payload = "x" * 1024
    db.rows.insert_many([{"_id": i, "payload": payload, "count": 0} for i in range(256)])
    # Each client runs 20% extra iterations at the beginning of each case.
    total = count + count // 5
    cmd = [*CLIENTS[driver], uri, str(total), str(scans + scans // 5)]
    output = subprocess.check_output(cmd, text=True, timeout=300)
    result = {}
    for line, case in zip(output.splitlines(), CASES, strict=True):
        name, *values = line.split()
        n = scans if case == "scan" else count
        if name != case or len(values) != n + n // 5:
            raise ValueError(f"{driver}: invalid {case} output")
        times = sorted(map(int, values[-n:]))
        if times[0] <= 0:
            raise ValueError(f"{driver}: invalid {case} time")
        result[case] = {
            "ops_s": round(n * 1e9 / sum(times), 2),
            "p50_us": statistics.median(times) / 1000,
            "p99_us": times[math.ceil(n * 0.99) - 1] / 1000,
        }

    for i, row in zip(range(total), db.writes.find().sort("_id"), strict=True):
        if row != {"_id": i, "payload": payload}:
            raise ValueError(f"{driver}: incorrect insert {i}")
    for i, row in zip(range(256), db.rows.find().sort("_id"), strict=True):
        expected = total // 256 + int(i < total % 256)
        if row != {"_id": i, "payload": payload, "count": expected}:
            raise ValueError(f"{driver}: incorrect update {i}")
    return result


def version(*cmd):
    return subprocess.check_output(cmd, text=True).splitlines()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mongod", default="mongod", help="path to the mongod executable")
    parser.add_argument("--smoke", action="store_true", help="one short correctness run")
    parser.add_argument("--out", type=Path, default=Path(".build/run.json"))
    args = parser.parse_args()
    count, scans, rounds = (300, 10, 1) if args.smoke else (10000, 500, 5)
    crates = tomllib.loads(Path("rust/Cargo.lock").read_text())["package"]
    data = {
        "rust_driver": next(p["version"] for p in crates if p["name"] == "mongodb"),
        "node_driver": json.loads(Path(".build/node/node_modules/mongodb/package.json").read_text())["version"],
        "go_driver": version("go", "-C", "go", "list", "-m", "go.mongodb.org/mongo-driver/v2"),
        "date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": platform.platform(),
        "base_commit": version("git", "rev-parse", "HEAD"),
        "mongo_version": re.search(r'version: "([^"]+)"', Path("../package.blood").read_text())[1],
        "bson_version": re.search(r'name: "bson"\s+url: "[^"]+"\s+version: "([^"]+)"', Path("../package.lock").read_text())[1],
        "blood": version("blood", "version"),
        "rust": version("rustc", "--version"),
        "go": version("go", "version"),
        "node": version("node", "--version"),
        "python": platform.python_version(),
        "pymongo": pymongo.version,
        "pymongo_c": pymongo.has_c(),
        "count": count, "scans": scans, "rounds": rounds, "runs": [],
    }
    if platform.system() == "Darwin":
        data["cpu"] = version("sysctl", "-n", "machdep.cpu.brand_string")
    with server(args.mongod) as (db, uri, data["mongodb"]):
        drivers = list(CLIENTS)
        for i in range(rounds):
            for driver in drivers[i:] + drivers[:i]:
                print(f"{i + 1}/{rounds} {driver}", flush=True)
                result = run_client(db, uri, driver, count, scans)
                data["runs"].append({"round": i + 1, "driver": driver, "metrics": result})
                print("  ".join(f"{k} {v['ops_s']:,.0f}/s" for k, v in result.items()), flush=True)
    args.out.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
