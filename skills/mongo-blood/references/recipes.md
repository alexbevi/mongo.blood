# Recipes for mongo

Each one is tested, on a server too. `User` is the struct in [SKILL.md](../SKILL.md).

## Indexes, when the program starts

An index that exists already is left alone, so this can run on every start. `partial_filter` lets several users have no email.

```rust
/// Run this once when the program starts.
fn prepare(db: mongo.Database) needs { mongo.Io } fails { mongo.Error } {
    let _ = db.collection("users").create_index(bson.doc().with("email", 1i32), mongo.IndexOptions {
        unique: true
        partial_filter: bson.doc().with("email", bson.doc().with(r"$exists", true))
    })?
    // The server deletes a login an hour after the date in `at`.
    let _ = db.collection("logins").create_index(bson.doc().with("at", 1i32), mongo.IndexOptions { expire_after_seconds: .Some(3600) })?
}
```

## Pages

Go on after the last id. `skip` reads everything that it skips, so it gets slower with every page.

```rust
/// The page after `last`, which is the id at the end of the page before, or "" for the first.
fn page(users: mongo.Collection, last: str) -> Vec<User> needs { mongo.Io } fails { mongo.Error } {
    let after = bson.doc().with("_id", bson.doc().with(r"$gt", last))
    users.find(after, mongo.FindOptions { sort: bson.doc().with("_id", 1i32), limit: 20 })?.all<User>()?
}
```

## A queue of jobs

`find_one_and_update` finds and changes in one step.

```rust
/// Takes the oldest job that nobody has. Two workers never get the same one.
fn claim(jobs: mongo.Collection, worker: str) -> Option<bson.Document> needs { mongo.Io } fails { mongo.Error } {
    let free = bson.doc().with("worker", bson.Value.Null)
    let mine = bson.doc().with(r"$set", bson.doc().with("worker", worker))
    jobs.find_one_and_update(free, mine, mongo.FindAndModifyOptions { sort: bson.doc().with("_id", 1i32), return_new: true })?
}
```

## Totals

A struct can take the rows of an aggregation. In a pipeline, `r"$city"` is the value of the field `city`.

```rust
@derive(Eq, bson.Model)
struct Total {
    @bson.Model(rename: "_id")
    city: str,
    users: i64,
}

fn by_city(users: mongo.Collection) -> Vec<Total> needs { mongo.Io } fails { mongo.Error } {
    let group = bson.doc().with("_id", r"$city").with("users", bson.doc().with(r"$sum", 1i64))
    let stages: Vec<bson.Document> = [
        bson.doc().with(r"$match", bson.doc().with("city", bson.doc().with(r"$type", "string"))),
        bson.doc().with(r"$group", group),
        bson.doc().with(r"$sort", bson.doc().with("users", -1i32)),
    ]
    users.aggregate(stages)?.all<Total>()?
}
```

## Many writes in one request

```rust
/// Adds or changes many at once. Fails with `Error.Write` if any didn't work, and `result` counts those that did.
fn save_names(users: mongo.Collection, names: Vec<(str, str)>) -> u64 needs { mongo.Io } fails { mongo.Error } {
    let writes: Vec<mongo.Write> = []
    for (id, name) in names {
        let change = bson.doc().with(r"$set", bson.doc().with("name", name))
        writes.push(.UpdateOne { filter: bson.doc().with("_id", id), update: change, upsert: true })
    }
    let done = users.bulk_write(writes, mongo.BulkOptions { ordered: false })?
    done.modified + done.upserted.len()
}
```

With `ordered: true`, which is the default, it stops at the first that fails.

## Follow changes

This needs a replica set. An event can come twice after a restart, so handling one again must do no harm. It fails with `Error.Closed` once the collection is dropped or renamed.

```rust
/// Passes on every new user, and remembers where it was, so that a restart misses nothing.
fn follow(db: mongo.Database, handle: |bson.Document| -> ()) needs { mongo.Io } fails { mongo.Error, bson.Error } {
    let places = db.collection("places")
    let me = bson.doc().with("_id", "follow-users")
    let place: Option<bson.Document> = places.find_one(me)?
    let after: Option<bson.Document> = if place is .Some(p) { .Some(p.get<bson.Document>("token")?) } else { .None }
    let users = db.collection("users")
    let stream = users.watch([bson.doc().with(r"$match", bson.doc().with("operationType", "insert"))], mongo.WatchOptions { resume_after: after })?
    defer stream.close()
    loop {
        // `.None` only means that nothing happened for ten seconds.
        let .Some(event) = stream.next<bson.Document>(10_000)? else { continue }
        handle(event.get<bson.Document>("fullDocument")?)
        // After the event is handled. Before it, a crash would lose the event.
        let _ = places.update_one(me, bson.doc().with(r"$set", bson.doc().with("token", stream.resume_token())), mongo.UpdateOptions { upsert: true })?
    }
}
```
