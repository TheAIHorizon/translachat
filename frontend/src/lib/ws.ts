// Resilient WebSocket client for a TranslaChat room.
//
// Responsibilities:
//  - Connect to /ws/{roomCode}; send a `hello` envelope after `open`.
//  - Exponential-backoff auto-reconnect on close.
//  - Keepalive ping every 20 s; treat absence of pong as a dead connection.
//  - Decode incoming envelopes into typed events for consumers.

import type { ClientToServer, ServerToClient } from "./protocol";

export interface WsHandlers {
  onMessage: (m: ServerToClient) => void;
  onStatus: (s: "connecting" | "open" | "closed") => void;
}

export interface WsConnectOpts {
  roomCode: string;
  hello: Extract<ClientToServer, { type: "hello" }>["data"];
  handlers: WsHandlers;
}

export class RoomWs {
  private ws: WebSocket | null = null;
  private stopped = false;
  private reconnectDelayMs = 500;
  private pingTimer: number | null = null;
  private lastPongAt = 0;

  constructor(private readonly opts: WsConnectOpts) {}

  connect() {
    if (this.stopped) return;
    this.opts.handlers.onStatus("connecting");
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${window.location.host}/ws/${encodeURIComponent(this.opts.roomCode)}`;
    const ws = new WebSocket(url);
    this.ws = ws;

    ws.addEventListener("open", () => {
      this.reconnectDelayMs = 500;
      this.send({ type: "hello", data: this.opts.hello });
      this.opts.handlers.onStatus("open");
      this.startPing();
    });
    ws.addEventListener("message", (ev) => {
      try {
        const parsed = JSON.parse(ev.data) as ServerToClient;
        if (parsed.type === "pong") {
          this.lastPongAt = Date.now();
          return;
        }
        this.opts.handlers.onMessage(parsed);
      } catch {
        /* ignore malformed */
      }
    });
    ws.addEventListener("close", () => {
      this.stopPing();
      this.ws = null;
      this.opts.handlers.onStatus("closed");
      if (!this.stopped) {
        const delay = Math.min(this.reconnectDelayMs, 10_000);
        this.reconnectDelayMs = Math.min(this.reconnectDelayMs * 2, 10_000);
        window.setTimeout(() => this.connect(), delay);
      }
    });
    ws.addEventListener("error", () => {
      try {
        ws.close();
      } catch {
        /* noop */
      }
    });
  }

  send(msg: ClientToServer) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    this.ws.send(JSON.stringify(msg));
  }

  close() {
    this.stopped = true;
    this.stopPing();
    if (this.ws) {
      try {
        this.ws.close(1000);
      } catch {
        /* noop */
      }
    }
  }

  private startPing() {
    this.stopPing();
    this.lastPongAt = Date.now();
    this.pingTimer = window.setInterval(() => {
      if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      this.send({ type: "ping", data: {} });
      if (Date.now() - this.lastPongAt > 60_000) {
        try {
          this.ws.close();
        } catch {
          /* noop */
        }
      }
    }, 20_000);
  }

  private stopPing() {
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }
}
