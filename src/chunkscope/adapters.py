"""Turn chunks and source documents from any framework into the generic model.

Detection uses duck typing: chunkscope never imports LangChain, LlamaIndex,
Haystack, Chonkie, Docling or Unstructured, so it adds no dependency and does
not break when one of them is missing. Pass ``framework=`` to skip detection.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any

from .models import Chunk, SourceDocument

FRAMEWORKS = (
    "text",
    "dict",
    "langchain",
    "llamaindex",
    "haystack",
    "chonkie",
    "docling",
    "unstructured",
    "generic",
)

_TEXT_KEYS = ("text", "content", "page_content", "chunk", "body")
_START_KEYS = ("start", "start_index", "start_char_idx", "start_char", "split_idx_start", "char_start")
_END_KEYS = ("end", "end_index", "end_char_idx", "end_char", "split_idx_end", "char_end")
_DOC_KEYS = ("doc_id", "document_id", "source_id", "ref_doc_id", "doc", "document", "source", "file", "filename")


# ── Detection ─────────────────────────────────────────────────────────────────


def detect(obj: Any) -> str:
    """Return the name of the framework an object most likely comes from."""
    if isinstance(obj, str):
        return "text"
    if isinstance(obj, Mapping):
        return "dict"
    if hasattr(obj, "page_content") and hasattr(obj, "metadata"):
        return "langchain"
    if hasattr(obj, "start_char_idx") or (hasattr(obj, "get_content") and hasattr(obj, "node_id")):
        return "llamaindex"
    if hasattr(obj, "content") and hasattr(obj, "meta"):
        return "haystack"
    if hasattr(obj, "text") and hasattr(obj, "start_index") and hasattr(obj, "end_index"):
        return "chonkie"
    meta = getattr(obj, "meta", None)
    if hasattr(obj, "text") and meta is not None and (hasattr(meta, "doc_items") or hasattr(meta, "headings")):
        return "docling"
    metadata = getattr(obj, "metadata", None)
    if hasattr(obj, "text") and metadata is not None and hasattr(metadata, "to_dict"):
        return "unstructured"
    if hasattr(obj, "text"):
        return "generic"
    raise TypeError(
        f"chunkscope cannot read a chunk of type {type(obj).__name__!r}. "
        "Pass strings, dicts with a 'text' key, or objects from a supported framework "
        f"({', '.join(FRAMEWORKS)})."
    )


# ── Chunk adapters ────────────────────────────────────────────────────────────


def is_scored_pair(obj: Any) -> bool:
    """``(chunk, score)``, as returned by LangChain's similarity_search_with_score."""
    return (
        isinstance(obj, tuple)
        and len(obj) == 2
        and isinstance(obj[1], (int, float))
        and not isinstance(obj[1], bool)
        and not isinstance(obj[0], (int, float))
    )


def unwrap_score(obj: Any) -> tuple[Any, float | None]:
    """Separate a retrieval score from the chunk object that carries it."""
    if is_scored_pair(obj):
        return obj[0], float(obj[1])
    if not isinstance(obj, (str, Mapping)) and hasattr(obj, "node") and hasattr(obj, "score"):  # LlamaIndex NodeWithScore
        score = obj.score
        return obj.node, float(score) if score is not None else None
    return obj, None


def to_chunk(obj: Any, framework: str | None = None) -> tuple[Chunk, str]:
    """Convert one chunk object. Returns the chunk and the framework name used."""
    obj, score = unwrap_score(obj)
    chunk, name = _convert(obj, framework)
    if score is not None:
        chunk.score = score
    return chunk, name


def _convert(obj: Any, framework: str | None) -> tuple[Chunk, str]:
    name = framework or detect(obj)
    try:
        adapter = _CHUNK_ADAPTERS[name]
    except KeyError:
        raise ValueError(f"Unknown framework {name!r}; expected one of {', '.join(FRAMEWORKS)}") from None
    chunk = adapter(obj)
    if not isinstance(chunk.text, str):
        raise TypeError(f"Chunk text must be a string, got {type(chunk.text).__name__}")
    return chunk, name


def _from_text(obj: str) -> Chunk:
    return Chunk(text=obj)


