"use client";

import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Clock, Image as ImageIcon, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, TradeDetail } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatPrice, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export function TradeDrawer({
  tradeId,
  onClose,
  onSaved,
}: {
  tradeId: string | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const locale = useAppStore((s) => s.locale);
  const lastEventAt = useAppStore((s) => s.lastEventAt);
  const t = dictionary[locale];

  const [detail, setDetail] = useState<TradeDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedBanner, setSavedBanner] = useState(false);

  const [htfBias, setHtfBias] = useState<"BULLISH" | "BEARISH" | "NEUTRAL" | "">("");
  const [confidence, setConfidence] = useState<string>("80");
  const [emotion, setEmotion] = useState<string>("CALM");
  const [slReason, setSlReason] = useState("");
  const [tpReason, setTpReason] = useState("");
  const [notes, setNotes] = useState("");

  useEffect(() => {
    if (!tradeId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setSavedBanner(false);
    apiClient
      .getTradeDetail(tradeId)
      .then((res) => {
        if (cancelled) return;
        const d = res.data;
        setDetail(d);
        setHtfBias(d.journal_entry?.htf_bias || "");
        setConfidence(
          d.journal_entry?.confidence_pct !== null && d.journal_entry?.confidence_pct !== undefined
            ? String(d.journal_entry.confidence_pct)
            : "80",
        );
        setEmotion(d.journal_entry?.emotion_before?.[0] || "CALM");
        setSlReason(d.journal_entry?.sl_reason || "");
        setTpReason(d.journal_entry?.tp_reason || "");
        setNotes(d.journal_entry?.notes_text || "");
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tradeId, lastEventAt]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tradeId) return;
    setSaving(true);
    setSavedBanner(false);
    try {
      await apiClient.patchTradeJournal(tradeId, {
        htf_bias: htfBias || null,
        confidence_pct: confidence ? Number(confidence) : null,
        emotion_before: emotion ? [emotion] : null,
        sl_reason: slReason || null,
        tp_reason: tpReason || null,
        notes_text: notes || null,
        completed_via: "WEB",
      });
      setSavedBanner(true);
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  return (
    <AnimatePresence>
      {tradeId && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/70 backdrop-blur-sm"
          />

          <motion.div
            initial={{ x: locale === "fa" ? "-100%" : "100%" }}
            animate={{ x: 0 }}
            exit={{ x: locale === "fa" ? "-100%" : "100%" }}
            transition={{ type: "spring", stiffness: 260, damping: 28 }}
            className="relative z-10 w-full max-w-2xl bg-[#0B101C] border-s border-[#1E293B] h-full overflow-y-auto p-6 space-y-6"
          >
            <div className="flex items-center justify-between border-b border-[#1E293B] pb-4">
              <div>
                <h2 className="text-base font-bold text-slate-100">{t.journal.drawerTitle}</h2>
                {detail && (
                  <div className="text-xs text-slate-400 font-num mt-0.5">
                    #{detail.broker_ticket} • {detail.symbol} • {detail.direction}
                  </div>
                )}
              </div>
              <button
                type="button"
                aria-label="Close trade detail"
                onClick={onClose}
                className="p-2 rounded-xl border border-[#1E293B] text-slate-300 hover:bg-slate-800 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {loading && !detail ? (
              <div className="py-12 flex justify-center">
                <Loader2 className="w-6 h-6 text-cyan-400 animate-spin" />
              </div>
            ) : detail ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="glass-card rounded-xl p-3">
                    <div className="text-[11px] text-slate-400">{t.journal.pnl}</div>
                    <div
                      className={`text-sm font-bold font-num mt-1 ${
                        Number(detail.net_pnl || 0) >= 0 ? "text-emerald-400" : "text-red-400"
                      }`}
                    >
                      {formatMoney(detail.net_pnl)}
                    </div>
                  </div>
                  <div className="glass-card rounded-xl p-3">
                    <div className="text-[11px] text-slate-400">{t.journal.rrTriple}</div>
                    <div className="text-xs font-num text-slate-200 mt-1">
                      {formatR(detail.rr_planned)} / {formatR(detail.rr_realized)} /{" "}
                      {formatR(detail.rr_max_potential)}
                    </div>
                  </div>
                  <div className="glass-card rounded-xl p-3">
                    <div className="text-[11px] text-slate-400">{t.journal.mfeMae}</div>
                    <div className="text-xs font-num text-slate-200 mt-1">
                      +{detail.mfe_pips || "0"} / -{detail.mae_pips || "0"}
                    </div>
                  </div>
                  <div className="glass-card rounded-xl p-3">
                    <div className="text-[11px] text-slate-400">{t.journal.entryExit}</div>
                    <div className="text-xs font-num text-slate-200 mt-1">
                      {formatPrice(detail.actual_entry_price)} → {formatPrice(detail.exit_price)}
                    </div>
                  </div>
                </div>

                {/* Interventions Timeline */}
                <div className="space-y-2.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {t.journal.interventions}
                  </h3>
                  {detail.interventions.length === 0 ? (
                    <div className="text-xs text-slate-500 rounded-xl border border-[#1E293B] p-3">
                      {t.journal.noInterventions}
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {detail.interventions.map((iv) => (
                        <div
                          key={iv.id}
                          className="rounded-xl border border-[#1E293B] bg-[#111827]/70 p-3 flex items-center justify-between gap-2 text-xs"
                        >
                          <div className="flex items-center gap-2">
                            <Clock className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                            <Badge tone={iv.intervention_type === "SL_WIDENED" ? "crimson" : "amber"}>
                              {iv.intervention_type}
                            </Badge>
                            <span className="font-num text-slate-300">
                              SL: {formatPrice(iv.old_sl)} → {formatPrice(iv.new_sl)}
                            </span>
                          </div>
                          <span className="font-num text-slate-500">
                            {formatDateTime(iv.event_time, locale)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Screenshots Gallery */}
                <div className="space-y-2.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {t.journal.screenshots}
                  </h3>
                  {detail.media.length === 0 ? (
                    <div className="text-xs text-slate-500 rounded-xl border border-[#1E293B] p-3 flex items-center gap-2">
                      <ImageIcon className="w-4 h-4" />
                      <span>{t.journal.noMedia}</span>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {detail.media.map((m) => (
                        <div
                          key={m.id}
                          className="rounded-xl border border-[#1E293B] bg-[#090D16] overflow-hidden"
                        >
                          {m.signed_url ? (
                            <img
                              src={m.signed_url}
                              alt={`${detail.symbol} ${m.media_type}`}
                              loading="lazy"
                              className="w-full h-44 object-cover"
                            />
                          ) : (
                            <div className="h-44 flex items-center justify-center text-xs text-slate-500">
                              {m.storage_path}
                            </div>
                          )}
                          <div className="px-3 py-2 flex items-center justify-between text-[11px] text-slate-400">
                            <span>
                              {m.media_type} {m.timeframe ? `(${m.timeframe})` : ""}
                            </span>
                            <span className="font-num">{formatDateTime(m.captured_at, locale)}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Quick Journal Form */}
                <form onSubmit={handleSave} className="glass-card rounded-2xl p-4 space-y-4">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-100">{t.journal.quickJournal}</h3>
                    {detail.journal_entry?.completed_via && (
                      <Badge tone="cyan">{detail.journal_entry.completed_via}</Badge>
                    )}
                  </div>

                  {savedBanner && (
                    <div className="rounded-xl bg-emerald-500/15 border border-emerald-500/30 px-3 py-2 text-xs text-emerald-300 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span>{t.journal.savedMsg}</span>
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.htfBias}</label>
                      <select
                        value={htfBias}
                        onChange={(e) =>
                          setHtfBias(e.target.value as "BULLISH" | "BEARISH" | "NEUTRAL" | "")
                        }
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="">—</option>
                        <option value="BULLISH">BULLISH</option>
                        <option value="BEARISH">BEARISH</option>
                        <option value="NEUTRAL">NEUTRAL</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.confidence}</label>
                      <Input
                        type="number"
                        min={0}
                        max={100}
                        value={confidence}
                        onChange={(e) => setConfidence(e.target.value)}
                      />
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1">
                        {t.journal.emotionBefore}
                      </label>
                      <select
                        value={emotion}
                        onChange={(e) => setEmotion(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="CALM">CALM</option>
                        <option value="DISCIPLINED">DISCIPLINED</option>
                        <option value="FOMO">FOMO</option>
                        <option value="FEAR">FEAR</option>
                        <option value="REVENGE">REVENGE</option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.slReason}</label>
                      <Input value={slReason} onChange={(e) => setSlReason(e.target.value)} />
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.tpReason}</label>
                      <Input value={tpReason} onChange={(e) => setTpReason(e.target.value)} />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs text-slate-400 mb-1">{t.journal.notes}</label>
                    <textarea
                      rows={3}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      className="w-full rounded-xl border border-[#1E293B] bg-[#090D16]/80 p-3 text-sm text-slate-100 focus:border-cyan-500/70 focus:outline-none"
                    />
                  </div>

                  <Button type="submit" disabled={saving} className="w-full">
                    {saving ? t.journal.saving : t.journal.saveJournal}
                  </Button>
                </form>
              </>
            ) : null}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
