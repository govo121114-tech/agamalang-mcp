#!/usr/bin/env python3
"""MCP-сервер базы знаний языка AgamaLang.

Отдаёт нейросети (через MCP-клиент) инструменты для работы с документацией:
  - list_docs()      — список документов базы знаний
  - read_doc(name)   — полное содержимое документа
  - search_kb(query) — полнотекстовый поиск по секциям всех документов

Запуск (stdio — для Cline, Claude Desktop и большинства клиентов):
    python server.py

Запуск как HTTP/SSE (для Open WebUI и браузерных клиентов):
    python server.py sse --port 8765

Папка базы знаний по умолчанию: ../knowledge-base относительно этого файла.
Можно переопределить через переменную окружения AGAMA_KB_DIR.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer

_DEFAULT_KB_DIR = Path(__file__).resolve().parent.parent / "knowledge-base"
KB_DIR = Path(os.environ.get("AGAMA_KB_DIR", str(_DEFAULT_KB_DIR)))

mcp = MCPServer("agamalang-kb")

# ---------------------------------------------------------------------------
# Индексирование базы знаний
# ---------------------------------------------------------------------------

_DOC_DESCRIPTIONS = {
    "00-README-AI.md": "Индекс базы знаний: главные правила языка, пример подключения, 10 правил",
    "01-syntax-and-tokens.md": "Лексер: токены, ключевые слова, литералы, escape-последовательности",
    "02-types.md": "Система типов: int, char, bool, void, upint, unint, fixed, указатели, массивы, struct",
    "03-expression-operators.md": "Выражения и операторы: приоритеты, арифметика, сравнение, логика, присваивание",
    "04-control-flow.md": "Управляющие конструкции: if/else, while, for, break, continue, return",
    "05-functions-structs.md": "Функции, параметры, точка входа main, struct, sizeof",
    "06-builtins.md": "Встроенные функции: print, println, str_len, str_eq, str_to_int, malloc, free, read_file, write_file, cmdline",
    "07-eat-math.md": "eat math: abs, min, max, clamp, pow, gcd, rand, srand",
    "08-eat-gdi.md": "eat gdi: window_create, create_buffer, set_pixel, present, poll_events, key_down, sleep",
    "09-memory-and-calls.md": "Модель памяти, стек, указатели, куча, Win64 calling convention",
    "10-compiler-internals.md": "Устройство компилятора и PE-файла (для модификации языка)",
    "11-grammar.bnf": "Формальная BNF-грамматика языка",
    "12-examples.md": "примеры программ с проверенным ожидаемым выводом",
    "13-pitfalls.md": "частые ошибки и подводные камни",
}


class _Section:
    __slots__ = ("doc", "heading", "text", "tokens")

    def __init__(self, doc: str, heading: str, text: str):
        self.doc = doc
        self.heading = heading
        self.text = text
        self.tokens = tokenize(heading) + tokenize(text)


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zа-яё0-9_]+", text.lower())


def _split_sections(text: str) -> list[_Section]:
    lines = text.splitlines()
    sections: list[_Section] = []
    cur_heading = "(начало)"
    cur_lines: list[str] = []
    for line in lines:
        if re.match(r"^#{1,6}\s", line):
            if cur_lines:
                sections.append(_Section("", cur_heading, "\n".join(cur_lines)))
            cur_heading = re.sub(r"^#{1,6}\s+", "", line)
            cur_lines = []
        else:
            cur_lines.append(line)
    sections.append(_Section("", cur_heading, "\n".join(cur_lines)))
    return sections


def load_index() -> list[_Section]:
    """Загрузить все документы и нарезать на секции."""
    sections: list[_Section] = []
    if not KB_DIR.is_dir():
        mcp_log(f"ВНИМАНИЕ: папка базы знаний не найдена: {KB_DIR}")
        return sections
    for path in sorted(KB_DIR.iterdir()):
        if path.suffix not in (".md", ".bnf"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            mcp_log(f"Не удалось прочитать {path.name}: {exc}")
            continue
        for sec in _split_sections(text):
            sec.doc = path.name
            sections.append(sec)
    return sections


def mcp_log(msg: str) -> None:
    # В stdio-режиме stdout занят каналом MCP, поэтому логируем в stderr.
    print(msg, file=sys.stderr)


def _format_section(sec: _Section, max_chars: int = 1200) -> str:
    body = sec.text.strip()
    if len(body) > max_chars:
        body = body[:max_chars].rstrip() + "\n... (обрезано)"
    return f"[{sec.doc}] {sec.heading}\n{body}"


def _sanitize_doc_name(name: str) -> Path | None:
    """Принять имя документа (или его уникальный префикс), без path traversal."""
    if not name:
        return None
    clean = Path(name).name
    for p in sorted(KB_DIR.iterdir()):
        if p.suffix in (".md", ".bnf") and p.name.startswith(clean):
            return p
    return None


# ---------------------------------------------------------------------------
# MCP-инструменты
# ---------------------------------------------------------------------------


@mcp.tool()
def list_docs() -> str:
    """Список документов базы знаний AgamaLang с кратким описанием.

    Вызывай, чтобы узнать, какая документация доступна. Каждый документ можно
    потом прочитать целиком через read_doc.
    """
    lines = ["Доступные документы базы знаний AgamaLang:"]
    lines.append(f"Папка: {KB_DIR}")
    existing = {p.name for p in KB_DIR.iterdir() if p.suffix in (".md", ".bnf")}
    for name, desc in sorted(_DOC_DESCRIPTIONS.items()):
        mk = "есть" if name in existing else "НЕТ на диске"
        lines.append(f"  {name + ' ': <30} {mk} — {desc}")
    return "\n".join(lines)


@mcp.tool()
def read_doc(name: str) -> str:
    """Прочитать полное содержимое одного документа базы знаний AgamaLang.

    Аргументы:
      name: имя документа, например "02-types.md" или уникальный префикс
            "02-types". Без пути — разрешены только файлы внутри базы знаний.

    Возвращает весь текст документа (Markdown). Для быстрых справок и непрерывных
    вопросов лучше использовать search_kb.
    """
    path = _sanitize_doc_name(name)
    if path is None:
        docs = "\n".join("  " + n for n in sorted(_DOC_DESCRIPTIONS))
        return f"Документ '{name}' не найден. Доступные документы:\n{docs}"
    try:
        return path.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        return f"Ошибка чтения {path.name}: {exc}"


@mcp.tool()
def search_kb(query: str, top_n: int = 5) -> str:
    """Полнотекстовый поиск по базе знаний AgamaLang.

    Возвращает наиболее релевантные фрагменты документации по запросу.
    Используй перед написанием кода на AgamaLang, чтобы проверить:
      - синтаксис конструкций (функции, циклы, структуры, массивы, указатели)
      - типы и их размеры
      - встроенные функции и расширения eat math / eat gdi
      - известные ограничения и частые ошибки

    Аргументы:
      query: запрос на русском или английском (например "как объявить struct",
             "print println разница", "malloc free")
      top_n: сколько фрагментов вернуть (1-10, по умолчанию 5)
    """
    sections = load_index()
    if not sections:
        return (f"База знаний пуста или не найдена (искал в {KB_DIR}). "
                "Проверь, что папка knowledge-base существует рядом с сервером.")
    q_words = tokenize(query)
    if not q_words:
        return "Задай непустой запрос, например: 'как объявить переменную'."

    scored: list[tuple[float, _Section]] = []
    for sec in sections:
        if not sec.tokens:
            continue
        hit = sum(sec.tokens.count(w) for w in q_words)
        title_hits = sum(tokenize(sec.heading).count(w) for w in q_words)
        score = hit + 4.0 * title_hits
        if score > 0:
            scored.append((score / (1.0 + len(sec.tokens) ** 0.5), sec))
    scored.sort(key=lambda pair: -pair[0])

    try:
        top_k = max(1, min(int(top_n), 10))
    except (TypeError, ValueError):
        top_k = 5

    if not scored:
        return (f"По запросу '{query}' ничего не найдено. "
                "Попробуй другой запрос или посмотри список документов: "
                "read_doc('12-examples.md').")

    out = [f"Результаты поиска по запросу: '{query}' ({min(len(scored), top_k)} фрагментов):", ""]
    for score, sec in scored[:top_k]:
        out.append(f"--- Релевантность {score:.3f} ---")
        out.append(_format_section(sec))
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP-сервер базы знаний AgamaLang")
    parser.add_argument("transport", nargs="?", default="stdio",
                        choices=["stdio", "sse", "streamable-http"],
                        help="Транспорт MCP (по умолчанию stdio)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    async def _run() -> None:
        if args.transport == "stdio":
            await mcp.run_stdio_async()
        elif args.transport == "sse":
            if _port_in_use(args.host, args.port):
                mcp_log(f"Порт {args.port} уже занят — сервер уже запущен. Выход.")
                return
            mcp_log(f"MCP запущен на SSE: http://{args.host}:{args.port}/sse")
            await mcp.run_sse_async(host=args.host, port=args.port)
        else:
            if _port_in_use(args.host, args.port):
                mcp_log(f"Порт {args.port} уже занят — сервер уже запущен. Выход.")
                return
            mcp_log(f"MCP запущен на streamable-http: http://{args.host}:{args.port}/mcp")
            await mcp.run_streamable_http_async(host=args.host, port=args.port)

    asyncio.run(_run())


def _port_in_use(host: str, port: int) -> bool:
    """Проверка: не запущен ли уже другой экземпляр сервера на этом порту."""
    import socket

    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


if __name__ == "__main__":
    main()