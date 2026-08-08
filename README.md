# MCP-сервер базы знаний AgamaLang

Подключает документацию языка **AgamaLang** к любой нейросети через
[Model Context Protocol](https://modelcontextprotocol.io). Модель сама будет
искать в базе знаний нужные разделы (синтаксис, типы, встроенные функции,
примеры, ограничения) и отвечать на основе документации.

## Что умеет

| Инструмент | Описание |
|------------|----------|
| `list_docs()` | список документов базы знаний |
| `search_kb(query, top_n=5)` | полнотекстовый поиск по секциям всех документов |
| `read_doc(name)` | полное содержимое документа (например `12-examples`) |

Пример диалога с моделью:

```
Вы: напиши программу, которая читает файл и печатает его размер
Модель: (вызывает search_kb("read_file размер файла"),
         получает документацию и пишет корректный код)
```

## Установка

```powershell
cd D:\agamalang\mcp-agamalang
pip install -r requirements.txt
```

## Проверка

```powershell
python test_client.py
```

Должен появиться список инструментов и результаты поиска по базе знаний.

## Запуск

**stdio** (по умолчанию; используется Cline, Claude Desktop и большинством клиентов):

```powershell
python D:\agamalang\mcp-agamalang\server.py
```

**SSE / HTTP** (для Open WebUI и браузерных клиентов):

```powershell
python D:\agamalang\mcp-agamalang\server.py sse --port 8765
# или
python D:\agamalang\mcp-agamalang\server.py streamable-http --port 8765
```

Папка базы знаний определяется автоматически (`D:\agamalang\knowledge-base`).
Если она в другом месте — задайте переменную окружения `AGAMA_KB_DIR`.

---

## Подключение к вашей модели (Ollama)

### Вариант 1 — Open WebUI (рекомендуется, веб-чат)

Open WebUI — бесплатный веб-интерфейс для Ollama с поддержкой MCP-инструментов.

1. Запустите MCP-сервер в фоне:
   ```powershell
   python D:\agamalang\mcp-agamalang\server.py sse --port 8765
   ```
2. В Open WebUI: **Админ-панель → Settings → Tools → MCP servers → Add server**:
   - **Name**: `agamalang-kb`
   - **Type**: `SSE` (или `Streamable HTTP`)
   - **URL**: `http://127.0.0.1:8765/sse` (или `http://127.0.0.1:8765/mcp`)
3. Выберите модель `ornith:9b`, включите для неё инструмент `agamalang-kb`
   (Settings → Models → разрешить Tools).
4. Готово — в чате модель сама вызывает `search_kb` / `read_doc`.

### Вариант 2 — Cline (VS Code)

1. В VS Code откройте `Cline → MCP Servers → Configure MCP Servers`.
2. Добавьте в `cline_mcp_settings.json`:
   ```json
   {
     "mcpServers": {
       "agamalang-kb": {
         "command": "python",
         "args": ["D:/agamalang/mcp-agamalang/server.py"],
         "env": {},
         "disabled": false,
         "autoApprove": []
       }
     }
   }
   ```
3. В настройках Cline выберите провайдер **Ollama**, модель `ornith:9b`.
4. Задача «напиши программу на AgamaLang» — Cline подключит инструменты
   и будет обращаться к базе знаний.

### Вариант 3 — любой MCP-клиент

Стандартная конфигурация (stdio):

```json
{
  "mcpServers": {
    "agamalang-kb": {
      "command": "python",
      "args": ["D:/agamalang/mcp-agamalang/server.py"]
    }
  }
}
```

Поддерживается любым MCP-клиентом (Claude Desktop, LibreChat, Continue
и др.), включая клиенты с SSE/HTTP.

---

## Файлы проекта

```
mcp-agamalang/
  server.py        — MCP-сервер (stdio / SSE / streamable-http)
  test_client.py   — тест-клиент для проверки
  requirements.txt — зависимость mcp
```

## Требования

- Python 3.10+
- `pip install mcp` (уже в requirements.txt)
- для работы модели — локальный Ollama (у вас есть) и MCP-клиент
  (Open WebUI / Cline / другое)
