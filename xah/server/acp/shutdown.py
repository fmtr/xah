from __future__ import annotations

import asyncio
import signal

from websockets.asyncio.server import Server


async def serve_until_sigterm(server: Server) -> None:
    shutdown_requested = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, shutdown_requested.set)
    try:
        async with server:
            await shutdown_requested.wait()
    finally:
        loop.remove_signal_handler(signal.SIGTERM)
