import { Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { RequireAuth } from "@/components/RequireAuth";
import Overview from "@/pages/Overview";
import Strategies from "@/pages/Strategies";
import StrategyDetail from "@/pages/StrategyDetail";
import NewStrategy from "@/pages/NewStrategy";
import BacktestHub from "@/pages/BacktestHub";
import Settings from "@/pages/Settings";
import CryptoPulsePage from "@/pages/CryptoPulse";
import Login from "@/pages/Login";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<Overview />} />
          <Route path="/strategies" element={<Strategies />} />
          <Route path="/cryptopulse" element={<CryptoPulsePage />} />
          <Route path="/backtest" element={<BacktestHub />} />
          <Route path="/strategies/new" element={<NewStrategy />} />
          <Route path="/strategies/:id" element={<StrategyDetail />} />
          <Route path="/settings" element={<Settings />} />
        </Route>
      </Route>
    </Routes>
  );
}
