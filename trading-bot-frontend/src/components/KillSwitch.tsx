import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";

export function KillSwitch() {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const status = useQuery({
    queryKey: ["system-status"],
    queryFn: api.systemStatus,
  });
  const mutate = useMutation({
    mutationFn: (on: boolean) => api.killSwitch(on),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["system-status"] }),
  });

  const on = status.data?.kill_switch ?? false;

  return (
    <>
      <Button
        variant={on ? "secondary" : "danger"}
        size="sm"
        onClick={() => setConfirm(true)}
      >
        {on ? "解除 Kill Switch" : "Kill Switch"}
      </Button>
      <Dialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={on ? "解除 Kill Switch?" : "啟動 Kill Switch?"}
      >
        <p className="text-sm text-muted mb-5">
          {on
            ? "解除後策略可以恢復執行。"
            : "將立即暫停所有策略。取消其所有掛單需要另外操作。"}
        </p>
        <div className="flex gap-3 justify-end">
          <Button variant="outline" onClick={() => setConfirm(false)}>
            取消
          </Button>
          <Button
            variant={on ? "primary" : "danger"}
            onClick={() => {
              mutate.mutate(!on);
              setConfirm(false);
            }}
          >
            {on ? "解除" : "確定啟動"}
          </Button>
        </div>
      </Dialog>
    </>
  );
}
