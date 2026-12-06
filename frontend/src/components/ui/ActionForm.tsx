"use client";

import { createContext, useRef, useState, type FormEvent, type FormHTMLAttributes } from "react";
import { toast } from "@/stores/toastStore";

export const FormBusyContext = createContext(false);

export function ActionForm({ onSubmit, children, ...props }: Omit<FormHTMLAttributes<HTMLFormElement>, "onSubmit"> & {
  onSubmit?: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  return <FormBusyContext.Provider value={busy}>
    <form {...props} aria-busy={busy || undefined} onSubmit={async (event) => {
      event.preventDefault();
      if (busyRef.current || !onSubmit) return;
      busyRef.current = true;
      setBusy(true);
      try { await onSubmit(event); }
      catch (error) { toast.error(error instanceof Error ? error.message : (document.documentElement.lang === "fa" ? "عملیات انجام نشد" : "Action failed")); }
      finally { busyRef.current = false; setBusy(false); }
    }}>{children}</form>
  </FormBusyContext.Provider>;
}
