"use client";

import { useMemo } from "react";

import { EChartsBox } from "@/components/quant/EChartsBox";
import { BacktestStats, MfeMaeResponse, WhatIfResponse } from "@/lib/api";

export function EquityCurveChart({
  curve,
  label = "Equity ($)",
  ddLabel = "Drawdown ($)",
}: {
  curve: BacktestStats["equity_curve"];
  label?: string;
  ddLabel?: string;
}) {
  const option = useMemo(() => {
    const xs = curve.map((p) => `#${p.index} ${p.symbol}`);
    const eq = curve.map((p) => p.cumulative_equity);
    const dd = curve.map((p) => p.drawdown_usd);
    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "axis" },
      legend: { data: [label, ddLabel], textStyle: { color: "#94A3B8" } },
      grid: { left: 52, right: 52, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: xs,
        axisLine: { lineStyle: { color: "#1E293B" } },
        axisLabel: { color: "#64748B", fontSize: 10 },
      },
      yAxis: [
        {
          type: "value",
          splitLine: { lineStyle: { color: "#1E293B", type: "dashed" } },
          axisLabel: { color: "#94A3B8", fontSize: 10 },
        },
        {
          type: "value",
          inverse: true,
          splitLine: { show: false },
          axisLabel: { color: "#EF4444", fontSize: 10 },
        },
      ],
      series: [
        {
          name: label,
          type: "line",
          smooth: true,
          data: eq,
          lineStyle: { color: "#10B981", width: 2.5 },
          itemStyle: { color: "#10B981" },
          areaStyle: {
            color: {
              type: "linear",
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: "rgba(16,185,129,0.28)" },
                { offset: 1, color: "rgba(16,185,129,0.02)" },
              ],
            },
          },
        },
        {
          name: ddLabel,
          type: "bar",
          yAxisIndex: 1,
          data: dd,
          itemStyle: { color: "rgba(239,68,68,0.45)" },
        },
      ],
    };
  }, [curve, label, ddLabel]);

  return <EChartsBox option={option} height={300} />;
}

