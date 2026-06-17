import os
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Any

class ArxivCache:
    def __init__(self, cache_dir: Optional[Path] = None):
        if cache_dir is None:
            # Default to user home directory, fallback to local directory if permissions fail
            try:
                self.cache_dir = Path.home() / ".cache" / "mcp-arxiv-analyzer"
                self.cache_dir.mkdir(parents=True, exist_ok=True)
            except Exception:
                import tempfile
                self.cache_dir = Path(tempfile.gettempdir()) / "mcp-arxiv-analyzer"
        else:
            self.cache_dir = Path(cache_dir)

        self.pdf_dir = self.cache_dir / "pdf"
        self.parsed_dir = self.cache_dir / "parsed"

        # Ensure directories exist
        for d in [self.pdf_dir, self.parsed_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def _sanitize_id(self, arxiv_id: str) -> str:
        # Validate format to prevent path traversal / directory escape
        if not re.match(r'^[a-zA-Z0-9.\-/]+$', arxiv_id) or ".." in arxiv_id:
            raise ValueError(f"Invalid arXiv ID format: {arxiv_id}")
            
        # arXiv IDs can contain slashes (e.g. hep-ph/0211022), sanitize for filenames
        # We keep the version suffix to avoid cache collisions between versions.
        return arxiv_id.replace("/", "_")

    def get_pdf_path(self, arxiv_id: str) -> Path:
        sanitized = self._sanitize_id(arxiv_id)
        return self.pdf_dir / f"{sanitized}.pdf"

    def has_pdf(self, arxiv_id: str) -> bool:
        return self.get_pdf_path(arxiv_id).exists()

    def save_parsed_sections(self, arxiv_id: str, data: Dict[str, Any]) -> None:
        sanitized = self._sanitize_id(arxiv_id)
        filepath = self.parsed_dir / f"{sanitized}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_parsed_sections(self, arxiv_id: str) -> Optional[Dict[str, Any]]:
        sanitized = self._sanitize_id(arxiv_id)
        filepath = self.parsed_dir / f"{sanitized}.json"
        if not filepath.exists():
            return None
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def save_summary(self, arxiv_id: str, summary: str, focus_area: Optional[str] = None) -> None:
        sanitized = self._sanitize_id(arxiv_id)
        suffix = f"_{focus_area.replace(' ', '_')}" if focus_area else ""
        filepath = self.parsed_dir / f"{sanitized}_summary{suffix}.md"
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(summary)

    def get_summary(self, arxiv_id: str, focus_area: Optional[str] = None) -> Optional[str]:
        sanitized = self._sanitize_id(arxiv_id)
        suffix = f"_{focus_area.replace(' ', '_')}" if focus_area else ""
        filepath = self.parsed_dir / f"{sanitized}_summary{suffix}.md"
        if not filepath.exists():
            return None
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return None
