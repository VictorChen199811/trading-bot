import { create } from "zustand";

interface AppState {
  wsConnected: boolean;
  theme: "dark" | "light";
  /** null = 尚未從 /api/health 載入 */
  authRequired: boolean | null;
  setWsConnected: (v: boolean) => void;
  setAuthRequired: (v: boolean) => void;
  toggleTheme: () => void;
}

export const useAppStore = create<AppState>((set) => ({
  wsConnected: false,
  theme: "dark",
  authRequired: null,
  setWsConnected: (v) => set({ wsConnected: v }),
  setAuthRequired: (v) => set({ authRequired: v }),
  toggleTheme: () =>
    set((s) => {
      const next = s.theme === "dark" ? "light" : "dark";
      document.documentElement.classList.toggle("light", next === "light");
      document.documentElement.classList.toggle("dark", next === "dark");
      return { theme: next };
    }),
}));
