import { Bell } from "lucide-react";
import { useReminders } from "@/lib/push";
import { Button } from "@/components/ui/button";

export default function Reminders({ token, pushKey }) {
  const { state, busy, failed, enable, disable } = useReminders(token, pushKey);
  if (state === "loading") return null;
  if (state === "on") {
    return (
      <div className="flex items-center justify-between text-sm text-muted-foreground">
        <span className="flex items-center gap-2"><Bell className="size-4" /> Erinnerungen sind an</span>
        <Button size="sm" variant="ghost" onClick={disable}>Ausschalten</Button>
      </div>
    );
  }
  const hints = {
    install: "Für Erinnerungen: unten auf „Teilen“, dann „Zum Home-Bildschirm“, und die App von dort öffnen.",
    unsupported: "Dieser Browser kann keine Erinnerungen empfangen.",
    denied: "Meldungen sind blockiert. Erlaube sie in den Einstellungen des Handys oder Browsers.",
  };
  if (hints[state]) return <p className="rounded-lg border p-3 text-sm text-muted-foreground">{hints[state]}</p>;
  return (
    <div className="space-y-1">
      <Button className="w-full" disabled={busy} onClick={enable}><Bell /> Erinnerungen einschalten</Button>
      {failed && <p className="text-sm text-destructive">Das hat nicht geklappt. Bitte später noch einmal versuchen.</p>}
    </div>
  );
}
