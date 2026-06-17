import asyncio
import logging
import mcp.types as types
from mcp.server import Server, NotificationOptions
from mcp.server.stdio import stdio_server
from mcp.server.models import InitializationOptions

from mcp_arxiv_analyzer.cache import ArxivCache
from mcp_arxiv_analyzer.arxiv_client import search_arxiv, download_paper_pdf
from mcp_arxiv_analyzer.pdf_parser import parse_pdf_to_sections, get_paper_outline, get_section_by_name, build_paper_context



logger = logging.getLogger("mcp-arxiv-analyzer")
server = Server("mcp-arxiv-analyzer")

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    """List available tools for the arXiv Analyzer server."""
    return [
        types.Tool(
            name="search_arxiv",
            description="Search arXiv for research papers matching a query.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query (e.g. 'transformer self attention')"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of results to return (default 5)",
                        "default": 5
                    }
                },
                "required": ["query"]
            }
        ),
        types.Tool(
            name="download_paper",
            description="Download an arXiv paper by ID, parse its PDF into sections, and cache it.",
            inputSchema={
                "type": "object",
                "properties": {
                    "arxiv_id": {
                        "type": "string",
                        "description": "arXiv paper ID (e.g. '2305.10601v1' or '2305.10601')"
                    }
                },
                "required": ["arxiv_id"]
            }
        ),
        types.Tool(
            name="get_paper_sections",
            description="Get the section titles and outline of a cached paper.",
            inputSchema={
                "type": "object",
                "properties": {
                    "arxiv_id": {
                        "type": "string",
                        "description": "arXiv paper ID"
                    }
                },
                "required": ["arxiv_id"]
            }
        ),
        types.Tool(
            name="get_section_text",
            description="Retrieve the raw text content of a specific section of a paper.",
            inputSchema={
                "type": "object",
                "properties": {
                    "arxiv_id": {
                        "type": "string",
                        "description": "arXiv paper ID"
                    },
                    "section_name": {
                        "type": "string",
                        "description": "Name of the section (e.g. 'Abstract', 'Introduction', 'Methodology')"
                    }
                },
                "required": ["arxiv_id", "section_name"]
            }
        ),
        types.Tool(
            name="get_paper_context",
            description="Retrieve a token-efficient pre-assembled overview context of the paper (Abstract, Intro, Conclusion, Outline, and focus-related sections) for summarization.",
            inputSchema={
                "type": "object",
                "properties": {
                    "arxiv_id": {
                        "type": "string",
                        "description": "arXiv paper ID"
                    },
                    "focus_area": {
                        "type": ["string", "null"],
                        "description": "Optional topic/question to retrieve relevant technical sections for",
                        "default": None
                    }
                },
                "required": ["arxiv_id"]
            }
        ),
        types.Tool(
            name="extract_key_findings",
            description="Generate a structured summary of contributions, methods, experiments, and limitations using an LLM.",
            inputSchema={
                "type": "object",
                "properties": {
                    "arxiv_id": {
                        "type": "string",
                        "description": "arXiv paper ID"
                    },
                    "focus_area": {
                        "type": ["string", "null"],
                        "description": "Optional focus area for the key findings",
                        "default": None
                    }
                },
                "required": ["arxiv_id"]
            }
        )
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict | None) -> list[types.TextContent]:
    """Execute tool logic based on the tool name and arguments."""
    cache = ArxivCache()
    
    if not arguments:
        arguments = {}
        
    try:
        if name == "search_arxiv":
            query = arguments["query"]
            max_results = arguments.get("max_results", 5)
            results = await asyncio.to_thread(search_arxiv, query, max_results=max_results)
            
            # Format results as a readable markdown list
            if not results:
                return [types.TextContent(type="text", text="No papers found matching the query.")]
                
            md_lines = []
            for r in results:
                md_lines.append(f"### ID: `{r['id']}` - **{r['title']}**")
                md_lines.append(f"- **Authors**: {', '.join(r['authors'])}")
                md_lines.append(f"- **Published**: {r['published']} | **Category**: {r['primary_category']}")
                md_lines.append(f"- **PDF URL**: {r['pdf_url']}")
                md_lines.append(f"- **Summary**: {r['summary']}\n")
            return [types.TextContent(type="text", text="\n".join(md_lines))]
            
        elif name == "download_paper":
            arxiv_id = arguments["arxiv_id"]
            
            # 1. Download
            pdf_path = await asyncio.to_thread(download_paper_pdf, arxiv_id, cache)
            
            # 2. Parse (if not already parsed in cache)
            parsed_data = cache.get_parsed_sections(arxiv_id)
            if not parsed_data:
                sections = await asyncio.to_thread(parse_pdf_to_sections, pdf_path)
                parsed_data = {
                    "arxiv_id": arxiv_id,
                    "sections": sections
                }
                cache.save_parsed_sections(arxiv_id, parsed_data)
            else:
                sections = parsed_data["sections"]
                
            outline = get_paper_outline(sections)
            outline_str = "\n".join([f"- {title}" for title in outline])
            return [
                types.TextContent(
                    type="text", 
                    text=f"Successfully downloaded and parsed paper `{arxiv_id}`.\n\nOutline:\n{outline_str}"
                )
            ]
            
        elif name == "get_paper_sections":
            arxiv_id = arguments["arxiv_id"]
            parsed_data = cache.get_parsed_sections(arxiv_id)
            
            if not parsed_data:
                return [
                    types.TextContent(
                        type="text",
                        text=f"Paper `{arxiv_id}` is not currently cached. Please call `download_paper` first."
                    )
                ]
                
            outline = get_paper_outline(parsed_data["sections"])
            outline_str = "\n".join([f"- {title}" for title in outline])
            return [types.TextContent(type="text", text=f"Outline for `{arxiv_id}`:\n{outline_str}")]
            
        elif name == "get_section_text":
            arxiv_id = arguments["arxiv_id"]
            section_name = arguments["section_name"]
            
            parsed_data = cache.get_parsed_sections(arxiv_id)
            if not parsed_data:
                return [
                    types.TextContent(
                        type="text",
                        text=f"Paper `{arxiv_id}` is not currently cached. Please call `download_paper` first."
                    )
                ]
                
            text = get_section_by_name(parsed_data["sections"], section_name)
            if not text:
                available = ", ".join([f"'{s['title']}'" for s in parsed_data["sections"]])
                return [
                    types.TextContent(
                        type="text",
                        text=f"Section '{section_name}' not found. Available sections: {available}"
                    )
                ]
                
            return [types.TextContent(type="text", text=f"## {section_name}\n\n{text}")]
            
        elif name == "get_paper_context":
            arxiv_id = arguments["arxiv_id"]
            focus_area = arguments.get("focus_area")
            
            parsed_data = cache.get_parsed_sections(arxiv_id)
            if not parsed_data:
                # Proactively download/parse first if not cached
                try:
                    pdf_path = await asyncio.to_thread(download_paper_pdf, arxiv_id, cache)
                    sections = await asyncio.to_thread(parse_pdf_to_sections, pdf_path)
                    parsed_data = {
                        "arxiv_id": arxiv_id,
                        "sections": sections
                    }
                    cache.save_parsed_sections(arxiv_id, parsed_data)
                except Exception as e:
                    return [
                        types.TextContent(
                            type="text",
                            text=f"Paper `{arxiv_id}` is not cached and could not be downloaded/parsed: {e}"
                        )
                    ]
            
            context_text = build_paper_context(parsed_data["sections"], focus_area=focus_area)
            return [types.TextContent(type="text", text=context_text)]
            
        elif name == "extract_key_findings":
            arxiv_id = arguments["arxiv_id"]
            focus_area = arguments.get("focus_area")
            
            # Check cached summary first
            summary = cache.get_summary(arxiv_id, focus_area=focus_area)
            if summary:
                return [types.TextContent(type="text", text=summary)]
                
            parsed_data = cache.get_parsed_sections(arxiv_id)
            if not parsed_data:
                # Proactively download/parse first if not cached
                try:
                    pdf_path = await asyncio.to_thread(download_paper_pdf, arxiv_id, cache)
                    sections = await asyncio.to_thread(parse_pdf_to_sections, pdf_path)
                    parsed_data = {
                        "arxiv_id": arxiv_id,
                        "sections": sections
                    }
                    cache.save_parsed_sections(arxiv_id, parsed_data)
                except Exception as e:
                    return [
                        types.TextContent(
                            type="text",
                            text=f"Paper `{arxiv_id}` is not cached and could not be downloaded/parsed: {e}"
                        )
                    ]
            
            context_text = build_paper_context(parsed_data["sections"], focus_area=focus_area)
            ctx = server.request_context
            from mcp_arxiv_analyzer.llm import generate_summary
            summary = await generate_summary(context_text, focus_area=focus_area, session=ctx.session)
            
            if not summary.startswith("Error:"):
                cache.save_summary(arxiv_id, summary, focus_area=focus_area)
                
            return [types.TextContent(type="text", text=summary)]
            
        else:
            raise ValueError(f"Unknown tool: {name}")
            
    except Exception as e:
        logger.error(f"Error executing tool {name}: {e}")
        return [types.TextContent(type="text", text=f"Error executing tool {name}: {e}")]

