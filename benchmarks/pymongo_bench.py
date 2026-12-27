import sys
from time import perf_counter_ns

from pymongo import MongoClient


def verify(row, expected):
    if row["_id"] != expected or len(row["payload"]) != 1024:
        raise ValueError("wrong row")


def main(uri, count, scans):
    with MongoClient(uri) as client:
        db = client.bench
        rows, writes = db.rows, db.writes
        payload = "x" * 1024
        for name in ("ping", "find", "insert", "update", "scan"):
            times = []
            for i in range(scans if name == "scan" else count):
                key = i % 256
                start = perf_counter_ns()
                if name == "ping":
                    db.command({"ping": 1})
                elif name == "find":
                    verify(rows.find_one({"_id": key}), key)
                elif name == "insert":
                    writes.insert_one({"_id": i, "payload": payload})
                elif name == "update":
                    result = rows.update_one({"_id": key}, {"$inc": {"count": 1}})
                    if result.modified_count != 1:
                        raise ValueError("missing update")
                elif name == "scan":
                    seen = 0
                    for row in rows.find({}, sort=[("_id", 1)], limit=256, batch_size=64):
                        verify(row, seen)
                        seen += 1
                    if seen != 256:
                        raise ValueError("short scan")
                times.append(perf_counter_ns() - start)
            print(name, *times)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
