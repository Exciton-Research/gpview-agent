"""Reach GPView from Slack and from other tools, the way a Hermes gateway does."""

from __future__ import annotations

import base64
import hmac
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from gpview_agent.chat import _read_config, config_path, load_settings, system_prompt

HELP = """\
usage: gpview gateway

Keep one GPView session open for Slack and for other tools.

Slack uses Socket Mode, so this machine does not need a public URL.
Set both tokens, from a Slack app with Socket Mode enabled:

  export GPVIEW_SLACK_BOT_TOKEN=xoxb-...
  export GPVIEW_SLACK_APP_TOKEN=xapp-...

Direct messages and @mentions are answered. The bot token posts the reply.

Other tools POST to the local inbox:

  POST http://127.0.0.1:8766/v1/message
  Authorization: Bearer <gateway token>
  {"text": "create an h2o optimization", "chat": "telegram"}

The gateway token is created once and stored in the GPView config file.
"""


def encode_frame(text: str) -> bytes:
    """One masked client text frame."""
    payload = text.encode()
    header = bytearray([0x81])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header += length.to_bytes(2, "big")
    else:
        header.append(0x80 | 127)
        header += length.to_bytes(8, "big")
    mask = os.urandom(4)
    header += mask
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return bytes(header) + masked


def read_frame(read) -> tuple[int, bytes]:
    """Read one websocket frame. `read(n)` returns exactly n bytes."""
    first = read(2)
    opcode = first[0] & 0x0F
    masked = bool(first[1] & 0x80)
    code = first[1] & 0x7F
    if code == 126:
        code = int.from_bytes(read(2), "big")
    elif code == 127:
        code = int.from_bytes(read(8), "big")
    mask = read(4) if masked else b""
    payload = read(code)
    if mask:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return opcode, payload


def parse_slack_socket(message: dict) -> dict:
    """Turn one Socket Mode message into an ack and, when it is a person speaking, a turn."""
    envelope = message.get("envelope_id")
    action = {
        "ack": {"envelope_id": envelope} if envelope else None,
        "reconnect": message.get("type") == "disconnect",
        "turn": None,
    }
    if message.get("type") != "events_api":
        return action
    event = (message.get("payload") or {}).get("event") or {}
    if event.get("bot_id") or event.get("subtype") in {"bot_message", "message_changed", "message_deleted"}:
        return action
    kind = event.get("type")
    if kind == "message" and event.get("channel_type") != "im":
        return action
    if kind not in {"message", "app_mention"}:
        return action
    text = _MENTION.sub(" ", str(event.get("text") or ""))
    text = " ".join(text.split())
    channel = str(event.get("channel") or "")
    if not text or not channel:
        return action
    thread = event.get("thread_ts")
    if kind == "app_mention" and not thread:
        thread = event.get("ts")
    action["turn"] = {"chat": f"slack:{channel}", "channel": channel, "thread": thread, "text": text}
    return action


_MENTION = re.compile(r"<@[^>]+>")


def slack_post_body(channel: str, text: str, thread: str | None) -> dict:
    body = {"channel": channel, "text": text[:39000]}
    if thread:
        body["thread_ts"] = thread
    return body


def gateway_settings() -> dict:
    file_values = _read_config()
    slack = file_values.get("slack") if isinstance(file_values.get("slack"), dict) else {}
    gate = file_values.get("gateway") if isinstance(file_values.get("gateway"), dict) else {}
    port = os.environ.get("GPVIEW_GATEWAY_PORT") or gate.get("port") or 8766
    return {
        "bot_token": os.environ.get("GPVIEW_SLACK_BOT_TOKEN") or str(slack.get("bot_token") or ""),
        "app_token": os.environ.get("GPVIEW_SLACK_APP_TOKEN") or str(slack.get("app_token") or ""),
        "token": os.environ.get("GPVIEW_GATEWAY_TOKEN") or str(gate.get("token") or ""),
        "port": int(port),
    }


def ensure_gateway_token(current: str) -> tuple[str, bool]:
    """Return the inbox token, creating and storing one the first time."""
    if current:
        return current, False
    token = secrets.token_urlsafe(24)
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _read_config()
    block = data.get("gateway") if isinstance(data.get("gateway"), dict) else {}
    block["token"] = token
    data["gateway"] = block
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)
    return token, True


def _authorized(header: str, token: str) -> bool:
    offered = header[7:].strip() if header.lower().startswith("bearer ") else ""
    return bool(offered) and hmac.compare_digest(offered, token)


