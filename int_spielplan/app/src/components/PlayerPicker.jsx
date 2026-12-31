import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import BottomSheet from "@/components/BottomSheet";
import { color, longLabel, rpc } from "@/lib/schedule";
import { title } from "@/lib/services";

/* One tap on a name saves and closes. */
export default function PlayerPicker({ cell, data, onClose, onSaved }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => setError(""), [cell]);
  const service = cell && data.services.find((s) => s.id === cell.service);
  const role = cell && data.roles.find((r) => r.id === cell.role);
  if (!service || !role) return null;
  const assigned = service.assignments.filter((a) => a.role === role.id && !a.declined).map((a) => a.player);
  const declined = service.assignments.filter((a) => a.role === role.id && a.declined).map((a) => a.player);

  const choose = async (player) => {
    setBusy(true);
    setError("");
    try {
      if (!(await rpc("/int_spielplan/admin/assign", { service_id: service.id, role_id: role.id, player_id: player }))) throw new Error();
      onSaved();
      onClose();
    } catch {
      setError("Nicht gespeichert. Bitte später noch einmal versuchen.");
    } finally {
      setBusy(false);
    }
  };

  const option = "flex h-12 w-full items-center gap-3 rounded-xl px-3 text-left text-base disabled:opacity-50";
  return (
    <BottomSheet open onClose={onClose} title={longLabel(service.date)} sub={`${title(service)} · ${role.name}`}>
      {assigned.length > 1 ? <p className="text-muted-foreground">Hier sind mehrere eingeteilt. Bitte in Odoo ändern.</p> : (
        <div className="max-h-[55vh] space-y-1 overflow-y-auto">
          {data.players.filter((p) => data.choices.includes(p.id)).map((p) => (
            <button key={p.id} disabled={busy} onClick={() => choose(p.id)} aria-pressed={assigned.includes(p.id)}
              className={`${option} ${assigned.includes(p.id) ? "bg-accent font-semibold" : ""}`}>
              <span className="size-2.5 rounded-full" style={{ background: color(p) }} />
              <span className="grow">{p.name}</span>
              {declined.includes(p.id) && <span className="text-sm text-muted-foreground">kann nicht</span>}
              {assigned.includes(p.id) && <Check className="size-5 text-primary" />}
            </button>
          ))}
          <button disabled={busy} onClick={() => choose(false)} className={`${option} text-muted-foreground`}>Niemand</button>
        </div>
      )}
      {error && <p className="pt-2 text-sm text-destructive">{error}</p>}
    </BottomSheet>
  );
}
