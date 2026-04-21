import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { setToken } from "@/lib/authToken";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/Card";
import { useAppStore } from "@/store";

export default function Login() {
  const navigate = useNavigate();
  const authRequired = useAppStore((s) => s.authRequired);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (authRequired === false) {
      navigate("/", { replace: true });
    }
  }, [authRequired, navigate]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      const out = await api.login(username.trim(), password);
      setToken(out.access_token);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "登入失敗");
    } finally {
      setPending(false);
    }
  }

  if (authRequired === null) {
    return (
      <div className="min-h-screen flex items-center justify-center text-muted">
        載入中…
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center px-4">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <h1 className="text-2xl font-semibold tracking-wide">
            <span className="text-accent">◆</span> Binance Grid Bot
          </h1>
          <p className="text-sm text-muted mt-2">請登入以使用儀表板</p>
        </div>
        <Card>
          <CardHeader>
            <CardTitle>登入</CardTitle>
          </CardHeader>
          <CardBody>
            <form onSubmit={onSubmit} className="space-y-4">
              <div>
                <label className="block text-xs text-muted mb-1.5">帳號</label>
                <Input
                  name="username"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1.5">密碼</label>
                <Input
                  type="password"
                  name="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              {error ? (
                <p className="text-sm text-red-500 dark:text-red-400">{error}</p>
              ) : null}
              <Button type="submit" className="w-full" disabled={pending}>
                {pending ? "登入中…" : "登入"}
              </Button>
            </form>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
