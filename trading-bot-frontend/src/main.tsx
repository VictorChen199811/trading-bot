import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import "./index.css";
import { api } from "@/lib/api";
import { useAppStore } from "@/store";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 3_000, refetchInterval: 5_000 },
  },
});

function AuthBootstrap({ children }: { children: React.ReactNode }) {
  const setAuthRequired = useAppStore((s) => s.setAuthRequired);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .health()
      .then((h) => {
        if (!cancelled) setAuthRequired(!!h.auth_enabled);
      })
      .catch(() => {
        if (!cancelled) setAuthRequired(false);
      })
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [setAuthRequired]);

  if (!ready) {
    return (
      <div className="min-h-screen flex items-center justify-center text-muted">
        載入中…
      </div>
    );
  }
  return <>{children}</>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthBootstrap>
          <App />
        </AuthBootstrap>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
