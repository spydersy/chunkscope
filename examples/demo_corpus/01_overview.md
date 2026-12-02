# Quillstore Overview

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## What Quillstore Is

Quillstore is an embedded, persistent key-value store for services that need fast local reads and durable writes without running a separate database server. It links into your application as a library, stores data in a single directory, and can optionally replicate that directory to two or more peers.

Quillstore is designed for three workloads: session and cache data that must survive restarts, event logs that are written once and read in order, and configuration snapshots that change rarely but must be identical on every node.

## Core Concepts

### Keyspaces

A keyspace is a named collection of keys with its own settings. Each keyspace chooses a compaction strategy, a compression codec and a retention policy. Keys are byte strings of up to 4 KiB; values can be up to 64 MiB, although values above 1 MiB are stored out of line in blob files.

### Records and Versions

Every write creates a new version of a record. A version carries a 64-bit sequence number assigned by the writer, a timestamp, and an optional time-to-live. Readers see the latest version unless they open a snapshot, which pins the sequence number at the moment it was created.

### The Write-Ahead Log

Before a write is acknowledged, it is appended to the write-ahead log (WAL) and, depending on the durability level, flushed to disk. The WAL is the only structure that must be written synchronously; everything else is rebuilt from it after a crash.

### Segments

Data on disk lives in immutable segment files. A segment holds sorted keys, a sparse index and a Bloom filter. Segments are merged in the background by compaction, which discards overwritten and expired versions.

## Architecture at a Glance

A Quillstore node has four layers. The table below lists them from the application down to the disk.

| Layer | Responsibility | Main settings |
|---|---|---|
| API | Get, put, delete, scan, transactions | `max_batch_bytes`, `read_timeout` |
| Memtable | In-memory sorted buffer for recent writes | `memtable_size`, `memtable_count` |
| Storage engine | WAL, segments, compaction, blob files | `durability`, `compaction`, `codec` |
| Replication | Log shipping to peers, leader election | `peers`, `quorum`, `election_timeout` |

Each layer can be tuned independently, but the defaults are chosen to work well together for small and medium datasets of up to a few hundred gigabytes per node.

## When Not to Use Quillstore

Quillstore is not a relational database. It has no query planner, no joins and no secondary indexes beyond what you build yourself with additional keyspaces. It is also not designed for datasets that do not fit on one machine: replication copies the whole dataset to every peer instead of sharding it.

If you need ad-hoc queries across many fields, or a dataset that grows beyond a single node's disk, use a dedicated database server instead.

## Glossary

| Term | Meaning |
|---|---|
| Blob file | A file holding large values outside the segments |
| Compaction | Background merging of segments to reclaim space |
| Durability level | How far a write must travel before it is acknowledged |
| Leader | The peer that accepts writes in a replicated group |
| Memtable | The in-memory buffer of recent writes |
| Quorum | The number of peers that must confirm a replicated write |
| Segment | An immutable sorted file of keys and values |
| Snapshot | A consistent read view pinned to one sequence number |
| Tombstone | A marker that records the deletion of a key |
| WAL | Write-ahead log, the append-only record of every write |
