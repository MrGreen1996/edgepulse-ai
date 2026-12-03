"use client";

import type { ECharts } from "echarts/core";
import { useEffect, useRef } from "react";

let echartsRegistered = false;

export function EChartsBox({
  option,
  height = 320,
  className = "",
}: {
  option: Record<string, unknown>;
  height?: number;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<ECharts | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !containerRef.current) return;
    let disposed = false;
    let observer: ResizeObserver | null = null;

    Promise.all([
      import("echarts/core"),
      import("echarts/charts"),
      import("echarts/components"),
      import("echarts/renderers"),
    ]).then(([core, charts, components, renderers]) => {
      if (disposed || !containerRef.current) return;
      if (!echartsRegistered) {
        core.use([
          charts.LineChart,
          charts.BarChart,
          charts.HeatmapChart,
          charts.ScatterChart,
          components.TitleComponent,
          components.GridComponent,
          components.TooltipComponent,
          components.LegendComponent,
          components.VisualMapComponent,
          components.MarkLineComponent,
          renderers.CanvasRenderer,
        ]);
        echartsRegistered = true;
      }

      const instance = core.init(containerRef.current, undefined, { renderer: "canvas" });
      chartRef.current = instance;
      instance.setOption(option, true);

      observer = new ResizeObserver(() => {
        if (!disposed && chartRef.current) {
          chartRef.current.resize();
        }
      });
      observer.observe(containerRef.current);
    });

    return () => {
      disposed = true;
      if (observer) {
        observer.disconnect();
      }
      if (chartRef.current) {
        chartRef.current.dispose();
        chartRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (chartRef.current) {
      chartRef.current.setOption(option, true);
    }
  }, [option]);

  return (
    <div
      ref={containerRef}
      style={{ height: `${height}px`, width: "100%" }}
      className={className}
    />
  );
}
