"use client";

import {
  Award,
  Check,
  Copy,
  Download,
  Flame,
  Loader2,
  Share2,
  Trash2,
  Trophy,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { toast } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { StyledSelect } from "@/components/ui/StyledSelect";
import {
  apiClient,
  GamificationOverview,
  LeaderboardRow,
  MentorShareCreated,
  MentorShareSummary,
} from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatDateTime } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function ArenaPage() {
  const user = useAppStore((s) => s.user);
  const realtimeAt = useAppStore((s) => s.lastEventAt);
  const locale = useAppStore((s) => s.locale);
  const t = dictionary[locale];

  const [overview, setOverview] = useState<GamificationOverview | null>(null);
  const [leaderboard, setLeaderboard] = useState<LeaderboardRow[]>([]);
  const [shares, setShares] = useState<MentorShareSummary[]>([]);
  const [createdShare, setCreatedShare] = useState<MentorShareCreated | null>(null);
  const [copiedUrl, setCopiedUrl] = useState(false);

  const [scope, setScope] = useState<"FULL_JOURNAL" | "PLAYBOOK_ONLY" | "VERIFIED_CARD">("FULL_JOURNAL");
  const [hideBalance, setHideBalance] = useState(true);
  const [expiresDays, setExpiresDays] = useState("30");
  const [creatingShare, setCreatingShare] = useState(false);
  const [cardPreviewUrl, setCardPreviewUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadArena = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const [ovRes, lbRes, shRes, svgBlob] = await Promise.all([
        apiClient.getGamificationOverview(),
        apiClient.getLeaderboard(25),
        apiClient.listMentorShares(),
        apiClient.fetchVerifiedCardBlob("svg").catch(() => null),
      ]);
      setOverview(ovRes.data);
      setLeaderboard(lbRes.data.items);
      setShares(shRes.data.items);
      if (svgBlob) {
        const objUrl = URL.createObjectURL(svgBlob);
        setCardPreviewUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return objUrl;
        });
      }
    } catch {
      // handled silently
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (!user) return;
    void loadArena();
  }, [user, loadArena, realtimeAt]);

  useEffect(() => {
    return () => {
      if (cardPreviewUrl) URL.revokeObjectURL(cardPreviewUrl);
    };
  }, [cardPreviewUrl]);

  const handleCreateShare = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingShare(true);
    try {
      const res = await apiClient.createMentorShare({
        scope,
        hide_balance: hideBalance,
        expires_days: expiresDays ? Number(expiresDays) : null,
      });
      setCreatedShare(res.data);
      await loadArena();
    } finally {
      setCreatingShare(false);
    }
  };

  const handleRevoke = async (shareId: string) => {
    await apiClient.revokeMentorShare(shareId);
    await loadArena();
  };

  const handleDownloadCard = async (fmt: "svg" | "png") => {
    const blob = await apiClient.fetchVerifiedCardBlob(fmt);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `edgepulse-verified-card.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(locale === "fa" ? "کارت تأییدشده دریافت شد" : "Verified card downloaded");
  };

  const xpProgress = overview
    ? Math.min(100, (overview.profile.total_xp / Math.max(1, overview.profile.next_rank_xp)) * 100)
    : 0;

  return (
    <AppShell>
      <div>
        <h1 className="text-lg font-bold text-slate-100">{t.arena.title}</h1>
        <p className="text-xs text-slate-400 mt-0.5">{t.arena.subtitle}</p>
      </div>

      {loading && !overview ? (
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 text-cyan-400 animate-spin" />
        </div>
      ) : (
        <div className="space-y-6">
          {/* Gamification Profile Summary */}
          {overview && (
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="emerald">
                    <Trophy className="w-3.5 h-3.5" />
                    <span>{formatEnumLabel(locale, "level_rank", overview.profile.level_rank)}</span>
                  </Badge>
                  <Badge tone="cyan">{formatEnumLabel(locale, "league_tier", overview.profile.league_tier)}</Badge>
                  <Badge tone="amber" className="font-num">
                    <Flame className="w-3.5 h-3.5" />
                    <span>
                      {t.hud.streak}: {overview.profile.current_discipline_streak}
                    </span>
                  </Badge>
                </div>
                <div className="text-xs font-num text-slate-300">
                  {overview.profile.total_xp} / {overview.profile.next_rank_xp} {locale === "fa" ? "امتیاز" : "XP"}
                </div>
              </div>
              <div className="h-2.5 rounded-full bg-slate-900 border border-[#1E293B] overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-emerald-500 to-cyan-400 rounded-full transition-all"
                  style={{ width: `${xpProgress}%` }}
                />
              </div>
            </Card>
          )}

          {/* Quests & Badges */}
          {overview && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card title={t.arena.quests}>
                {overview.quests.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    {locale === "fa"
                      ? "هنوز کوئستی فعال نیست؛ از بخش مربی هوش مصنوعی مرور هفتگی بسازید."
                      : "No active quests yet. Generate a Daily/Weekly Debrief in AI Co-Pilot."}
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {overview.quests.map((q) => {
                      const pct = Math.min(100, (q.progress_current / Math.max(1, q.progress_target)) * 100);
                      return (
                        <div
                          key={q.id}
                          className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 space-y-2 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-100">
                              {locale === "fa" ? q.title_fa || q.title : q.title_en || q.title}
                            </span>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <Badge tone={q.status === "EARNED" ? "emerald" : "cyan"}>
                                {formatEnumLabel(locale, "quest_status", q.status)}
                              </Badge>
                              <Badge tone="amber" className="font-num">+{q.xp_reward} XP</Badge>
                            </div>
                          </div>
                          {q.description && <p className="text-slate-400 text-[11px]">{q.description}</p>}
                          <div className="flex items-center gap-2">
                            <div className="flex-1 h-2 rounded-full bg-slate-900 overflow-hidden">
                              <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${pct}%` }} />
                            </div>
                            <span className="font-num text-[11px] text-slate-400">
                              {q.progress_current}/{q.progress_target}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </Card>

              <Card title={t.arena.badges}>
                {overview.badges.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    {locale === "fa"
                      ? "با اجرای منظم معاملات (SNIPER / IRON_NERVES / JOURNAL_MASTER / SET_AND_FORGET_PRO) نشان‌ها باز می‌شوند."
                      : "Earn SNIPER, IRON_NERVES, JOURNAL_MASTER & SET_AND_FORGET_PRO through disciplined execution."}
                  </p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {overview.badges.map((b) => (
                      <div
                        key={b.id}
                        className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-1 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-emerald-300 flex items-center gap-1.5">
                            <Award className="w-3.5 h-3.5" />
                            {locale === "fa" ? b.title_fa || b.title : b.title_en || b.title}
                          </span>
                          <Badge tone="amber" className="font-num">+{b.xp_reward} XP</Badge>
                        </div>
                        {(locale === "fa" ? b.description_fa || b.description : b.description_en || b.description) && (
                          <p className="text-slate-400 text-[11px]">
                            {locale === "fa" ? b.description_fa || b.description : b.description_en || b.description}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}

          {/* Anonymous Discipline Leaderboard (Zero USD Balances) */}
          <Card title={t.arena.leaderboard}>
            {leaderboard.length === 0 ? (
              <p className="text-xs text-slate-500">—</p>
            ) : (
              <>
                <div className="md:hidden space-y-2">
                  {leaderboard.map((row) => (
                    <div
                      key={row.rank}
                      className={`rounded-xl border p-3 text-xs space-y-1.5 ${
                        row.is_self
                          ? "border-emerald-500/40 bg-emerald-500/10"
                          : "border-[#1E293B] bg-[#090D16]/70"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-100">
                          #{row.rank} • {row.handle}
                        </span>
                        <Badge tone="cyan" className="font-num">
                          {row.avg_discipline_score}/100
                        </Badge>
                      </div>
                      <div className="flex items-center justify-between font-num text-[11px] text-slate-400">
                        <span>
                          {formatEnumLabel(locale, "level_rank", row.level_rank)} (
                          {formatEnumLabel(locale, "league_tier", row.league_tier)})
                        </span>
                        <span>{row.total_xp} XP • {row.total_r}R</span>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="hidden md:block overflow-x-auto">
                  <table className="w-full text-start text-xs">
                    <thead className="border-b border-[#1E293B] text-slate-400">
                      <tr>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "رتبه" : "Rank"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "معامله‌گر" : "Trader"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "لیگ و سطح" : "League"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "میانگین انضباط" : "Avg Discipline"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "امتیاز" : "XP"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "مجموع R" : "Total R"}</th>
                        <th className="py-2 px-3 text-start">{locale === "fa" ? "تداوم" : "Streak"}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1E293B]">
                      {leaderboard.map((row) => (
                        <tr key={row.rank} className={row.is_self ? "bg-emerald-500/10" : ""}>
                          <td className="py-2 px-3 font-num text-slate-300">#{row.rank}</td>
                          <td className="py-2 px-3 font-semibold text-slate-100">{row.handle}</td>
                          <td className="py-2 px-3 text-slate-300">
                            {formatEnumLabel(locale, "level_rank", row.level_rank)} •{" "}
                            {formatEnumLabel(locale, "league_tier", row.league_tier)}
                          </td>
                          <td className="py-2 px-3 font-num text-cyan-300">{row.avg_discipline_score}/100</td>
                          <td className="py-2 px-3 font-num text-amber-300">{row.total_xp}</td>
                          <td className="py-2 px-3 font-num text-emerald-300">{row.total_r}R</td>
                          <td className="py-2 px-3 font-num text-slate-300">{row.discipline_streak}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </Card>

          {/* Mentor Portal Links & Verified Card */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card title={t.arena.mentorPortal} className="space-y-4 overflow-visible">
              <ActionForm onSubmit={handleCreateShare} className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "محدوده دسترسی مربی" : "Access Scope"}
                    </label>
                    <StyledSelect
                      ariaLabel={locale === "fa" ? "محدوده دسترسی مربی" : "Access Scope"}
                      value={scope}
                      onChange={(val) =>
                        setScope(val as "FULL_JOURNAL" | "PLAYBOOK_ONLY" | "VERIFIED_CARD")
                      }
                      options={["FULL_JOURNAL", "PLAYBOOK_ONLY", "VERIFIED_CARD"].map((code) => ({
                        value: code,
                        label: formatEnumLabel(locale, "mentor_scope", code),
                      }))}
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1.5">
                      {locale === "fa" ? "مدت اعتبار (روز)" : "Expires (days)"}
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={365}
                      value={expiresDays}
                      onChange={(e) => setExpiresDays(e.target.value)}
                    />
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={hideBalance}
                    onChange={(e) => setHideBalance(e.target.checked)}
                    className="accent-emerald-500"
                  />
                  <span>{t.arena.hideBalance}</span>
                </label>

                <Button type="submit" isLoading={creatingShare} className="gap-1.5">
                  <Share2 className="w-3.5 h-3.5" />
                  <span>{creatingShare ? "..." : t.arena.createLink}</span>
                </Button>
              </ActionForm>

              {createdShare && (
                <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 space-y-2 text-xs">
                  <div className="text-emerald-200 font-semibold">
                    {locale === "fa" ? "لینک عمومی اختصاصی مربی" : "Mentor Public URL"}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <code className="flex-1 min-w-0 truncate rounded-lg bg-[#090D16] px-2.5 py-1.5 text-cyan-300 font-num">
                      {createdShare.public_url}
                    </code>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        await navigator.clipboard.writeText(createdShare.public_url);
                        setCopiedUrl(true);
                        toast.success(locale === "fa" ? "پیوند کپی شد" : "Link copied");
                        setTimeout(() => setCopiedUrl(false), 2000);
                      }}
                    >
                      {copiedUrl ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                      <span>{t.arena.copyUrl}</span>
                    </Button>
                  </div>
                </div>
              )}

              <div className="space-y-2">
                {shares.map((s) => (
                  <div
                    key={s.id}
                    className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div className="space-y-0.5">
                      <div className="flex items-center gap-2">
                        <Badge tone="cyan">{formatEnumLabel(locale, "mentor_scope", s.scope)}</Badge>
                        <Badge tone={s.hide_balance ? "emerald" : "amber"}>
                          {s.hide_balance
                            ? locale === "fa"
                              ? "موجودی مخفی"
                              : "Balance Hidden"
                            : locale === "fa"
                              ? "نمایش کامل آمار"
                              : "Full Metrics"}
                        </Badge>
                      </div>
                      {s.expires_at && (
                        <div className="text-[11px] font-num text-slate-500">
                          {locale === "fa" ? "انقضا:" : "Expires:"} {formatDateTime(s.expires_at, locale)}
                        </div>
                      )}
                    </div>
                    <Button type="button" size="sm" variant="danger" onClick={() => handleRevoke(s.id)}>
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>{t.arena.revoke}</span>
                    </Button>
                  </div>
                ))}
              </div>
            </Card>

            <Card
              title={t.arena.verifiedCard}
              action={
                <div className="flex items-center gap-2">
                  <Button type="button" size="sm" variant="outline" onClick={() => handleDownloadCard("svg")}>
                    <Download className="w-3.5 h-3.5" />
                    <span>{t.arena.downloadSvg}</span>
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => handleDownloadCard("png")}>
                    <Download className="w-3.5 h-3.5" />
                    <span>{t.arena.downloadPng}</span>
                  </Button>
                </div>
              }
            >
              {cardPreviewUrl ? (
                <div className="rounded-xl overflow-hidden border border-[#1E293B] bg-[#090D16]">
                  <img
                    src={cardPreviewUrl}
                    alt="Verified Performance Card"
                    className="w-full h-auto block"
                  />
                </div>
              ) : (
                <div className="py-10 text-center text-xs text-slate-500">—</div>
              )}
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
