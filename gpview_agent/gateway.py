"""Reach GPView from Slack and from other tools, the way a Hermes gateway does."""

from __future__ import annotations

import base64
import hmac
import html
import json
import os
import queue
import re
import secrets
import shlex
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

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

  gpview gateway setup       save Slack tokens and the member allowlist
  gpview gateway status      show what is configured, without secrets
  gpview gateway             run in the foreground
  gpview gateway install     keep it running after the terminal closes
  gpview gateway stop
  gpview gateway uninstall

Inside the chat, /gateway shows the same status.
Slack denies everyone until a member ID is saved. That is the Hermes default.
install uses a systemd user service on Linux and a launchd agent on macOS.
The service works in the folder where you run install.
"""


def _client_frame(opcode: int, payload: bytes) -> bytes:
    """One masked client frame. Payloads of 126 bytes or more use the extended length."""
    header = bytearray([0x80 | (opcode & 0x0F)])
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


def encode_frame(text: str) -> bytes:
    """One masked client text frame."""
    return _client_frame(0x1, text.encode())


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
    user = str(event.get("user") or "")
    if not text or not channel or not user:
        return action
    thread = event.get("thread_ts")
    if kind == "app_mention" and not thread:
        thread = event.get("ts")
    action["turn"] = {
        "chat": f"slack:{channel}",
        "channel": channel,
        "user": user,
        "thread": thread,
        "text": text,
    }
    return action


_MENTION = re.compile(r"<@[^>]+>")


def slack_post_body(channel: str, text: str, thread: str | None) -> dict:
    body = {"channel": channel, "text": text[:39000]}
    if thread:
        body["thread_ts"] = thread
    return body


def _allowed_users(slack: dict) -> list[str]:
    raw = os.environ.get("GPVIEW_SLACK_ALLOWED_USERS")
    if not raw:
        raw = slack.get("allowed_users") or ""
    if isinstance(raw, list):
        parts = [str(item) for item in raw]
    else:
        parts = str(raw).split(",")
    return [part.strip() for part in parts if part.strip()]


def gateway_settings() -> dict:
    file_values = _read_config()
    slack = file_values.get("slack") if isinstance(file_values.get("slack"), dict) else {}
    gate = file_values.get("gateway") if isinstance(file_values.get("gateway"), dict) else {}
    port = os.environ.get("GPVIEW_GATEWAY_PORT") or gate.get("port") or 8766
    return {
        "bot_token": os.environ.get("GPVIEW_SLACK_BOT_TOKEN") or str(slack.get("bot_token") or ""),
        "app_token": os.environ.get("GPVIEW_SLACK_APP_TOKEN") or str(slack.get("app_token") or ""),
        "token": os.environ.get("GPVIEW_GATEWAY_TOKEN") or str(gate.get("token") or ""),
        "allowed": _allowed_users(slack),
        "port": int(port),
    }


def slack_allowed(user_id: str, allowed: list[str]) -> bool:
    """Hermes denies Slack messages when the allowlist is empty."""
    user = user_id.strip()
    if not user or not allowed:
        return False
    return "*" in allowed or user in allowed


def _write_config(data: dict) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


def save_slack(bot_token: str, app_token: str, allowed: list[str]) -> None:
    """Store Slack credentials. Tokens stay in the config file and are not printed."""
    bot = bot_token.strip()
    app = app_token.strip()
    if not bot.startswith("xoxb-") or not app.startswith("xapp-"):
        raise ValueError("The bot token must start with xoxb- and the app token with xapp-.")
    data = _read_config()
    block = data.get("slack") if isinstance(data.get("slack"), dict) else {}
    block["bot_token"] = bot
    block["app_token"] = app
    block["allowed_users"] = allowed
    data["slack"] = block
    _write_config(data)


def gateway_pid_path():
    return config_path().parent / "gateway.pid"


def running_pid() -> int | None:
    path = gateway_pid_path()
    if not path.is_file():
        return None
    try:
        pid = int(path.read_text().strip())
    except ValueError:
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    return pid


def status_text() -> str:
    """What is configured. This never includes a token."""
    cfg = gateway_settings()
    try:
        ready = load_settings().ready
    except ValueError:
        ready = False
    pid = running_pid()
    lines = [
        "GPView gateway",
        f"model: {'ready' if ready else 'choose /model and save a key'}",
        f"process: running ({pid})" if pid else "process: stopped. Start it with gpview gateway",
        f"inbox: http://127.0.0.1:{cfg['port']}/v1/message",
        "inbox token: saved" if cfg["token"] else "inbox token: created the first time the gateway runs",
    ]
    if cfg["bot_token"] and cfg["app_token"]:
        count = len(cfg["allowed"])
        if "*" in cfg["allowed"]:
            who = "open to every Slack member"
        elif count:
            who = f"{count} member{'s' if count != 1 else ''} allowed"
        else:
            who = "allowlist empty, so Slack messages are denied"
        lines.append(f"slack: configured, {who}")
    else:
        lines.append("slack: not configured. Run gpview gateway setup")
    lines.append(service_status())
    lines.append("Direct messages and @mentions are answered. Other tools POST to the inbox.")
    return "\n".join(lines)


_SETUP_STEPS = """\
Slack, the same shape as Hermes gateway setup:

