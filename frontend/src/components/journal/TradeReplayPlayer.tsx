"use client";

import {
  ChevronLeft,
  ChevronRight,
  Loader2,
  Pause,
  Play,
  RotateCcw,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiClient, TradeReplayResponse } from "@/lib/api";
import { formatMoney, formatPrice, formatR } from "@/lib/utils";
import { useAppStore } from "@/stores/appStore";
import { replayContextRange, replayEntryIndex } from "@/lib/replayViewport";

type LwcModule = typeof import("lightweight-charts");
type UTCTimestamp = import("lightweight-charts").UTCTimestamp;
type IChartApi = import("lightweight-charts").IChartApi;
type ISeriesApi = import("lightweight-charts").ISeriesApi<"Candlestick">;
type ISeriesMarkersPluginApi = import("lightweight-charts").ISeriesMarkersPluginApi<import("lightweight-charts").Time>;

export function TradeReplayPlayer({ tradeId }: { tradeId: string }) {
  const locale = useAppStore((s) => s.locale);
  const [replay, setReplay] = useState<TradeReplayResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [stepIndex, setStepIndex] = useState<number>(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<1 | 2 | 5>(1);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi | null>(null);
  const markersPluginRef = useRef<ISeriesMarkersPluginApi | null>(null);
  const resetViewportRef = useRef(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setPlaying(false);
    apiClient
      .getTradeReplay(tradeId)
      .then((res) => {
        if (cancelled) return;
        setReplay(res.data);
        const entry = res.data.markers.find((marker) => marker.type === "ENTRY");
        setStepIndex(replayEntryIndex(res.data.candles, entry?.time_unix ?? null));
        resetViewportRef.current = true;
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load replay");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tradeId]);

  const candles = replay?.candles ?? [];

  useEffect(() => {
    if (!playing || candles.length === 0) return;
    const intervalMs = speed === 5 ? 160 : speed === 2 ? 380 : 750;
    const id = window.setInterval(() => {
      setStepIndex((prev) => {
        if (prev >= candles.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);
    return () => window.clearInterval(id);
  }, [playing, speed, candles.length]);

  useEffect(() => {
    if (typeof window === "undefined" || !containerRef.current || !replay || candles.length === 0) {
      return;
    }

    let disposed = false;
    let observer: ResizeObserver | null = null;

    import("lightweight-charts").then((lwc: LwcModule) => {
      if (disposed || !containerRef.current) return;

      const chart = lwc.createChart(containerRef.current, {
        layout: {
          background: { color: "#090D16" },
          textColor: "#94A3B8",
        },
        grid: {
          vertLines: { color: "#1E293B" },
          horzLines: { color: "#1E293B" },
        },
        crosshair: {
          mode: 1,
        },
        timeScale: {
          timeVisible: true,
          secondsVisible: false,
          borderColor: "#1E293B",
        },
        rightPriceScale: {
          borderColor: "#1E293B",
        },
        height: 360,
        width: containerRef.current.clientWidth || 600,
      });

      const series = chart.addSeries(lwc.CandlestickSeries, {
        upColor: "#10B981",
        downColor: "#EF4444",
        borderUpColor: "#10B981",
        borderDownColor: "#EF4444",
        wickUpColor: "#10B981",
        wickDownColor: "#EF4444",
      });

      const t = replay.trade;
      if (t.actual_entry_price !== null) {
        series.createPriceLine({
          price: t.actual_entry_price,
          color: "#06B6D4",
          lineWidth: 2,
          lineStyle: 0,
          axisLabelVisible: true,
          title: "ENTRY",
        });
      }
      if (t.initial_sl !== null) {
        series.createPriceLine({
          price: t.initial_sl,
          color: "#EF4444",
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: "INIT SL",
        });
      }
      if (t.final_sl !== null && t.final_sl !== t.initial_sl) {
        series.createPriceLine({
          price: t.final_sl,
          color: "#F59E0B",
          lineWidth: 1,
          lineStyle: 1,
          axisLabelVisible: true,
          title: "FINAL SL",
        });
      }
      if (t.initial_tp !== null) {
        series.createPriceLine({
          price: t.initial_tp,
          color: "#10B981",
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: "TP",
        });
      }

      const markersPlugin = lwc.createSeriesMarkers(series, []);
      chartRef.current = chart;
      seriesRef.current = series;
      markersPluginRef.current = markersPlugin;

      const initialSlice = candles.slice(0, Math.min(candles.length, stepIndex + 1)).map((c) => ({
        time: c.time_unix as UTCTimestamp,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }));
      series.setData(initialSlice);
      chart.timeScale().setVisibleLogicalRange(replayContextRange(stepIndex, candles.length - 1, (containerRef.current.clientWidth || 600) / 8));
      resetViewportRef.current = false;

      observer = new ResizeObserver((entries) => {
        if (disposed || !chartRef.current) return;
        for (const entry of entries) {
          if (entry.contentRect.width > 0) {
            chartRef.current.applyOptions({ width: Math.floor(entry.contentRect.width) });
          }
        }
      });
      observer.observe(containerRef.current);
    });

    return () => {
      disposed = true;
      if (observer) observer.disconnect();
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
        seriesRef.current = null;
        markersPluginRef.current = null;
      }
    };
  }, [replay]);

  useEffect(() => {
    if (!seriesRef.current || !replay || candles.length === 0) return;
    const clampedIdx = Math.max(0, Math.min(candles.length - 1, stepIndex));
    const visibleCandles = candles.slice(0, clampedIdx + 1);
    const maxTime = visibleCandles[visibleCandles.length - 1]?.time_unix ?? 0;

    seriesRef.current.setData(
      visibleCandles.map((c) => ({
        time: c.time_unix as UTCTimestamp,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      })),
    );

    if (markersPluginRef.current) {
      if (resetViewportRef.current && chartRef.current) {
        chartRef.current.timeScale().setVisibleLogicalRange(replayContextRange(clampedIdx, candles.length - 1, (containerRef.current?.clientWidth || 600) / 8));
        resetViewportRef.current = false;
      }
      const snapToCandleTime = (markerUnix: number): number | null => {
        if (visibleCandles.length === 0 || markerUnix > maxTime) return null;
        let snapped = visibleCandles[0].time_unix;
        for (let idx = 0; idx < visibleCandles.length; idx += 1) {
          if (visibleCandles[idx].time_unix <= markerUnix) {
            snapped = visibleCandles[idx].time_unix;
          } else {
            break;
          }
        }
        return snapped;
      };

      const visibleMarkers = replay.markers
        .map((m) => {
          const snappedTime = snapToCandleTime(m.time_unix);
          if (snappedTime === null) return null;
          const isBuy = replay.trade.direction === "BUY";
          const position: "belowBar" | "aboveBar" =
            m.type === "ENTRY"
              ? isBuy
                ? "belowBar"
                : "aboveBar"
              : m.type === "EXIT"
                ? isBuy
                  ? "aboveBar"
                  : "belowBar"
                : "aboveBar";
          const color =
            m.type === "ENTRY"
              ? "#06B6D4"
              : m.type === "EXIT"
                ? (m.rr_realized ?? 0) >= 0
                  ? "#10B981"
                  : "#EF4444"
                : m.type === "SL_WIDENED"
                  ? "#EF4444"
                  : "#F59E0B";
          const shape: "arrowUp" | "arrowDown" | "circle" =
            m.type === "ENTRY"
              ? isBuy
                ? "arrowUp"
                : "arrowDown"
              : m.type === "EXIT"
                ? "circle"
                : "circle";
          return {
            time: snappedTime as UTCTimestamp,
            position,
            color,
            shape,
            text: m.label,
          };
        })
        .filter((item): item is NonNullable<typeof item> => item !== null)
        .sort((a, b) => Number(a.time) - Number(b.time));
      markersPluginRef.current.setMarkers(visibleMarkers);
    }
  }, [stepIndex, replay, candles]);

  const currentCandle = useMemo(() => {
    if (candles.length === 0) return null;
    return candles[Math.max(0, Math.min(candles.length - 1, stepIndex))] ?? null;
  }, [candles, stepIndex]);

  if (loading) {
    return (
      <div className="h-[420px] flex items-center justify-center rounded-2xl border border-[#1E293B] bg-[#090D16]">
        <Loader2 className="w-6 h-6 text-cyan-400 animate-spin" />
      </div>
    );
  }

  if (error || !replay) {
    return (
      <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-4 text-xs text-red-300">
        {error || (locale === "fa" ? "داده‌های بازپخش در دسترس نیست." : "Replay data unavailable")}
      </div>
    );
  }

  if (candles.length === 0) {
    return (
      <div className="rounded-2xl border border-[#1E293B] bg-[#090D16] p-8 text-center text-xs text-slate-400">
        {locale === "fa"
          ? "هنوز کندلی (قبل از ورود، حین معامله یا پس از خروج) برای بازپخش این معامله دریافت نشده است."
          : "No OHLCV replay bars have been ingested for this trade yet."}
      </div>
    );
  }

  const phaseLabelMap: Record<string, string> =
    locale === "fa"
      ? {
          PRE_ENTRY: "پیش از ورود",
          IN_TRADE: "در جریان معامله",
          POST_EXIT: "پس از خروج",
          POST_EXIT_FIXED_30M: "۳۰ دقیقه بعد از خروج",
          POST_EXIT_ADAPTIVE_BARS: "پس از خروج (تطبیقی)",
        }
      : {
          PRE_ENTRY: "Pre-Entry",
          IN_TRADE: "In-Trade",
          POST_EXIT: "Post-Exit",
          POST_EXIT_FIXED_30M: "Post-Exit 30m",
          POST_EXIT_ADAPTIVE_BARS: "Post-Exit Adaptive",
        };

  return (
    <div className="space-y-4">
      <div className="glass-card rounded-2xl p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="cyan">{replay.trade.symbol}</Badge>
          <Badge tone={replay.trade.direction === "BUY" ? "emerald" : "crimson"}>
            {replay.trade.direction === "BUY"
              ? locale === "fa"
                ? "خرید"
                : "Buy"
              : locale === "fa"
                ? "فروش"
                : "Sell"}
          </Badge>
          <Badge tone="neutral">{replay.trade.entry_tf}</Badge>
          {currentCandle && (
            <Badge tone="amber">{phaseLabelMap[currentCandle.bar_phase] || currentCandle.bar_phase}</Badge>
          )}
        </div>
        <div className="flex items-center gap-3 text-xs font-num">
          <span className="text-slate-400">
            {locale === "fa" ? "سود/زیان:" : "PnL:"}{" "}
            <strong className={(replay.trade.net_pnl ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}>
              {formatMoney(replay.trade.net_pnl)}
            </strong>
          </span>
          <span className="text-slate-400">
            {locale === "fa" ? "ریسک به ریوارد:" : "R:"}{" "}
            <strong className="text-cyan-300">{formatR(replay.trade.rr_realized)}</strong>
          </span>
        </div>
      </div>

      <div className="rounded-2xl border border-[#1E293B] overflow-hidden bg-[#090D16]">
        <div ref={containerRef} className="w-full h-[260px] sm:h-[360px]" dir="ltr" />
      </div>

      {/* Controls Bar */}
      <div className="glass-card rounded-2xl p-3 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => {
                setPlaying(false);
                resetViewportRef.current = true;
                const entry = replay.markers.find((marker) => marker.type === "ENTRY");
                const entryIndex = replayEntryIndex(candles, entry?.time_unix ?? null);
                setStepIndex(entryIndex);
                chartRef.current?.timeScale().setVisibleLogicalRange(replayContextRange(entryIndex, candles.length - 1, (containerRef.current?.clientWidth || 600) / 8));
              }}
              aria-label="Reset replay"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => {
                setPlaying(false);
                setStepIndex((p) => Math.max(0, p - 1));
              }}
              aria-label="Step backward"
            >
              <ChevronLeft className="w-4 h-4" />
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => {
                if (stepIndex >= candles.length - 1) {
                  resetViewportRef.current = true;
                  setStepIndex(replayEntryIndex(candles, replay.markers.find((marker) => marker.type === "ENTRY")?.time_unix ?? null));
                }
                setPlaying((p) => !p);
              }}
              className="gap-1.5"
            >
              {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span>
                {playing
                  ? locale === "fa"
                    ? "توقف"
                    : "Pause"
                  : locale === "fa"
                    ? "پخش"
                    : "Play"}
              </span>
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => {
                setPlaying(false);
                setStepIndex((p) => Math.min(candles.length - 1, p + 1));
              }}
              aria-label="Step forward"
            >
              <ChevronRight className="w-4 h-4" />
            </Button>
          </div>

          <div className="flex items-center gap-1.5">
            {([1, 2, 5] as const).map((sp) => (
              <button
                key={sp}
                type="button"
                onClick={() => setSpeed(sp)}
                className={`px-2.5 py-1 rounded-lg text-xs font-num border cursor-pointer ${
                  speed === sp
                    ? "border-cyan-500/60 bg-cyan-500/20 text-cyan-200"
                    : "border-[#1E293B] bg-[#090D16] text-slate-400"
                }`}
              >
                {sp}x
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <input
            type="range"
            min={0}
            max={Math.max(0, candles.length - 1)}
            value={stepIndex}
            onChange={(e) => {
              setPlaying(false);
              setStepIndex(Number(e.target.value));
            }}
            className="w-full accent-cyan-400"
          />
          <span className="text-xs font-num text-slate-400 shrink-0">
            {stepIndex + 1} / {candles.length}
          </span>
        </div>

        {currentCandle && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 text-[11px] font-num text-slate-300 border-t border-[#1E293B]">
            <div>O: {formatPrice(currentCandle.open)}</div>
            <div>H: {formatPrice(currentCandle.high)}</div>
            <div>L: {formatPrice(currentCandle.low)}</div>
            <div>C: {formatPrice(currentCandle.close)}</div>
          </div>
        )}
      </div>

      {replay.post_exit_analyses.length > 0 && (
        <div className="space-y-2">
          {replay.post_exit_analyses.map((pe) => (
            <div
              key={pe.id}
              className="rounded-xl border border-[#1E293B] bg-[#111827]/70 p-3 text-xs space-y-1"
            >
              <div className="flex items-center justify-between">
                <Badge tone={pe.hit_tp_after_sl ? "crimson" : "cyan"}>{pe.window_type}</Badge>
                <span className="font-num text-slate-400">
                  {pe.bars_evaluated} {locale === "fa" ? "کندل" : "bars"} |{" "}
                  {locale === "fa" ? "سود جاگذاشته:" : "LOT:"} {pe.left_on_table_r ?? 0}R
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
      )}
    </div>
  );
}
