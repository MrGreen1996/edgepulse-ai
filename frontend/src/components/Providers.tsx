"use client";

import { MotionConfig } from "framer-motion";
import { useEffect } from "react";

import { wsClient } from "@/lib/ws";
import { useAppStore } from "@/stores/appStore";
import { ToastContainer } from "@/components/ui/ToastContainer";

export function Providers({ children }: { children: React.ReactNode }) {
  const hydrateAuth = useAppStore((s) => s.hydrateAuth);
  const user = useAppStore((s) => s.user);
  const locale = useAppStore((s) => s.locale);

  useEffect(() => {
    void hydrateAuth();
  }, [hydrateAuth]);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === "fa" ? "rtl" : "ltr";
  }, [locale]);

  useEffect(() => {
    if (user) {
      wsClient.start();
    } else {
      wsClient.stop();
    }
    return () => {
      wsClient.stop();
    };
  }, [user?.id]);

  return <MotionConfig reducedMotion="user">{children}<ToastContainer /></MotionConfig>;
}