def _from_dict(obj: Mapping[str, Any]) -> Chunk:
    text = _first(obj, _TEXT_KEYS)
    if text is None:
        raise ValueError(f"Chunk dict has no text; expected one of the keys {', '.join(_TEXT_KEYS)}")
    metadata = dict(obj.get("metadata") or obj.get("meta") or {})
    known = set(_TEXT_KEYS) | set(_START_KEYS) | set(_END_KEYS) | {"id", "parent_id", "metadata", "meta", "score"} | set(_DOC_KEYS)
    metadata.update({k: v for k, v in obj.items() if k not in known})
    doc = _first(obj, _DOC_KEYS)
    if doc is None:
        doc = _first(metadata, ("source", "file_name", "filename", "file_path"))
    return Chunk(
        text=text,
        start=_int_or_none(_first(obj, _START_KEYS)),
        end=_int_or_none(_first(obj, _END_KEYS)),
        id=_str_or_none(obj.get("id")),
        parent_id=_str_or_none(obj.get("parent_id")),
        doc_id=_str_or_none(doc),
        metadata=metadata,
        score=_float_or_none(obj.get("score")),
    )


def langchain_key(metadata: Mapping[str, Any]) -> str | None:
    """LangChain documents are identified by ``source`` (+ ``page`` for per-page loaders)."""
    source = metadata.get("source")
    if source is None:
        return None
    if metadata.get("page") is not None:
        return f"{source}#page={metadata['page']}"
    return str(source)


def _from_langchain(obj: Any) -> Chunk:
    metadata = dict(obj.metadata or {})
    start = _int_or_none(metadata.get("start_index"))
    return Chunk(
        text=obj.page_content,
        start=start,
        end=start + len(obj.page_content) if start is not None else None,
        id=_str_or_none(getattr(obj, "id", None)),
        doc_id=langchain_key(metadata),
        metadata=metadata,
    )


def _from_llamaindex(obj: Any) -> Chunk:
    text = obj.get_content() if hasattr(obj, "get_content") else obj.text
    parent = None
    relationships = getattr(obj, "relationships", None) or {}
    for relation, info in relationships.items():
        if "PARENT" in str(relation).upper():
            parent = getattr(info, "node_id", None)
    return Chunk(
        text=text if isinstance(text, str) else str(text),
        start=_int_or_none(getattr(obj, "start_char_idx", None)),
        end=_int_or_none(getattr(obj, "end_char_idx", None)),
        id=_str_or_none(getattr(obj, "node_id", None)),
        parent_id=_str_or_none(parent),
        doc_id=_str_or_none(_safe_attr(obj, "ref_doc_id")),
        metadata=dict(getattr(obj, "metadata", None) or {}),
    )


def _from_haystack(obj: Any) -> Chunk:
    meta = dict(obj.meta or {})
    start = _int_or_none(meta.get("split_idx_start"))
    text = obj.content or ""
    return Chunk(
        text=text,
        start=start,
        end=start + len(text) if start is not None else None,
        id=_str_or_none(getattr(obj, "id", None)),
        doc_id=_str_or_none(meta.get("source_id")),
        metadata=meta,
        score=_float_or_none(getattr(obj, "score", None)),
    )


def _from_chonkie(obj: Any) -> Chunk:
    extra = getattr(obj, "metadata", None)
    metadata: dict[str, Any] = dict(extra) if isinstance(extra, Mapping) else {}
    for name in ("token_count", "level", "sentences", "context"):
        value = getattr(obj, name, None)
        if value is not None and not callable(value):
            metadata[name] = len(value) if name == "sentences" and isinstance(value, list) else value
    return Chunk(
        text=obj.text,
        start=_int_or_none(obj.start_index),
        end=_int_or_none(obj.end_index),
        id=_str_or_none(getattr(obj, "id", None)),
        metadata=metadata,
    )


def _from_docling(obj: Any) -> Chunk:
    meta = obj.meta
    metadata: dict[str, Any] = {}
    headings = getattr(meta, "headings", None)
    if headings:
        metadata["headings"] = list(headings)
    pages: set[int] = set()
    for item in getattr(meta, "doc_items", None) or []:
        for prov in getattr(item, "prov", None) or []:
            page = getattr(prov, "page_no", None)
            if page is not None:
                pages.add(page)
    if pages:
        metadata["pages"] = sorted(pages)
    origin = getattr(meta, "origin", None)
    filename = getattr(origin, "filename", None) if origin is not None else None
    if filename:
        metadata["filename"] = filename
    return Chunk(text=obj.text, doc_id=_str_or_none(filename), metadata=metadata)


def _from_unstructured(obj: Any) -> Chunk:
    metadata = obj.metadata.to_dict() if hasattr(obj.metadata, "to_dict") else dict(obj.metadata)
    metadata.pop("orig_elements", None)  # large, serialized originals
    category = getattr(obj, "category", None)
    if category:
        metadata["category"] = category
    return Chunk(
        text=obj.text,
        id=_str_or_none(getattr(obj, "id", None)),
        doc_id=_str_or_none(metadata.get("filename") or metadata.get("file_directory")),
        metadata=metadata,
    )


