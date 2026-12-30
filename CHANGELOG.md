# Changelog

## 0.3.0

For Blood 0.0.28. **Breaking:** `mongo.Io` includes `tls.Tls`, which `std.sys.Host` doesn't provide. Every app has to choose a TLS layer in `main` and in its tests.

Before:

```rust
provide { std.sys.Host } {
```

After:

```rust
provide { std.sys.Host, tls.Unaudited } {
```

- Use `tls.Disabled` instead where nothing uses TLS, such as tests with `mongo.Fake`.
- In `package.blood`, add `Dep { name: "tls", source: .Blood, caps: [.Fs] }`. Remove the grant for `["mongo", "tls"]`, and add `source: .Blood` to the one for `["mongo", "tls.io"]`.
- Connecting with TLS while the app provides `tls.Disabled` fails with an error that says so.

## 0.2.4

For Blood 0.0.26. Fixes found with MongoDB's shared driver tests. The public API is unchanged.

- `Client.database_names` and `Session.abort` retry once after a connection failure. Before, a lost abort could leave a transaction's locks in place until the server timed it out.
- The client's read concern now applies to transactions that begin with a write.
- Writes in a session are causally consistent with its earlier operations, as reads already were.
- `find` sends a `batchSize` of `limit + 1` when `batch_size` equals `limit`, as the CRUD specification requires.
- `ServerError.details` has `keyPattern` and `keyValue` for duplicate keys in `find_one_and_update` and `find_one_and_replace`.
- An empty `authSource=` is an error. Before, it was ignored with a warning.
- `Session.begin` and `Session.commit` use the error messages of the transactions specification, such as `transaction already in progress`.

Testing and documentation:

- CI runs on MongoDB 7.0, 8.0, 8.3 and 9.0, including the shared driver tests.
- Added a [skill for coding agents](skills/mongo-blood/SKILL.md).

## 0.2.3

For Blood 0.0.26 and its connection pool, Snappy and TLS packages. The public API is unchanged.

- Updated `bson` to `v0.1.4`. If your `package.blood` lists `bson` directly, use the same tag.

## 0.2.2

For Blood 0.0.25. The public API is unchanged.

- Updated the connection pool, Snappy and TLS packages to Blood 0.0.25.
- Updated `bson` to `v0.1.3`. If your `package.blood` lists `bson` directly, use the same tag.
- Numeric URI options and DNS labels are checked without copying their bytes. Login messages hand their buffers to BSON.
- Added [benchmarks](benchmarks/README.md) against the official Rust, Go, Node.js and Python drivers, with an interactive chart on the [homepage](https://mongo.bloodpkgs.org/#benchmarks).

## 0.2.1

For Blood 0.0.23.

- Uses `bson` v0.1.2. If your `package.blood` lists `bson`, change its tag to `v0.1.2` too, or `blood pkg lock` fails.
- A server that can't be reached no longer keeps the client from trying the others.
- A server that freezes or drops off the network is noticed even without `timeoutMS`. Before, an operation could wait forever.
- With `timeoutMS`, each batch of a cursor now has the whole limit to itself, as documented. Before, the server counted all batches together.
- `Collection.drop` succeeds if there is no such collection. Before, it failed on MongoDB 6 and older.

## 0.2.0

For Blood 0.0.21.

### Breaking changes since 0.1

- Uses `bson` v0.1.1. If your `package.blood` lists `bson`, change its tag to `v0.1.1` too, or `blood pkg lock` fails.
- `find_one_and_*` returns `Error.WriteDecode` when a write succeeds but decoding the result fails. `is_outcome_unknown()` returns true for this error. Repeating the write could apply it twice.
- If a batch stops after some writes completed, catch `Error.Write`. Its `result` holds the counts and `interrupted` holds the cause. Earlier versions returned only the cause.
- `Error.Network` and `Error.Timeout` gained a `sent` field. Existing patterns ending in `..` still match.

### Queries, tests and retries

- `Cursor.advance` and `Cursor.current` let you [read fields from the current batch](docs/read-and-write.md#read-in-place).
- [`Fake`](docs/testing.md) records commands, returns scripted replies and simulates lost connections.
- `Error.is_outcome_unknown` flags writes whose outcome needs checking. If a retry made no change, the driver now reports the original error.

## 0.1.0

First release, for Blood 0.0.19.

- Validate command-specific options, authentication settings, DNS answers and write replies. Authentication errors omit server messages.
- Counted writes require acknowledgement. Use `bulk_write_unacknowledged` for explicit `w=0` batches. Aggregation writes and database drops report write concern failures.
- Preserve the outer transaction after a rejected nested begin. Uncertain commits can be retried on the same session. Change streams retain events after typed decoding fails.
- Bound encoded batch storage, share deadlines across write batches and transaction retries, and negotiate the handshake.
- Require printable ASCII for SCRAM-SHA-256 pending SASLprep support. The Blood transport and cryptography limitations still apply.

---

[Versioning](https://semver.org/) · Minor releases may break compatibility before 1.0.
