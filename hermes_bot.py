"""Stdio MCP for Hermes' own Telegram bot. Requires mcp>=2.3,<3 and python-dotenv."""

import http.client
import json
import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

mcp = MCPServer("telegram_formats")
home = Path(os.getenv("HERMES_HOME") or Path.home() / ".hermes")


def _call(method, payload):
    config = dotenv_values(home / ".env", interpolate=False)
    token = config.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ToolError("Missing TELEGRAM_BOT_TOKEN in Hermes .env")
    if method in ("sendChecklist", "editMessageChecklist"):
        connection = config.get("TELEGRAM_BUSINESS_CONNECTION_ID")
        if not connection:
            raise ToolError("Native checklists require TELEGRAM_BUSINESS_CONNECTION_ID. Do not simulate checkboxes.")
        payload["business_connection_id"] = connection
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=20)
    try:
        conn.request("POST", f"/bot{token}/{method}", json.dumps(payload), {"Content-Type": "application/json"})
        data = json.load(conn.getresponse())
    except (OSError, http.client.HTTPException, ValueError):
        raise ToolError("Telegram response unavailable. Check the chat before retrying.") from None
    finally:
        conn.close()
    if not data.get("ok"):
        raise ToolError(data.get("description", "Telegram rejected the request"))
    return {"message_id": data["result"]["message_id"], "chat_id": data["result"]["chat"]["id"]}


@mcp.tool()
def send_article(
    chat_id: int | str,
    content: str,
    markup: Literal["markdown", "html"] = "markdown",
    message_thread_id: int | None = None,
    edit_message_id: int | None = None,
) -> dict:
    """Send a native Telegram article (headings, lists, tables, quotes) or edit by ID. Confirm target and content first."""
    if not content.strip():
        raise ToolError("Empty article")
    payload = {"chat_id": chat_id, "rich_message": {markup: content}}
    if edit_message_id is not None:
        return _call("editMessageText", dict(payload, message_id=edit_message_id))
    if message_thread_id is not None:
        payload["message_thread_id"] = message_thread_id
    return _call("sendRichMessage", payload)


@mcp.tool()
def send_checklist(
    chat_id: int | str, title: str, items: list[str], others_can_complete: bool = True, others_can_append: bool = False
) -> dict:
    """Send a real interactive Telegram checklist via connected Business account. Confirm target and items first."""
    if (
        not 1 <= len(title.strip()) <= 255
        or not 1 <= len(items) <= 30
        or any(not 1 <= len(t.strip()) <= 100 for t in items)
    ):
        raise ToolError("Require title (1-255 characters) and 1-30 tasks (1-100 characters each)")
    checklist = {
        "title": title.strip(),
        "tasks": [{"id": n, "text": t.strip()} for n, t in enumerate(items, 1)],
        "others_can_mark_tasks_as_done": others_can_complete,
        "others_can_add_tasks": others_can_append,
    }
    return _call("sendChecklist", {"chat_id": chat_id, "checklist": checklist})


@mcp.tool()
def send_formatted_text(
    chat_id: int | str,
    text: str,
    parse_mode: Literal["HTML", "MarkdownV2", "plain"] = "HTML",
    message_thread_id: int | None = None,
) -> dict:
    """Send Telegram text with spoilers, quotes, links and code. Confirm target and text first."""
    payload = {"chat_id": chat_id, "text": text}
    if parse_mode != "plain":
        payload["parse_mode"] = parse_mode
    if message_thread_id is not None:
        payload["message_thread_id"] = message_thread_id
    return _call("sendMessage", payload)


if __name__ == "__main__":
    mcp.run()
