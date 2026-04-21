import { useEffect } from "react";
import { wsClient } from "@/lib/ws";
import { useAppStore } from "@/store";
import type { WsMessage } from "@/types";

export function useWebSocket(listener?: (msg: WsMessage) => void) {
  const setConnected = useAppStore((s) => s.setWsConnected);

  useEffect(() => {
    wsClient.onConnectedChange = setConnected;
    wsClient.start();
    return () => {
      wsClient.stop();
    };
  }, [setConnected]);

  useEffect(() => {
    if (!listener) return;
    return wsClient.subscribe(listener);
  }, [listener]);
}
