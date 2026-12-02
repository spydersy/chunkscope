# Replication

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## How Replication Works

A replicated Quillstore group has one leader and one or more followers. Only the leader accepts writes. It appends each write to its WAL and ships the new WAL entries to every follower, which append them to their own WAL and apply them to their memtable. A write is acknowledged once a quorum of peers, including the leader, has stored it according to the durability level.

Followers can serve reads. Those reads may be slightly behind the leader; see the consistency levels below.

## Setting Up a Group

Every peer lists all peers, including itself, in the `peers` option. The order does not matter.

```toml
[store]
peers = ["10.0.0.11:7400", "10.0.0.12:7400", "10.0.0.13:7400"]
quorum = "majority"
election_timeout = "1500ms"
```

Start the peers in any order. When a majority can reach each other, they elect a leader, and the group starts accepting writes. A group of three tolerates one failed peer; a group of five tolerates two.

## Leader Election

Peers exchange heartbeats every `election_timeout / 5`. When a follower misses heartbeats for a full `election_timeout`, it becomes a candidate and asks the others for votes. A peer votes for a candidate only if the candidate's log is at least as complete as its own, which guarantees that a new leader never loses acknowledged writes.

During an election, writes fail with `NoLeader` and should be retried. Elections usually finish within two election timeouts.

## Consistency Levels

Reads accept a consistency level that trades freshness for latency.

| Level | Served by | Guarantee | Typical latency |
|---|---|---|---|
| `local` | Any peer | May return stale data | Lowest |
| `bounded` | Any peer | At most `max_lag` behind the leader | Low |
| `leader` | The leader | Sees all acknowledged writes | Medium |
| `linearizable` | The leader, after a quorum check | Sees all writes acknowledged before the read started | Highest |

Use `leader` by default. Use `local` for caches and dashboards that tolerate stale data, and `linearizable` only for reads that must observe a write made by another client a moment earlier.

## Failure Modes

The table below lists the failures a group handles automatically and those that need an operator.

| Failure | Detected by | Automatic response | Operator action |
|---|---|---|---|
| Follower crash | Missing heartbeat replies | Leader keeps serving with remaining quorum | Restart the follower; it catches up from the leader |
| Leader crash | Followers miss heartbeats | New leader elected | Restart the old leader; it rejoins as a follower |
| Network partition | Missing heartbeats on both sides | Minority side stops accepting writes | Fix the network; the minority catches up |
| Slow disk on a follower | Growing replication lag | Leader throttles shipping to that follower | Replace the disk or remove the peer |
| Disk failure | `CorruptBlock` or I/O errors | Peer stops and reports the failed path | Follow the node recovery runbook |
| Lost quorum | No leader can be elected | Group becomes read-only | Restore failed peers or force a new configuration |

## Changing Membership

Peers are added and removed one at a time with `quill peers add` and `quill peers remove`. Each change is itself replicated, so it only takes effect once a quorum has stored it. Never edit the `peers` option of a running group by hand: peers with different lists can elect two leaders.

## Replication Lag

The leader tracks how far behind each follower is, in WAL entries and in bytes. `quill status` shows the lag for each peer. A lag that keeps growing means the follower cannot keep up, usually because of a slow disk or a saturated network link. Short spikes during compaction are normal.
