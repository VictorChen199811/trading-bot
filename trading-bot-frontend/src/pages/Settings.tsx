import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useAppStore } from "@/store";
import { formatPct, formatWithUnit } from "@/lib/utils";

export default function Settings() {
  const s = useQuery({ queryKey: ["system-settings"], queryFn: api.settings });
  const theme = useAppStore((st) => st.theme);
  const toggleTheme = useAppStore((st) => st.toggleTheme);

  if (s.isLoading) return <div className="text-muted">載入中…</div>;
  const d = s.data ?? {};

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <h1 className="text-2xl font-semibold">設定</h1>

      <Card>
        <CardHeader>
          <CardTitle>API Key</CardTitle>
        </CardHeader>
        <CardBody className="space-y-3 text-sm">
          <p className="text-muted">
            API Key 從 <code className="bg-bg px-1 rounded">.env</code> 載入。
            如需更換,請停機後修改 <code className="bg-bg px-1 rounded">.env</code>{" "}
            並重新部署。
          </p>
          <Row label="環境">
            <Badge tone={d.binance_env === "mainnet" ? "danger" : "accent"}>
              {String(d.binance_env ?? "-").toUpperCase()}
            </Badge>
          </Row>
          <Row label="API Key">
            <code>{String(d.api_key_masked || "未配置")}</code>
          </Row>
          <Row label="API Secret">
            <code>{String(d.api_secret_masked || "未配置")}</code>
          </Row>
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>預設交易成本(模擬盤使用)</CardTitle>
        </CardHeader>
        <CardBody className="space-y-3 text-sm">
          <Row label="Taker 手續費">
            <code>{formatPct(Number(d.default_taker_fee))}</code>
          </Row>
          <Row label="Maker 手續費">
            <code>{formatPct(Number(d.default_maker_fee))}</code>
          </Row>
          <Row label="滑點">
            <code>{formatPct(Number(d.default_slippage))}</code>
          </Row>
          <Row label="Paper 初始餘額">
            <code>{formatWithUnit(Number(d.paper_initial_balance), "USDT")}</code>
          </Row>
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>風控限制</CardTitle>
        </CardHeader>
        <CardBody className="space-y-3 text-sm">
          <Row label="最大同時運行策略數">
            <code>
              {d.max_strategies != null ? `${d.max_strategies} 個` : "-"}
            </code>
          </Row>
          <Row label="日虧損上限">
            <code>{formatPct(Number(d.max_daily_loss_pct))}</code>
          </Row>
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>外觀</CardTitle>
        </CardHeader>
        <CardBody className="flex items-center justify-between">
          <span className="text-sm text-muted">主題</span>
          <Button variant="outline" size="sm" onClick={toggleTheme}>
            切換 ({theme === "dark" ? "深色" : "淺色"})
          </Button>
        </CardBody>
      </Card>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-muted">{label}</span>
      <span>{children}</span>
    </div>
  );
}
