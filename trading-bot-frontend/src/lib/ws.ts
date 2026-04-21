import type { WsMessage } from "@/types";
import { getToken } from "@/lib/authToken";

type Listener = (msg: WsMessage) => void;

function buildUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const base = `${proto}://${window.location.host}/api/ws`;
  const token = getToken();
  if (!token) return base;
  const u = new URL(base);
  u.searchParams.set("token", token);
  return u.toString();
}

export class WsClient {
  private ws: WebSocket | null = null;
  private listeners: Set<Listener> = new Set();
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private stopped = false;
  public connected = false;
  public onConnectedChange?: (connected: boolean) => void;

  start() {
    this.stopped = false;
    this.connect();
  }

  stop() {
    this.stopped = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.ws?.close();
    this.ws = null;
  }

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  private setConnected(v: boolean) {
    this.connected = v;
    this.onConnectedChange?.(v);
  }

  private connect() {
    const ws = new WebSocket(buildUrl());
    this.ws = ws;
    ws.onopen = () => {
      this.setConnected(true);
      // simple heartbeat
      const iv = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) ws.send("ping");
      }, 20_000);
      ws.addEventListener("close", () => clearInterval(iv));
    };
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as WsMessage;
        this.listeners.forEach((l) => l(data));
      } catch {
        /* ignore */
      }
    };
    ws.onclose = () => {
      this.setConnected(false);
      if (!this.stopped) {
        this.reconnectTimer = setTimeout(() => this.connect(), 2000);
      }
    };
    ws.onerror = () => ws.close();
  }
}

export const wsClient = new WsClient();
