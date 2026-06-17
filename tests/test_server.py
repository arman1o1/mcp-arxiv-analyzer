import pytest
import mcp.types as types
from unittest.mock import patch, MagicMock
from mcp_arxiv_analyzer.server import (
    handle_list_tools,
    handle_call_tool,
    handle_list_prompts,
    handle_get_prompt,
    handle_list_resources,
    handle_read_resource,
)

@pytest.mark.asyncio
async def test_list_tools():
    """Verify tool listing returns the correct schemas."""
    tools = await handle_list_tools()
    
    assert len(tools) == 6
    tool_names = [t.name for t in tools]
    assert "search_arxiv" in tool_names
    assert "download_paper" in tool_names
    assert "get_paper_sections" in tool_names
    assert "get_section_text" in tool_names
    assert "get_paper_context" in tool_names
    assert "extract_key_findings" in tool_names

@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.search_arxiv")
async def test_call_tool_search(mock_search):
    """Test the search_arxiv tool call."""
    mock_search.return_value = [
        {
            "id": "1234.5678",
            "title": "Test Paper",
            "authors": ["A. Author"],
            "summary": "This is a summary.",
            "published": "2026-06-17T00:00:00",
            "primary_category": "cs.LG",
            "pdf_url": "https://arxiv.org/pdf/1234.5678"
        }
    ]
    
    response = await handle_call_tool("search_arxiv", {"query": "test query"})
    
    assert len(response) == 1
    assert isinstance(response[0], types.TextContent)
    assert "Test Paper" in response[0].text
    assert "1234.5678" in response[0].text
    mock_search.assert_called_once_with("test query", max_results=5)

@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.download_paper_pdf")
@patch("mcp_arxiv_analyzer.server.parse_pdf_to_sections")
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_call_tool_download(mock_cache_cls, mock_parse, mock_download):
    """Test the download_paper tool call."""
    mock_cache = MagicMock()
    mock_cache.get_parsed_sections.return_value = None  # Cache miss
    mock_cache_cls.return_value = mock_cache
    
    mock_download.return_value = "mock_path.pdf"
    mock_parse.return_value = [
        {"title": "Abstract", "text": "Paper abstract"},
        {"title": "Introduction", "text": "Paper introduction"}
    ]
    
    response = await handle_call_tool("download_paper", {"arxiv_id": "1234.5678"})
    
    assert len(response) == 1
    assert "Successfully downloaded and parsed" in response[0].text
    assert "Abstract" in response[0].text
    assert "Introduction" in response[0].text
    
    mock_download.assert_called_once()
    mock_parse.assert_called_once()
    mock_cache.save_parsed_sections.assert_called_once()

@pytest.mark.asyncio
async def test_list_prompts():
    """Verify prompt listing returns the correct templates."""
    prompts = await handle_list_prompts()
    
    assert len(prompts) == 1
    assert prompts[0].name == "analyze_paper"

@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_get_prompt(mock_cache_cls):
    """Test resolving the analyze_paper prompt."""
    mock_cache = MagicMock()
    mock_cache.get_parsed_sections.return_value = {
        "arxiv_id": "1234.5678",
        "sections": [
            {"title": "Abstract", "text": "Abstract text"},
            {"title": "1. Introduction", "text": "Intro text"}
        ]
    }
    mock_cache_cls.return_value = mock_cache
    
    prompt_result = await handle_get_prompt("analyze_paper", {"arxiv_id": "1234.5678", "focus": "methods"})
    
    assert prompt_result.description == "Analysis checklist for arXiv paper 1234.5678"
    assert len(prompt_result.messages) == 1
    assert "methods" in prompt_result.messages[0].content.text
    assert "1. Introduction" in prompt_result.messages[0].content.text


@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_list_resources(mock_cache_cls):
    """Test listing cached resources."""
    mock_cache = MagicMock()
    mock_cache.parsed_dir.exists.return_value = True
    
    # Mock glob results using a side effect to handle different glob patterns
    def glob_side_effect(pattern):
        if pattern == "*.json":
            mock_path = MagicMock()
            mock_path.stem = "hep-ph_0211022"
            return [mock_path]
        elif pattern == "*_summary.md":
            mock_path = MagicMock()
            mock_path.stem = "hep-ph_0211022_summary"
            return [mock_path]
        return []
    mock_cache.parsed_dir.glob.side_effect = glob_side_effect
    
    mock_cache_cls.return_value = mock_cache
    
    resources = await handle_list_resources()
    
    assert len(resources) == 2
    uris = [str(r.uri) for r in resources]
    assert "arxiv://paper/hep-ph/0211022/text" in uris
    assert "arxiv://paper/hep-ph/0211022/summary" in uris


