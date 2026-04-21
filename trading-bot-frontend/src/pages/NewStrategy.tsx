import { FormEvent, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Label, Select } from "@/components/ui/Input";
import { Dialog } from "@/components/ui/Dialog";
import { formatPriceForInput, suggestedGridBounds } from "@/lib/gridSuggest";
import { cn, formatWithUnit, parseSymbolParts } from "@/lib/utils";
import type { Direction, GridType, Market, Mode } from "@/types";

interface FormState {
  name: string;
  symbol: string;
  market: Market;
  mode: Mode;
  lower_price: string;
  upper_price: string;
  grid_count: string;
  grid_type: GridType;
  infinite: boolean;
  quote_per_grid: string;
  leverage: string;
  direction: Direction;
  trailing_stop_pct: string;
  take_profit_pct: string;
  stop_loss_price: string;
  take_profit_price: string;
  auto_shift: boolean;
  shift_trigger_pct: string;
  initial_balance: string;
  risk_bypass_ack: boolean;
}

const initial: FormState = {
  name: "",
  symbol: "BTC/USDT",
  market: "spot",
  mode: "paper",
  lower_price: "50000",
  upper_price: "70000",
  grid_count: "20",
  grid_type: "arithmetic",
  infinite: false,
  quote_per_grid: "50",
  leverage: "1",
  direction: "long",
  trailing_stop_pct: "",
  take_profit_pct: "",
  stop_loss_price: "",
  take_profit_price: "",
  auto_shift: false,
  shift_trigger_pct: "0.1",
  initial_balance: "10000",
  risk_bypass_ack: false,
};

