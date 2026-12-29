"""WebSocket reverse-proxy for y-websocket.

The browser connects to `/yjs/{room_name}` on the TranslaChat origin. We open
an upstream connection to the yjs-server (port 1234) and pipe frames both ways.
This keeps a single deployable origin (single ngrok tunnel, single Caddy vhost)
even though real-time editing state is stored on the sidecar.

Concerns handled:
  - Binary frames (yjs sync uses them exclusively)
  - Close semantics on either side propagate to the other
  - Normal cancellation unwinds both tasks
"""
from __future__ import annotations

import asyncio
import logging

import websockets
from fastapi import WebSocket, WebSocketDisconnect

from ..config import settings

logger = logging.getLogger(__name__)


async def proxy(ws: WebSocket, path: str) -> None:
    if not settings.yjs_enabled:
        await ws.close(code=1013)
        return
    upstream_url = f"{settings.yjs_ws_url.rstrip('/')}/{path}"
    await ws.accept(subprotocol=ws.headers.get("sec-websocket-protocol", "").split(",")[0].strip() or None)

    try:
        async with websockets.connect(upstream_url, subprotocols=["yjs"]) as upstream:
            async def client_to_upstream():
                try:
                    while True:
                        msg = await ws.receive()
                        if msg["type"] == "websocket.disconnect":
                            break
                        if "bytes" in msg and msg["bytes"] is not None:
                            await upstream.send(msg["bytes"])
                        elif "text" in msg and msg["text"] is not None:
                            await upstream.send(msg["text"])
                except WebSocketDisconnect:
                    pass
                except Exception as exc:
                    logger.debug("yjs client->upstream ended: %s", exc)
                finally:
                    try:
                        await upstream.close()
                    except Exception:
                        pass

            async def upstream_to_client():
                try:
                    async for frame in upstream:
                        if isinstance(frame, (bytes, bytearray)):
                            await ws.send_bytes(bytes(frame))
                        else:
                            await ws.send_text(frame)
                except Exception as exc:
                    logger.debug("yjs upstream->client ended: %s", exc)
                finally:
                    try:
                        await ws.close()
                    except Exception:
                        pass

            await asyncio.gather(
                client_to_upstream(),
                upstream_to_client(),
                return_exceptions=True,
            )
    except Exception as exc:
        logger.warning("yjs upstream connect failed: %s", exc)
        try:
            await ws.close(code=1011)
        except Exception:
            pass
