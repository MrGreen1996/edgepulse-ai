"use client";

import { AlertTriangle, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { apiClient } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

function MagicLoginContent() {
  const router = useRouter();
  const params = useSearchParams();
  const locale = useAppStore((s) => s.locale);
  const setSession = useAppStore((s) => s.setSession);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);

  const t = dictionary[locale];
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const token = params.get("token");
    if (!token) {
      setErrorMsg(t.auth.magicFailed);
      return;
    }

    let active = true;
    apiClient
      .magicLogin(token)
      .then(async (resp) => {
        if (!active) return;
        setSession(resp.data.access_token, resp.data.refresh_token, resp.data.user);
        await refreshDashboard();
        router.replace("/");
      })
      .catch((err) => {
        if (!active) return;
        setErrorMsg(err instanceof Error ? err.message : t.auth.magicFailed);
      });

    return () => {
      active = false;
    };
  }, [params, router, setSession, refreshDashboard, t.auth.magicFailed]);

  return (
    <div className="min-h-screen bg-[#090D16] flex items-center justify-center p-4">
      <Card className="w-full max-w-md text-center space-y-4 py-8">
        {!errorMsg ? (
          <>
            <Loader2 className="w-8 h-8 text-emerald-400 animate-spin mx-auto" />
            <p className="text-sm text-slate-200">{t.auth.magicLoggingIn}</p>
          </>
        ) : (
          <>
            <AlertTriangle className="w-8 h-8 text-red-400 mx-auto" />
            <p className="text-sm text-red-300">{errorMsg}</p>
            <Link href="/login">
              <Button variant="outline">{t.auth.backToLogin}</Button>
            </Link>
          </>
        )}
      </Card>
    </div>
  );
}

export default function MagicLoginPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen bg-[#090D16] flex items-center justify-center">
          <Loader2 className="w-8 h-8 text-cyan-400 animate-spin" />
        </div>
      }
    >
      <MagicLoginContent />
    </Suspense>
  );
}