@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_read_resource_success(mock_cache_cls):
    """Test reading cached resources successfully, including IDs with slashes."""
    mock_cache = MagicMock()
    
    # 1. Test text resource with slash
    mock_cache.get_parsed_sections.return_value = {
        "arxiv_id": "hep-ph/0211022",
        "sections": [{"title": "Abstract", "text": "Paper abstract text"}]
    }
    # 2. Test summary resource with slash
    mock_cache.get_summary.return_value = "Paper summary text"
    
    mock_cache_cls.return_value = mock_cache
    
    contents_text = await handle_read_resource("arxiv://paper/hep-ph/0211022/text")
    assert len(contents_text) == 1
    assert "Paper abstract text" in contents_text[0].text
    mock_cache.get_parsed_sections.assert_called_with("hep-ph/0211022")

    contents_summary = await handle_read_resource("arxiv://paper/hep-ph/0211022/summary")
    assert len(contents_summary) == 1
    assert "Paper summary text" in contents_summary[0].text
    mock_cache.get_summary.assert_called_with("hep-ph/0211022")


@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_call_tool_get_paper_context(mock_cache_cls):
    """Test the get_paper_context tool call."""
    mock_cache = MagicMock()
    mock_cache.get_parsed_sections.return_value = {
        "arxiv_id": "1234.5678",
        "sections": [
            {"title": "Abstract", "text": "This is abstract text."},
            {"title": "Introduction", "text": "This is intro text."},
            {"title": "Conclusion", "text": "This is conclusion text."},
            {"title": "Methodology", "text": "This is methodology text."}
        ]
    }
    mock_cache_cls.return_value = mock_cache
    
    # 1. Without focus area
    response = await handle_call_tool("get_paper_context", {"arxiv_id": "1234.5678"})
    assert len(response) == 1
    text = response[0].text
    assert "Abstract" in text
    assert "Introduction" in text
    assert "Conclusion" in text
    assert "Section: Methodology" not in text  # Not in primary list of key sections, and no focus area
    
    # 2. With focus area matching Methodology
    response = await handle_call_tool("get_paper_context", {"arxiv_id": "1234.5678", "focus_area": "Methodology"})
    assert len(response) == 1
    text_focus = response[0].text
    assert "Abstract" in text_focus
    assert "Methodology" in text_focus  # Included because it matches focus terms


@pytest.mark.asyncio
@patch("mcp_arxiv_analyzer.llm.generate_summary")
@patch("mcp_arxiv_analyzer.server.ArxivCache")
async def test_call_tool_extract_key_findings(mock_cache_cls, mock_gen_summary):
    """Test the extract_key_findings tool call."""
    mock_cache = MagicMock()
    mock_cache.get_summary.return_value = None  # Cache miss
    mock_cache.get_parsed_sections.return_value = {
        "arxiv_id": "1234.5678",
        "sections": [
            {"title": "Abstract", "text": "Abstract text"},
            {"title": "Introduction", "text": "Intro text"}
        ]
    }
    mock_cache_cls.return_value = mock_cache
    
    mock_gen_summary.return_value = "Mocked LLM Summary"
    
    from mcp.server.lowlevel.server import request_ctx
    mock_session = MagicMock()
    mock_ctx = MagicMock()
    mock_ctx.session = mock_session
    token = request_ctx.set(mock_ctx)
    try:
        response = await handle_call_tool("extract_key_findings", {"arxiv_id": "1234.5678", "focus_area": "results"})
    finally:
        request_ctx.reset(token)
    
    assert len(response) == 1
    assert response[0].text == "Mocked LLM Summary"
    mock_cache.save_summary.assert_called_once_with("1234.5678", "Mocked LLM Summary", focus_area="results")
    assert mock_gen_summary.call_args[1]["session"] == mock_session


@pytest.mark.asyncio
async def test_generate_summary_sampling():
    """Test that generate_summary correctly requests sampling from the client session."""
    from mcp_arxiv_analyzer.llm import generate_summary
    from mcp.types import CreateMessageResult, TextContent
    from unittest.mock import AsyncMock
    
    mock_session = MagicMock()
    mock_result = MagicMock(spec=CreateMessageResult)
    mock_content = MagicMock(spec=TextContent)
    mock_content.text = "Generated summary text"
    mock_result.content = mock_content
    
    mock_session.create_message = AsyncMock(return_value=mock_result)
    
    summary = await generate_summary("Paper text content", focus_area="Methodology", session=mock_session)
    assert summary == "Generated summary text"
    mock_session.create_message.assert_called_once()