def serve_inbox(answer, token: str, host: str = "127.0.0.1", port: int = 8766) -> ThreadingHTTPServer:
    """Local inbox. Other tools POST a message and receive the agent's reply."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/health":
                self._send(404, {"ok": False, "error": "not found"})
                return
            self._send(200, {"ok": True})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/v1/message":
                self._send(404, {"ok": False, "error": "not found"})
                return
            if not _authorized(self.headers.get("Authorization", ""), token):
                self._send(401, {"ok": False, "error": "unauthorized"})
                return
            length = int(self.headers.get("Content-Length", "0") or 0)
            try:
                loaded = json.loads(self.rfile.read(length).decode() or "{}")
            except (UnicodeError, ValueError):
                self._send(400, {"ok": False, "error": "the body is not json"})
                return
            text = str(loaded.get("text") or "").strip() if isinstance(loaded, dict) else ""
            if not text:
                self._send(400, {"ok": False, "error": "text is empty"})
                return
            chat = str(loaded.get("chat") or "inbox") if isinstance(loaded, dict) else "inbox"
            self._send(200, {"ok": True, "reply": answer(f"inbox:{chat}", text)})

    server = ThreadingHTTPServer((host, port), Handler)
    return server


def run_turn(sessions: dict, chat: str, text: str, settings) -> str:
    """Run one request in the conversation that belongs to this chat."""
    from gpview_agent.__main__ import _run_chat, parse_request
    from gpview_agent.intent import choose_agent, classify_intent

    history = sessions.setdefault(chat, [{"role": "system", "content": system_prompt()}])
    parsed = parse_request(text)
    intent = classify_intent(parsed["message"], parsed["paths"])
    agent = choose_agent(parsed["message"], parsed["paths"], None)
    lines: list[str] = []
    code = _run_chat(parsed, settings, history, lines.append, intent, agent)
    reply = "\n".join(line for line in lines if line).strip()
    if code and not reply:
        reply = "The request failed."
    return reply[:39000] or "(no reply)"


def post_slack(bot_token: str, body: dict) -> None:
    request = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {bot_token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        loaded = json.loads(response.read().decode())
    if not loaded.get("ok"):
        raise RuntimeError(str(loaded.get("error") or "slack rejected the reply"))


def open_slack_socket(app_token: str) -> str:
    request = urllib.request.Request(
        "https://slack.com/api/apps.connections.open",
        data=b"",
        headers={"Authorization": f"Bearer {app_token}", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            loaded = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"slack refused the socket ({exc.code})") from exc
    if not loaded.get("ok") or not loaded.get("url"):
        raise RuntimeError(str(loaded.get("error") or "slack did not open a socket"))
    return str(loaded["url"])


def connect_websocket(url: str, timeout: int = 30):
    parts = urllib.parse.urlsplit(url)
    port = parts.port or (443 if parts.scheme == "wss" else 80)
    raw = socket.create_connection((parts.hostname, port), timeout=timeout)
    if parts.scheme == "wss":
        sock = ssl.create_default_context().wrap_socket(raw, server_hostname=parts.hostname)
    else:
        sock = raw
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    key = base64.b64encode(os.urandom(16)).decode()
    host = parts.hostname if port in {80, 443} else f"{parts.hostname}:{port}"
    request = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {host}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(request.encode())
    received = b""
    while b"\r\n\r\n" not in received:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("socket closed during the handshake")
        received += chunk
    status = received.split(b"\r\n", 1)[0]
    if b" 101 " not in status:
        raise ConnectionError("the server did not accept the websocket")
    extra = received.split(b"\r\n\r\n", 1)[1]

    def read(count: int, pending: dict = {"extra": extra}) -> bytes:
        while len(pending["extra"]) < count:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("socket closed")
            pending["extra"] += chunk
        out, pending["extra"] = pending["extra"][:count], pending["extra"][count:]
        return out

    sock.settimeout(None)
    return sock, read


def run_slack(app_token: str, bot_token: str, answer, pause=None) -> None:
    """Listen on Slack Socket Mode and send each reply back to the same channel."""
    while True:
        url = open_slack_socket(app_token)
        sock, read = connect_websocket(url)
        try:
            while True:
                opcode, payload = read_frame(read)
                if opcode == 8:
                    break
                if opcode == 9:
                    sock.sendall(_pong(payload))
                    continue
                if opcode != 1:
                    continue
                action = parse_slack_socket(json.loads(payload.decode()))
                if action["ack"]:
                    sock.sendall(encode_frame(json.dumps(action["ack"])))
                if action["reconnect"]:
                    break
                turn = action["turn"]
                if not turn:
                    continue
                reply = answer(turn["chat"], turn["text"])
                post_slack(bot_token, slack_post_body(turn["channel"], reply, turn.get("thread")))
        except (ConnectionError, json.JSONDecodeError, TimeoutError):
            pass
        finally:
            sock.close()
        if pause is None:
            time.sleep(2)
        else:
            pause()


def _pong(payload: bytes) -> bytes:
    """Masked pong frame."""
    header = bytearray([0x8A, 0x80 | len(payload)])
    mask = os.urandom(4)
    header += mask
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return bytes(header) + masked


def main(argv: list[str] | None = None) -> int:
    args = list(argv or [])
    if "-h" in args or "--help" in args:
        print(HELP, end="")
        return 0
    try:
        settings = load_settings()
    except ValueError as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 2
    if not settings.ready:
        print("Choose a model and save a key before starting the gateway.", file=sys.stderr)
        return 2
    from gpview_agent.workspace import prepare

    try:
        prepare()
    except OSError as exc:
        print(f"gpview: cannot use this folder: {exc}", file=sys.stderr)
        return 1
    cfg = gateway_settings()
    token, created = ensure_gateway_token(cfg["token"])
    sessions: dict = {}

    def answer(chat: str, text: str) -> str:
        return run_turn(sessions, chat, text, settings)

    try:
        server = serve_inbox(answer, token, "127.0.0.1", cfg["port"])
    except OSError as exc:
        print(f"gpview: the inbox port is not available: {exc}", file=sys.stderr)
        return 1
    threading.Thread(target=server.serve_forever, name="gpview-inbox", daemon=True).start()
    host, port = server.server_address
    print(f"Inbox http://{host}:{port}/v1/message")
    if created:
        print("A gateway token was saved for other tools. Send it as Authorization: Bearer.")
        print(token)
    if cfg["bot_token"] and cfg["app_token"]:
        print("Slack is on. Direct messages and mentions come here.")
        try:
            run_slack(cfg["app_token"], cfg["bot_token"], answer)
        except KeyboardInterrupt:
            return 0
        except (OSError, RuntimeError, urllib.error.URLError, ValueError) as exc:
            print(f"gpview: slack stopped: {exc}", file=sys.stderr)
            return 1
    print("Slack is off until GPVIEW_SLACK_BOT_TOKEN and GPVIEW_SLACK_APP_TOKEN are set.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        return 0
    return 0
