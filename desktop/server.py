#!/usr/bin/env python3
"""Executable entry point for the TradingView Desktop Python MCP server."""

from tv_mcp.mcp_server import MCPServer
from tv_mcp.tradingview_tools import TradingViewTools


def main() -> None:
    tools = TradingViewTools()
    server = MCPServer(
        name="tradingview-desktop-mcp",
        version="0.2.0",
        tools=tools.definitions(),
    )
    server.run()


if __name__ == "__main__":
    main()
