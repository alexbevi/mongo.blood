package main

import (
	"bufio"
	"context"
	"fmt"
	"os"
	"strconv"
	"strings"
	"time"

	"go.mongodb.org/mongo-driver/v2/bson"
	"go.mongodb.org/mongo-driver/v2/mongo"
	"go.mongodb.org/mongo-driver/v2/mongo/options"
)

func check(err error) {
	if err != nil {
		panic(err)
	}
}

func verify(row bson.M, id int32) {
	if row["_id"] != id || len(row["payload"].(string)) != 1024 {
		panic("wrong row")
	}
}

func main() {
	ctx := context.Background()
	client, err := mongo.Connect(options.Client().ApplyURI(os.Args[1]))
	check(err)
	defer client.Disconnect(ctx)
	db := client.Database("bench")
	rows, writes := db.Collection("rows"), db.Collection("writes")
	payload := strings.Repeat("x", 1024)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for _, name := range []string{"ping", "find", "insert", "update", "scan"} {
		arg := os.Args[2]
		if name == "scan" {
			arg = os.Args[3]
		}
		n, err := strconv.Atoi(arg)
		check(err)
		times := make([]int64, n)
		for i := range times {
			id := int32(i % 256)
			start := time.Now()
			switch name {
			case "ping":
				var reply bson.M
				check(db.RunCommand(ctx, bson.D{{Key: "ping", Value: 1}}).Decode(&reply))
			case "find":
				var row bson.M
				check(rows.FindOne(ctx, bson.M{"_id": id}).Decode(&row))
				verify(row, id)
			case "insert":
				_, err := writes.InsertOne(ctx, bson.M{"_id": int32(i), "payload": payload})
				check(err)
			case "update":
				result, err := rows.UpdateOne(ctx, bson.M{"_id": id}, bson.M{"$inc": bson.M{"count": 1}})
				check(err)
				if result.ModifiedCount != 1 {
					panic("missing update")
				}
			case "scan":
				cursor, err := rows.Find(ctx, bson.M{}, options.Find().SetSort(bson.M{"_id": 1}).SetLimit(256).SetBatchSize(64))
				check(err)
				var seen int32
				for cursor.Next(ctx) {
					var row bson.M
					check(cursor.Decode(&row))
					verify(row, seen)
					seen++
				}
				check(cursor.Err())
				check(cursor.Close(ctx))
				if seen != 256 {
					panic("short scan")
				}
			}
			times[i] = time.Since(start).Nanoseconds()
		}
		fmt.Fprint(out, name)
		for _, t := range times {
			fmt.Fprint(out, " ", t)
		}
		fmt.Fprintln(out)
	}
}
