import httpx
from mcp.server.fastmcp import FastMCP

from app.config import TAVILY_API_KEY


mcp = FastMCP(
    "Tavily Web Search",
    instructions="Search the public web for up-to-date, externally verifiable information.",
)


@mcp.tool()
def search_web(query: str, max_results: int = 5) -> dict:
    """Search the web through Tavily and return titles, URLs, snippets, and scores."""
    query = query.strip()
    if not query:
        raise ValueError("Search query cannot be empty.")
    if not TAVILY_API_KEY:
        raise RuntimeError("TAVILY_API_KEY is not configured.")

    max_results = max(1, min(max_results, 10))
    response = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": TAVILY_API_KEY,
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
            "include_answer": False,
        },
        timeout=20.0,
    )
    response.raise_for_status()
    data = response.json()
    results = [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "content": item.get("content", ""),
            "score": item.get("score"),
        }
        for item in data.get("results", [])
        if item.get("url") and item.get("content")
    ]
    return {"query": query, "results": results}


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8001,
    )
