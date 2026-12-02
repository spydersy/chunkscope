"""Size counters.

Any ``callable(str) -> int`` works. These helpers wrap the common tokenizers
so the report counts sizes the way the developer's embedding model does.
The tokenizer libraries are optional and only imported when asked for.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Counter = Callable[[str], int]


def characters(text: str) -> int:
    return len(text)


def words(text: str) -> int:
    return len(text.split())


def tiktoken_counter(encoding: str = "cl100k_base") -> Counter:
    """Count tokens with an OpenAI-style tiktoken encoding (``pip install chunkscope[tiktoken]``)."""
    try:
        import tiktoken
    except ImportError as error:
        raise ImportError("tiktoken is not installed: pip install 'chunkscope[tiktoken]'") from error
    try:
        encoder = tiktoken.get_encoding(encoding)
    except ValueError:
        encoder = tiktoken.encoding_for_model(encoding)
    return lambda text: len(encoder.encode(text, disallowed_special=()))


def huggingface_counter(name: str, add_special_tokens: bool = False) -> Counter:
    """Count tokens with a Hugging Face tokenizer (``pip install chunkscope[hf]``).

    Uses the ``tokenizers`` library, or ``transformers`` if that is what is installed.
    The tokenizer files are loaded from the local Hugging Face cache, or downloaded
    the first time.
    """
    try:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_pretrained(name)
        return lambda text: len(tokenizer.encode(text, add_special_tokens=add_special_tokens).ids)
    except ImportError:
        pass
    try:
        from transformers import AutoTokenizer
    except ImportError as error:
        raise ImportError("Install 'tokenizers' or 'transformers': pip install 'chunkscope[hf]'") from error
    auto = AutoTokenizer.from_pretrained(name)
    return lambda text: len(auto.encode(text, add_special_tokens=add_special_tokens))


def as_counter(obj: Any) -> Counter:
    """Accept a counting function or a tokenizer object and return a counting function.

    Supported: ``callable(str) -> int``; tiktoken encodings; Hugging Face
    ``tokenizers.Tokenizer`` and ``transformers`` tokenizers; objects with a
    ``tokenizer`` attribute such as a sentence-transformers model.
    """
    if obj is None:
        return characters
    if hasattr(obj, "tokenizer") and hasattr(obj.tokenizer, "encode"):
        obj = obj.tokenizer
    if hasattr(obj, "encode") and not _is_plain_function(obj):
        encode = obj.encode

        def count(text: str) -> int:
            encoded = encode(text)
            ids = getattr(encoded, "ids", encoded)
            return len(ids)

        return count
    if callable(obj):

        def count_with(text: str) -> int:
            value = obj(text)
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"token_counter must return an int, got {type(value).__name__}")
            return value

        return count_with
    raise TypeError("token_counter must be a callable(str) -> int or a tokenizer with an encode() method")


def _is_plain_function(obj: Any) -> bool:
    return callable(obj) and not hasattr(obj, "decode")


def from_spec(spec: str) -> tuple[Counter, str]:
    """Build a counter from a CLI spec: ``chars``, ``words``, ``tiktoken:<encoding>``, ``hf:<model>``."""
    kind, _, value = spec.partition(":")
    if kind in ("chars", "characters"):
        return characters, "chars"
    if kind == "words":
        return words, "words"
    if kind == "tiktoken":
        return tiktoken_counter(value or "cl100k_base"), "tokens"
    if kind in ("hf", "huggingface"):
        if not value:
            raise ValueError("Use hf:<model name>, for example hf:BAAI/bge-small-en-v1.5")
        return huggingface_counter(value), "tokens"
    raise ValueError(f"Unknown tokenizer {spec!r}; use chars, words, tiktoken:<encoding> or hf:<model>")
