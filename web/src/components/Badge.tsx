import type { ReactNode } from "react";

const TONES = {
  good: "bg-brand-soft text-green-800",
  warn: "bg-amber-100 text-amber-800",
  bad: "bg-red-100 text-red-800",
  neutral: "bg-zinc-100 text-zinc-700",
};

export type BadgeTone = keyof typeof TONES;

export function Badge({ tone, children }: { tone: BadgeTone; children: ReactNode }) {
  return (
    <span className={`inline-flex shrink-0 items-center rounded-full px-2.5 py-1 text-xs leading-4 font-semibold ${TONES[tone]}`}>
      {children}
    </span>
  );
}
