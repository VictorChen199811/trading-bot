import { Badge } from "@/components/ui/Badge";
import type { Mode } from "@/types";

export function LiveBadge({ mode }: { mode: Mode }) {
  return (
    <Badge tone={mode === "live" ? "live" : "paper"}>
      {mode === "live" ? "實盤 LIVE" : "模擬 PAPER"}
    </Badge>
  );
}
