"use client";

import { create } from "zustand";

export type ToastTone = "success" | "error" | "info" | "warning";
export interface ToastMessage { id: string; tone: ToastTone; message: string }
interface ToastState {
  toasts: ToastMessage[];
  push: (tone: ToastTone, message: string) => string;
  dismiss: (id: string) => void;
}
const timers = new Map<string, ReturnType<typeof setTimeout>>();
let sequence = 0;

export const useToastStore = create<ToastState>((set, get) => ({
  toasts: [],
  dismiss: (id) => {
    clearTimeout(timers.get(id));
    timers.delete(id);
    set((state) => ({ toasts: state.toasts.filter((item) => item.id !== id) }));
  },
  push: (tone, text) => {
    const message = text.trim();
    if (!message) return "";
    const duplicate = get().toasts.find((item) => item.tone === tone && item.message === message);
    if (duplicate) return duplicate.id;
    const id = `toast-${++sequence}`;
    const evicted = get().toasts.length >= 4 ? get().toasts[0] : null;
    if (evicted) get().dismiss(evicted.id);
    set((state) => ({ toasts: [...state.toasts, { id, tone, message }] }));
    timers.set(id, setTimeout(() => get().dismiss(id), 4000));
    return id;
  },
}));

export const toast = {
  success: (message: string) => useToastStore.getState().push("success", message),
  error: (message: string) => useToastStore.getState().push("error", message),
  info: (message: string) => useToastStore.getState().push("info", message),
  warning: (message: string) => useToastStore.getState().push("warning", message),
  dismiss: (id: string) => useToastStore.getState().dismiss(id),
};

export function cancelledFeedback(): void {
  toast.info(typeof document !== "undefined" && document.documentElement.lang === "fa" ? "تغییرات لغو شد" : "Changes cancelled");
}
