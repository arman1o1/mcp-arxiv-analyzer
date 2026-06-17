import pytest
from pathlib import Path
from mcp_arxiv_analyzer.cache import ArxivCache

def test_cache_initialization(tmp_path):
    """Test that the cache initializes and creates the expected directory structure."""
    cache = ArxivCache(cache_dir=tmp_path)
    
    assert cache.cache_dir == tmp_path
    assert cache.pdf_dir.exists()
    assert cache.parsed_dir.exists()

def test_pdf_path(tmp_path):
    """Test PDF path generation and sanitization."""
    cache = ArxivCache(cache_dir=tmp_path)
    
    # Standard ID (version suffix should be retained)
    path1 = cache.get_pdf_path("2305.10601v1")
    assert path1 == tmp_path / "pdf" / "2305.10601v1.pdf"
    
    # Sub-category ID (sanitization test)
    path2 = cache.get_pdf_path("hep-ph/0211022")
    assert path2 == tmp_path / "pdf" / "hep-ph_0211022.pdf"

    # Sub-category ID with version (version suffix should be retained)
    path3 = cache.get_pdf_path("hep-ph/0211022v3")
    assert path3 == tmp_path / "pdf" / "hep-ph_0211022v3.pdf"

def test_parsed_sections_cache(tmp_path):
    """Test saving and loading parsed sections to/from the cache."""
    cache = ArxivCache(cache_dir=tmp_path)
    arxiv_id = "test-paper-1"
    
    data = {
        "arxiv_id": arxiv_id,
        "sections": [
            {"title": "Abstract", "text": "This is the abstract."},
            {"title": "Introduction", "text": "This is the intro."}
        ]
    }
    
    # Check cache miss
    assert cache.get_parsed_sections(arxiv_id) is None
    
    # Save and check cache hit
    cache.save_parsed_sections(arxiv_id, data)
    cached_data = cache.get_parsed_sections(arxiv_id)
    
    assert cached_data is not None
    assert cached_data["arxiv_id"] == arxiv_id
    assert len(cached_data["sections"]) == 2
    assert cached_data["sections"][0]["title"] == "Abstract"
    assert cached_data["sections"][0]["text"] == "This is the abstract."


def test_cache_path_traversal_protection(tmp_path):
    """Test that path traversal attempts and invalid IDs raise ValueError."""
    cache = ArxivCache(cache_dir=tmp_path)
    
    # Path traversal payloads
    bad_ids = [
        "../exploit",
        "..\\exploit",
        "../../etc/passwd",
        "C:\\Windows\\System32",
        "invalid_id_with_spaces ",
        "id_with_special_chars$#",
    ]
    
    for bad_id in bad_ids:
        with pytest.raises(ValueError, match="Invalid arXiv ID format"):
            cache.get_pdf_path(bad_id)

def test_summary_cache(tmp_path):
    """Test saving and retrieving summaries from the cache."""
    cache = ArxivCache(cache_dir=tmp_path)
    arxiv_id = "2305.10601v1"
    summary_text = "This is the generated summary."
    
    # Check cache miss
    assert cache.get_summary(arxiv_id) is None
    
    # Save and check cache hit without focus area
    cache.save_summary(arxiv_id, summary_text)
    assert cache.get_summary(arxiv_id) == summary_text
    
    # Save and check cache hit with focus area
    focus_summary = "This is the focus area summary."
    cache.save_summary(arxiv_id, focus_summary, focus_area="Methodology")
    assert cache.get_summary(arxiv_id, focus_area="Methodology") == focus_summary
    # Ensure standard summary is still unchanged
    assert cache.get_summary(arxiv_id) == summary_text
