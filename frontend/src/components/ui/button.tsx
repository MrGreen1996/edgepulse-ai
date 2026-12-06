"use client";

import * as React from "react";
import { Loader2 } from "lucide-react";
import { toast } from "@/stores/toastStore";
import { FormBusyContext } from "@/components/ui/ActionForm";

import { cn } from "@/lib/utils";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  isLoading?: boolean;
  loadingText?: string;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", isLoading = false, loadingText, children, disabled, onClick, ...props }, ref) => {
    const [pending, setPending] = React.useState(false);
    const formBusy = React.useContext(FormBusyContext);
    const pendingRef = React.useRef(false);
    const busy = isLoading || pending || (formBusy && props.type === "submit");
    const variants: Record<NonNullable<ButtonProps["variant"]>, string> = {
      primary:
        "bg-emerald-500 text-slate-950 font-semibold hover:bg-emerald-400 focus-visible:ring-emerald-400",
      secondary:
        "bg-slate-800 text-slate-100 hover:bg-slate-700 border border-slate-700 focus-visible:ring-slate-500",
      outline:
        "bg-transparent text-slate-200 border border-[#1E293B] hover:bg-slate-800/70 focus-visible:ring-cyan-500",
      ghost: "bg-transparent text-slate-300 hover:bg-slate-800/60 focus-visible:ring-slate-500",
      danger:
        "bg-red-500/20 text-red-300 border border-red-500/40 hover:bg-red-500/30 focus-visible:ring-red-400",
    };

    const sizes: Record<NonNullable<ButtonProps["size"]>, string> = {
      sm: "h-8 px-3 text-xs rounded-lg",
      md: "h-10 px-4 text-sm rounded-xl",
      lg: "h-11 px-5 text-sm rounded-xl",
    };

    return (
      <button
        ref={ref}
        disabled={disabled || busy || formBusy}
        aria-busy={busy || undefined}
        onClick={(event) => {
          if (pendingRef.current || busy) { event.preventDefault(); return; }
          try {
            const result = onClick?.(event) as unknown;
            if (result && typeof (result as Promise<unknown>).then === "function") {
              pendingRef.current = true;
              setPending(true);
              void Promise.resolve(result).catch((error: unknown) => {
                toast.error(error instanceof Error ? error.message : (document.documentElement.lang === "fa" ? "عملیات انجام نشد" : "Action failed"));
              }).finally(() => { pendingRef.current = false; setPending(false); });
            }
          } catch (error) {
            toast.error(error instanceof Error ? error.message : (document.documentElement.lang === "fa" ? "عملیات انجام نشد" : "Action failed"));
          }
        }}
        className={cn(
          "relative inline-flex max-w-full items-center justify-center gap-2 transition-colors duration-150 active:brightness-90 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2",
          variants[variant],
          sizes[size],
          className,
        )}
        {...props}
      >
        <span className={`inline-flex min-w-0 items-center justify-center gap-2 ${busy ? "invisible" : ""}`}>{children}</span>
        {busy && <span className="absolute inset-0 flex items-center justify-center gap-2 px-2" role="status"><Loader2 aria-hidden="true" className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none" />{loadingText ? <span className="truncate">{loadingText}</span> : <span className="sr-only">{typeof document !== "undefined" && document.documentElement.lang === "fa" ? "در حال انجام" : "Loading"}</span>}</span>}
      </button>
    );
  },
);
Button.displayName = "Button";
