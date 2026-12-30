import { useState } from "react";
import { Button } from "@/components/ui/button";
import Arrows from "@/components/Arrows";
import Empty from "@/components/Empty";
import ServiceCard from "@/components/ServiceCard";
import { dayLabel, monthLabel, parse } from "@/lib/schedule";
import { isMine, missing } from "@/lib/services";

export default function Calendar({ data, today }) {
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
