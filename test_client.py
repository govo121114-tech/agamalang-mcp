#!/usr/bin/env python3
"""Тест-клиент MCP-сервера базы знаний AgamaLang.

Запускает server.py как stdio-процесс, вызывает все инструменты и печатает
результаты. Используется только для проверки, что сервер работает.
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parent / "server.py"

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


async def call(session: ClientSession, name: str, args: dict) -> None:
    print(f"\n=== tool: {name}({args}) ===")
    res = await session.call_tool(name, args)
    for content in res.content:
        if hasattr(content, "text"):
            print(content.text)


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Доступные инструменты:", [t.name for t in tools.tools])

            await call(session, "list_docs", {})
            await call(session, "search_kb", {"query": "как объявить структуру struct"})
            await call(session, "search_kb", {"query": "read_file размер файла"})
            await call(session, "read_doc", {"name": "12-examples"})
            await call(session, "search_kb", {"query": "такой запрос ничего не найдёт"})
            await call(session, "read_doc", {"name": "несуществующий.md"})
    print("\nOK — все проверки пройдены")


if __name__ == "__main__":
    asyncio.run(main())