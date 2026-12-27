import { MongoClient } from "mongodb";
import { hrtime } from "node:process";

function verify(row, id) {
  if (row._id !== id || row.payload.length !== 1024) throw Error("wrong row");
}

const [uri, count, scans] = process.argv.slice(2);
const client = new MongoClient(uri);
try {
  await client.connect();
  const db = client.db("bench");
  const rows = db.collection("rows");
  const writes = db.collection("writes");
  const payload = "x".repeat(1024);
  for (const name of ["ping", "find", "insert", "update", "scan"]) {
    const n = Number(name === "scan" ? scans : count);
    const times = [];
    for (let i = 0; i < n; i++) {
      const id = i % 256;
      const start = hrtime.bigint();
      switch (name) {
        case "ping":
          await db.command({ ping: 1 });
          break;
        case "find":
          verify(await rows.findOne({ _id: id }), id);
          break;
        case "insert":
          await writes.insertOne({ _id: i, payload });
          break;
        case "update": {
          const result = await rows.updateOne({ _id: id }, { $inc: { count: 1 } });
          if (result.modifiedCount !== 1) throw Error("missing update");
          break;
        }
        case "scan": {
          let seen = 0;
          const cursor = rows.find({}, { sort: { _id: 1 }, limit: 256, batchSize: 64 });
          for await (const row of cursor) verify(row, seen++);
          if (seen !== 256) throw Error("short scan");
          break;
        }
      }
      times.push(hrtime.bigint() - start);
    }
    console.log(name, times.join(" "));
  }
} finally {
  await client.close();
}
