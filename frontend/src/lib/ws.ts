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

  start(): void {
    this.stopped = false;
    this.connect();
  }

  stop(): void {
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
    this.ws = socket;

    socket.onopen = () => {
      this.attempt = 0;
      useAppStore.getState().setWsStatus("connected");
      if (this.pingTimer) clearInterval(this.pingTimer);
      this.pingTimer = setInterval(() => {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
          this.ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);
    };

    socket.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data as string) as {
          type?: string;
          payload?: Record<string, unknown>;
        };
        if (
          msg.type &&
          msg.type !== "connected" &&
          msg.type !== "pong"
        ) {
          useAppStore.getState().handleRealtimeEvent(msg.type, msg.payload || {});
        }
      } catch {
        // ignore malformed frames
      }
    };

    socket.onclose = async (event) => {
      if (this.pingTimer) clearInterval(this.pingTimer);
      this.pingTimer = null;
      this.ws = null;
      if (this.stopped) return;

      if (event.code === 4001) {
        useAppStore.getState().setWsStatus("reconnecting");
        const newAccess = await refreshAccessToken();
        if (this.stopped) return;
        if (!newAccess) {
          this.stopped = true;
          clearTokens();
          useAppStore.getState().setWsStatus("disconnected");
          void useAppStore.getState().hydrateAuth();
          return;
        }
        this.attempt = 0;
        this.reconnectTimer = setTimeout(() => this.connect(), 250);
        return;
      }

      this.attempt = Math.min(4, this.attempt + 1);
      const delayMs = Math.min(15000, 1000 * 2 ** this.attempt);
      useAppStore.getState().setWsStatus("reconnecting");
      this.reconnectTimer = setTimeout(() => this.connect(), delayMs);
    };

    socket.onerror = () => {
      socket.close();
    };
  }
}

export const wsClient = new EdgePulseWsClient();
