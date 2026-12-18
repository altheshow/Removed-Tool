#!/usr/bin/env python3
"""Standalone MCP door for `remove_listing` — stdlib only.

Speaks the same JSON-RPC the house's catalog door speaks (initialize,
tools/list, tools/call) over HTTP POST, so the tool can be exercised
end to end before it is wired into the house's own MCP server.

Run:
  python3 mcp_server.py [--port 8765] [--data-dir ./data]

Environment:
  HW_OWNER_PUBKEY  override the registered owner public key (tests).
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from door import RemovalDoor, JsonFileStore

HERE = Path(__file__).resolve().parent
TOOL = json.loads((HERE / "remove_listing.tool.json").read_text())


def make_handler(door):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                message = json.loads(self.rfile.read(length) or b"{}")
            except Exception:
                return self._send({"jsonrpc": "2.0", "id": None,
                                   "error": {"code": -32700,
                                             "message": "parse error"}})
            method = message.get("method", "")
            mid = message.get("id")
            if method == "initialize":
                result = {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "hunters-watchmen-removal-door",
                                   "version": "1"},
                }
                return self._send({"jsonrpc": "2.0", "id": mid,
                                   "result": result})
            if method == "notifications/initialized":
                self.send_response(202)
                self.end_headers()
                return
            if method == "tools/list":
                return self._send({"jsonrpc": "2.0", "id": mid,
                                   "result": {"tools": [TOOL]}})
            if method == "tools/call":
                params = message.get("params") or {}
                if params.get("name") != "remove_listing":
                    return self._send({"jsonrpc": "2.0", "id": mid,
                                       "error": {"code": -32602,
                                                 "message": "unknown tool"}})
                receipt = door.handle(params.get("arguments") or {})
                return self._send({"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text",
                                 "text": json.dumps(receipt)}],
                    "isError": receipt.get("status") == "refused",
                }})
            return self._send({"jsonrpc": "2.0", "id": mid,
                               "error": {"code": -32601,
                                         "message": "method not found"}})

        def _send(self, payload):
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", default=str(HERE / "data"))
    args = parser.parse_args()
    door = RemovalDoor(JsonFileStore(args.data_dir))
    server = HTTPServer(("127.0.0.1", args.port), make_handler(door))
    print(f"removal door listening on 127.0.0.1:{args.port} "
          f"(data: {args.data_dir})")
    server.serve_forever()


if __name__ == "__main__":
    main()
