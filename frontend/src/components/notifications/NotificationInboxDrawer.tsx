"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Bell, CheckCheck, ExternalLink, FileText, Image as ImageIcon, Mic, Video, X } from "lucide-react";
import { useEffect } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiClient, NotificationInboxItem } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { cn, formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

function MediaIcon({ type }: { type: string }) {
  const up = (type || "TEXT").toUpperCase();
  if (up === "PHOTO") return <ImageIcon className="w-4 h-4 text-cyan-400" />;
  if (up === "VIDEO") return <Video className="w-4 h-4 text-violet-400" />;
  if (up === "VOICE") return <Mic className="w-4 h-4 text-emerald-400" />;
  if (up === "DOCUMENT") return <FileText className="w-4 h-4 text-amber-400" />;
  return <Bell className="w-4 h-4 text-slate-400" />;
}

export function NotificationInboxDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const locale = useAppStore((s) => s.locale);
  const notifications = useAppStore((s) => s.notifications);
  const unreadNotifications = useAppStore((s) => s.unreadNotifications);
  const refreshInbox = useAppStore((s) => s.refreshInbox);

  const t = dictionary[locale];
  const isFa = locale === "fa";

  useEffect(() => {
    if (open) {
      void refreshInbox();
    }
  }, [open, refreshInbox]);

  const handleMarkRead = async (item: NotificationInboxItem) => {
    if (item.is_read) return;
    try {
      await apiClient.markNotificationRead(item.id);
      await refreshInbox();
    } catch {
      // ignore transient error
    }
  };

  const handleMarkAll = async () => {
    try {
      await apiClient.markAllNotificationsRead();
      await refreshInbox();
    } catch {
      // ignore transient error
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
          />
          <motion.aside
            initial={{ x: isFa ? -360 : 360 }}
            animate={{ x: 0 }}
            exit={{ x: isFa ? -360 : 360 }}
            transition={{ type: "spring", stiffness: 260, damping: 28 }}
            className="relative z-10 w-full max-w-md bg-[#0B101C] border-s border-[#1E293B] h-full flex flex-col shadow-2xl"
          >
            <div className="p-4 border-b border-[#1E293B] flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bell className="w-4 h-4 text-cyan-400" />
                <h2 className="text-sm font-bold text-slate-100">{t.inbox.title}</h2>
                {unreadNotifications > 0 && (
                  <Badge tone="cyan" className="font-num">
                    {unreadNotifications} {t.inbox.unreadBadge}
                  </Badge>
                )}
              </div>
              <div className="flex items-center gap-1.5">
                {unreadNotifications > 0 && (
                  <Button variant="ghost" size="sm" onClick={handleMarkAll}>
                    <CheckCheck className="w-3.5 h-3.5" />
                    <span className="text-xs">{t.inbox.markAllRead}</span>
                  </Button>
                )}
                <button
                  type="button"
                  onClick={onClose}
                  aria-label="Close notifications"
                  className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-800 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {notifications.length === 0 ? (
                <div className="rounded-2xl bg-slate-900/60 border border-[#1E293B] p-6 text-center text-xs text-slate-400">
                  {t.inbox.empty}
                </div>
              ) : (
                notifications.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    aria-label={`${n.is_read ? "" : (isFa ? "خوانده نشده: " : "Unread: ")}${n.title}`}
                    onClick={() => handleMarkRead(n)}
                    className={cn(
                      "w-full text-start rounded-2xl p-3.5 border transition-colors cursor-pointer space-y-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400",
                      n.is_read
                        ? "bg-slate-900/50 border-[#1E293B] opacity-80"
                        : "bg-cyan-500/10 border-cyan-500/35",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <MediaIcon type={n.media_type} />
                        <span className="text-xs font-semibold text-slate-100 truncate">
                          {n.title}
                        </span>
                      </div>
                      <Badge tone={n.is_read ? "neutral" : "emerald"}>
                        {formatEnumLabel(locale, "media_type", n.media_type)}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                      {n.body_text}
                    </p>
                    {n.media_url && n.media_type === "PHOTO" && (
                      <img
                        src={n.media_url}
                        alt={n.media_filename || n.title}
                        className="w-full max-h-48 object-cover rounded-xl border border-[#1E293B]"
                      />
                    )}
                    {n.media_url && n.media_type !== "PHOTO" && (
                      <a
                        href={n.media_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 text-xs text-cyan-400 hover:underline"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                        <span>{n.media_filename || formatEnumLabel(locale, "media_type", n.media_type)}</span>
                      </a>
                    )}
                    <div className="text-[10px] font-num text-slate-500">
                      {formatDateTime(n.created_at, locale)}
                    </div>
                  </button>
                ))
              )}
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}