def _from_generic(obj: Any) -> Chunk:
    metadata = getattr(obj, "metadata", None) or getattr(obj, "meta", None) or {}
    metadata = dict(metadata) if isinstance(metadata, Mapping) else {}
    return Chunk(
        text=obj.text,
        start=_int_or_none(_first_attr(obj, _START_KEYS)),
        end=_int_or_none(_first_attr(obj, _END_KEYS)),
        id=_str_or_none(getattr(obj, "id", None)),
        parent_id=_str_or_none(getattr(obj, "parent_id", None)),
        doc_id=_str_or_none(_first_attr(obj, _DOC_KEYS)),
        metadata=metadata,
        score=_float_or_none(getattr(obj, "score", None)),
    )


_CHUNK_ADAPTERS: dict[str, Callable[[Any], Chunk]] = {
    "text": _from_text,
    "dict": _from_dict,
    "langchain": _from_langchain,
    "llamaindex": _from_llamaindex,
    "haystack": _from_haystack,
    "chonkie": _from_chonkie,
    "docling": _from_docling,
    "unstructured": _from_unstructured,
    "generic": _from_generic,
}


# ── Source documents ──────────────────────────────────────────────────────────


def to_sources(sources: Any) -> list[SourceDocument]:
    """Normalize the ``sources`` argument.

    Accepts a mapping ``{id: text}``, or an iterable of strings, dicts
    (``{"id", "text", "title"}``) or framework documents (LangChain, LlamaIndex,
    Haystack), whose ids match the ``doc_id`` of the chunks split from them.
    """
    if isinstance(sources, str):
        return [SourceDocument(id="document", text=sources)]
    if isinstance(sources, Mapping):
        return [SourceDocument(id=str(key), text=_as_text(value, key)) for key, value in sources.items()]
    if not isinstance(sources, Iterable):
        raise TypeError("sources must be a string, a mapping {id: text} or a list of documents")

    documents = []
    for position, obj in enumerate(sources):
        documents.append(_to_source(obj, position))
    return documents


def _to_source(obj: Any, position: int) -> SourceDocument:
    fallback = f"document {position + 1}"
    if isinstance(obj, str):
        return SourceDocument(id=fallback, text=obj)
    if isinstance(obj, Mapping):
        text = _first(obj, _TEXT_KEYS)
        if text is None:
            raise ValueError(f"Source dict #{position} has no text; expected one of {', '.join(_TEXT_KEYS)}")
        doc = _first(obj, ("id", *_DOC_KEYS))
        return SourceDocument(id=str(doc) if doc is not None else fallback, text=text, title=_str_or_none(obj.get("title")))
    if hasattr(obj, "page_content"):  # LangChain Document
        key = langchain_key(obj.metadata or {})
        return SourceDocument(id=key or fallback, text=obj.page_content, title=key)
    if hasattr(obj, "get_content") and hasattr(obj, "node_id"):  # LlamaIndex Document
        title = (getattr(obj, "metadata", None) or {}).get("file_name")
        return SourceDocument(id=str(obj.node_id), text=obj.get_content(), title=title)
    if hasattr(obj, "content") and hasattr(obj, "meta"):  # Haystack Document
        title = (obj.meta or {}).get("file_path") or (obj.meta or {}).get("name")
        return SourceDocument(id=str(obj.id), text=obj.content or "", title=title)
    if hasattr(obj, "text"):
        doc = _first_attr(obj, ("id", *_DOC_KEYS))
        return SourceDocument(id=str(doc) if doc is not None else fallback, text=obj.text)
    raise TypeError(f"chunkscope cannot read a source document of type {type(obj).__name__!r}")


def _as_text(value: Any, key: Any) -> str:
    if isinstance(value, str):
        return value
    if hasattr(value, "page_content"):
        return value.page_content
    if hasattr(value, "get_content"):
        return value.get_content()
    if hasattr(value, "content"):
        return value.content or ""
    if hasattr(value, "text"):
        return value.text
    raise TypeError(f"Source {key!r} is not text (got {type(value).__name__})")


# ── Helpers ───────────────────────────────────────────────────────────────────


def _first(mapping: Mapping[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value is not None:
            return value
    return None


def _first_attr(obj: Any, names: Iterable[str]) -> Any:
    for name in names:
        value = _safe_attr(obj, name)
        if value is not None and not callable(value):
            return value
    return None


def _safe_attr(obj: Any, name: str) -> Any:
    try:
        return getattr(obj, name, None)
    except Exception:  # some frameworks compute attributes and may raise
        return None


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _str_or_none(value: Any) -> str | None:
    return None if value is None else str(value)
