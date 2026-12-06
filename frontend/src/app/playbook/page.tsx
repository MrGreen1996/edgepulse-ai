"use client";

import {
  Award,
  BookOpen,
  Loader2,
  Plus,
  Trash2,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { TradeDrawer } from "@/components/journal/TradeDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { cancelledFeedback, toast } from "@/stores/toastStore";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiClient, PlaybookChecklistItem, PlaybookItem } from "@/lib/api";
import { dictionary, formatEnumLabel } from "@/lib/i18n";
import { formatMoney, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";

export default function PlaybookPage() {
  const locale = useAppStore((s) => s.locale);
  const user = useAppStore((s) => s.user);
  const t = dictionary[locale];

  const [playbooks, setPlaybooks] = useState<PlaybookItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [creatingOpen, setCreatingOpen] = useState(false);
  const [inspectTradeId, setInspectTradeId] = useState<string | null>(null);

  // Builder state
  const [name, setName] = useState("");
  const [category, setCategory] = useState("ICT / SMC");
  const [description, setDescription] = useState("");
  const [entryRulesText, setEntryRulesText] = useState("");
  const [exitRulesText, setExitRulesText] = useState("");
  const [sessionsText, setSessionsText] = useState("LONDON, OVERLAP");
  const [symbolsText, setSymbolsText] = useState("EURUSD, XAUUSD");
  const [checklist, setChecklist] = useState<PlaybookChecklistItem[]>([
    { id: "item_1", label: "HTF Structure Aligned", weight: 2 },
    { id: "item_2", label: "Liquidity Sweep Confirmed", weight: 2 },
    { id: "item_3", label: "Stop Loss Beyond Structural High/Low", weight: 1 },
  ]);
  const [saving, setSaving] = useState(false);

  const loadPlaybooks = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const res = await apiClient.listPlaybooks(true);
      setPlaybooks(res.data.items);
      if (res.data.items.length > 0 && !selectedId) {
        setSelectedId(res.data.items[0].id);
      } else if (selectedId && !res.data.items.some((p) => p.id === selectedId)) {
        setSelectedId(res.data.items[0]?.id ?? null);
      }
    } finally {
      setLoading(false);
    }
  }, [user, selectedId]);

  useEffect(() => {
    loadPlaybooks();
  }, [loadPlaybooks]);

  const selected = playbooks.find((p) => p.id === selectedId) ?? playbooks[0] ?? null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      const res = await apiClient.createPlaybook({
        name: name.trim(),
        style_category: category.trim() || null,
        description: description.trim() || null,
        entry_rules: {
          rules: entryRulesText
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
        },
        exit_rules: {
          rules: exitRulesText
            .split("\n")
            .map((s) => s.trim())
            .filter(Boolean),
        },
        checklist_items: checklist.filter((c) => c.label.trim().length > 0),
        preferred_sessions: sessionsText
          .split(",")
          .map((s) => s.trim().toUpperCase())
          .filter(Boolean),
        preferred_symbols: symbolsText
          .split(",")
          .map((s) => s.trim().toUpperCase())
          .filter(Boolean),
      });
      setName("");
      setDescription("");
      setEntryRulesText("");
      setExitRulesText("");
      setCreatingOpen(false);
      setSelectedId(res.data.id);
      await loadPlaybooks();
    } finally {
      setSaving(false);
    }
  };

  const handleArchive = async (id: string) => {
    await apiClient.deletePlaybook(id);
    if (selectedId === id) setSelectedId(null);
    await loadPlaybooks();
  };

  const cancelCreate = () => {
    setName(""); setCategory("ICT / SMC"); setDescription("");
    setEntryRulesText(""); setExitRulesText("");
    setSessionsText("LONDON, OVERLAP"); setSymbolsText("EURUSD, XAUUSD");
    setChecklist([
      { id: "item_1", label: "HTF Structure Aligned", weight: 2 },
      { id: "item_2", label: "Liquidity Sweep Confirmed", weight: 2 },
      { id: "item_3", label: "Stop Loss Beyond Structural High/Low", weight: 1 },
    ]);
    setCreatingOpen(false); cancelledFeedback();
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-100 flex items-center gap-2">
              <BookOpen className="w-5 h-5 text-emerald-400" />
              <span>{t.playbook.title}</span>
            </h1>
            <p className="text-xs text-slate-400 mt-1">{t.playbook.subtitle}</p>
          </div>
          <Button onClick={() => { if (creatingOpen) cancelCreate(); else setCreatingOpen(true); }} className="gap-2">
            <Plus className="w-4 h-4" />
            <span>{t.playbook.newBtn}</span>
          </Button>
        </div>

        {creatingOpen && (
          <Card title={t.playbook.createTitle}>
            <ActionForm onSubmit={handleCreate} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.nameLabel}</label>
                  <Input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="London Killzone Sweep"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.categoryLabel}</label>
                  <Input value={category} onChange={(e) => setCategory(e.target.value)} />
                </div>
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1">{t.playbook.descLabel}</label>
                <Input value={description} onChange={(e) => setDescription(e.target.value)} />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.entryRulesLabel}</label>
                  <textarea
                    rows={3}
                    value={entryRulesText}
                    onChange={(e) => setEntryRulesText(e.target.value)}
                    className="w-full rounded-xl border border-[#1E293B] bg-[#090D16] p-3 text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.exitRulesLabel}</label>
                  <textarea
                    rows={3}
                    value={exitRulesText}
                    onChange={(e) => setExitRulesText(e.target.value)}
                    className="w-full rounded-xl border border-[#1E293B] bg-[#090D16] p-3 text-xs text-slate-100"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.sessionsLabel}</label>
                  <Input value={sessionsText} onChange={(e) => setSessionsText(e.target.value)} />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">{t.playbook.symbolsLabel}</label>
                  <Input value={symbolsText} onChange={(e) => setSymbolsText(e.target.value)} />
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-300">{t.playbook.checklistBuilder}</span>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      setChecklist((prev) => [
                        ...prev,
                        { id: `item_${prev.length + 1}`, label: "", weight: 1 },
                      ])
                    }
                  >
                    + {t.playbook.addChecklistItem}
                  </Button>
                </div>
                <div className="space-y-2">
                  {checklist.map((item, idx) => (
                    <div key={item.id} className="flex items-center gap-2">
                      <Input
                        value={item.label}
                        className="min-w-0 flex-1"
                        placeholder={locale === "fa" ? "شرط ورود یا قانون چک‌لیست..." : "Checklist condition..."}
                        onChange={(e) =>
                          setChecklist((prev) =>
                            prev.map((c, i) => (i === idx ? { ...c, label: e.target.value } : c)),
                          )
                        }
                      />
                      <Input
                        type="number"
                        step="0.5"
                        min={0.5}
                        max={10}
                        className="w-20 shrink-0"
                        value={item.weight}
                        onChange={(e) =>
                          setChecklist((prev) =>
                            prev.map((c, i) =>
                              i === idx ? { ...c, weight: Number(e.target.value) || 1 } : c,
                            ),
                          )
                        }
                      />
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => setChecklist((prev) => prev.filter((_, i) => i !== idx))}
                      >
                        <Trash2 className="w-4 h-4 text-red-400" />
                      </Button>
                    </div>
                  ))}
                </div>
              </div>

              <Button type="button" variant="outline" onClick={cancelCreate}>{locale === "fa" ? "انصراف" : "Cancel"}</Button>
              <Button type="submit" isLoading={saving}>
                {saving ? "..." : t.playbook.savePlaybook}
              </Button>
            </ActionForm>
          </Card>
        )}

        {loading && playbooks.length === 0 ? (
          <div className="py-12 flex justify-center">
            <Loader2 className="w-7 h-7 text-emerald-400 animate-spin" />
          </div>
        ) : playbooks.length === 0 ? (
          <Card className="p-8 text-center text-xs text-slate-400">{t.playbook.empty}</Card>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Playbooks Selector List */}
            <div className="space-y-3">
              {playbooks.map((pb) => {
                const isSelected = selected?.id === pb.id;
                return (
                  <button
                    key={pb.id}
                    type="button"
                    onClick={() => setSelectedId(pb.id)}
                    className={`w-full text-start rounded-2xl border p-4 transition-colors cursor-pointer ${
                      isSelected
                        ? "border-emerald-500/50 bg-emerald-500/10"
                        : "border-[#1E293B] bg-[#0B101C] hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm text-slate-100">{pb.name}</span>
                      {pb.style_category && <Badge tone="cyan">{pb.style_category}</Badge>}
                    </div>
                    <div className="flex items-center justify-between text-xs font-num text-slate-400 mt-2">
                      <span>
                        {pb.stats?.closed_trades ?? 0} {locale === "fa" ? "معامله" : "trades"}
                      </span>
                      <span className="text-emerald-300">
                        {locale === "fa" ? "نرخ برد:" : "WR:"} {pb.stats?.win_rate_pct ?? 0}%
                      </span>
                      <span className="text-cyan-300">
                        {locale === "fa" ? "برآیند:" : "Exp:"}{" "}
                        {pb.stats?.expectancy_r !== null && pb.stats?.expectancy_r !== undefined
                          ? `${pb.stats.expectancy_r}R`
                          : "—"}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Selected Playbook Deep View */}
            {selected && (
              <div className="lg:col-span-2 space-y-5">
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="text-lg font-bold text-slate-100">{selected.name}</h2>
                        {selected.style_category && <Badge tone="cyan">{selected.style_category}</Badge>}
                      </div>
                      {selected.description && (
                        <p className="text-xs text-slate-400 mt-1">{selected.description}</p>
                      )}
                    </div>
                    <Button
                      size="sm"
                      variant="danger"
                      onClick={() => handleArchive(selected.id)}
                      className="gap-1.5"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>{t.playbook.archiveBtn}</span>
                    </Button>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4">
                    <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3">
                      <div className="text-[11px] text-slate-400">{t.kpi.winRate}</div>
                      <div className="text-base font-bold font-num text-emerald-400 mt-1">
                        {selected.stats?.win_rate_pct ?? 0}%
                      </div>
                    </div>
                    <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3">
                      <div className="text-[11px] text-slate-400">{t.kpi.expectancy}</div>
                      <div className="text-base font-bold font-num text-cyan-300 mt-1">
                        {selected.stats?.expectancy_r ?? "—"}R
                      </div>
                    </div>
                    <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3">
                      <div className="text-[11px] text-slate-400">{t.playbook.bestSession}</div>
                      <div className="text-sm font-bold text-slate-100 mt-1">
                        {selected.stats?.best_session
                          ? formatEnumLabel(locale, "session", selected.stats.best_session)
                          : "—"}
                      </div>
                    </div>
                    <div className="rounded-xl border border-[#1E293B] bg-[#090D16]/70 p-3">
                      <div className="text-[11px] text-slate-400">{t.playbook.bestRegime}</div>
                      <div className="text-sm font-bold text-amber-300 mt-1">
                        {selected.stats?.best_regime
                          ? formatEnumLabel(locale, "regime", selected.stats.best_regime)
                          : "—"}
                      </div>
                    </div>
                  </div>
                </Card>

                {/* Weighted Checklist & Grade Matrix */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Card title={t.playbook.checklistBuilder}>
                    <div className="space-y-2">
                      {selected.checklist_items.map((c) => (
                        <div
                          key={c.id}
                          className="flex items-center justify-between rounded-xl border border-[#1E293B] bg-[#090D16]/70 px-3 py-2 text-xs"
                        >
                          <span className="text-slate-200">{c.label}</span>
                          <Badge tone="neutral">
                            {locale === "fa" ? "وزن" : "wt"}: {c.weight}
                          </Badge>
                        </div>
                      ))}
                    </div>
                  </Card>

                  <Card title={locale === "fa" ? "تفکیک کیفیت اجرا (A+ / A / B / C)" : "Setup Grade Breakdown (A+ / A / B / C)"}>
                    <div className="space-y-2">
                      {(selected.stats?.grade_breakdown ?? []).length === 0 ? (
                        <div className="text-xs text-slate-500">
                          {locale === "fa"
                            ? "هنوز معامله درجه‌بندی‌شده‌ای برای این استراتژی ثبت نشده است."
                            : "No graded trades yet."}
                        </div>
                      ) : (
                        selected.stats?.grade_breakdown.map((g) => (
                          <div
                            key={g.grade}
                            className="flex flex-wrap items-center justify-between gap-1.5 rounded-xl border border-[#1E293B] bg-[#090D16]/70 px-3 py-2 text-xs"
                          >
                            <div className="flex items-center gap-2">
                              <Award className="w-3.5 h-3.5 text-amber-400" />
                              <span className="font-bold text-slate-100">{g.grade}</span>
                            </div>
                            <span className="font-num text-slate-300">
                              {g.trades} {locale === "fa" ? "معامله" : "T"} | {locale === "fa" ? "نرخ برد" : "WR"}{" "}
                              {g.win_rate_pct}% | {locale === "fa" ? "برآیند" : "Exp"} {g.expectancy_r ?? "—"}R
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  </Card>
                </div>

                {/* Best & Worst Trades */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Card title={t.playbook.bestTrades}>
                    <div className="space-y-2">
                      {(selected.stats?.best_trades ?? []).map((tr) => (
                        <button
                          key={tr.id}
                          type="button"
                          onClick={() => setInspectTradeId(tr.id)}
                          className="w-full flex items-center justify-between rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-xs hover:bg-emerald-500/10 cursor-pointer"
                        >
                          <span className="flex items-center gap-2 text-slate-200">
                            <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
                            {tr.symbol} ({formatEnumLabel(locale, "direction", tr.direction)})
                          </span>
                          <span className="font-num text-emerald-300">
                            {formatR(tr.rr_realized)} • {formatMoney(tr.net_pnl)}
                          </span>
                        </button>
                      ))}
                    </div>
                  </Card>

                  <Card title={t.playbook.worstTrades}>
                    <div className="space-y-2">
                      {(selected.stats?.worst_trades ?? []).map((tr) => (
                        <button
                          key={tr.id}
                          type="button"
                          onClick={() => setInspectTradeId(tr.id)}
                          className="w-full flex items-center justify-between rounded-xl border border-red-500/20 bg-red-500/5 px-3 py-2 text-xs hover:bg-red-500/10 cursor-pointer"
                        >
                          <span className="flex items-center gap-2 text-slate-200">
                            <TrendingDown className="w-3.5 h-3.5 text-red-400" />
                            {tr.symbol} ({formatEnumLabel(locale, "direction", tr.direction)})
                          </span>
                          <span className="font-num text-red-300">
                            {formatR(tr.rr_realized)} • {formatMoney(tr.net_pnl)}
                          </span>
                        </button>
                      ))}
                    </div>
                  </Card>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <TradeDrawer
        tradeId={inspectTradeId}
        onClose={() => setInspectTradeId(null)}
        onSaved={() => loadPlaybooks()}
      />
    </AppShell>
  );
}
