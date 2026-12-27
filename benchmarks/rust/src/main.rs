use futures_util::TryStreamExt;
use mongodb::{
    Client,
    bson::{Document, doc},
};
use std::time::Instant;

fn verify(row: &Document, id: i32) {
    assert_eq!(row.get_i32("_id").unwrap(), id);
    assert_eq!(row.get_str("payload").unwrap().len(), 1024);
}

#[tokio::main]
async fn main() -> mongodb::error::Result<()> {
    let args: Vec<_> = std::env::args().collect();
    let client = Client::with_uri_str(&args[1]).await?;
    let db = client.database("bench");
    let rows = db.collection::<Document>("rows");
    let writes = db.collection::<Document>("writes");
    let payload = "x".repeat(1024);
    for name in ["ping", "find", "insert", "update", "scan"] {
        let n: usize = args[if name == "scan" { 3 } else { 2 }].parse().unwrap();
        let mut times = Vec::with_capacity(n);
        for i in 0..n {
            let id = (i % 256) as i32;
            let start = Instant::now();
            match name {
                "ping" => {
                    db.run_command(doc! {"ping": 1}).await?;
                }
                "find" => {
                    let row = rows.find_one(doc! {"_id": id}).await?.expect("missing row");
                    verify(&row, id);
                }
                "insert" => {
                    writes
                        .insert_one(doc! {"_id": i as i32, "payload": &payload})
                        .await?;
                }
                "update" => {
                    let result = rows
                        .update_one(doc! {"_id": id}, doc! {"$inc": {"count": 1}})
                        .await?;
                    assert_eq!(result.modified_count, 1);
                }
                "scan" => {
                    let mut cursor = rows
                        .find(doc! {})
                        .sort(doc! {"_id": 1})
                        .limit(256)
                        .batch_size(64)
                        .await?;
                    let mut seen = 0;
                    while let Some(row) = cursor.try_next().await? {
                        verify(&row, seen);
                        seen += 1;
                    }
                    assert_eq!(seen, 256);
                }
                _ => unreachable!(),
            }
            times.push(start.elapsed().as_nanos());
        }
        let samples = times
            .iter()
            .map(u128::to_string)
            .collect::<Vec<_>>()
            .join(" ");
        println!("{name} {samples}");
    }
    client.shutdown().await;
    Ok(())
}