1. Open https://api.slack.com/apps and create an app from the manifest written beside the config.
2. Turn on Socket Mode and create an app-level token with the connections:write scope. It starts with xapp-.
3. Install the app to the workspace. Copy the Bot User OAuth Token. It starts with xoxb-.
4. Subscribe to the bot events message.im and app_mention.
5. In Slack, open your profile, then the menu, then Copy member ID.

An empty allowlist denies every Slack message. The inbox is separate and uses its own token.
"""


def ensure_gateway_token(current: str) -> tuple[str, bool]:
    """Return the inbox token, creating and storing one the first time."""
    if current:
        return current, False
    token = secrets.token_urlsafe(24)
    data = _read_config()
    block = data.get("gateway") if isinstance(data.get("gateway"), dict) else {}
    block["token"] = token
    data["gateway"] = block
    _write_config(data)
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
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                self._send(400, {"ok": False, "error": "the body is not json"})
                return
            if length < 0 or length > 100_000:
                self._send(400, {"ok": False, "error": "the message is too long"})
                return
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
    from gpview_agent.commands import command_reply
    from gpview_agent.__main__ import _run_chat, parse_request
    from gpview_agent.intent import choose_agent, classify_intent

    shortcut = command_reply(text)
    if shortcut is not None:
        return shortcut[:39000]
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


def run_slack(app_token: str, bot_token: str, answer, allowed: list[str], pause=None) -> None:
    """Listen on Slack Socket Mode. The socket stays free while a reply is computed."""
    turns: queue.Queue = queue.Queue()

    def worker() -> None:
        while True:
            turn = turns.get()
            if turn is None:
                return
            try:
                if not slack_allowed(turn.get("user", ""), allowed):
                    text = "This Slack account is not allowed. Add the member ID with gpview gateway setup."
                else:
                    text = answer(turn["chat"], turn["text"])
                post_slack(bot_token, slack_post_body(turn["channel"], text, turn.get("thread")))
            except (OSError, RuntimeError, urllib.error.URLError, ValueError):
                try:
                    post_slack(
                        bot_token,
                        slack_post_body(turn["channel"], "GPView could not finish that request.", turn.get("thread")),
                    )
                except (OSError, RuntimeError, urllib.error.URLError, ValueError):
                    continue

    threading.Thread(target=worker, name="gpview-slack", daemon=True).start()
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
                if action["turn"]:
                    turns.put(action["turn"])
        except (ConnectionError, json.JSONDecodeError, TimeoutError):
            pass
        finally:
            sock.close()
        if pause is None:
            time.sleep(2)
        else:
            pause()


def _pong(payload: bytes) -> bytes:
    """Masked pong frame, including a payload longer than 125 bytes."""
    return _client_frame(0xA, payload)


def write_manifest() -> str:
    """A Slack app manifest with the scopes and events this gateway uses. It contains no tokens."""
    manifest = {
        "display_information": {"name": "GPView", "description": "Wave function analysis and visualization."},
        "features": {"bot_user": {"display_name": "GPView", "always_online": True}},
        "oauth_config": {
            "scopes": {
                "bot": [
                    "chat:write",
                    "app_mentions:read",
                    "channels:history",
                    "groups:history",
                    "im:history",
                    "im:read",
                    "im:write",
                    "users:read",
                ]
            }
        },
        "settings": {
            "event_subscriptions": {"bot_events": ["message.im", "app_mention"]},
            "socket_mode_enabled": True,
            "org_deploy_enabled": False,
            "token_rotation_enabled": False,
        },
    }
    path = config_path().parent / "slack-manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    path.chmod(0o600)
    return str(path)


def setup_slack(read_secret, read_line) -> int:
    """Ask for the two Slack tokens and the member allowlist, then store them."""
    if not sys.stdin.isatty():
        print("Run gpview gateway setup from a terminal.", file=sys.stderr)
        return 1
    print(_SETUP_STEPS)
    print(f"Manifest: {write_manifest()}")
    bot = read_secret("Slack bot token (xoxb-): ")
    app = read_secret("Slack app token (xapp-): ")
    allowed = [part.strip() for part in read_line("Allowed member IDs, comma-separated: ").split(",") if part.strip()]
    try:
        save_slack(bot, app, allowed)
    except ValueError as exc:
        print(f"gpview: {exc}", file=sys.stderr)
        return 2
    print("Slack settings saved.")
    if not allowed:
        print("The allowlist is empty, so Slack messages stay denied until you add a member ID.")
    print(status_text())
    return 0


def _mark_running() -> None:
    gateway_pid_path().write_text(f"{os.getpid()}\n")
    gateway_pid_path().chmod(0o600)


def _mark_stopped() -> None:
    path = gateway_pid_path()
    try:
        if path.is_file() and int(path.read_text().strip()) == os.getpid():
            path.unlink()
    except (OSError, ValueError):
        return


def launch_command() -> list[str]:
    found = shutil.which("gpview")
    if found:
        return [found, "gateway", "run"]
    return [sys.executable, "-m", "gpview_agent", "gateway", "run"]


def _systemd_value(value: str) -> str:
    if any(char.isspace() or char in "\"'\\" for char in value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def systemd_unit(command: list[str], folder: str) -> str:
    """A user service that restarts the gateway when it stops."""
    start = " ".join(shlex.quote(part) for part in command)
    return (
        "[Unit]\n"
        "Description=GPView gateway\n"
        "After=network-online.target\n"
        "StartLimitIntervalSec=60\n"
        "StartLimitBurst=5\n"
        "\n"
        "[Service]\n"
        "Type=simple\n"
        f"WorkingDirectory={_systemd_value(folder)}\n"
        f"ExecStart={start}\n"
        "Restart=on-failure\n"
        "RestartSec=2\n"
        "RestartPreventExitStatus=2\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def launchd_plist(command: list[str], folder: str) -> str:
    arguments = "\n".join(f"    <string>{html.escape(part)}</string>" for part in command)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        "<dict>\n"
        "  <key>Label</key>\n"
        "  <string>gpview.gateway</string>\n"
        "  <key>WorkingDirectory</key>\n"
        f"  <string>{html.escape(folder)}</string>\n"
        "  <key>ProgramArguments</key>\n"
        "  <array>\n"
        f"{arguments}\n"
        "  </array>\n"
        "  <key>RunAtLoad</key>\n"
        "  <true/>\n"
        "  <key>KeepAlive</key>\n"
        "  <true/>\n"
        "</dict>\n"
        "</plist>\n"
    )


def _service_paths() -> tuple[Path, str]:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / "gpview.gateway.plist", "launchd"
    return Path.home() / ".config" / "systemd" / "user" / "gpview-gateway.service", "systemd"


def service_status() -> str:
    """Whether the restarting service is installed. No secrets."""
    path, kind = _service_paths()
    if not path.is_file():
        return "service: not installed. gpview gateway install keeps it running after the terminal closes"
    if kind == "launchd":
        return "service: installed (launchd). It stays up after the terminal closes"
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return "service: unit is written, and systemctl is not available"
    try:
        completed = subprocess.run(
            [systemctl, "--user", "is-active", "gpview-gateway.service"],
            capture_output=True,
            text=True,
            timeout=3,
        )
    except subprocess.TimeoutExpired:
        return "service: status check timed out"
    state = (completed.stdout or "").strip() or "unknown"
    return f"service: {state}"


def install_service(folder: Path | None = None) -> tuple[str, int]:
    """Install the user service in the current folder and start it."""
    try:
        settings = load_settings()
    except ValueError as exc:
        return f"gpview: {exc}", 2
    if not settings.ready:
        return "Choose a model and save a key before installing the gateway.", 2
    folder = (folder or Path.cwd()).resolve()
    command = launch_command()
    path, kind = _service_paths()
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "launchd":
        path.write_text(launchd_plist(command, str(folder)))
        path.chmod(0o644)
        uid = os.getuid()
        target = f"gui/{uid}"
        subprocess.run(["launchctl", "bootout", target, str(path)], capture_output=True, text=True)
        completed = subprocess.run(["launchctl", "bootstrap", target, str(path)], capture_output=True, text=True)
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            return f"launchd agent written at {path}. launchctl: {detail}", 1
        return f"gateway service is running from {folder}", 0
    path.write_text(systemd_unit(command, str(folder)))
    path.chmod(0o644)
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return f"unit written at {path}. systemctl is not available, so it was not started", 1
    subprocess.run([systemctl, "--user", "daemon-reload"], capture_output=True, text=True)
    completed = subprocess.run(
        [systemctl, "--user", "enable", "--now", "gpview-gateway.service"],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        return f"unit written at {path}. systemctl: {detail}", 1
    return f"gateway service is running from {folder}", 0


def _service_action(action: str) -> tuple[str, int]:
    path, kind = _service_paths()
    if not path.is_file() and action != "uninstall":
        return "The gateway service is not installed. Run gpview gateway install.", 1
    if kind == "launchd":
        uid = os.getuid()
        target = f"gui/{uid}/gpview.gateway"
        if action == "uninstall":
            subprocess.run(["launchctl", "bootout", target], capture_output=True, text=True)
            path.unlink(missing_ok=True)
            return "gateway service removed", 0
        if action == "stop":
            completed = subprocess.run(["launchctl", "bootout", target], capture_output=True, text=True)
        else:
            completed = subprocess.run(["launchctl", "kickstart", "-k", target], capture_output=True, text=True)
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            return f"launchctl: {detail}", 1
        return f"gateway service {action}ed", 0
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return "systemctl is not available", 1
    if action == "uninstall":
        subprocess.run([systemctl, "--user", "disable", "--now", "gpview-gateway.service"], capture_output=True, text=True)
        path.unlink(missing_ok=True)
        subprocess.run([systemctl, "--user", "daemon-reload"], capture_output=True, text=True)
        return "gateway service removed", 0
    completed = subprocess.run([systemctl, "--user", action, "gpview-gateway.service"], capture_output=True, text=True)
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        return f"systemctl: {detail}", 1
    return f"gateway service {action}ed", 0


def main(argv: list[str] | None = None) -> int:
    args = list(argv or [])
    command = args[0] if args else "run"
    if command in {"-h", "--help", "help"}:
        print(HELP, end="")
        return 0
    if command == "status":
        print(status_text())
        return 0
    if command == "install":
        message, code = install_service()
        print(message, file=sys.stderr if code else sys.stdout)
        return code
    if command in {"start", "stop", "uninstall"}:
        message, code = _service_action(command)
        print(message, file=sys.stderr if code else sys.stdout)
        return code
    if command == "setup":
        import getpass

        return setup_slack(getpass.getpass, input)
    if command not in {"run", "gateway"}:
        print(HELP, end="", file=sys.stderr)
        return 2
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
    _mark_running()
    print(status_text())
    print(f"Listening at http://{host}:{port}/v1/message")
    if created:
        print("A gateway token was saved for other tools. Send it as Authorization: Bearer.")
        print(token)
    try:
        if cfg["bot_token"] and cfg["app_token"]:
            run_slack(cfg["app_token"], cfg["bot_token"], answer, cfg["allowed"])
        else:
            threading.Event().wait()
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, urllib.error.URLError, ValueError) as exc:
        print(f"gpview: slack stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        _mark_stopped()
    return 0
