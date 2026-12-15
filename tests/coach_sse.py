"""Realistic provider SSE replies; never opens a connection or calls a paid API."""
import json
from contextlib import nullcontext

import httpx


def stream_reply(message):
    deltas = []
    if message.get("extra_content"):
        deltas.append({"extra_content": message["extra_content"]})
    content = message.get("content")
    if content:
        middle = max(1, len(content) // 2)
        deltas.extend({"content": part} for part in (content[:middle], content[middle:]) if part)
    for index, original in enumerate(message.get("tool_calls", [])):
        call = {**original, "index": index}
        function = original["function"]
        arguments = function["arguments"]
        middle = len(arguments) // 2
        deltas.append({"tool_calls": [{**call, "function": {**function, "arguments": arguments[:middle]}}]})
        deltas.append({"tool_calls": [{"index": index, "function": {"arguments": arguments[middle:]}}]})
    text = ": provider heartbeat\n\n" + "".join("data: " + json.dumps({"choices": [{"delta": delta}]}) + "\n\n" for delta in deltas) + "data: [DONE]\n\n"
    return nullcontext(httpx.Response(200, headers={"content-type": "text/event-stream"}, text=text, request=httpx.Request("POST", "https://provider.example/chat/completions")))
