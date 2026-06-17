import pytest
import fitz
from pathlib import Path
from mcp_arxiv_analyzer.pdf_parser import parse_pdf_to_sections, get_paper_outline, get_section_by_name

@pytest.fixture
def sample_pdf_path(tmp_path):
    """Create a basic PDF with headings using PyMuPDF for testing parser logic."""
    pdf_file = tmp_path / "sample_paper.pdf"
    
    doc = fitz.open()
    
    # Page 1: Abstract and Introduction
    page1 = doc.new_page()
    page1.insert_text((50, 50), "A Sample Research Paper Title", fontsize=16)
    page1.insert_text((50, 80), "Author Name", fontsize=11)
    
    page1.insert_text((50, 120), "Abstract", fontsize=12)
    page1.insert_text((50, 140), "This paper explores the design of new model architectures.", fontsize=10)
    
    page1.insert_text((50, 200), "1. Introduction", fontsize=12)
    page1.insert_text((50, 220), "Introduction text goes here. We propose some novel ideas.", fontsize=10)
    
    # Page 2: Methods and Conclusion
    page2 = doc.new_page()
    page2.insert_text((50, 50), "2. Methodology", fontsize=12)
    page2.insert_text((50, 70), "We implement an MCP server. The details are described below.", fontsize=10)
    
    page2.insert_text((50, 150), "Conclusion", fontsize=12)
    page2.insert_text((50, 170), "This concludes our study of research paper analyzer servers.", fontsize=10)
    
    page2.insert_text((50, 250), "References", fontsize=12)
    page2.insert_text((50, 270), "[1] A. Scholar, 'Writing code is fun', 2026.", fontsize=10)
    
    doc.save(pdf_file)
    doc.close()
    
    return pdf_file

def test_parse_pdf_to_sections(sample_pdf_path):
    """Test that sections are correctly segmented by heading names."""
    sections = parse_pdf_to_sections(sample_pdf_path)
    
    assert len(sections) > 0
    
    outline = get_paper_outline(sections)
    
    # Ensure headings were identified
    assert any("Abstract" in o for o in outline)
    assert any("Introduction" in o for o in outline)
    assert any("Methodology" in o for o in outline)
    assert any("Conclusion" in o for o in outline)
    assert any("References" in o for o in outline)
    
    # Test retrieving section by name
    abstract_text = get_section_by_name(sections, "Abstract")
    assert abstract_text is not None
    assert "design of new model architectures" in abstract_text
    
    intro_text = get_section_by_name(sections, "1. Introduction")
    assert intro_text is not None
    assert "Introduction text goes here" in intro_text
    
    methodology_text = get_section_by_name(sections, "methodology")
    assert methodology_text is not None
    assert "We implement an MCP server" in methodology_text
    
    # Check fuzzy matching
    conclusion_text = get_section_by_name(sections, "concl")
    assert conclusion_text is not None
    assert "This concludes our study" in conclusion_text
    
    # Non-existent section
    assert get_section_by_name(sections, "Discussion") is None
