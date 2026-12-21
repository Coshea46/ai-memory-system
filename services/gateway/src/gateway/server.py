"""One event loop for the two private, socket-identified listeners."""

import socket
from contextlib import ExitStack

import uvicorn

from gateway.app import create_app
from gateway.config import ADMIN_PORT, MCP_PORT


def main():
    with ExitStack() as stack:
        listeners = [
            stack.enter_context(socket.create_server(("127.0.0.1", port)))
            for port in (ADMIN_PORT, MCP_PORT)
        ]
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(), proxy_headers=False, access_log=False, ws="none"
            )
        )
        server.run(sockets=listeners)


if __name__ == "__main__":
    main()
