# Operations Runbook

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## Before You Start

> **Warning:** commands in this runbook change data on disk. Run them on one peer at a time, and only after taking a backup or confirming that the other peers are healthy.

Each procedure lists its symptoms, the checks to run, and the steps to fix the problem. Run the checks first: several symptoms look alike but need different fixes.

## Recovering a Node After a Disk Failure

### Symptoms

The peer stops and logs `I/O error` or `CorruptBlock` with a file path. `quill status` on another peer shows it as unreachable, and the group keeps serving writes if a quorum remains.

### Checks

1. Confirm that the remaining peers still form a quorum: `quill status --peer 10.0.0.12:7400`.
2. Check the kernel log of the failed machine for disk errors: `dmesg | grep -i error`.
3. If the disk is still readable, run the verification script from the storage engine guide to list damaged segments.

### Recovery Steps

If only a few segments are damaged and the disk is healthy, restore those segments from a peer:

```bash
quill restore-segment --from 10.0.0.12:7400 --store /var/lib/myapp/store 000123.seg
quill verify --store /var/lib/myapp/store
```

If the disk has failed, replace it and rebuild the peer from scratch:

```bash
# On the new, empty disk
mkdir -p /var/lib/myapp/store
quill bootstrap --from 10.0.0.12:7400 --store /var/lib/myapp/store
systemctl start myapp
```

`quill bootstrap` copies the newest segments from a healthy peer and then replays the WAL entries written since. For a 200 GB store on a 1 Gbit/s link, expect about 30 minutes. The peer rejoins the group automatically when it has caught up.

> **Warning:** commands in this runbook change data on disk. Run them on one peer at a time, and only after taking a backup or confirming that the other peers are healthy.

## Backups

### Taking a Backup

`quill backup` creates a consistent copy of a running store without stopping it. It opens a snapshot, copies the segments it references and the WAL up to the snapshot's sequence number, and writes a manifest.

```bash
quill backup --store /var/lib/myapp/store --to /backups/store-$(date +%F)
```

Backups are incremental by default: segments already present in the previous backup are hard-linked instead of copied.

### Restoring a Backup

Restoring replaces the whole store. Stop the application, move the current directory aside, and restore:

```bash
systemctl stop myapp
mv /var/lib/myapp/store /var/lib/myapp/store.old
quill restore --from /backups/store-2026-11-30 --to /var/lib/myapp/store
systemctl start myapp
```

In a replicated group, restore a backup on one peer only, then rebuild the other peers from it with `quill bootstrap`.

## Monitoring

Quillstore exposes metrics on `/metrics` when `metrics_port` is set. The most useful ones are listed below.

| Metric | Meaning | Alert when |
|---|---|---|
| `quill_write_latency_seconds` | Time to acknowledge a write | p99 above 50 ms for 10 minutes |
| `quill_read_latency_seconds` | Time to serve a read | p99 above 20 ms for 10 minutes |
| `quill_compaction_pending_bytes` | Data waiting to be compacted | Growing for more than an hour |
| `quill_tombstone_ratio` | Share of tombstones in scanned data | Above 0.3 |
| `quill_replication_lag_entries` | WAL entries a follower is behind | Above 100 000 for 5 minutes |
| `quill_disk_free_bytes` | Free space on the data volume | Below twice the dataset size |
| `quill_corrupt_blocks_total` | Checksum failures since start | Any increase |

## Slow Writes

When write latency rises, check the compaction backlog first. If `quill_compaction_pending_bytes` keeps growing, compaction cannot keep up with the write rate: add compaction threads, move write-heavy keyspaces to tiered compaction, or reduce the write rate. If the backlog is stable, check the disk with `iostat -x 5` for saturation.

## Running Out of Disk Space

Compaction needs free space to write new segments before deleting old ones. When free space falls below the size of the largest compaction, Quillstore stops compacting and logs `compaction paused: disk full`. Free space by lowering retention on large keyspaces, deleting old backups from the same volume, or moving blob files to another disk with `quill move-blobs`.
