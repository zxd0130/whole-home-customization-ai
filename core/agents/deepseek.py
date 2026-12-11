import json
from collections.abc import Callable, Generator, Iterable, Iterator, Sequence
from contextlib import closing
from http.client import HTTPException, HTTPMessage
from typing import BinaryIO, Literal, TypedDict
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from core.agents.deepseek_key import load_api_key
from core.models import DemoError, UserQuery
from core.state import ConversationTurn

MODEL = "deepseek-flash"
_ENDPOINT = "https://api.deepseek.com/chat/completions"
_HISTORY_LIMIT = 6


class DeepSeekError(DemoError):
    """A provider failure safe to display in the demo."""


class ChatMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req: Request, fp: BinaryIO, code: int, msg: str,
                         headers: HTTPMessage, newurl: str) -> None:
        return None


def _event_data(lines: Iterable[bytes]) -> Iterator[bytes]:
    fields = []
    for raw_line in lines:
        line = raw_line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            fields.append(line[5:].removeprefix(b" "))
        elif not line and fields:
            yield b"\n".join(fields)
            fields.clear()
    if fields:
        yield b"\n".join(fields)


def _answer_chunks(lines: Iterable[bytes]) -> Iterator[str]:
    has_content = False
    finish_reason = None
    for data in _event_data(lines):
        if data == b"[DONE]":
            if finish_reason == "length":
                raise DeepSeekError("DeepSeek 本次回答达到长度上限，可发送「继续」。")
            if not has_content:
                raise DeepSeekError("DeepSeek 返回了空回答")
            return
        try:
            event = json.loads(data)
            if event.get("error"):
                raise DeepSeekError("DeepSeek 返回了流式错误")
            choices = event["choices"]
            if not choices:
                continue
            choice = choices[0]
            finish_reason = choice.get("finish_reason")
            content = choice["delta"].get("content")
            if content is not None and not isinstance(content, str):
                raise TypeError("Invalid text delta")
        except DeepSeekError:
            raise
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            raise DeepSeekError("DeepSeek 流式响应格式不符合要求") from error
        if finish_reason not in (None, "stop", "length"):
            raise DeepSeekError("DeepSeek 未生成完整回答")
        if content:
            has_content = has_content or bool(content.strip())
            yield content
    raise DeepSeekError("DeepSeek 流式连接提前中断")


def request_answer(key: str, messages: list[ChatMessage]) -> Generator[str, None, None]:
    payload = {
        "model": MODEL, "thinking": {"type": "disabled"}, "max_tokens": 1536,
        "stream": True, "messages": messages,
    }
    request = Request(_ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json", "Accept": "text/event-stream"}, method="POST")
    request.add_unredirected_header("Authorization", f"Bearer {key}")
    try:
        with build_opener(_NoRedirect()).open(request, timeout=30) as response:
            yield from _answer_chunks(response)
    except HTTPError as error:
        error.close()
        raise DeepSeekError(f"DeepSeek 返回 HTTP {error.code}") from error
    except (URLError, OSError, HTTPException) as error:
        raise DeepSeekError("DeepSeek 连接失败或超时") from error


def run_deepseek_turn(query: UserQuery, history: Sequence[ConversationTurn] = (),
                     *, on_chunk: Callable[[str], None] | None = None) -> ConversationTurn:
    prior = [turn for turn in history
             if turn.session_id == query.session_id and getattr(turn, "mode", "system") == "deepseek" and turn.answer]
    messages: list[ChatMessage] = []
    for turn in prior[-_HISTORY_LIMIT:]:
        messages.extend([{"role": "user", "content": turn.question},
                         {"role": "assistant", "content": turn.answer}])
    messages.append({"role": "user", "content": query.text})
    turn = ConversationTurn(session_id=query.session_id, question=query.text, answer="", mode="deepseek")
    chunks = []
    try:
        key = load_api_key()
        if not key:
            raise DeepSeekError("DeepSeek 密钥不可用")
        with closing(request_answer(key, messages)) as response:
            for chunk in response:
                chunks.append(chunk)
                if on_chunk is not None:
                    on_chunk(chunk)
    except DeepSeekError as error:
        return turn.model_copy(update={"answer": "".join(chunks).strip(), "answer_note": str(error)})
    return turn.model_copy(update={"answer": "".join(chunks).strip()})
