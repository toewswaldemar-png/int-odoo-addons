import { useEffect, useState } from "react";
import BottomSheet from "@/components/BottomSheet";
import { Button } from "@/components/ui/button";
import { longLabel, rpc } from "@/lib/schedule";
import { coming, title } from "@/lib/services";

/* "I cannot come" takes a second tap here, so a stray tap in the list changes nothing. */
export default function DeclineSheet({ serviceId, data, token, onClose, onSaved }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => setError(""), [serviceId]);
  const service = data.services.find((s) => s.id === serviceId);
  const own = service?.assignments.filter((a) => a.player === data.me) ?? [];
  if (!own.length) return null;

  const send = async (role, declined) => {
    setBusy(true);
    setError("");
    try {
      if (!(await rpc("/int_spielplan/decline", { token, service_id: service.id, role_id: role, declined }))) throw new Error();
      onSaved();
      onClose();
    } catch {
      setError("Nicht gespeichert. Bitte später noch einmal versuchen.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <BottomSheet open onClose={onClose} title={longLabel(service.date)} sub={title(service)}>
      <div className="space-y-3">
        {own.map((a) => {
          const role = data.roles.find((r) => r.id === a.role).name;
          if (!a.declined) return <Button key={a.role} disabled={busy} onClick={() => send(a.role, true)} className="h-12 w-full text-base">Ich kann nicht · {role}</Button>;
          if (coming(service, a.role).length) return <p key={a.role} className="text-muted-foreground">{role}: schon neu besetzt.</p>;
          return <Button key={a.role} variant="outline" disabled={busy} onClick={() => send(a.role, false)} className="h-12 w-full text-base">Doch, ich kann · {role}</Button>;
        })}
        {own.some((a) => !a.declined) && <p className="text-sm text-muted-foreground">Die Verwaltung bekommt eine Meldung.</p>}
      </div>
      {error && <p className="pt-2 text-sm text-destructive">{error}</p>}
    </BottomSheet>
  );
}
