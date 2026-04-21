import { cn } from "@/lib/utils";
import { HTMLAttributes } from "react";

type Tone = "neutral" | "success" | "danger" | "warn" | "accent" | "live" | "paper";

const toneClass: Record<Tone, string> = {
  neutral: "bg-border/60 text-text",
  success: "bg-success/20 text-success",
  danger: "bg-danger/20 text-danger",
  warn: "bg-warn/20 text-warn",
  accent: "bg-accent/20 text-accent",
  live: "bg-danger/20 text-danger border border-danger/50",
  paper: "bg-accent/20 text-accent border border-accent/40",
};

export function Badge({
  tone = "neutral",
  className,
  ...rest
}: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium uppercase tracking-wider",
        toneClass[tone],
        className,
      )}
      {...rest}
    />
  );
}
