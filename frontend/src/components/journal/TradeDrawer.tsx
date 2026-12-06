"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  Award,
  CheckCircle2,
  Clock,
  Eye,
  Image as ImageIcon,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  Newspaper,
  PlayCircle,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { TradeReplayPlayer } from "@/components/journal/TradeReplayPlayer";
import { ExitReasonSelector } from "@/components/journal/ExitReasonSelector";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { StyledSelect } from "@/components/ui/StyledSelect";
import { apiClient, PlaybookItem, TradeDetail } from "@/lib/api";
import { dictionary, exitReasonLabels, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime, formatMoney, formatPrice, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";
import { cancelledFeedback, toast } from "@/stores/toastStore";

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
  const realtimeVersion = useAppStore((s) => s.realtimeVersion);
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
  const [exitReason, setExitReason] = useState("");
  const [exitReasonCustom, setExitReasonCustom] = useState("");
  const [resetVersion, setResetVersion] = useState(0);
  const dirtyRef = useRef(false);

  const [recording, setRecording] = useState(false);
  const [voiceLoading, setVoiceLoading] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const [visionLoading, setVisionLoading] = useState(false);
  const [visionError, setVisionError] = useState<string | null>(null);
  const [shotLoading, setShotLoading] = useState(false);
  const [shotMsg, setShotMsg] = useState<string | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!tradeId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setDetail(null);
    dirtyRef.current = false;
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
        setExitReason(d.journal_entry?.exit_reason || "");
        setExitReasonCustom(d.journal_entry?.exit_reason_custom || "");
        setNotes(d.journal_entry?.notes_text || "");
      })
      .catch((error: unknown) => toast.error(error instanceof Error ? error.message : (locale === "fa" ? "بارگذاری معامله ناموفق بود" : "Unable to load trade")))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tradeId, resetVersion]);

  useEffect(() => {
    const event = useAppStore.getState().lastRealtimeEvent;
    if (!tradeId || !event || event.type === "ea.heartbeat" || (event.payload.trade_id && event.payload.trade_id !== tradeId)) return;
    if (!/^(trade\.|journal\.|mentor\.|stream\.)/.test(event.type)) return;
    let cancelled = false;
    void apiClient.getTradeDetail(tradeId).then(({ data }) => {
      if (cancelled) return;
      setDetail(data);
      if (!dirtyRef.current) {
        // Refresh editable fields through the same initialization path only
        // when it cannot discard an unsaved local draft.
        setResetVersion((version) => version + 1);
      } else if (event.type === "journal.updated") {
        toast.info(locale === "fa" ? "ژورنال همگام شد؛ پیش‌نویس شما حفظ شده است" : "Journal synced; your unsaved draft is preserved");
      }
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [tradeId, realtimeVersion]);

  const cancelChanges = () => {
    dirtyRef.current = false;
    setResetVersion((version) => version + 1);
    cancelledFeedback();
  };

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
    if (saving) return;
    if (exitReason === "CUSTOM" && !exitReasonCustom.trim()) {
      toast.warning(locale === "fa" ? "لطفاً دلیل خروج را وارد کنید" : "Please enter an exit reason");
      return;
    }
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
        exit_reason: exitReason || null,
        exit_reason_custom: exitReason === "CUSTOM" ? exitReasonCustom.trim() : null,
        notes_text: notes || null,
        completed_via: "WEB",
      });
      setDetail((prev) => (prev ? { ...prev, journal_entry: res.data } : prev));
      setSavedBanner(true);
      dirtyRef.current = false;
      onSaved();
    } catch {
      // apiRequest reports the error and the draft remains available to retry.
    } finally {
      setSaving(false);
    }
  };

  const processAudioBlob = async (blob: Blob, filename: string) => {
    if (!tradeId) return;
    setVoiceLoading(true);
    setVoiceError(null);
    try {
      const res = await apiClient.voiceToJournal(blob, filename, tradeId);
      const v = res.data;
      if (v.setup_id) setSetupId(v.setup_id);
      if (v.htf_bias) setHtfBias(v.htf_bias);
      if (v.confidence_pct !== null && v.confidence_pct !== undefined) {
        setConfidence(String(v.confidence_pct));
      }
      if (v.emotion_before?.[0]) setEmotionBefore(v.emotion_before[0]);
      if (v.emotion_during?.[0]) setEmotionDuring(v.emotion_during[0]);
      if (v.emotion_after?.[0]) setEmotionAfter(v.emotion_after[0]);
      if (v.sl_reason) setSlReason(v.sl_reason);
      if (v.tp_reason) setTpReason(v.tp_reason);
      if (v.notes_text || v.transcript) setNotes(v.notes_text || v.transcript);
      if (v.error_category === "NONE" || v.error_category === "SYSTEMIC_STOP" || v.error_category === "HUMAN_ERROR") {
        setErrorCategory(v.error_category);
      }
      const refreshed = await apiClient.getTradeDetail(tradeId);
      setDetail(refreshed.data);
      setSavedBanner(true);
      onSaved();
    } catch (err) {
      setVoiceError(err instanceof Error ? err.message : "Voice transcription failed");
    } finally {
      setVoiceLoading(false);
    }
  };

  const handleToggleMic = async () => {
    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }
    setVoiceError(null);
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setVoiceError("Microphone recording not supported in this browser; please upload an audio file.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
        void processAudioBlob(blob, "voice-note.webm");
      };
      mediaRecorderRef.current = rec;
      rec.start();
      setRecording(true);
    } catch (err) {
      setVoiceError(err instanceof Error ? err.message : "Microphone permission denied");
    }
  };

  const handleRunVisionAudit = async () => {
    if (!tradeId) return;
    setVisionLoading(true);
    setVisionError(null);
    try {
      await apiClient.runVisionAudit(tradeId);
      const refreshed = await apiClient.getTradeDetail(tradeId);
      setDetail(refreshed.data);
      onSaved();
    } catch (err) {
      setVisionError(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "خطا در ممیزی هوشمند تصویر"
            : "Vision audit failed",
      );
    } finally {
      setVisionLoading(false);
    }
  };

  const handleRequestScreenshot = async () => {
    if (!tradeId) return;
    setShotLoading(true);
    setShotMsg(null);
    try {
      await apiClient.requestTradeScreenshot(tradeId);
      setShotMsg(
        locale === "fa"
          ? "دستور عکسبرداری برای متاتریدر ثبت شد؛ طی چند ثانیه تصویر نمودار بارگذاری می‌شود."
          : "Screenshot command queued for MetaTrader; chart image will arrive shortly.",
      );
    } catch (err) {
      setShotMsg(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "خطا در ارسال دستور تصویر نمودار"
            : "Failed requesting chart screenshot",
      );
    } finally {
      setShotLoading(false);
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
            className="relative z-10 w-full sm:max-w-3xl bg-[#0B101C] border-s border-[#1E293B] h-[100dvh] max-h-[100dvh] flex flex-col overflow-hidden"
          >
            {/* Sticky Drawer Header & 2-Tab Switcher */}
            <div className="shrink-0 p-4 sm:p-5 border-b border-[#1E293B] bg-[#0B101C]/95 backdrop-blur-md space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <h2 className="text-base font-bold text-slate-100">{t.journal.drawerTitle}</h2>
                  {detail && (
                    <div className="text-xs text-slate-400 font-num mt-0.5 flex flex-wrap items-center gap-1.5">
                      <span>
                        #{detail.broker_ticket} • {detail.symbol} • {formatEnumLabel(locale, "direction", detail.direction)}
                      </span>
                      {detail.discipline_score !== null && detail.discipline_score !== undefined && (
                        <Badge tone={detail.discipline_score >= 80 ? "emerald" : detail.discipline_score >= 55 ? "amber" : "crimson"}>
                          <Award className="w-3 h-3 me-1 inline" />
                          {t.journal.disciplineScore}: {detail.discipline_score}/100
                        </Badge>
                      )}
                      {regimeName && <Badge tone="cyan">{formatEnumLabel(locale, "regime", regimeName)}</Badge>}
                      {isNewsTrade && (
                        <Badge tone="amber">
                          <Newspaper className="w-3 h-3 me-1 inline" />
                          {nearestNewsTitle || (locale === "fa" ? "پنجره خبر" : "News Window")}
                        </Badge>
                      )}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  aria-label={locale === "fa" ? "بستن پنجره معامله" : "Close trade detail"}
                  onClick={onClose}
                  className="p-2 rounded-xl border border-[#1E293B] text-slate-300 hover:bg-slate-800 cursor-pointer shrink-0"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <SegmentedControl
                layoutId="trade-drawer-tabs"
                columns={2}
                value={activeTab}
                onChange={(val) => setActiveTab(val as "details" | "replay")}
                options={[
                  {
                    value: "details",
                    label: t.journal.detailsTab,
                    icon: <Activity className="w-3.5 h-3.5" />,
                    tone: "emerald",
                  },
                  {
                    value: "replay",
                    label: t.journal.replayTab,
                    icon: <PlayCircle className="w-3.5 h-3.5" />,
                    tone: "cyan",
                  },
                ]}
              />
            </div>

            {/* Scrollable Body */}
            <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden p-4 sm:p-6 pb-8 space-y-5">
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
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <Badge tone={pe.hit_tp_after_sl ? "crimson" : "cyan"}>{pe.window_type}</Badge>
                              {pe.hit_tp_after_sl && (
                                <Badge tone="crimson">{locale === "fa" ? "شکار حد ضرر" : "Stop Hunt"}</Badge>
                              )}
                            </div>
                            <span className="font-num text-slate-400">
                              {pe.bars_evaluated} {locale === "fa" ? "کندل" : "bars"} | {locale === "fa" ? "سود جاگذاشته:" : "Left on Table:"} {pe.left_on_table_r ?? 0}R
                            </span>
                          </div>
                          {(locale === "fa" ? pe.ai_micro_report_fa || pe.ai_micro_report : pe.ai_micro_report_en || pe.ai_micro_report) && (
                            <p className="text-slate-300">
                              {locale === "fa"
                                ? pe.ai_micro_report_fa || pe.ai_micro_report
                                : pe.ai_micro_report_en || pe.ai_micro_report}
                            </p>
                          )}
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
                          className="rounded-xl border border-[#1E293B] bg-[#111827]/70 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <Clock className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                            <Badge tone={iv.intervention_type === "SL_WIDENED" ? "crimson" : "amber"}>
                              {formatEnumLabel(locale, "intervention", iv.intervention_type)}
                            </Badge>
                            <span className="font-num text-slate-300">
                              {locale === "fa" ? "حد ضرر:" : "SL:"} {formatPrice(iv.old_sl)} → {formatPrice(iv.new_sl)}
                            </span>
                          </div>
                          <span className="font-num text-slate-500 shrink-0">
                            {formatDateTime(iv.event_time, locale)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Screenshots Gallery & Vision AI Audit */}
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      {t.journal.screenshots}
                    </h3>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        isLoading={shotLoading}
                        onClick={() => handleRequestScreenshot()}
                        className="gap-1.5 text-xs"
                      >
                        {shotLoading ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : (
                          <ImageIcon className="w-3.5 h-3.5 text-emerald-400" />
                        )}
                        <span>
                          {locale === "fa" ? "دریافت تصویر نمودار از متاتریدر" : "Request Chart Screenshot"}
                        </span>
                      </Button>
                      {detail.media.length > 0 && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={visionLoading}
                          onClick={() => handleRunVisionAudit()}
                          className="gap-1.5 text-xs"
                        >
                          {visionLoading ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Eye className="w-3.5 h-3.5 text-cyan-400" />
                          )}
                          <span>{visionLoading ? t.journal.auditing : t.journal.runVisionAudit}</span>
                        </Button>
                      )}
                    </div>
                  </div>
                  {shotMsg && (
                    <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
                      {shotMsg}
                    </div>
                  )}
                  {visionError && (
                    <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                      {visionError}
                    </div>
                  )}
                  {detail.journal_entry?.ai_vision_audit && (
                    <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/5 p-3 space-y-2 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-cyan-200">{t.journal.visionAudit}</span>
                        <div className="flex items-center gap-2">
                          <Badge
                            tone={
                              detail.journal_entry.ai_vision_audit.verdict === "ALIGNED"
                                ? "emerald"
                                : detail.journal_entry.ai_vision_audit.verdict === "PARTIAL"
                                  ? "amber"
                                  : "crimson"
                            }
                          >
                            {formatEnumLabel(locale, "verdict", detail.journal_entry.ai_vision_audit.verdict)}
                          </Badge>
                          <Badge tone="cyan" className="font-num">
                            {detail.journal_entry.ai_vision_audit.alignment_score}/100
                          </Badge>
                        </div>
                      </div>
                      <p className="text-slate-200">
                        {locale === "fa"
                          ? detail.journal_entry.ai_vision_audit.coaching_note_fa
                          : detail.journal_entry.ai_vision_audit.coaching_note_en}
                      </p>
                      {detail.journal_entry.ai_vision_audit.visual_observations?.length > 0 && (
                        <ul className="list-disc list-inside text-slate-400 space-y-0.5">
                          {detail.journal_entry.ai_vision_audit.visual_observations.map((obs, idx) => (
                            <li key={idx}>{obs}</li>
                          ))}
                        </ul>
                      )}
                      {detail.journal_entry.ai_vision_audit.rule_violations?.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {detail.journal_entry.ai_vision_audit.rule_violations.map((rv, idx) => (
                            <Badge key={idx} tone="crimson">
                              {rv}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                  {detail.media.length === 0 ? (
                    <div className="text-xs text-slate-400 rounded-xl border border-[#1E293B] bg-[#090D16]/60 p-3 flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-2">
                        <ImageIcon className="w-4 h-4 text-slate-500" />
                        <span>{t.journal.noMedia}</span>
                      </span>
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

                {/* Mentor Feedback Section */}
                <div className="space-y-2.5">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                    <MessageSquare className="w-3.5 h-3.5 text-cyan-400" />
                    <span>{t.journal.mentorComments}</span>
                  </h3>
                  {!detail.mentor_comments || detail.mentor_comments.length === 0 ? (
                    <div className="text-xs text-slate-500 rounded-xl border border-[#1E293B] p-3">
                      {t.journal.noMentorComments}
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {detail.mentor_comments.map((mc) => (
                        <div
                          key={mc.id}
                          className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 space-y-1 text-xs"
                        >
                          <div className="flex items-center justify-between text-emerald-300 font-semibold">
                            <span>{mc.mentor_name}</span>
                            {mc.created_at && (
                              <span className="font-num text-[11px] text-slate-400">
                                {formatDateTime(mc.created_at, locale)}
                              </span>
                            )}
                          </div>
                          <p className="text-slate-200">{mc.comment_text}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Quick Journal Form */}
                  <form id="trade-journal-form" onSubmit={handleSave} onChangeCapture={() => { dirtyRef.current = true; }} onClickCapture={() => { dirtyRef.current = true; }} className="glass-card rounded-2xl p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-100">{t.journal.quickJournal}</h3>
                    <div className="flex flex-wrap items-center gap-2">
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

                  {/* Voice-to-Journal AI Toolbar */}
                  <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-slate-300">{t.journal.voiceJournal}</span>
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant={recording ? "danger" : "secondary"}
                          isLoading={voiceLoading}
                          onClick={() => handleToggleMic()}
                          className="gap-1.5 text-xs"
                        >
                          {voiceLoading ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : recording ? (
                            <MicOff className="w-3.5 h-3.5" />
                          ) : (
                            <Mic className="w-3.5 h-3.5 text-emerald-400" />
                          )}
                          <span>{recording ? t.journal.stopRecord : t.journal.voiceJournal}</span>
                        </Button>
                        <input
                          ref={audioInputRef}
                          type="file"
                          accept="audio/*"
                          className="hidden"
                          onChange={(ev) => {
                            const f = ev.target.files?.[0];
                            if (f) void processAudioBlob(f, f.name);
                            ev.target.value = "";
                          }}
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={voiceLoading}
                          onClick={() => audioInputRef.current?.click()}
                          className="gap-1.5 text-xs"
                        >
                          <Upload className="w-3.5 h-3.5" />
                          <span>{t.journal.uploadAudio}</span>
                        </Button>
                      </div>
                    </div>
                    {voiceError && <p className="text-[11px] text-red-400">{voiceError}</p>}
                    {detail.journal_entry?.voice_transcript && (
                      <p className="text-[11px] text-slate-400 bg-[#111827] rounded-lg px-2.5 py-1.5">
                        {detail.journal_entry.voice_transcript}
                      </p>
                    )}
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
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.playbookSelect}</label>
                      <StyledSelect
                        ariaLabel={t.journal.playbookSelect}
                        searchable={playbooks.length > 5}
                        value={setupId}
                        onChange={(val) => setSetupId(val)}
                        options={[
                          { value: "", label: t.journal.noPlaybook },
                          ...playbooks.map((pb) => ({
                            value: pb.id,
                            label: pb.name,
                            badge: pb.style_category || undefined,
                          })),
                        ]}
                      />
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
                                <span className="font-num text-[10px] text-slate-500">
                                  {locale === "fa" ? "وزن" : "wt"}: {item.weight}
                                </span>
                              </label>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.htfBias}</label>
                      <StyledSelect
                        ariaLabel={t.journal.htfBias}
                        value={htfBias}
                        onChange={(val) => setHtfBias(val as "BULLISH" | "BEARISH" | "NEUTRAL" | "")}
                        options={[
                          { value: "", label: "—" },
                          { value: "BULLISH", label: formatEnumLabel(locale, "htf_bias", "BULLISH") },
                          { value: "BEARISH", label: formatEnumLabel(locale, "htf_bias", "BEARISH") },
                          { value: "NEUTRAL", label: formatEnumLabel(locale, "htf_bias", "NEUTRAL") },
                        ]}
                      />
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.confidence}</label>
                      <Input
                        type="number"
                        min={0}
                        max={100}
                        value={confidence}
                        onChange={(e) => setConfidence(e.target.value)}
                      />
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.errorCategory}</label>
                      <StyledSelect
                        ariaLabel={t.journal.errorCategory}
                        value={errorCategory}
                        onChange={(val) =>
                          setErrorCategory(val as "NONE" | "SYSTEMIC_STOP" | "HUMAN_ERROR")
                        }
                        options={[
                          { value: "NONE", label: formatEnumLabel(locale, "error_category", "NONE") },
                          { value: "SYSTEMIC_STOP", label: formatEnumLabel(locale, "error_category", "SYSTEMIC_STOP") },
                          { value: "HUMAN_ERROR", label: formatEnumLabel(locale, "error_category", "HUMAN_ERROR") },
                        ]}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.emotionBefore}</label>
                      <StyledSelect
                        ariaLabel={t.journal.emotionBefore}
                        value={emotionBefore}
                        onChange={(val) => setEmotionBefore(val)}
                        options={["CALM", "DISCIPLINED", "FOMO", "FEAR", "REVENGE"].map((code) => ({
                          value: code,
                          label: formatEnumLabel(locale, "emotion", code),
                        }))}
                      />
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.emotionDuring}</label>
                      <StyledSelect
                        ariaLabel={t.journal.emotionDuring}
                        value={emotionDuring}
                        onChange={(val) => setEmotionDuring(val)}
                        options={["CALM", "PATIENT", "ANXIOUS", "GREED", "TILT"].map((code) => ({
                          value: code,
                          label: formatEnumLabel(locale, "emotion", code),
                        }))}
                      />
                    </div>

                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.emotionAfter}</label>
                      <StyledSelect
                        ariaLabel={t.journal.emotionAfter}
                        value={emotionAfter}
                        onChange={(val) => setEmotionAfter(val)}
                        options={["SATISFIED", "DISCIPLINED", "REGRET", "FRUSTRATED", "RELIEVED"].map((code) => ({
                          value: code,
                          label: formatEnumLabel(locale, "emotion", code),
                        }))}
                      />
                    </div>
                  </div>

                  <ExitReasonSelector value={exitReason} custom={exitReasonCustom} locale={locale} disabled={saving}
                    onChange={(value) => { dirtyRef.current = true; setExitReason(value); }}
                    onCustomChange={(value) => { dirtyRef.current = true; setExitReasonCustom(value); }} />
                  {detail.journal_entry?.exit_reason && <p className="break-words text-xs text-slate-300">
                    {locale === "fa" ? "دلیل خروج ثبت‌شده: " : "Saved exit reason: "}
                    {detail.journal_entry.exit_reason_custom || exitReasonLabels[detail.journal_entry.exit_reason]?.[locale] || detail.journal_entry.exit_reason}
                  </p>}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.slReason}</label>
                      <Input value={slReason} onChange={(e) => setSlReason(e.target.value)} />
                    </div>
                    <div>
                      <label className="block text-xs text-slate-400 mb-1.5">{t.journal.tpReason}</label>
                      <Input value={tpReason} onChange={(e) => setTpReason(e.target.value)} />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">{t.journal.notes}</label>
                    <textarea
                      rows={3}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      className="w-full rounded-xl border border-[#1E293B] bg-[#090D16]/80 p-3 text-sm text-slate-100 focus:border-cyan-500/70 focus:outline-none"
                    />
                  </div>
                </form>
              </>
            ) : null}
            </div>

            {/* Sticky Bottom Footer Save Bar */}
            {activeTab === "details" && detail && (
              <div className="shrink-0 flex gap-2 p-3.5 sm:p-4 border-t border-[#1E293B] bg-[#0B101C]/95 backdrop-blur-md pb-[calc(0.875rem+env(safe-area-inset-bottom))]">
                <Button type="button" variant="outline" disabled={saving} onClick={cancelChanges}>{locale === "fa" ? "لغو تغییرات" : "Cancel changes"}</Button>
                <Button
                  type="submit"
                  form="trade-journal-form"
                  isLoading={saving}
                  className="w-full h-11 text-sm font-semibold shadow-lg shadow-emerald-500/20"
                >
                  {saving ? t.journal.saving : t.journal.saveJournal}
                </Button>
              </div>
            )}
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
