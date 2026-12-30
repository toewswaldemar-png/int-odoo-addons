import { useLiveUpdates } from "@/lib/live";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import Empty from "@/components/Empty";
import Reminders from "@/components/Reminders";
import ServiceCard from "@/components/ServiceCard";
import Calendar from "@/views/Calendar";
import Now from "@/views/Now";
import { iso, useSchedule } from "@/lib/schedule";
import { isMine } from "@/lib/services";

export default function App({ token, busVersion }) {
  const { data, error, refresh } = useSchedule(token);
  useLiveUpdates(token, busVersion, refresh);
  if (error === "invalid") return <main className="mx-auto max-w-xl p-6"><Empty>Dieser Link ist nicht mehr gültig. Bitte frage nach einem neuen.</Empty></main>;
  if (!data) {
    return (
      <main className="mx-auto max-w-xl p-6 text-center">
        <Empty>{error ? "Keine Verbindung." : "Wird geladen …"}</Empty>
        {error && <Button variant="outline" onClick={refresh}>Erneut versuchen</Button>}
      </main>
    );
  }
  const today = iso(new Date());
  const me = data.players.find((p) => p.id === data.me);
  const mine = data.services.filter((s) => s.date >= today && isMine(s, data.me));
  return (
    <main className="mx-auto max-w-xl px-4 pb-16 pt-5">
      <header className="mb-4">
        <h1 className="text-2xl font-semibold tracking-tight">Spielplan</h1>
        <p className="text-sm text-muted-foreground">Hallo {me.name}{error === "offline" && " · ohne Verbindung, Stand von vorhin"}</p>
      </header>
      <Tabs defaultValue="now">
        <TabsList className="grid w-full grid-cols-3">
          <TabsTrigger value="now">Aktuell</TabsTrigger>
          <TabsTrigger value="calendar">Kalender</TabsTrigger>
          <TabsTrigger value="mine">Meine</TabsTrigger>
        </TabsList>
        <TabsContent value="now" className="space-y-3 pt-2">
          <Reminders token={token} pushKey={data.push_key} />
          <Now data={data} today={today} />
        </TabsContent>
        <TabsContent value="calendar" className="space-y-3 pt-2"><Calendar data={data} today={today} /></TabsContent>
        <TabsContent value="mine" className="space-y-3 pt-2">
          {mine.length === 0 && <Empty>Du hast keine kommenden Einsätze.</Empty>}
          {mine.map((s) => <ServiceCard key={s.id} service={s} data={data} />)}
        </TabsContent>
      </Tabs>
    </main>
  );
}
