"""Build artifact checks for the statically served frontend."""

from __future__ import annotations

import gzip
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
pytestmark = pytest.mark.skipif(not DIST.is_dir(), reason="frontend/dist is not built")


class ModuleScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.sources: list[str] = []
        self.class_tokens: set[str] = set()

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        if tag == "script" and attributes.get("type") == "module" and attributes.get("src"):
            self.sources.append(attributes["src"])
        self.class_tokens.update(attributes.get("class", "").split())


def test_static_data_is_copied_into_dist():
    assert (DIST / "data" / "map.json").is_file()
    assert (DIST / "data" / "topics.json").is_file()
    assert (DIST / "demo" / "index.json").is_file()


def test_built_index_contains_no_starter_chip_class():
    parser = ModuleScripts()
    parser.feed((DIST / "index.html").read_text(encoding="utf-8"))
    assert "chip" not in parser.class_tokens
    assert not any("chip" in token for token in parser.class_tokens)


def test_entry_bundle_is_small_and_three_is_separate():
    parser = ModuleScripts()
    parser.feed((DIST / "index.html").read_text(encoding="utf-8"))
    assert parser.sources, "No module entry script was found in dist/index.html"

    entry_path = parser.sources[0].split("?", 1)[0].lstrip("/")
    entry = DIST / entry_path
    entry_bytes = entry.read_bytes()
    assert len(entry_bytes) < 100_000, f"entry bundle is {len(entry_bytes):,} bytes"

    entry_text = entry_bytes.decode("utf-8", errors="replace").lower()
    for three_marker in ("orbitcontrols", "webglrenderer", "shadermaterial"):
        assert three_marker not in entry_text, f"Three.js marker {three_marker!r} in entry bundle"

    three_chunks = list((DIST / "assets").glob("three-*.js"))
    assert three_chunks, "No separate Three.js chunk was emitted"
    assert any(
        marker in chunk.read_text(encoding="utf-8", errors="replace")
        for chunk in three_chunks
        for marker in ("WebGLRenderer", "OrbitControls", "ShaderMaterial")
    ), "Separate Three.js chunk does not appear to contain Three.js code"

    lazy_chunks = [p for p in (DIST / "assets").glob("*.js") if p != entry]
    total_lazy_gzip = sum(len(gzip.compress(p.read_bytes(), compresslevel=9)) for p in lazy_chunks)
    assert total_lazy_gzip < 260_000, f"lazy JS chunks total gzip={total_lazy_gzip:,} bytes (>= 260 KB)"
