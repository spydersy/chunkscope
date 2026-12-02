from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def guide() -> str:
    return (FIXTURES / "guide.md").read_text(encoding="utf-8")


def fixed_size(text: str, size: int, overlap: int = 0) -> list[dict]:
    """A tiny fixed-size chunker with offsets, used across tests."""
    step = size - overlap
    return [{"text": text[i : i + size], "start": i, "end": min(i + size, len(text))} for i in range(0, len(text), step)]