export function HourDayHeatmapChart({
  matrix,
}: {
  matrix: BacktestStats["hour_day_matrix"];
}) {
  const option = useMemo(() => {
    const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
    const hours = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, "0")}`);
    const data = matrix
      .filter((c) => c.trades > 0)
      .map((c) => [c.hour, c.day_index, Number((c.total_r ?? 0).toFixed(2))]);
    const maxAbs = Math.max(
      1,
      ...data.map((d) => Math.abs(d[2])),
    );

    return {
      backgroundColor: "transparent",
      tooltip: {
        position: "top",
        formatter: (params: { data: [number, number, number] }) => {
          const [h, dIdx, val] = params.data;
          const cell = matrix.find((m) => m.hour === h && m.day_index === dIdx);
          return `${days[dIdx]} ${hours[h]}:00 UTC<br/>R: <b>${val}R</b> | Trades: ${cell?.trades ?? 0} | WR: ${cell?.win_rate_pct ?? 0}%`;
        },
      },
      grid: { left: 46, right: 20, top: 14, bottom: 52 },
      xAxis: {
        type: "category",
        data: hours,
        axisLabel: { color: "#94A3B8", fontSize: 10 },
        axisLine: { lineStyle: { color: "#1E293B" } },
      },
      yAxis: {
        type: "category",
        data: days,
        axisLabel: { color: "#94A3B8", fontSize: 10 },
        axisLine: { lineStyle: { color: "#1E293B" } },
      },
      visualMap: {
        min: -maxAbs,
        max: maxAbs,
        calculable: false,
        orient: "horizontal",
        left: "center",
        bottom: 4,
        textStyle: { color: "#94A3B8", fontSize: 10 },
        inRange: {
          color: ["#EF4444", "#1E293B", "#10B981"],
        },
      },
      series: [
        {
          name: "R-Matrix",
          type: "heatmap",
          data,
          label: { show: false },
          emphasis: {
            itemStyle: { borderColor: "#06B6D4", borderWidth: 1.5 },
          },
        },
      ],
    };
  }, [matrix]);

  return <EChartsBox option={option} height={280} />;
}

export function MfeMaeScatterChart({
  data,
}: {
  data: MfeMaeResponse;
}) {
  const option = useMemo(() => {
    const wins = data.scatter_points
      .filter((p) => p.outcome === "WIN" && p.mae_r !== null && p.mfe_r !== null)
      .map((p) => [p.mae_r, p.mfe_r, p.symbol, p.rr_realized]);
    const losses = data.scatter_points
      .filter((p) => p.outcome !== "WIN" && p.mae_r !== null && p.mfe_r !== null)
      .map((p) => [p.mae_r, p.mfe_r, p.symbol, p.rr_realized]);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        formatter: (params: { data: [number, number, string, number] }) => {
          const [mae, mfe, sym, rr] = params.data;
          return `<b>${sym}</b><br/>MAE: ${mae}R<br/>MFE: ${mfe}R<br/>Realized: ${rr}R`;
        },
      },
      legend: { data: ["Winners", "Losses / BE"], textStyle: { color: "#94A3B8" } },
      grid: { left: 50, right: 24, top: 38, bottom: 42 },
      xAxis: {
        type: "value",
        name: "MAE (R)",
        nameLocation: "middle",
        nameGap: 24,
        nameTextStyle: { color: "#94A3B8", fontSize: 11 },
        splitLine: { lineStyle: { color: "#1E293B", type: "dashed" } },
        axisLabel: { color: "#94A3B8", fontSize: 10 },
      },
      yAxis: {
        type: "value",
        name: "MFE (R)",
        nameTextStyle: { color: "#94A3B8", fontSize: 11 },
        splitLine: { lineStyle: { color: "#1E293B", type: "dashed" } },
        axisLabel: { color: "#94A3B8", fontSize: 10 },
      },
      series: [
        {
          name: "Winners",
          type: "scatter",
          symbolSize: 11,
          data: wins,
          itemStyle: { color: "#10B981" },
          markLine: data.optimal_sl_80th_r !== null
            ? {
                symbol: "none",
                label: { formatter: `SL 80%: ${data.optimal_sl_80th_r}R`, color: "#F59E0B" },
                lineStyle: { color: "#F59E0B", type: "dashed" },
                data: [{ xAxis: data.optimal_sl_80th_r }],
              }
            : undefined,
        },
        {
          name: "Losses / BE",
          type: "scatter",
          symbolSize: 10,
          data: losses,
          itemStyle: { color: "#EF4444" },
        },
      ],
    };
  }, [data]);

  return <EChartsBox option={option} height={340} />;
}

export function WhatIfComparisonChart({
  data,
  realLabel = "Real Equity",
  simLabel = "Simulated Equity",
}: {
  data: WhatIfResponse;
  realLabel?: string;
  simLabel?: string;
}) {
  const option = useMemo(() => {
    const maxLen = Math.max(data.real_curve.length, data.simulated_curve.length);
    const xs = Array.from({ length: maxLen }, (_, i) => `#${i + 1}`);
    const realSeries = data.real_curve.map((p) => p.cumulative_equity);
    const simSeries = data.simulated_curve.map((p) => p.cumulative_equity);

    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "axis" },
      legend: { data: [realLabel, simLabel], textStyle: { color: "#94A3B8" } },
      grid: { left: 56, right: 20, top: 38, bottom: 28 },
      xAxis: {
        type: "category",
        data: xs,
        axisLabel: { color: "#64748B", fontSize: 10 },
        axisLine: { lineStyle: { color: "#1E293B" } },
      },
      yAxis: {
        type: "value",
        splitLine: { lineStyle: { color: "#1E293B", type: "dashed" } },
        axisLabel: { color: "#94A3B8", fontSize: 10 },
      },
      series: [
        {
          name: realLabel,
          type: "line",
          smooth: true,
          data: realSeries,
          lineStyle: { color: "#64748B", width: 2, type: "dashed" },
          itemStyle: { color: "#64748B" },
        },
        {
          name: simLabel,
          type: "line",
          smooth: true,
          data: simSeries,
          lineStyle: { color: "#06B6D4", width: 3 },
          itemStyle: { color: "#06B6D4" },
          areaStyle: {
            color: {
              type: "linear",
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: "rgba(6,182,212,0.28)" },
                { offset: 1, color: "rgba(6,182,212,0.02)" },
              ],
            },
          },
        },
      ],
    };
  }, [data, realLabel, simLabel]);

  return <EChartsBox option={option} height={320} />;
}
