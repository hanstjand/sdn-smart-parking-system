import type { ReactNode } from "react";

const TONES = {
  info: "border-zinc-200 bg-white text-zinc-700",
  warn: "border-warn/30 bg-amber-50 text-amber-900",
  error: "border-taken/30 bg-red-50 text-red-900",
};

export function Notice({ tone = "info", children }: { tone?: keyof typeof TONES; children: ReactNode }) {
  return (
    <div role={tone === "info" ? "status" : "alert"} className={`rounded-2xl border px-4 py-3 text-sm ${TONES[tone]}`}>
      {children}
    </div>
  );
}
