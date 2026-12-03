"use client";

import { animate, motion } from "framer-motion";
import * as React from "react";

import { cn } from "@/lib/utils";

export function AnimatedNumber({
  value,
  decimals = 0,
  prefix = "",
  suffix = "",
}: {
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
}) {
  const [display, setDisplay] = React.useState(value);
  const prevRef = React.useRef(value);

  React.useEffect(() => {
    const start = prevRef.current;
    prevRef.current = value;
    const ctrl = animate(start, value, {
      duration: 0.45,
      ease: "easeOut",
      onUpdate: (latest) => setDisplay(latest),
    });
    return () => ctrl.stop();
  }, [value]);

  const formatted = Number.isFinite(display)
    ? display.toFixed(decimals)
    : value.toFixed(decimals);

  return (
    <span className="font-num tabular-nums">
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
}

export function MotionCard({
  children,
  className,
  delay = 0,
  glowTone = "emerald",
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
  glowTone?: "emerald" | "cyan" | "amber" | "crimson" | "violet";
}) {
  const ringMap: Record<string, string> = {
    emerald: "hover:border-emerald-500/45 hover:shadow-emerald-500/10",
    cyan: "hover:border-cyan-500/45 hover:shadow-cyan-500/10",
    amber: "hover:border-amber-500/45 hover:shadow-amber-500/10",
    crimson: "hover:border-red-500/45 hover:shadow-red-500/10",
    violet: "hover:border-violet-500/45 hover:shadow-violet-500/10",
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, delay, ease: [0.22, 1, 0.36, 1] }}
      whileTap={{ scale: 0.99 }}
      className={cn(
        "vibrant-card relative overflow-hidden rounded-2xl p-4 sm:p-5 shadow-lg shadow-black/25",
        ringMap[glowTone] || ringMap.emerald,
        className,
      )}
    >
      {children}
    </motion.div>
  );
}

export function AmbientBackdrop() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 aurora-canvas overflow-hidden"
    >
      <div className="aurora-orb-a will-change-transform absolute -top-28 -start-24 w-[420px] h-[420px] rounded-full bg-emerald-500/12 blur-[90px]" />
      <div className="aurora-orb-b will-change-transform absolute top-1/4 -end-28 w-[380px] h-[380px] rounded-full bg-cyan-500/12 blur-[95px]" />
      <div className="aurora-orb-c will-change-transform absolute -bottom-28 start-1/3 w-[360px] h-[360px] rounded-full bg-violet-500/10 blur-[100px]" />
    </div>
  );
}
