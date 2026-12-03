import * as React from "react";

import { cn } from "@/lib/utils";

export interface CardProps extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  action?: React.ReactNode;
}

export function Card({
  title,
  subtitle,
  action,
  className,
  children,
  ...props
}: CardProps) {
  return (
    <div
      className={cn(
        "glass-card rounded-2xl p-5 shadow-lg shadow-black/20",
        className,
      )}
      {...props}
    >
      {(title || subtitle || action) && (
        <div className="mb-3 pb-2.5 border-b border-[#1E293B] flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            {title && (
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                {title}
              </h3>
            )}
            {subtitle && <p className="text-[11px] text-slate-400 mt-0.5">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      {children}
    </div>
  );
}
