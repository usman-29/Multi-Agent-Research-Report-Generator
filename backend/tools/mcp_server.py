"""
NEXUS MCP Server

Run standalone:  python -m backend.tools.mcp_server
Agents connect via stdio (default) or SSE transport.
"""
import asyncio
import json
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, TextContent, Tool

from backend.tools.fetch_url import fetch_url
from backend.tools.vector_search import vector_search
from backend.tools.web_search import web_search

server = Server("nexus-mcp")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="web_search",
            description="Search the web for information. Returns titles, URLs, and snippets.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="fetch_url",
            description="Fetch and extract the text content of a URL.",
            inputSchema={
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        ),
        Tool(
            name="vector_search",
            description="Search the internal knowledge base for relevant context.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "k": {"type": "integer", "default": 5},
                    "task_id": {"type": "string"},
                },
                "required": ["query"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    try:
        if name == "web_search":
            result = await web_search(arguments["query"], arguments.get("max_results", 5))
        elif name == "fetch_url":
            result = await fetch_url(arguments["url"])
        elif name == "vector_search":
            result = await vector_search(
                arguments["query"],
                arguments.get("k", 5),
                arguments.get("task_id"),
            )
        else:
            result = {"error": f"Unknown tool: {name}"}
    except Exception as exc:
        result = {"error": str(exc)}

    return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
