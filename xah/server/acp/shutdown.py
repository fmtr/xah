from __future__ import annotations

import asyncio
import signal
import time

from websockets.asyncio.server import Server

from xah.obs import logger


async def serve_until_sigterm(server: Server) -> None:
    """

    Serve ACP clients until SIGTERM, then close once active requests finish.

    """
    shutdown_requested = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, shutdown_requested.set)
    try:
        async with server:
            await shutdown_requested.wait()
            shutdown_started = time.monotonic()
            connection_count = len(server.connections)
            connection_word = "connection" if connection_count == 1 else "connections"
            logger.info(
                f"ACP shutdown: SIGTERM received; closing {connection_count} client "
                f"{connection_word} and waiting for active requests",
            )
    except Exception:
        logger.error("ACP shutdown failed", _exc_info=True)
        raise
    else:
        shutdown_seconds = time.monotonic() - shutdown_started
        logger.info(
            f"ACP shutdown: server closed after active requests finished in {shutdown_seconds:.2f}s",
        )
    finally:
        loop.remove_signal_handler(signal.SIGTERM)