@server.list_resources()
async def handle_list_resources() -> list[types.Resource]:
    """Expose cached papers as browseable resources."""
    resources = []
    cache = ArxivCache()
    
    # Expose text resources
    if cache.parsed_dir.exists():
        for path in cache.parsed_dir.glob("*.json"):
            arxiv_id = path.stem.replace("_", "/")
            resources.append(
                types.Resource(
                    uri=f"arxiv://paper/{arxiv_id}/text",
                    name=f"Full Text of Paper {arxiv_id}",
                    mimeType="text/plain",
                    description=f"Layout-extracted text of arXiv paper {arxiv_id}"
                )
            )
            
        # Expose summary resources
        for path in cache.parsed_dir.glob("*_summary.md"):
            stem = path.stem
            # Strip trailing '_summary'
            arxiv_id = stem[:-8].replace("_", "/")
            resources.append(
                types.Resource(
                    uri=f"arxiv://paper/{arxiv_id}/summary",
                    name=f"Key Findings Summary of Paper {arxiv_id}",
                    mimeType="text/plain",
                    description=f"LLM-generated key findings of arXiv paper {arxiv_id}"
                )
            )
            
    return resources

@server.read_resource()
async def handle_read_resource(uri: str) -> list[types.TextResourceContents]:
    """Read contents of a specific arXiv resource."""
    if not uri.startswith("arxiv://"):
        raise ValueError(f"Unsupported URI scheme: {uri}")
        
    parts = uri.replace("arxiv://", "").split("/")
    if len(parts) < 3 or parts[0] != "paper":
        raise ValueError(f"Unsupported URI format: {uri}")
        
    resource_type = parts[-1]  # "text" or "summary"
    arxiv_id = "/".join(parts[1:-1])
    
    cache = ArxivCache()
    
    if resource_type == "text":
        parsed_data = cache.get_parsed_sections(arxiv_id)
        if not parsed_data:
            raise ValueError(f"Paper `{arxiv_id}` is not cached. Please run download_paper first.")
            
        full_text = []
        for s in parsed_data["sections"]:
            full_text.append(f"## {s['title']}\n\n{s['text']}\n")
            
        return [
            types.TextResourceContents(
                uri=uri,
                mimeType="text/plain",
                text="\n".join(full_text)
            )
        ]
        
    elif resource_type == "summary":
        summary = cache.get_summary(arxiv_id)
        if not summary:
            raise ValueError(f"Summary for paper `{arxiv_id}` is not cached. Please run extract_key_findings first.")
            
        return [
            types.TextResourceContents(
                uri=uri,
                mimeType="text/plain",
                text=summary
            )
        ]
 
    else:
        raise ValueError(f"Unsupported resource type: {resource_type}")

