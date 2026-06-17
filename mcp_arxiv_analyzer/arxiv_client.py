import arxiv
import httpx
import logging
from pathlib import Path
from typing import List, Dict, Any
from mcp_arxiv_analyzer.cache import ArxivCache

logger = logging.getLogger("mcp-arxiv-analyzer")

def search_arxiv(query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """Search arXiv and return metadata for matching papers."""
    try:
        client = arxiv.Client()
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance
        )
        
        results = []
        for r in client.results(search):
            # Parse out the base ID (without the version number at the end, or keep it)
            # entry_id is usually like 'http://arxiv.org/abs/2305.10601v1'
            arxiv_id = r.entry_id.split("/abs/")[-1]
            
            results.append({
                "id": arxiv_id,
                "title": r.title.replace("\n", " ").strip(),
                "authors": [a.name for a in r.authors],
                "summary": r.summary.replace("\n", " ").strip(),
                "published": r.published.isoformat(),
                "updated": r.updated.isoformat(),
                "pdf_url": r.pdf_url,
                "primary_category": r.primary_category,
                "categories": r.categories
            })
        return results
    except Exception as e:
        logger.error(f"Error searching arXiv with query '{query}': {e}")
        raise e

def download_paper_pdf(arxiv_id: str, cache: ArxivCache) -> Path:
    """Download the PDF for a given arXiv ID if it's not already cached."""
    dest_path = cache.get_pdf_path(arxiv_id)
    if dest_path.exists():
        logger.info(f"PDF for {arxiv_id} already cached at {dest_path}")
        return dest_path
        
    # Standardize ID and construct PDF URL
    # Sanitized ID might contain underscores instead of slashes, but the download URL needs the original ID
    # e.g., if arXiv ID is hep-ph/0211022, URL is https://arxiv.org/pdf/hep-ph/0211022.pdf
    pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
    
    logger.info(f"Downloading PDF from {pdf_url} to {dest_path}")
    
    try:
        # Stream download using httpx
        headers = {
            "User-Agent": "mcp-arxiv-analyzer/0.1.0 (https://github.com/user/repo)"
        }
        with httpx.Client(follow_redirects=True, timeout=30.0, headers=headers) as client:
            with client.stream("GET", pdf_url) as response:
                response.raise_for_status()
                
                # Write to a temporary file first, then replace to ensure atomic writes
                temp_path = dest_path.with_suffix(".tmp")
                with open(temp_path, "wb") as f:
                    for chunk in response.iter_bytes(chunk_size=8192):
                        f.write(chunk)
                temp_path.replace(dest_path)
            
        logger.info(f"Successfully downloaded PDF to {dest_path}")
        return dest_path
    except Exception as e:
        logger.error(f"Failed to download PDF for {arxiv_id}: {e}")
        # Clean up temp file if it exists
        temp_path = dest_path.with_suffix(".tmp")
        if temp_path.exists():
            temp_path.unlink()
        raise e
