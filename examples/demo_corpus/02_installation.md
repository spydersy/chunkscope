# Installation and Configuration

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## Requirements

Quillstore runs on 64-bit Linux and macOS. It needs a filesystem that supports `fsync` on directories, which rules out some network filesystems. For production, use a local SSD and reserve at least twice the size of your dataset, because compaction temporarily needs room for both the old and the new segments.

## Installing the Library

The library is published for Python, Go and Rust. Pick the package for your language:

```bash
pip install quillstore            # Python 3.10 or newer
go get example.org/quillstore/v2  # Go 1.22 or newer
cargo add quillstore              # Rust 2021 edition
```

The command-line tool, `quill`, is installed with the Python package. It is used for inspection, backups and recovery and never needs to run while your application is running.

## Opening a Store

A store is opened on a directory. If the directory is empty, Quillstore creates the files it needs.

```python
import quillstore

store = quillstore.open(
    "/var/lib/myapp/store",
    durability="fsync",
    memtable_size="64MiB",
)

with store.transaction() as tx:
    tx.put(b"user:42", b'{"name": "Ada"}')
    tx.put(b"user:43", b'{"name": "Grace"}')

print(store.get(b"user:42"))
store.close()
```

Always close the store before the process exits. Closing flushes the memtable and writes a clean-shutdown marker, which makes the next start faster because the WAL does not need to be replayed.

## Configuration File

Instead of passing options in code, you can keep them in a `quillstore.toml` file next to the data directory. Options passed in code override the file.

```toml
[store]
durability = "fsync"
memtable_size = "64MiB"
memtable_count = 2

[keyspace.sessions]
compaction = "tiered"
codec = "lz4"
ttl = "24h"

[keyspace.events]
compaction = "leveled"
codec = "zstd"
retention = "30d"
```

## Configuration Reference

The table below lists every store-level option, its default and when to change it.

| Option | Default | Description |
|---|---|---|
| `durability` | `fsync` | `none`, `flush` or `fsync`; see the storage engine guide |
| `memtable_size` | `32MiB` | Size at which a memtable is frozen and written to a segment |
| `memtable_count` | `2` | Number of memtables kept in memory, including frozen ones |
| `max_batch_bytes` | `4MiB` | Largest batch a single transaction may write |
| `read_timeout` | `2s` | Time a read waits for a lock before failing |
| `compaction_threads` | `2` | Background threads used for compaction |
| `blob_threshold` | `1MiB` | Values above this size are stored in blob files |
| `codec` | `lz4` | Default compression: `none`, `lz4` or `zstd` |
| `bloom_bits_per_key` | `10` | Bloom filter size; higher means fewer false positives |
| `cache_size` | `256MiB` | Block cache shared by all keyspaces |
| `max_open_files` | `1000` | Segment files kept open at the same time |
| `checksum` | `crc32c` | Checksum used for WAL entries and segment blocks |
| `peers` | empty | Addresses of replication peers |
| `quorum` | `majority` | Peers that must confirm a replicated write |
| `election_timeout` | `1500ms` | Time without a heartbeat before peers elect a new leader |

Most applications only change `durability`, `memtable_size` and `cache_size`. The others exist for unusual workloads and are safe to leave at their defaults.

## Environment Variables

Two environment variables are read at startup. `QUILL_LOG` sets the log level (`error`, `warn`, `info` or `debug`), and `QUILL_CONFIG` points to a configuration file in a different location. Environment variables never override options passed in code.

## Upgrading

Quillstore reads data written by the previous two minor versions. To upgrade across more versions, upgrade one step at a time and open the store once at each step, which converts the segment format. Never downgrade a store that has been opened by a newer version: older versions refuse to open it, to prevent silent data loss.
