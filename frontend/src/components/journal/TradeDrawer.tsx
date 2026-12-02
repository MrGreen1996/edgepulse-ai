"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  CheckCircle2,
  Clock,
  Image as ImageIcon,
  Loader2,
  Newspaper,
  PlayCircle,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { TradeReplayPlayer } from "@/components/journal/TradeReplayPlayer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiClient, PlaybookItem, TradeDetail } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatPrice, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

function computeLiveGrade(
  snapshot: Record<string, boolean>,
  playbook: PlaybookItem | undefined,
): string | null {
  const items = playbook?.checklist_items ?? [];
  if (items.length > 0) {
    let totalW = 0;
    let checkedW = 0;
    items.forEach((item) => {
      const w = item.weight || 1;
      totalW += w;
      if (snapshot[item.id] || snapshot[item.label]) checkedW += w;
    });
    if (totalW <= 0) return null;
    const pct = (checkedW / totalW) * 100;
    if (pct >= 90) return "A+";
    if (pct >= 75) return "A";
    if (pct >= 50) return "B";
    return "C";
  }
  const vals = Object.values(snapshot);
  if (vals.length === 0) return null;
  const pct = (vals.filter(Boolean).length / vals.length) * 100;
  if (pct >= 90) return "A+";
  if (pct >= 75) return "A";
  if (pct >= 50) return "B";
  return "C";
}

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

  const [activeTab, setActiveTab] = useState<"details" | "replay">("details");
  const [detail, setDetail] = useState<TradeDetail | null>(null);
  const [playbooks, setPlaybooks] = useState<PlaybookItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedBanner, setSavedBanner] = useState(false);

  const [setupId, setSetupId] = useState<string>("");
  const [checklistState, setChecklistState] = useState<Record<string, boolean>>({});
  const [htfBias, setHtfBias] = useState<"BULLISH" | "BEARISH" | "NEUTRAL" | "">("");
  const [confidence, setConfidence] = useState<string>("80");
  const [emotionBefore, setEmotionBefore] = useState<string>("CALM");
  const [emotionDuring, setEmotionDuring] = useState<string>("CALM");
  const [emotionAfter, setEmotionAfter] = useState<string>("SATISFIED");
  const [errorCategory, setErrorCategory] = useState<"NONE" | "SYSTEMIC_STOP" | "HUMAN_ERROR">("NONE");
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
    setActiveTab("details");

    Promise.all([
      apiClient.getTradeDetail(tradeId),
      apiClient.listPlaybooks(true).catch(() => ({ data: { items: [] } })),
    ])
      .then(([tradeRes, pbRes]) => {
        if (cancelled) return;
        const d = tradeRes.data;
        setDetail(d);
        setPlaybooks(pbRes.data.items);
        setSetupId(d.journal_entry?.setup_id || "");

        const rawSnap = d.journal_entry?.checklist_snapshot;
        const nextSnap: Record<string, boolean> = {};
        if (rawSnap && typeof rawSnap === "object") {
          Object.entries(rawSnap).forEach(([k, v]) => {
            if (k !== "checked_ids") nextSnap[k] = Boolean(v);
          });
        }
        setChecklistState(nextSnap);
        setHtfBias(d.journal_entry?.htf_bias || "");
        setConfidence(
          d.journal_entry?.confidence_pct !== null && d.journal_entry?.confidence_pct !== undefined
            ? String(d.journal_entry.confidence_pct)
            : "80",
        );
        setEmotionBefore(d.journal_entry?.emotion_before?.[0] || "CALM");
        setEmotionDuring(d.journal_entry?.emotion_during?.[0] || "CALM");
        setEmotionAfter(d.journal_entry?.emotion_after?.[0] || "SATISFIED");
        const errCat = (d.journal_entry?.error_category || "NONE") as "NONE" | "SYSTEMIC_STOP" | "HUMAN_ERROR";
        setErrorCategory(errCat);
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

  const selectedPlaybook = useMemo(
    () => playbooks.find((pb) => pb.id === setupId),
    [playbooks, setupId],
  );

  const previewGrade = useMemo(() => {
    if (selectedPlaybook && selectedPlaybook.checklist_items.length > 0) {
      return computeLiveGrade(checklistState, selectedPlaybook);
    }
    return detail?.journal_entry?.setup_grade || null;
  }, [selectedPlaybook, checklistState, detail]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tradeId) return;
    setSaving(true);
    setSavedBanner(false);
    try {
      const res = await apiClient.patchTradeJournal(tradeId, {
        setup_id: setupId || null,
        checklist_snapshot: Object.keys(checklistState).length > 0 ? checklistState : null,
        htf_bias: htfBias || null,
        confidence_pct: confidence ? Number(confidence) : null,
        emotion_before: emotionBefore ? [emotionBefore] : null,
        emotion_during: emotionDuring ? [emotionDuring] : null,
        emotion_after: emotionAfter ? [emotionAfter] : null,
        error_category: errorCategory,
        sl_reason: slReason || null,
        tp_reason: tpReason || null,
        notes_text: notes || null,
        completed_via: "WEB",
      });
      setDetail((prev) => (prev ? { ...prev, journal_entry: res.data } : prev));
      setSavedBanner(true);
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const regimeName =
    detail?.market_regime && typeof detail.market_regime === "object"
      ? String((detail.market_regime as Record<string, unknown>).regime || "UNKNOWN")
      : null;
  const isNewsTrade =
    detail?.news_proximity && typeof detail.news_proximity === "object"
      ? Boolean((detail.news_proximity as Record<string, unknown>).is_news_trade)
      : false;
  const nearestNewsTitle =
    detail?.news_proximity && typeof detail.news_proximity === "object"
      ? String((detail.news_proximity as Record<string, unknown>).nearest_event_title || "")
      : "";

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
            className="relative z-10 w-full max-w-3xl bg-[#0B101C] border-s border-[#1E293B] h-full overflow-y-auto p-6 space-y-5"
          >
            <div className="flex items-center justify-between border-b border-[#1E293B] pb-4">
              <div>
                <h2 className="text-base font-bold text-slate-100">{t.journal.drawerTitle}</h2>
                {detail && (
                  <div className="text-xs text-slate-400 font-num mt-0.5 flex flex-wrap items-center gap-2">
                    <span>
                      #{detail.broker_ticket} • {detail.symbol} • {detail.direction}
                    </span>
                    {regimeName && <Badge tone="cyan">{regimeName}</Badge>}
                    {isNewsTrade && (
                      <Badge tone="amber">
                        <Newspaper className="w-3 h-3 me-1 inline" />
                        {nearestNewsTitle || "NEWS WINDOW"}
                      </Badge>
                    )}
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

            {/* Sub-Tab Switcher: Details & Journal vs Candle Replay */}
            <div className="flex items-center gap-2 border-b border-[#1E293B] pb-3">
              <button
                type="button"
                onClick={() => setActiveTab("details")}
                className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer transition-colors ${
                  activeTab === "details"
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                    : "text-slate-400 hover:text-slate-200 border border-transparent"
                }`}
              >
                <Activity className="w-3.5 h-3.5" />
                <span>{t.journal.detailsTab}</span>
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("replay")}
                className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer transition-colors ${
                  activeTab === "replay"
                    ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                    : "text-slate-400 hover:text-slate-200 border border-transparent"
                }`}
              >
                <PlayCircle className="w-3.5 h-3.5" />
                <span>{t.journal.replayTab}</span>
              </button>
            </div>

            {activeTab === "replay" ? (
              <TradeReplayPlayer tradeId={tradeId} />
            ) : loading && !detail ? (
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

                {/* Post-Exit Stop-Hunt / Left-on-Table Diagnostics */}
                {detail.post_exit_analyses && detail.post_exit_analyses.length > 0 && (
                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      {t.journal.postExitTitle}
                    </h3>
                    <div className="space-y-2">
                      {detail.post_exit_analyses.map((pe) => (
                        <div
                          key={pe.id}
                          className="rounded-xl border border-[#1E293B] bg-[#111827]/70 p-3 space-y-1 text-xs"
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-2">
                              <Badge tone={pe.hit_tp_after_sl ? "crimson" : "cyan"}>{pe.window_type}</Badge>
                              {pe.hit_tp_after_sl && <Badge tone="crimson">STOP HUNT</Badge>}
                            </div>
                            <span className="font-num text-slate-400">
                              {pe.bars_evaluated} bars | LOT: {pe.left_on_table_r ?? 0}R
                            </span>
                          </div>
                          {pe.ai_micro_report && <p className="text-slate-300">{pe.ai_micro_report}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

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
                    <div className="flex items-center gap-2">
                      {previewGrade && (
                        <Badge tone={previewGrade.startsWith("A") ? "emerald" : previewGrade === "B" ? "amber" : "crimson"}>
                          {t.journal.setupGrade}: {previewGrade}
                        </Badge>
                      )}
                      {detail.journal_entry?.completed_via && (
                        <Badge tone="cyan">{detail.journal_entry.completed_via}</Badge>
                      )}
                    </div>
                  </div>

                  {savedBanner && (
                    <div className="rounded-xl bg-emerald-500/15 border border-emerald-500/30 px-3 py-2 text-xs text-emerald-300 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      <span>{t.journal.savedMsg}</span>
                    </div>
                  )}

                  {/* Playbook Selector & Checklist */}
                  <div className="space-y-3 rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.playbookSelect}</label>
                      <select
                        value={setupId}
                        onChange={(e) => setSetupId(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="">{t.journal.noPlaybook}</option>
                        {playbooks.map((pb) => (
                          <option key={pb.id} value={pb.id}>
                            {pb.name} {pb.style_category ? `(${pb.style_category})` : ""}
                          </option>
                        ))}
                      </select>
                    </div>

                    {selectedPlaybook && selectedPlaybook.checklist_items.length > 0 && (
                      <div className="space-y-1.5 pt-1">
                        <div className="text-xs text-slate-400">{t.journal.checklistTitle}</div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {selectedPlaybook.checklist_items.map((item) => {
                            const checked = Boolean(checklistState[item.id]);
                            return (
                              <label
                                key={item.id}
                                className="flex items-center justify-between gap-2 rounded-lg border border-[#1E293B] bg-[#111827]/70 px-3 py-2 text-xs text-slate-200 cursor-pointer"
                              >
                                <span className="flex items-center gap-2">
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={(e) =>
                                      setChecklistState((prev) => ({
                                        ...prev,
                                        [item.id]: e.target.checked,
                                      }))
                                    }
                                    className="accent-emerald-500"
                                  />
                                  <span>{item.label}</span>
                                </span>
                                <span className="font-num text-[10px] text-slate-500">w:{item.weight}</span>
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>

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
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.errorCategory}</label>
                      <select
                        value={errorCategory}
                        onChange={(e) =>
                          setErrorCategory(e.target.value as "NONE" | "SYSTEMIC_STOP" | "HUMAN_ERROR")
                        }
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="NONE">NONE</option>
                        <option value="SYSTEMIC_STOP">SYSTEMIC_STOP</option>
                        <option value="HUMAN_ERROR">HUMAN_ERROR</option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.emotionBefore}</label>
                      <select
                        value={emotionBefore}
                        onChange={(e) => setEmotionBefore(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="CALM">CALM</option>
                        <option value="DISCIPLINED">DISCIPLINED</option>
                        <option value="FOMO">FOMO</option>
                        <option value="FEAR">FEAR</option>
                        <option value="REVENGE">REVENGE</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.emotionDuring}</label>
                      <select
                        value={emotionDuring}
                        onChange={(e) => setEmotionDuring(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="CALM">CALM</option>
                        <option value="PATIENT">PATIENT</option>
                        <option value="ANXIOUS">ANXIOUS</option>
                        <option value="GREED">GREED</option>
                        <option value="TILT">TILT</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1">{t.journal.emotionAfter}</label>
                      <select
                        value={emotionAfter}
                        onChange={(e) => setEmotionAfter(e.target.value)}
                        className="h-10 w-full rounded-xl border border-[#1E293B] bg-[#090D16] px-3 text-sm text-slate-100"
                      >
                        <option value="SATISFIED">SATISFIED</option>
                        <option value="DISCIPLINED">DISCIPLINED</option>
                        <option value="REGRET">REGRET</option>
                        <option value="FRUSTRATED">FRUSTRATED</option>
                        <option value="RELIEVED">RELIEVED</option>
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
