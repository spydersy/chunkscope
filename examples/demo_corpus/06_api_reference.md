# HTTP API Reference

> Quillstore is a fictional product. This documentation was written to demonstrate chunkscope and describes no real software.

## Overview

The optional HTTP API lets other processes read and write a store. Enable it with `http_port`. All requests and responses use JSON, keys and values are base64-encoded, and every response carries the store's current sequence number in the `X-Quill-Sequence` header.

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/v2/keyspaces/{ks}/keys/{key}` | Read the latest version of a key |
| `PUT` | `/v2/keyspaces/{ks}/keys/{key}` | Write a value |
| `DELETE` | `/v2/keyspaces/{ks}/keys/{key}` | Delete a key |
| `POST` | `/v2/keyspaces/{ks}/scan` | Read a range of keys |
| `POST` | `/v2/transactions` | Apply several writes atomically |
| `GET` | `/v2/status` | Peer role, sequence number and lag |
| `GET` | `/v2/keyspaces` | List keyspaces and their settings |

## Reading a Key

```http
GET /v2/keyspaces/sessions/keys/dXNlcjo0Mg== HTTP/1.1
Accept: application/json
X-Quill-Consistency: leader
```

```json
{
  "key": "dXNlcjo0Mg==",
  "value": "eyJuYW1lIjogIkFkYSJ9",
  "sequence": 918273,
  "expires_at": "2026-12-02T10:00:00Z"
}
```

A missing key returns `404` with the error code `KeyNotFound`. The consistency header is optional and defaults to `leader`.

## Writing Several Keys Atomically

A transaction applies all of its operations or none of them. Operations are applied in order, and a `check` operation fails the whole transaction if a key does not have the expected sequence number, which is how you implement compare-and-set.

```json
{
  "operations": [
    {"op": "check", "keyspace": "config", "key": "ZmVhdHVyZXM=", "sequence": 41},
    {"op": "put", "keyspace": "config", "key": "ZmVhdHVyZXM=", "value": "eyJkYXJrIjogdHJ1ZX0="},
    {"op": "delete", "keyspace": "sessions", "key": "dXNlcjo0Mw=="}
  ]
}
```

## Error Codes

| Status | Code | Meaning | Retry? |
|---|---|---|---|
| `400` | `BadRequest` | The request body or a parameter is invalid | No |
| `404` | `KeyNotFound` | The key does not exist or has expired | No |
| `409` | `CheckFailed` | A `check` operation did not match | After re-reading |
| `413` | `BatchTooLarge` | The transaction exceeds `max_batch_bytes` | No; split it |
| `423` | `ReadOnly` | The group has lost quorum | Yes, with backoff |
| `500` | `CorruptBlock` | A checksum failed while reading | No; see the runbook |
| `503` | `NoLeader` | An election is in progress | Yes, after 1–3 s |
| `504` | `Timeout` | The request exceeded `read_timeout` | Yes |

## Pagination

Scans return at most `limit` keys (default 1000) and a `next` cursor when more keys remain. Pass the cursor back unchanged to continue. Cursors are tied to a snapshot and expire after five minutes; an expired cursor returns `400` with the code `CursorExpired`.

## Authentication

The HTTP API supports bearer tokens. Set `http_tokens_file` to a file with one token per line; requests without a valid `Authorization: Bearer` header receive `401`. Tokens are compared in constant time and never logged. For anything beyond a trusted network, put the API behind a TLS-terminating proxy.
