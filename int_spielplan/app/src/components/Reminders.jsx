import { Bell } from "lucide-react";
import { Button } from "@/components/ui/button";

const HINTS = {
  install: "Für Erinnerungen: unten auf „Teilen“, dann „Zum Home-Bildschirm“, und die App von dort öffnen.",
  unsupported: "Dieser Browser kann keine Erinnerungen empfangen.",
  denied: "Meldungen sind blockiert. Erlaube sie in den Einstellungen des Handys oder Browsers.",
};

const Failed = ({ failed }) => failed && <p className="pt-2 text-sm text-destructive">Das hat nicht geklappt. Bitte später noch einmal versuchen.</p>;

/* Stays on the start page until the reminders are on: a player who misses them misses the service. */
export function ReminderBanner({ reminders: { state, busy, failed, enable } }) {
  if (state === "loading" || state === "on") return null;
  return (
    <div className="rounded-2xl border border-primary/30 bg-card p-4">
      {HINTS[state] ? <p className="text-sm text-muted-foreground">{HINTS[state]}</p> : (
        <div className="flex items-center gap-3">
          <p className="grow text-sm">Damit du keinen Einsatz verpasst.</p>
          <Button className="h-11" disabled={busy} onClick={enable}><Bell /> Erinnern</Button>
        </div>
      )}
      <Failed failed={failed} />
    </div>
  );
}

/* What the bell opens: switching off takes a second tap, never one on the bell itself. */
export function ReminderSettings({ reminders: { state, busy, failed, enable, disable } }) {
  if (HINTS[state]) return <p className="text-muted-foreground">{HINTS[state]}</p>;
  return (
    <>
      <p className="pb-4 text-muted-foreground">
        {state === "on" ? "Du bekommst eine Meldung bei Änderungen und am Vortag." : "Mit Erinnerungen bekommst du eine Meldung bei Änderungen und am Vortag."}
      </p>
      {state === "on"
        ? <Button variant="outline" className="h-11 w-full" onClick={disable}>Ausschalten</Button>
        : <Button className="h-11 w-full" disabled={busy || state === "loading"} onClick={enable}><Bell /> Erinnerungen einschalten</Button>}
      <Failed failed={failed} />
    </>
  );
}
