"use client";

import {
  clearTokens,
  getAccessToken,
  getWsBaseUrl,
  refreshAccessToken,
} from "@/lib/api";
import { useAppStore } from "@/stores/appStore";

export class EdgePulseWsClient {
  private ws: WebSocket | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private attempt = 0;
  private stopped = false;
  private lastFrameAt = 0;
  private generation = 0;

  start(): void {
    if (!this.stopped && (this.ws || this.reconnectTimer)) return;
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.generation++;
    this.stopped = true;
    if (this.pingTimer) clearInterval(this.pingTimer);
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.pingTimer = null;
    this.reconnectTimer = null;
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    useAppStore.getState().setWsStatus("disconnected");
  }

  private connect(): void {
    if (this.stopped || typeof window === "undefined") return;
    const token = getAccessToken();
    if (!token) {
      useAppStore.getState().setWsStatus("disconnected");
      return;
    }

    useAppStore.getState().setWsStatus(this.attempt > 0 ? "reconnecting" : "connecting");
    const wsUrl = `${getWsBaseUrl()}/stream?token=${encodeURIComponent(token)}`;
    const socket = new WebSocket(wsUrl);
    const generation = ++this.generation;
    this.ws = socket;

    socket.onopen = () => {
      if (this.stopped || generation !== this.generation) { socket.close(); return; }
      this.attempt = 0;
      this.lastFrameAt = Date.now();
      if (this.pingTimer) clearInterval(this.pingTimer);
      this.pingTimer = setInterval(() => {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          if (Date.now() - this.lastFrameAt > 60000) { socket.close(); return; }
          this.ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);
    };

    socket.onmessage = (evt) => {
      if (generation !== this.generation) return;
      try {
        const msg = JSON.parse(evt.data as string) as {
          type?: string;
          payload?: Record<string, unknown>;
        };
        if (!msg || typeof msg !== "object") return;
        this.lastFrameAt = Date.now();
        if (msg.type === "connected") {
          useAppStore.getState().setWsStatus("connected");
          // The server announces readiness after subscribing to Redis.
          useAppStore.getState().handleRealtimeEvent("stream.resynced", {});
          return;
        }
        if (msg.type === "ping") {
          socket.send(JSON.stringify({ type: "pong" }));
          return;
        }
        if (
          msg.type &&
          msg.type !== "connected" &&
          msg.type !== "pong" && msg.type !== "ping"
        ) {
          useAppStore.getState().handleRealtimeEvent(msg.type, msg.payload || {});
        }
      } catch {
        // ignore malformed frames
      }
    };

    socket.onclose = async (event) => {
      if (generation !== this.generation) return;
      if (this.pingTimer) clearInterval(this.pingTimer);
      this.pingTimer = null;
      this.ws = null;
      if (this.stopped) return;
      if (event.code === 4003) { this.stopped = true; await useAppStore.getState().logout(); return; }

      if (event.code === 4001) {
        useAppStore.getState().setWsStatus("reconnecting");
        const newAccess = await refreshAccessToken();
        if (this.stopped || generation !== this.generation) return;
        if (!newAccess) {
          this.stopped = true;
          clearTokens();
          useAppStore.getState().setWsStatus("disconnected");
          void useAppStore.getState().hydrateAuth();
          return;
        }
        this.attempt = 0;
        this.reconnectTimer = setTimeout(() => { this.reconnectTimer = null; this.connect(); }, 250);
        return;
      }

      this.attempt = Math.min(4, this.attempt + 1);
      const delayMs = Math.min(15000, 1000 * 2 ** this.attempt) + Math.round(Math.random() * 300);
      useAppStore.getState().setWsStatus("reconnecting");
      this.reconnectTimer = setTimeout(() => { this.reconnectTimer = null; this.connect(); }, delayMs);
    };

    socket.onerror = () => {
      socket.close();
    };
  }
}

export const wsClient = new EdgePulseWsClient();
