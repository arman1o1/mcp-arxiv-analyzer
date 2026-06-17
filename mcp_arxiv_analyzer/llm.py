import logging
from typing import Optional, Any
from mcp.types import SamplingMessage, TextContent

logger = logging.getLogger("mcp-arxiv-analyzer")

async def generate_summary(context: str, focus_area: Optional[str] = None, session: Optional[Any] = None) -> str:
    """Generate summary using the client LLM (sampling) via the MCP session."""
    if not session:
        logger.error("No MCP session provided to generate_summary")
        return "Error: No active MCP session available to request client LLM sampling."
        
    prompt = (
        "You are an expert research assistant. Analyze the provided research paper context and extract key findings.\n"
        "Provide a structured summary in Markdown containing:\n"
        "1. **Core Contributions**: What main problems does this paper solve?\n"
        "2. **Methodology**: What is the proposed method/architecture/technique?\n"
        "3. **Experiments & Results**: What were the key experiments, datasets, and quantitative/qualitative results?\n"
        "4. **Limitations & Future Work**: What are the limitations, assumptions, or future research directions pointed out by the authors?\n\n"
    )
    if focus_area:
        prompt += f"Focus specifically on the following area: {focus_area}\n\n"
        
    prompt += f"Paper Context:\n{context}"
    
    logger.info("Requesting client LLM sampling for key findings summary")
    try:
        result = await session.create_message(
            messages=[
                SamplingMessage(
                    role="user",
                    content=TextContent(type="text", text=prompt)
                )
            ],
            max_tokens=4000
        )
        if hasattr(result.content, "text"):
            return result.content.text
        return str(result.content)
    except Exception as e:
        logger.warning(f"Client LLM sampling failed, falling back to providing context for client-side summarization: {e}")
        fallback_msg = (
            f"Note: Client-side LLM sampling is not supported by your MCP host client ({e}).\n"
            "Please act as the LLM and generate the structured key findings summary yourself using the paper context below.\n\n"
            f"Focus Area: {focus_area or 'General'}\n\n"
            f"--- PAPER CONTEXT ---\n{context}"
        )
        return fallback_msg
