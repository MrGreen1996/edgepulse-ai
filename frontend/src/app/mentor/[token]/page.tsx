"use client";

import { Lock, MessageSquare, ShieldCheck } from "lucide-react";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { StyledSelect } from "@/components/ui/StyledSelect";
import { apiClient, MentorPublicView } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function PublicMentorPortalPage() {
  const params = useParams<{ token: string }>();
  const token = String(params?.token || "");
  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const t = dictionary[locale];

  const [data, setData] = useState<MentorPublicView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [mentorName, setMentorName] = useState("");
  const [tradeId, setTradeId] = useState("");
  const [commentText, setCommentText] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadView = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getPublicMentorView(token);
      setData(res.data);
      if (res.data.trades.length > 0 && !tradeId) {
        setTradeId(res.data.trades[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "لینک اشتراک‌گذاری یافت نشد یا منقضی شده است."
            : "Share link not found or expired",
      );
    } finally {
      setLoading(false);
    }
  }, [token, tradeId, locale]);

  useEffect(() => {
    void loadView();
  }, [loadView]);

  const handleSubmitComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !tradeId || !mentorName.trim() || !commentText.trim()) return;
    setSubmitting(true);
    try {
      await apiClient.postPublicMentorComment(token, {
        mentor_name: mentorName.trim(),
        trade_id: tradeId,
        comment_text: commentText.trim(),
      });
      setCommentText("");
      await loadView();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : locale === "fa"
            ? "ثبت نظر ناموفق بود."
            : "Failed to submit comment",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      dir={locale === "fa" ? "rtl" : "ltr"}
      className="min-h-screen bg-[#090D16] text-slate-100 p-4 sm:p-6 max-w-6xl mx-auto space-y-6 overflow-x-hidden"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E293B] pb-4">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="w-5 h-5 text-emerald-400" />
          <div>
            <h1 className="text-base sm:text-lg font-bold">{t.mentor.publicTitle}</h1>
            <p className="text-xs text-slate-400">{t.brand}</p>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setLocale(locale === "fa" ? "en" : "fa")}
          className="font-num"
        >
          {locale === "fa" ? "EN" : "FA"}
        </Button>
      </div>

      {loading ? (
        <Card className="py-12 text-center text-sm text-slate-400">
          {locale === "fa" ? "در حال بارگذاری..." : "Loading..."}
        </Card>
      ) : error || !data ? (
        <Card className="py-12 text-center text-sm text-red-400">
          {error || (locale === "fa" ? "لینک نامعتبر یا منقضی‌شده است." : "Invalid link")}
        </Card>
      ) : (
        <div className="space-y-6">
          {data.share.hide_balance && (
            <div className="rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-4 py-2.5 text-xs text-cyan-200 flex items-center gap-2">
              <Lock className="w-4 h-4 shrink-0" />
              <span>{t.mentor.balanceHidden}</span>
            </div>
          )}

          {/* Process & R Metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">{locale === "fa" ? "معامله‌گر" : "Trader"}</div>
              <div className="text-sm font-bold text-slate-100 mt-1 truncate">{data.metrics.username}</div>
              <div className="text-[11px] text-cyan-300">
                {formatEnumLabel(locale, "level_rank", data.metrics.level_rank)}
              </div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">
                {locale === "fa" ? "میانگین انضباط" : "Avg Discipline"}
              </div>
              <div className="text-lg font-bold font-num text-emerald-400 mt-1">
                {data.metrics.avg_discipline_score ?? "—"}/100
              </div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">{t.kpi.winRate}</div>
              <div className="text-lg font-bold font-num text-slate-100 mt-1">
                {data.metrics.win_rate_pct}%
              </div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">{locale === "fa" ? "مجموع R" : "Total R"}</div>
              <div className="text-lg font-bold font-num text-cyan-300 mt-1">
                {formatR(data.metrics.total_r)}
              </div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">{t.kpi.expectancy}</div>
              <div className="text-lg font-bold font-num text-slate-100 mt-1">
                {formatR(data.metrics.expectancy_r)}
              </div>
            </Card>
            <Card className="p-3.5">
              <div className="text-[11px] text-slate-400">{t.kpi.profitFactor}</div>
              <div className="text-lg font-bold font-num text-amber-300 mt-1">
                {data.metrics.profit_factor ?? "—"}
              </div>
            </Card>
          </div>

          {/* Shared Trades */}
          {data.trades.length > 0 && (
            <Card title={locale === "fa" ? "معاملات بسته‌شده اخیر (بر مبنای R)" : "Recent Closed Trades (R-Normalized)"}>
              <div className="space-y-2.5">
                {data.trades.map((tr) => (
                  <div
                    key={tr.id}
                    className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 space-y-1.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-100">{tr.symbol}</span>
                        <Badge tone={tr.direction === "BUY" ? "emerald" : "crimson"}>
                          {formatEnumLabel(locale, "direction", tr.direction)}
                        </Badge>
                        {tr.setup_grade && (
                          <Badge tone="cyan">
                            {locale === "fa" ? `درجه ${tr.setup_grade}` : `Grade ${tr.setup_grade}`}
                          </Badge>
                        )}
                      </div>
                      <div className="flex items-center gap-2 font-num">
                        <span className="text-cyan-300">{formatR(tr.rr_realized)}</span>
                        {tr.discipline_score !== null && (
                          <Badge tone={tr.discipline_score >= 80 ? "emerald" : "amber"}>
                            {tr.discipline_score}/100
                          </Badge>
                        )}
                      </div>
                    </div>
                    {tr.notes_text && <p className="text-slate-400 text-[11px]">{tr.notes_text}</p>}
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* Mentor Comments Form & History */}
          {data.trades.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card title={t.mentor.addComment} className="overflow-visible">
                <ActionForm onSubmit={handleSubmitComment} className="space-y-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">{t.mentor.mentorName}</label>
                    <Input
                      value={mentorName}
                      onChange={(e) => setMentorName(e.target.value)}
                      required
                      placeholder={locale === "fa" ? "مثلاً استاد رامین" : "Coach Alex"}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">{t.mentor.selectTrade}</label>
                    <StyledSelect
                      ariaLabel={t.mentor.selectTrade}
                      searchable={data.trades.length > 5}
                      value={tradeId}
                      onChange={(val) => setTradeId(val)}
                      options={data.trades.map((tr) => ({
                        value: tr.id,
                        label: `${tr.symbol} ${formatEnumLabel(locale, "direction", tr.direction)}`,
                        badge: formatR(tr.rr_realized),
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">{t.mentor.commentText}</label>
                    <textarea
                      rows={3}
                      value={commentText}
                      onChange={(e) => setCommentText(e.target.value)}
                      required
                      className="w-full rounded-xl border border-[#1E293B] bg-[#090D16]/80 p-3 text-sm text-slate-100 focus:border-cyan-500/70 focus:outline-none"
                    />
                  </div>
                  <Button type="submit" isLoading={submitting} className="w-full">
                    {submitting ? "..." : t.mentor.submitComment}
                  </Button>
                </ActionForm>
              </Card>

              <Card title={t.journal.mentorComments}>
                {data.comments.length === 0 ? (
                  <p className="text-xs text-slate-500">{t.journal.noMentorComments}</p>
                ) : (
                  <div className="space-y-2.5">
                    {data.comments.map((c) => (
                      <div
                        key={c.id}
                        className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 space-y-1 text-xs"
                      >
                        <div className="flex items-center justify-between text-emerald-300 font-semibold">
                          <span className="flex items-center gap-1.5">
                            <MessageSquare className="w-3.5 h-3.5" />
                            {c.mentor_name}
                          </span>
                          {c.created_at && (
                            <span className="font-num text-[11px] text-slate-400">
                              {formatDateTime(c.created_at, locale)}
                            </span>
                          )}
                        </div>
                        <p className="text-slate-200">{c.comment_text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
