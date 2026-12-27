# MongoDB driver results

2026-12-27 · Apple M4 Pro · MongoDB 7.0.28

mongo.blood 0.2.2 with bson 0.1.2 and Blood 0.0.25, Rust `mongodb` 3.11.0, Go `mongo-driver` v2.11.0, Node.js `mongodb` 8.0.0 and PyMongo 4.20.3.

These results show the medians of 5 rounds with one operation at a time. Each round measures 10,000 operations per driver per case, except for 500 scans. A scan reads all 256 documents in four batches.

This run used the local 0.2.2 checkout with the published bson 0.1.2 package. PyMongo used its C extensions. The Mac was on AC power.

Background load varied across rounds. For example, mongo.blood ranged from 14,380 to 27,440 indexed reads per second. Its median throughput was highest in all five cases, but the ranges overlap. Repeat the comparison on an idle machine before drawing conclusions about small differences.

## Operations per second

| Driver | Ping | Find | Insert | Update | Scan |
|---|---:|---:|---:|---:|---:|
| mongo.blood | 32,941 | 26,634 | 22,071 | 22,655 | 2,689 |
| Rust | 23,508 | 17,331 | 18,724 | 16,954 | 1,751 |
| Go | 29,529 | 22,864 | 19,874 | 17,972 | 1,246 |
| Node.js | 21,250 | 14,579 | 21,218 | 18,433 | 1,212 |
| PyMongo | 21,370 | 14,469 | 18,114 | 15,272 | 2,040 |

## Slowest to fastest round in operations per second

| Driver | Ping | Find | Insert | Update | Scan |
|---|---:|---:|---:|---:|---:|
| mongo.blood | 15,926–39,792 | 14,380–27,440 | 16,272–27,536 | 12,383–23,995 | 1,047–2,953 |
| Rust | 12,830–25,109 | 2,496–17,969 | 11,498–19,140 | 7,165–17,256 | 425–2,146 |
| Go | 7,833–32,718 | 8,305–23,089 | 6,614–23,971 | 6,500–21,374 | 365–1,479 |
| Node.js | 10,003–24,602 | 10,881–18,385 | 11,221–22,216 | 11,420–19,075 | 592–1,321 |
| PyMongo | 9,078–22,494 | 7,934–16,193 | 9,647–18,589 | 6,874–15,586 | 1,105–2,119 |

## Median latency in µs

| Driver | Ping | Find | Insert | Update | Scan |
|---|---:|---:|---:|---:|---:|
| mongo.blood | 27.1 | 36.9 | 35.2 | 41.7 | 362.2 |
| Rust | 41.6 | 55.6 | 51.8 | 58.3 | 522.2 |
| Go | 32.4 | 42.2 | 44.9 | 50.0 | 797.8 |
| Node.js | 42.9 | 53.2 | 45.5 | 52.7 | 757.2 |
| PyMongo | 45.3 | 64.8 | 53.1 | 61.1 | 480.7 |

## 99th percentile latency in µs

| Driver | Ping | Find | Insert | Update | Scan |
|---|---:|---:|---:|---:|---:|
| mongo.blood | 79.9 | 64.8 | 190.6 | 98.7 | 537.0 |
| Rust | 74.5 | 161.7 | 105.1 | 88.4 | 687.5 |
| Go | 80.3 | 82.5 | 155.7 | 148.5 | 1,199.8 |
| Node.js | 145.5 | 216.9 | 80.5 | 77.9 | 1,512.4 |
| PyMongo | 71.3 | 145.2 | 91.6 | 119.5 | 676.9 |

