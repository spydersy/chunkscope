# Release Notes

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## 2.4.0

- Tiered compaction now runs on a separate thread pool, so it no longer delays leveled compaction in other keyspaces.
- New `quill move-blobs` command moves blob files to another volume without downtime.
- Fixed a rare case where a cursor could skip keys written during a scan.

## 2.3.0

- Added the `bounded` consistency level.
- `quill backup` is incremental by default.
- The HTTP API returns `X-Quill-Sequence` on every response.

## 2.2.0

- Added bearer-token authentication to the HTTP API.
- Bloom filters use 10 bits per key by default, down from 12, saving memory with little effect on reads.
