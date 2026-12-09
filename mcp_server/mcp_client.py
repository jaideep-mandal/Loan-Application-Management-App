"""MCP client helper: discovers tools over the MCP protocol and exposes them to LangChain.

By default the server is reached in-process (in-memory transport, still the full MCP protocol).
Set MCP_SERVER_URL=http://127.0.0.1:8080/mcp to talk to a separately running HTTP server.
"""
from __future__ import annotations

import asyncio
import json
import os

from fastmcp import Client
from langchain_core.tools import StructuredTool

from agent.tools import _summarize_if_long


def _target():
    url = os.getenv("MCP_SERVER_URL")
    if url:
        return url
    from mcp_server.mcp_app import mcp

    return mcp


def _run(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


async def _list_tools():
    async with Client(_target()) as client:
        return await client.list_tools()


async def _call_tool(name: str, arguments: dict):
    async with Client(_target()) as client:
        return await client.call_tool(name, arguments, raise_on_error=False)


def list_mcp_tools():
    """Tool definitions (name, description, input schema) discovered via the MCP protocol."""
    return _run(_list_tools())


def call_mcp_tool(name: str, arguments: dict | None = None) -> dict:
    """Invoke a tool through MCP. Protocol-level errors (bad arguments) come back as {"error": ...}."""
    try:
        result = _run(_call_tool(name, arguments or {}))
    except Exception as exc:
        return {"error": "tool_call_failed", "detail": f"{type(exc).__name__}: {exc}"}
    if result.is_error:
        text = " ".join(getattr(block, "text", "") for block in result.content)
        return {"error": "invalid_input", "detail": text.strip()[:500]}
    data = result.data
    return data if isinstance(data, dict) else {"result": data}


def _schema(tool) -> dict:
    return getattr(tool, "input_schema", None) or tool.inputSchema


def build_langchain_tools() -> list[StructuredTool]:
    """Wrap every discovered MCP tool as a LangChain tool that calls back through MCP."""
    tools = []
    for definition in list_mcp_tools():
        def func(_name=definition.name, **kwargs) -> str:
            payload = json.dumps(call_mcp_tool(_name, kwargs), default=str)
            return _summarize_if_long(payload)

        tools.append(
            StructuredTool(
                name=definition.name,
                description=definition.description or definition.name,
                args_schema=_schema(definition),
                func=func,
            )
        )
    return tools
