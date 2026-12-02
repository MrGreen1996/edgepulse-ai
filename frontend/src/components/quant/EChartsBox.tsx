"use client";

import { useEffect, useRef } from "react";

type EChartsModule = typeof import("echarts");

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
  const chartRef = useRef<ReturnType<EChartsModule["init"]> | null>(null);

  useEffect(() => {
    if (typeof window === "undefined" || !containerRef.current) return;
    let disposed = false;
    let observer: ResizeObserver | null = null;

    import("echarts").then((echarts) => {
      if (disposed || !containerRef.current) return;
      const instance = echarts.init(containerRef.current, undefined, { renderer: "canvas" });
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
