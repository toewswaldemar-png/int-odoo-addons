import { useState } from "react";
import { Bell, ChevronLeft, ChevronRight } from "lucide-react";
import { useReminders } from "@/lib/push";
import { useLiveUpdates } from "@/lib/live";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PERIODS, color, dayLabel, iso, monthLabel, parse, useSchedule } from "@/lib/schedule";

const coming = (service, roleId) => service.assignments.filter((a) => a.role === roleId && !a.declined);
const missing = (service) => service.roles.filter((r) => !coming(service, r).length);
const isMine = (service, me) => service.assignments.some((a) => a.player === me && !a.declined);
const title = (service) => [service.name, PERIODS[service.period]].filter(Boolean).join(" · ");

function ServiceCard({ service, data, big, showDate = true }) {
  const mine = isMine(service, data.me);
  const player = (id) => data.players.find((p) => p.id === id);
  const roles = data.roles.filter((r) => service.roles.includes(r.id) || service.assignments.some((a) => a.role === r.id));
  return (
    <Card className={`py-4 ${mine ? "border-2 border-primary" : ""}`}>
      <CardContent className="space-y-3 px-4">
        <div className="font-semibold">
          {showDate && <span className="mr-2">{dayLabel(service.date)}</span>}
          <span className={showDate ? "font-normal text-muted-foreground" : ""}>{title(service)}</span>
        </div>
        {mine && <Badge className="rounded-full">Du bist dran</Badge>}
        {roles.map((role) => (
          <div key={role.id} className="flex items-center gap-3">
            <span className="w-16 shrink-0 text-sm text-muted-foreground">{role.name}</span>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {service.assignments.filter((a) => a.role === role.id).map((a) => (
                <span key={a.player} className={`flex items-center gap-2 font-semibold ${big ? "text-2xl" : "text-base"} ${a.declined ? "text-muted-foreground line-through" : ""}`}>
                  <span className="size-3 rounded-full" style={{ background: color(player(a.player)) }} />
                  {player(a.player).name}
                </span>
              ))}
              {missing(service).includes(role.id) && <Badge variant="destructive" className="rounded-full px-2.5 py-1">offen</Badge>}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

const Empty = ({ children }) => <p className="py-10 text-center text-sm text-muted-foreground">{children}</p>;

function Now({ data, today }) {
  const upcoming = data.services.filter((s) => s.date >= today);
  if (!upcoming.length) return <Empty>Noch keine kommenden Termine eingetragen.</Empty>;
  // all services of the next day stand together, such as Sunday morning and afternoon
  const next = upcoming.filter((s) => s.date === upcoming[0].date);
  const later = upcoming.slice(next.length, next.length + 3);
  return (
    <>
      <h2 className="text-sm font-medium text-muted-foreground">{upcoming[0].date === today ? "Heute" : "Als Nächstes"}</h2>
      {next.map((s) => <ServiceCard key={s.id} service={s} data={data} big />)}
      {later.length > 0 && <h2 className="pt-2 text-sm font-medium text-muted-foreground">Danach</h2>}
      {later.map((s) => <ServiceCard key={s.id} service={s} data={data} />)}
    </>
  );
}

function Arrows({ label, onPrev, onNext, prevLabel, nextLabel }) {
  return (
    <div className="flex items-center justify-between">
      <Button size="sm" variant="outline" aria-label={prevLabel} disabled={!onPrev} onClick={onPrev}><ChevronLeft /></Button>
      <div className="font-semibold">{label}</div>
      <Button size="sm" variant="outline" aria-label={nextLabel} disabled={!onNext} onClick={onNext}><ChevronRight /></Button>
    </div>
  );
}

function Calendar({ data, today }) {
  const days = [...new Set(data.services.map((s) => s.date))];
  const months = [...new Set(days.map((d) => d.slice(0, 7)))];
  const start = days.find((d) => d >= today) || days[days.length - 1];
  const [view, setView] = useState("month");
  const [day, setDay] = useState(start);
  const [month, setMonth] = useState(start?.slice(0, 7));
  if (!start) return <Empty>Noch keine Termine eingetragen.</Empty>;

  // the plan can change while the app is open
  const shownDay = days.includes(day) ? day : start;
  const shownMonth = months.includes(month) ? month : start.slice(0, 7);
  const d = days.indexOf(shownDay);
  const m = months.indexOf(shownMonth);
  const first = parse(`${shownMonth}-01`);
  const length = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  const monthArrows = (
    <Arrows label={monthLabel(shownMonth)} prevLabel="Voriger Monat" nextLabel="Nächster Monat"
      onPrev={m > 0 ? () => setMonth(months[m - 1]) : undefined}
      onNext={m < months.length - 1 ? () => setMonth(months[m + 1]) : undefined} />
  );

  return (
    <>
      <div className="grid grid-cols-3 gap-1 rounded-lg border p-1">
        {[["day", "Tag"], ["month", "Monat"], ["list", "Liste"]].map(([key, text]) => (
          <Button key={key} size="sm" variant={view === key ? "default" : "ghost"} onClick={() => setView(key)}>{text}</Button>
        ))}
      </div>

      {view === "day" && (
        <>
          <Arrows label={dayLabel(shownDay)} prevLabel="Voriger Tag" nextLabel="Nächster Tag"
            onPrev={d > 0 ? () => setDay(days[d - 1]) : undefined}
            onNext={d < days.length - 1 ? () => setDay(days[d + 1]) : undefined} />
          {data.services.filter((s) => s.date === shownDay).map((s) => <ServiceCard key={s.id} service={s} data={data} big showDate={false} />)}
        </>
      )}

      {view === "month" && (
        <>
          {monthArrows}
          <div className="grid grid-cols-7 gap-1 text-center">
            {["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"].map((w) => <div key={w} className="text-xs text-muted-foreground">{w}</div>)}
            {Array.from({ length: (first.getDay() + 6) % 7 }, (_, i) => <div key={`empty${i}`} />)}
            {Array.from({ length }, (_, i) => {
              const date = `${shownMonth}-${String(i + 1).padStart(2, "0")}`;
              const list = data.services.filter((s) => s.date === date);
              const mine = list.some((s) => isMine(s, data.me));
              return (
                <button key={date} disabled={!list.length} aria-label={dayLabel(date)} onClick={() => { setDay(date); setView("day"); }}
                  className={`flex h-12 flex-col items-center justify-center gap-1 rounded-md text-sm ${list.length ? "border font-medium" : "text-muted-foreground"} ${mine ? "border-2 border-primary bg-muted" : ""} ${date === today ? "underline" : ""}`}>
                  {i + 1}
                  <span className="flex h-1.5 gap-1">
                    {list.map((s) => <span key={s.id} className={`size-1.5 rounded-full ${missing(s).length ? "bg-destructive" : "bg-primary"}`} />)}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="text-xs text-muted-foreground">Punkt = Termin, rot = noch offen, dunkel umrandet = du bist dran.</p>
        </>
      )}

      {view === "list" && (
        <>
          {monthArrows}
          {data.services.filter((s) => s.date.startsWith(shownMonth)).map((s) => <ServiceCard key={s.id} service={s} data={data} />)}
        </>
      )}
    </>
  );
}

function Reminders({ token, pushKey }) {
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
