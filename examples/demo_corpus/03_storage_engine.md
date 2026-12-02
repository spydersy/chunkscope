# Storage Engine

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## The Write Path

A write travels through three stages before it becomes part of a segment. First, it is appended to the write-ahead log. Second, it is inserted into the active memtable, a sorted in-memory structure. Third, when the memtable reaches `memtable_size`, it is frozen and written to disk as a new segment by a background thread, after which the matching part of the WAL can be deleted.

The application only waits for the first two stages. The third happens in the background, which is why writes stay fast even while large segments are being written.

## Durability Levels

The durability level decides how far a write must travel before Quillstore acknowledges it. Choosing a level is a trade-off between speed and the amount of data you can lose in a crash.

| Level | Acknowledged after | Data lost on process crash | Data lost on power loss |
|---|---|---|---|
| `none` | Insert into memtable | Up to one memtable | Up to one memtable |
| `flush` | Write to the OS page cache | Nothing | Up to a few seconds |
| `fsync` | `fsync` of the WAL file | Nothing | Nothing |

With `fsync`, Quillstore groups concurrent writes into one `fsync` call, so the cost per write falls as the number of writers grows. A single writer on a typical SSD reaches a few thousand durable writes per second; sixteen writers reach several times that.

## The Read Path

A read checks the active memtable, then the frozen memtables, then the segments from newest to oldest. It stops at the first version it finds. Each segment has a Bloom filter, so most segments that do not contain the key are skipped without reading from disk.

Range scans merge all of these sources at once. They are efficient when the range is narrow or when compaction keeps the number of overlapping segments small.

## Compaction

Segments are immutable, so overwritten and deleted keys keep taking space until compaction merges segments and drops the old versions. Quillstore offers two strategies, chosen per keyspace.

### Leveled Compaction

Leveled compaction organizes segments into levels, each ten times larger than the previous one. Within a level, segments do not overlap, so a read touches at most one segment per level. The cost is higher write amplification: a key may be rewritten once per level as it moves down.

Use leveled compaction for read-heavy keyspaces and for keyspaces where keys are overwritten often.

### Tiered Compaction

Tiered compaction waits until several segments of similar size exist and merges them together. It writes each key fewer times, so it is cheaper for write-heavy workloads, but reads may have to check more segments and temporary disk usage is higher.

Use tiered compaction for append-heavy keyspaces such as event logs and for data with a short time-to-live.

### Comparing the Strategies

| Property | Leveled | Tiered |
|---|---|---|
| Write amplification | High (10–30×) | Low (3–6×) |
| Read amplification | Low | Medium |
| Space amplification | About 1.1× | Up to 2× |
| Best for | Reads, updates | Appends, expiring data |
| Default for | `sessions`, `config` | `events`, `metrics` |

## Tombstones and Expiry

Deleting a key writes a tombstone, a small marker that hides older versions. Tombstones are removed by compaction once no older version of the key remains in any segment. Keys with a time-to-live expire the same way: they become invisible to readers at expiry and are physically removed during the next compaction that touches them.

A keyspace with many deletes and little compaction can accumulate tombstones and slow down range scans. The `quill stats` command reports the tombstone ratio for each keyspace; above 30 %, consider a manual compaction.

## Blob Files

Values larger than `blob_threshold` are written to separate blob files, and the segment stores only a pointer. This keeps segments small and makes compaction cheaper, because large values are not rewritten when their keys move between levels. Blob files are garbage-collected when the share of unreferenced values in a file exceeds 50 %.

## Checksums and Corruption

Every WAL entry and every segment block carries a checksum. A mismatch on read fails the read with a `CorruptBlock` error instead of returning damaged data. The store keeps running, and the error message names the segment file, so you can restore that file from a replica or a backup.

The following script verifies every segment of a store offline and prints the files that need attention:

```bash
#!/usr/bin/env bash
# Verify every segment of a stopped store and list damaged files.
set -euo pipefail
STORE_DIR=${1:?usage: verify.sh STORE_DIR}

quill verify --store "$STORE_DIR" --format json > /tmp/verify.json
damaged=$(jq -r '.segments[] | select(.status != "ok") | .file' /tmp/verify.json)

if [ -z "$damaged" ]; then
  echo "All segments are healthy."
  exit 0
fi

echo "Damaged segments:"
for file in $damaged; do
  size=$(stat -c %s "$STORE_DIR/$file" 2>/dev/null || stat -f %z "$STORE_DIR/$file")
  echo "  $file ($size bytes)"
done
echo "Restore these files from a replica: quill restore-segment --from PEER FILE"
exit 1
```

Run the script while the store is closed. Verifying a store that is being written to may report segments that are still being created as incomplete.
