"use client";

import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { useAppStore } from "@/stores/appStore";

export function ConnectionStatus() {
  const accounts = useAppStore((state) => state.accounts);
  const accountId = useAppStore((state) => state.selectedAccountId);
  const wsStatus = useAppStore((state) => state.wsStatus);
  const locale = useAppStore((state) => state.locale);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
  const online = accounts.some((account) => {
    const age = now - Date.parse(account.last_heartbeat_at || "");
    return (!accountId || account.id === accountId) && age >= -1000 && age <= 25000;
  });
  const isFa = locale === "fa";
  return <div className="flex flex-wrap items-center gap-1.5 text-xs" aria-live="polite">
    <Badge tone={wsStatus === "connected" ? "emerald" : "amber"}>{isFa ? (wsStatus === "connected" ? "ارتباط وب زنده" : "در انتظار ارتباط وب") : (wsStatus === "connected" ? "WebSocket Live" : "WebSocket Reconnecting")}</Badge>
    <Badge tone={online ? "emerald" : "neutral"}>{isFa ? (online ? "متاتریدر آنلاین" : "متاتریدر آفلاین") : (online ? "EA Online" : "EA Offline")}</Badge>
  </div>;
}
