import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import TAVILY_MCP_URL


async def _search_web(query: str, max_results: int) -> list[dict]:
    async with streamable_http_client(TAVILY_MCP_URL) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(
                "search_web",
                {"query": query, "max_results": max_results},
            )

    if getattr(result, "isError", False):
        raise RuntimeError("The Tavily MCP search failed.")

    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        results = structured.get("results")
        if isinstance(results, list):
            return results

    for item in result.content:
        text = getattr(item, "text", None)
        if text:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed.get("results", [])
            if isinstance(parsed, list):
                return parsed
    return []


def search_web_via_mcp(query: str, max_results: int = 5) -> list[dict]:
    """Call the Tavily MCP server without coupling FastAPI routes to an HTTP implementation."""
    return asyncio.run(_search_web(query, max_results))
