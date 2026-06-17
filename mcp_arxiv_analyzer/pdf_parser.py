import fitz  # PyMuPDF
import re
import logging
from typing import List, Dict, Any, Tuple, Optional
from pathlib import Path

logger = logging.getLogger("mcp-arxiv-analyzer")

# Regular expression to match standard academic paper section headings
# Handles cases like: "1. Introduction", "1.1 Background", "I. INTRODUCTION", "ABSTRACT", "References"
SECTION_HEADING_PATTERNS = [
    r"(?i)^abstract$",
    r"(?i)^(references|bibliography)$",
    r"(?i)^acknowledgments?$",
    r"(?i)^(introduction|methodology|results|discussion|conclusion|related work|experiments|evaluation|future work)$",
    r"^(?:[0-9]+(?:\.[0-9]+)*|[IVX]+)\.?\s+([A-Z][a-zA-Z0-9\s,\-\:\(\)]+)$", # e.g. "1. Introduction", "1.1 Background", "I. Introduction"
    r"^(INTRODUCTION|METHODOLOGY|RESULTS|DISCUSSION|CONCLUSION|REFERENCES|BIBLIOGRAPHY|ACKNOWLEDGEMENTS?|ABSTRACT|METHODS|EXPERIMENTS|RELATED WORK|EVALUATION|FUTURE WORK)$", # e.g. "INTRODUCTION", "METHODOLOGY" in all caps
]

def is_heading(line: str) -> Tuple[bool, str]:
    """Check if a line matches any heading patterns. Returns (is_heading, cleaned_title)."""
    line_clean = line.strip()
    if not line_clean or len(line_clean) > 80:
        return False, ""
        
    for pattern in SECTION_HEADING_PATTERNS:
        match = re.match(pattern, line_clean)
        if match:
            # Return True and the matched heading
            return True, line_clean
            
    return False, ""

def parse_pdf_to_sections(pdf_path: Path) -> List[Dict[str, Any]]:
    """
    Parse a PDF file, extract text layout-awarely, 
    and segment it into sections based on headings.
    """
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found at {pdf_path}")
        
    logger.info(f"Parsing PDF {pdf_path}")
    sections = []
    current_section_title = "Pre-Abstract"
    current_section_text = []
    
    with fitz.open(pdf_path) as doc:
        for page_num in range(len(doc)):
            page = doc[page_num]
            # sort=True sorts text blocks top-to-bottom, left-to-right (respects 2-column format)
            blocks = page.get_text("blocks", sort=True)
            
            for block in blocks:
                # block[4] is the text content of the block
                text = block[4].strip()
                if not text:
                    continue
                    
                # Split block into lines to look for headings
                lines = text.split("\n")
                
                for line in lines:
                    line_clean = line.strip()
                    if not line_clean:
                        continue
                        
                    is_head, head_title = is_heading(line_clean)
                    
                    # Check if this line is a heading and is distinct from the current section
                    # (Ignore headings inside the pre-abstract block if they are false positives,
                    # but "Abstract" is the start of the formal structure)
                    if is_head and head_title.lower() != current_section_title.lower():
                        # Save current section before starting a new one
                        if current_section_text:
                            sections.append({
                                "title": current_section_title,
                                "text": "\n".join(current_section_text).strip()
                            })
                        current_section_title = head_title
                        current_section_text = []
                    else:
                        current_section_text.append(line_clean)
                
                # Add a spacer between blocks
                current_section_text.append("")
                
        # Append the last section
        if current_section_text:
            sections.append({
                "title": current_section_title,
                "text": "\n".join(current_section_text).strip()
            })
    
    # Consolidate and clean up sections
    final_sections = []
    for s in sections:
        cleaned_text = re.sub(r'\n{3,}', '\n\n', s["text"]).strip()
        if not cleaned_text:
            continue
            
        # If we have duplicate sections, merge them
        if final_sections and final_sections[-1]["title"] == s["title"]:
            final_sections[-1]["text"] += "\n\n" + cleaned_text
        else:
            final_sections.append({
                "title": s["title"],
                "text": cleaned_text
            })
            
    logger.info(f"Extracted {len(final_sections)} sections from {pdf_path}")
    return final_sections

def get_paper_outline(sections: List[Dict[str, Any]]) -> List[str]:
    """Return list of section titles."""
    return [s["title"] for s in sections]

def get_section_by_name(sections: List[Dict[str, Any]], section_name: str) -> Optional[str]:
    """Retrieve text of a specific section by a case-insensitive fuzzy match."""
    target = section_name.lower().strip()
    
    # 1. Exact match
    for s in sections:
        if s["title"].lower().strip() == target:
            return s["text"]
            
    # 2. Substring/fuzzy match
    for s in sections:
        title_lower = s["title"].lower()
        if target in title_lower or title_lower in target:
            return s["text"]
            
    return None

def build_paper_context(sections: List[Dict[str, Any]], focus_area: Optional[str] = None) -> str:
    """Build a concise, token-efficient context from paper sections."""
    context_parts = []
    
    # Include the outline
    outline = [s["title"] for s in sections]
    context_parts.append("### Paper Outline\n" + "\n".join([f"- {title}" for title in outline]))
    context_parts.append("\n---\n")
    
    # Prioritize key sections
    key_sections = ["abstract", "introduction", "conclusion", "discussion"]
    
    for s in sections:
        title_lower = s["title"].lower()
        if any(ks in title_lower for ks in key_sections):
            context_parts.append(f"### Section: {s['title']}\n\n{s['text']}\n")
            context_parts.append("\n---\n")
            
    # Include focus area relevant sections if provided
    if focus_area:
        context_parts.append(f"### Specific Focus Area: {focus_area}\n")
        focus_lower = focus_area.lower()
        added_focus_section = False
        
        for s in sections:
            title_lower = s["title"].lower()
            # If the section title matches any terms in focus area or common technical sections
            if any(term in title_lower for term in ["experiment", "result", "method", "evaluation", "ablation", "implementation"]):
                # Avoid adding abstract/intro twice
                if not any(ks in title_lower for ks in key_sections):
                    context_parts.append(f"### Relevant Section for Focus ({s['title']}):\n\n{s['text']}\n")
                    context_parts.append("\n---\n")
                    added_focus_section = True
                    
        if not added_focus_section:
            context_parts.append("*(No specific matching technical/experiment sections found)*\n")
            
    return "\n".join(context_parts).strip()
