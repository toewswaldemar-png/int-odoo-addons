import AppHeader from "@/components/AppHeader";
import DeclineSheet from "@/components/DeclineSheet";
import Empty from "@/components/Empty";
import PlayerPicker from "@/components/PlayerPicker";
import { Button } from "@/components/ui/button";
import Plan from "@/views/Plan";
import { useState } from "react";
import { useLiveUpdates } from "@/lib/live";
import { useReminders } from "@/lib/push";
import { iso, useSchedule } from "@/lib/schedule";

export default function App({ token, busVersion, editor }) {
  const { data, error, refresh } = useSchedule(token);
  useLiveUpdates(editor ? "editor" : token, busVersion, refresh);
  if (error === "invalid") return <main className="mx-auto max-w-md p-6"><Empty>Dieser Link ist nicht mehr gültig. Bitte frage nach einem neuen.</Empty></main>;
  if (!data) {
    return (
      <main className="mx-auto max-w-md p-6 text-center">
        <Empty>{error ? "Keine Verbindung." : "Wird geladen …"}</Empty>
        {error && <Button variant="outline" onClick={refresh}>Erneut versuchen</Button>}
      </main>
    );
  }
  if (editor) return <Editing data={data} offline={error === "offline"} refresh={refresh} />;
  return <Schedule token={token} data={data} offline={error === "offline"} refresh={refresh} />;
}

// its own component: the reminders need the key that comes with the data
function Schedule({ token, data, offline, refresh }) {
  // the service the player is cancelling or taking up again
  const [own, setOwn] = useState(null);
  const reminders = useReminders(token, data.push_key);
  const me = data.players.find((p) => p.id === data.me);
  return (
    <main className="mx-auto max-w-md px-4 pb-10 pt-5">
      <AppHeader title="Spielplan" sub={`Hallo, ${me.name}`} reminders={reminders} />
      {offline && <p className="pb-3 text-sm text-open">Ohne Verbindung, Stand von vorhin.</p>}
      <Plan data={data} today={iso(new Date())} reminders={reminders} onOwn={(service) => setOwn(service.id)} />
      <DeclineSheet serviceId={own} data={data} token={token} onClose={() => setOwn(null)} onSaved={refresh} />
    </main>
  );
}

function Editing({ data, offline, refresh }) {
  // which role of which service is being filled
  const [cell, setCell] = useState(null);
  return (
    <main className="mx-auto max-w-md px-4 pb-10 pt-5">
      <header className="pb-4">
        <h1 className="text-[27px] font-semibold leading-tight tracking-tight">Spielplan</h1>
        <p className="text-base text-muted-foreground">Verwaltung · {data.user}</p>
      </header>
      {offline && <p className="pb-3 text-sm text-open">Ohne Verbindung, Stand von vorhin.</p>}
      <Plan data={data} today={iso(new Date())} onEdit={(service, role) => setCell({ service: service.id, role: role.id })} />
      <PlayerPicker cell={cell} data={data} onClose={() => setCell(null)} onSaved={refresh} />
    </main>
  );
}