export default function NewStrategy() {
  const navigate = useNavigate();
  const status = useQuery({ queryKey: ["system-status"], queryFn: api.systemStatus });
  const [f, setF] = useState<FormState>(initial);
  const [suggestRangePct, setSuggestRangePct] = useState("10");
  const [confirm, setConfirm] = useState(false);
  const [confirmSymbol, setConfirmSymbol] = useState("");
  const [error, setError] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: (payload: unknown) => api.createStrategy(payload),
    onSuccess: (s) => {
      navigate(`/strategies/${s.id}`);
    },
    onError: (e: Error) => setError(e.message),
  });

  const update = <K extends keyof FormState>(k: K, v: FormState[K]) =>
    setF((prev) => ({ ...prev, [k]: v }));

  const hasRiskExit =
    f.trailing_stop_pct.trim() !== "" || f.stop_loss_price.trim() !== "";

  const buildPayload = () => {
    const opt = (s: string) => (s.trim() === "" ? null : Number(s));
    return {
      name: f.name,
      symbol: f.symbol,
      market: f.market,
      mode: f.mode,
      params: {
        lower_price: Number(f.lower_price),
        upper_price: Number(f.upper_price),
        grid_count: Number(f.grid_count),
        grid_type: f.grid_type,
        infinite: f.infinite,
        quote_per_grid: Number(f.quote_per_grid),
        leverage: Number(f.leverage),
        direction: f.direction,
        trailing_stop_pct: opt(f.trailing_stop_pct),
        take_profit_pct: opt(f.take_profit_pct),
        stop_loss_price: opt(f.stop_loss_price),
        take_profit_price: opt(f.take_profit_price),
        auto_shift: f.auto_shift,
        shift_trigger_pct: Number(f.shift_trigger_pct),
        initial_balance: f.mode === "paper" ? opt(f.initial_balance) : null,
      },
    };
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!hasRiskExit && !f.risk_bypass_ack) {
      setError(
        "請至少設定「跟隨止損」或「硬性止損價」其一；若刻意不設，請勾選下方「自行承擔風險」後再送出。",
      );
      return;
    }
    if (f.mode === "live") {
      setConfirm(true);
      return;
    }
    create.mutate(buildPayload());
  };

  const confirmLive = () => {
    if (!hasRiskExit && !f.risk_bypass_ack) {
      setError(
        "請至少設定「跟隨止損」或「硬性止損價」其一；若刻意不設，請勾選「自行承擔風險」。",
      );
      return;
    }
    if (confirmSymbol.trim() !== f.symbol) {
      setError("輸入的交易對不符");
      return;
    }
    setConfirm(false);
    setConfirmSymbol("");
    create.mutate(buildPayload());
  };

  const liveReady = status.data?.live_credentials_configured ?? false;
  const quoteAsset = parseSymbolParts(f.symbol).quote;

  const priceQ = useQuery({
    queryKey: ["market-price", f.market, f.symbol.trim()],
    queryFn: () => api.marketPrice(f.market, f.symbol.trim()),
    enabled: f.symbol.trim().length >= 3,
    refetchInterval: 15_000,
    staleTime: 5_000,
  });
  const midPrice = priceQ.data?.price ?? 0;
  const rangePctNum = Math.min(95, Math.max(0.5, Number(suggestRangePct) || 10));
  const suggestBounds = useMemo(
    () => suggestedGridBounds(midPrice, rangePctNum),
    [midPrice, rangePctNum],
  );
  const canApplySuggest =
    suggestBounds.lower > 0 &&
    suggestBounds.upper > suggestBounds.lower &&
    Number.isFinite(suggestBounds.lower) &&
    Number.isFinite(suggestBounds.upper);

  const applySuggestedBounds = () => {
    if (!canApplySuggest) return;
    setF((prev) => ({
      ...prev,
      lower_price: formatPriceForInput(suggestBounds.lower),
      upper_price: formatPriceForInput(suggestBounds.upper),
    }));
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <h1 className="text-2xl font-semibold">建立策略</h1>
      {error && (
        <div className="p-3 rounded-md bg-danger/20 text-danger text-sm">{error}</div>
      )}

      <form onSubmit={onSubmit} className="space-y-5">
        <Card>
          <CardHeader>
            <CardTitle>基本資訊</CardTitle>
          </CardHeader>
          <CardBody className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Field label="策略名稱" required>
              <Input
                required
                value={f.name}
                onChange={(e) => update("name", e.target.value)}
                placeholder="例: BTC 長期網格"
              />
            </Field>
            <Field label="交易對">
              <Input
                required
                value={f.symbol}
                onChange={(e) => update("symbol", e.target.value.toUpperCase())}
              />
            </Field>
            <Field label="市場">
              <Select
                value={f.market}
                onChange={(e) => update("market", e.target.value as Market)}
              >
                <option value="spot">現貨 Spot</option>
                <option value="futures">U 本位合約 Futures</option>
              </Select>
            </Field>
            <Field label="方向">
              <Select
                value={f.direction}
                onChange={(e) => update("direction", e.target.value as Direction)}
                disabled={f.market === "spot"}
              >
                <option value="long">做多 Long</option>
                <option value="short" disabled={f.market === "spot"}>
                  做空 Short(僅合約)
                </option>
                <option value="both" disabled={f.market === "spot"}>
                  雙向(僅合約)
                </option>
              </Select>
            </Field>
            {f.market === "futures" && (
              <Field label="槓桿 (1~125)">
                <div className="flex items-center gap-2">
                  <Input
                    type="number"
                    min={1}
                    max={125}
                    value={f.leverage}
                    onChange={(e) => update("leverage", e.target.value)}
                    className="flex-1 min-w-0"
                  />
                  <span className="text-sm text-muted shrink-0">x</span>
                </div>
              </Field>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>交易模式</CardTitle>
          </CardHeader>
          <CardBody>
            <div className="grid grid-cols-2 gap-3">
              <ModeTile
                active={f.mode === "paper"}
                onClick={() => update("mode", "paper")}
                title="模擬交易 Paper"
                desc="使用真實行情 + 虛擬餘額,不會下真實訂單"
                tone="accent"
              />
              <ModeTile
                active={f.mode === "live"}
                onClick={() =>
                  liveReady
                    ? update("mode", "live")
                    : setError(".env 未設定 BINANCE_API_KEY/SECRET,無法使用實盤")
                }
                title="實盤交易 LIVE"
                desc={
                  liveReady
                    ? "會透過 API 實際下單,請謹慎設定風控參數"
                    : "未配置 API Key,無法使用"
                }
                tone="danger"
                disabled={!liveReady}
              />
            </div>
            {f.mode === "paper" && (
              <div className="mt-4">
                <Field label="模擬初始餘額">
                  <div className="flex items-center gap-2">
                    <Input
                      type="number"
                      value={f.initial_balance}
                      onChange={(e) => update("initial_balance", e.target.value)}
                      className="flex-1 min-w-0"
                    />
                    <span className="text-sm text-muted shrink-0">USDT</span>
                  </div>
                </Field>
              </div>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>網格參數</CardTitle>
          </CardHeader>
          <CardBody className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <p className="md:col-span-2 text-xs text-muted leading-relaxed border border-border rounded-md p-3 bg-bg">
              請依交易對近期高低與波動設定上下界；價格常穿出區間時，未實現盈虧容易長期為負。可搭配下方「動態上下界平移」實驗，讓區間跟隨價格中心漂移（
              <span className="font-mono">shift_trigger_pct</span> 過小會頻繁平移，過大則反應遲鈍）。詳見倉庫{" "}
              <span className="font-mono">docs/操作教學.md</span>「6.1 網格區間與動態平移」。
            </p>

            <div className="md:col-span-2 rounded-md border border-accent/30 bg-accent/5 p-3 space-y-3">
              <div className="text-sm font-medium">網格上下界建議（依即時參考價）</div>
              <div className="flex flex-wrap items-end gap-3">
                <Field label="區間半寬（±%）">
                  <Select
                    value={suggestRangePct}
                    onChange={(e) => setSuggestRangePct(e.target.value)}
                  >
                    <option value="5">± 5%</option>
                    <option value="10">± 10%</option>
                    <option value="15">± 15%</option>
                    <option value="20">± 20%</option>
                    <option value="30">± 30%</option>
                  </Select>
                </Field>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={applySuggestedBounds}
                  disabled={!canApplySuggest}
                >
                  套用建議上下界
                </Button>
              </div>
              {priceQ.isLoading && (
                <p className="text-xs text-muted">正在取得參考價…</p>
              )}
              {priceQ.isError && (
                <p className="text-xs text-danger">
                  無法取得價格：{(priceQ.error as Error)?.message ?? "請稍後再試"}
                </p>
              )}
              {!priceQ.isLoading && !priceQ.isError && midPrice <= 0 && (
                <p className="text-xs text-muted">
                  尚無參考價。請確認交易對格式（例如{" "}
                  <span className="font-mono">BTC/USDT</span>
                  ）與市場類型一致，或稍後重試。
                </p>
              )}
              {!priceQ.isLoading && midPrice > 0 && (
                <div className="text-xs space-y-1 font-mono">
                  <div className="text-muted">
                    參考價（約每 15s 更新）{" "}
                    <span className="text-text">
                      {formatWithUnit(midPrice, quoteAsset, 4)}
                    </span>
                  </div>
                  <div>
                    建議下界{" "}
                    <span className="text-text">
                      {formatWithUnit(suggestBounds.lower, quoteAsset, 4)}
                    </span>
                    <span className="text-muted mx-1">｜</span>
                    建議上界{" "}
                    <span className="text-text">
                      {formatWithUnit(suggestBounds.upper, quoteAsset, 4)}
                    </span>
                  </div>
                  <p className="text-muted font-sans not-italic">
                    以參考價為中心對稱 ±{rangePctNum.toFixed(0)}%，實際波動請自行調整；合約與現貨報價可能略有差異。
                  </p>
                </div>
              )}
            </div>

            <Field label="價格下界">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  step="any"
                  required
                  value={f.lower_price}
                  onChange={(e) => update("lower_price", e.target.value)}
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">{quoteAsset}</span>
              </div>
            </Field>
            <Field label="價格上界">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  step="any"
                  required
                  value={f.upper_price}
                  onChange={(e) => update("upper_price", e.target.value)}
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">{quoteAsset}</span>
              </div>
            </Field>
            <Field label="網格數量 (2~500)">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  min={2}
                  max={500}
                  required
                  value={f.grid_count}
                  onChange={(e) => update("grid_count", e.target.value)}
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">格</span>
              </div>
            </Field>
            <Field label="網格類型">
              <Select
                value={f.grid_type}
                onChange={(e) => update("grid_type", e.target.value as GridType)}
              >
                <option value="arithmetic">等差 Arithmetic</option>
                <option value="geometric">等比 Geometric</option>
              </Select>
            </Field>
            <Field label="每格下單金額">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  step="any"
                  required
                  value={f.quote_per_grid}
                  onChange={(e) => update("quote_per_grid", e.target.value)}
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">USDT</span>
              </div>
            </Field>
            <Field label="無限網格">
              <label className="flex items-center gap-2 h-9">
                <input
                  type="checkbox"
                  checked={f.infinite}
                  onChange={(e) => update("infinite", e.target.checked)}
                />
                <span className="text-sm text-muted">
                  價格超越邊界時自動延展
                </span>
              </label>
            </Field>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>進階 / 風控</CardTitle>
          </CardHeader>
          <CardBody className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {!hasRiskExit && (
              <p className="md:col-span-2 text-xs text-amber-700 dark:text-amber-300/90 leading-relaxed border border-amber-500/40 rounded-md p-3 bg-amber-500/10">
                建議至少填寫「跟隨止損」或「硬性止損價」其一，作為區間設錯或單邊行情時的退場紀律。若兩者皆留空，送出前請勾選頁尾「自行承擔風險」。說明見{" "}
                <span className="font-mono">docs/操作教學.md</span>「6.2 退場風控」。
              </p>
            )}
            <Field label="跟隨止損 (%,空白=關)">
              <Input
                type="number"
                step="any"
                min={0}
                max={1}
                value={f.trailing_stop_pct}
                onChange={(e) => update("trailing_stop_pct", e.target.value)}
                placeholder="例: 0.05 = -5%"
              />
            </Field>
            <Field label="跟隨止盈 (%,空白=關)">
              <Input
                type="number"
                step="any"
                min={0}
                value={f.take_profit_pct}
                onChange={(e) => update("take_profit_pct", e.target.value)}
                placeholder="例: 0.2 = +20%"
              />
            </Field>
            <Field label="硬性止損價">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  step="any"
                  value={f.stop_loss_price}
                  onChange={(e) => update("stop_loss_price", e.target.value)}
                  placeholder="到達即全部清倉"
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">{quoteAsset}</span>
              </div>
            </Field>
            <Field label="硬性止盈價">
              <div className="flex items-center gap-2">
                <Input
                  type="number"
                  step="any"
                  value={f.take_profit_price}
                  onChange={(e) => update("take_profit_price", e.target.value)}
                  placeholder="到達即全部清倉"
                  className="flex-1 min-w-0"
                />
                <span className="text-sm text-muted shrink-0">{quoteAsset}</span>
              </div>
            </Field>
            <Field label="動態上下界平移">
              <label className="flex items-center gap-2 h-9">
                <input
                  type="checkbox"
                  checked={f.auto_shift}
                  onChange={(e) => update("auto_shift", e.target.checked)}
                />
                <span className="text-sm text-muted">突破時自動平移區間</span>
              </label>
            </Field>
            <Field label="平移觸發比例 (0~1)">
              <Input
                type="number"
                step="any"
                min={0}
                max={1}
                value={f.shift_trigger_pct}
                onChange={(e) => update("shift_trigger_pct", e.target.value)}
              />
            </Field>
          </CardBody>
        </Card>

        <label className="flex items-start gap-2 text-sm text-muted cursor-pointer select-none">
          <input
            type="checkbox"
            className="mt-1 shrink-0"
            checked={f.risk_bypass_ack}
            onChange={(e) => update("risk_bypass_ack", e.target.checked)}
          />
          <span>
            我了解風險：未設定跟隨止損與硬性止損價時，行情單邊穿出網格區間可能導致長期未實現虧損或實盤重大損失，仍要建立此策略。
          </span>
        </label>

        <div className="flex justify-end gap-3">
          <Button type="button" variant="outline" onClick={() => navigate(-1)}>
            取消
          </Button>
          <Button
            type="submit"
            variant={f.mode === "live" ? "danger" : "primary"}
            disabled={create.isPending}
          >
            {create.isPending
              ? "建立中…"
              : f.mode === "live"
                ? "建立 LIVE 策略"
                : "建立 PAPER 策略"}
          </Button>
        </div>
      </form>

      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title="⚠ 確認建立實盤策略"
      >
        <p className="text-sm text-muted mb-4">
          你即將建立一個使用實際資金的策略。為避免誤操作,請再輸入一次交易對名稱:
        </p>
        <div className="font-mono text-lg text-center py-2 rounded-md bg-bg mb-3">
          {f.symbol}
        </div>
        <Input
          value={confirmSymbol}
          onChange={(e) => setConfirmSymbol(e.target.value.toUpperCase())}
          placeholder="請輸入交易對"
          className="mb-4"
        />
        <div className="flex justify-end gap-3">
          <Button variant="outline" onClick={() => setConfirm(false)}>
            取消
          </Button>
          <Button variant="danger" onClick={confirmLive}>
            確認建立
          </Button>
        </div>
      </Dialog>
    </div>
  );
}

function Field({
  label,
  required,
  children,
}: {
  label: string;
  required?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div>
      <Label>
        {label}
        {required && <span className="text-danger ml-1">*</span>}
      </Label>
      {children}
    </div>
  );
}

function ModeTile({
  active,
  onClick,
  title,
  desc,
  tone,
  disabled,
}: {
  active: boolean;
  onClick: () => void;
  title: string;
  desc: string;
  tone: "accent" | "danger";
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "text-left rounded-lg border-2 p-4 transition-all",
        active
          ? tone === "danger"
            ? "border-danger bg-danger/10"
            : "border-accent bg-accent/10"
          : "border-border bg-bg hover:border-muted",
        disabled && "opacity-50 cursor-not-allowed",
      )}
    >
      <div className="font-semibold mb-1">{title}</div>
      <div className="text-xs text-muted">{desc}</div>
    </button>
  );
}
