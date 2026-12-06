"use client";

import { motion } from "framer-motion";
import { Cpu, Globe, Loader2, Lock } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ActionForm } from "@/components/ui/ActionForm";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiClient } from "@/lib/api";
import { dictionary } from "@/lib/i18n";
import { useAppStore } from "@/stores/appStore";

export default function LoginPage() {
  const router = useRouter();
  const locale = useAppStore((s) => s.locale);
  const setLocale = useAppStore((s) => s.setLocale);
  const setSession = useAppStore((s) => s.setSession);
  const refreshDashboard = useAppStore((s) => s.refreshDashboard);

  const t = dictionary[locale];
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    try {
      const resp = await apiClient.login(identifier.trim(), password);
      setSession(resp.data.access_token, resp.data.refresh_token, resp.data.user);
      await refreshDashboard();
      router.replace("/");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#090D16] flex flex-col items-center justify-center p-4">
      <div className="absolute top-4 end-4">
        <Button
          variant="outline"
          size="sm"
          onClick={() => setLocale(locale === "fa" ? "en" : "fa")}
          className="font-num"
        >
          <Globe className="w-3.5 h-3.5 text-cyan-400" />
          <span>{locale === "fa" ? "EN" : "FA"}</span>
        </Button>
      </div>

      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="w-full max-w-md"
      >
        <Card className="p-6 sm:p-8 space-y-6">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-emerald-500/20 to-cyan-500/20 border border-emerald-500/40 flex items-center justify-center">
              <Cpu className="w-6 h-6 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-100">{t.auth.loginTitle}</h1>
              <p className="text-xs text-slate-400">{t.auth.loginSubtitle}</p>
            </div>
          </div>

          {errorMsg && (
            <div className="rounded-xl border border-red-500/40 bg-red-500/15 px-3.5 py-2.5 text-xs text-red-300">
              {errorMsg}
            </div>
          )}

          <ActionForm onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs text-slate-300 mb-1.5">{t.auth.identifier}</label>
              <Input
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                required
                autoComplete="username"
                dir="ltr"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-300 mb-1.5">{t.auth.password}</label>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                dir="ltr"
              />
            </div>

            <Button type="submit" isLoading={loading} className="w-full" size="lg">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
              <span>{t.auth.signIn}</span>
            </Button>
          </ActionForm>

          <p className="text-xs text-slate-400 leading-relaxed text-center pt-2 border-t border-[#1E293B]">
            {t.auth.telegramHint}
          </p>
        </Card>
      </motion.div>
    </div>
  );
}