@server.list_prompts()
async def handle_list_prompts() -> list[types.Prompt]:
    """List pre-built prompts."""
    return [
        types.Prompt(
            name="analyze_paper",
            description="Guide an agent through a deep-dive analysis of a cached arXiv paper.",
            arguments=[
                types.PromptArgument(
                    name="arxiv_id",
                    description="arXiv Paper ID (e.g. '2305.10601')",
                    required=True
                ),
                types.PromptArgument(
                    name="focus",
                    description="Optional focus area (e.g. 'ablation study', 'mathematical proofs')",
                    required=False
                )
            ]
        )
    ]

@server.get_prompt()
async def handle_get_prompt(name: str, arguments: dict | None) -> types.GetPromptResult:
    """Resolve and return prompt templates."""
    if name != "analyze_paper":
        raise ValueError(f"Unknown prompt: {name}")
        
    if not arguments or "arxiv_id" not in arguments:
        raise ValueError("Missing required argument 'arxiv_id'")
        
    arxiv_id = arguments["arxiv_id"]
    focus = arguments.get("focus")
    
    cache = ArxivCache()
    parsed_data = cache.get_parsed_sections(arxiv_id)
    
    outline_str = ""
    if parsed_data:
        outline = get_paper_outline(parsed_data["sections"])
        outline_str = "\n".join([f"- {title}" for title in outline])
        
    prompt_text = f"Reviewing paper `{arxiv_id}`.\n\n"
    if outline_str:
        prompt_text += f"The paper has the following outline:\n{outline_str}\n\n"
        
    if focus:
        prompt_text += f"Your objective is to perform a deep-dive evaluation focusing specifically on: **{focus}**.\n"
    else:
        prompt_text += "Your objective is to evaluate the core contributions, methodology, and results of this paper.\n"
        
    prompt_text += (
        "\nTo analyze this effectively, execute the following steps:\n"
        f"1. Retrieve the pre-assembled paper context using the tool `get_paper_context` with `arxiv_id='{arxiv_id}'` (and optional `focus` if specified).\n"
        "2. Drill down into specific technical or experimental sections as needed using the tool `get_section_text`.\n"
        "3. Synthesize your final critique, extracting key contributions, methodology, results, and limitations using your own reasoning."
    )
    
    return types.GetPromptResult(
        description=f"Analysis checklist for arXiv paper {arxiv_id}",
        messages=[
            types.PromptMessage(
                role="user",
                content=types.TextContent(
                    type="text",
                    text=prompt_text
                )
            )
        ]
    )

async def run_server():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="mcp-arxiv-analyzer",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )

def main():
    """Main entrypoint to run the server."""
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_server())

if __name__ == "__main__":
    main()
