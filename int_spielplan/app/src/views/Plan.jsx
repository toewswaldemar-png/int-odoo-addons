import { useState } from "react";
import { MicVocal, Music, Piano } from "lucide-react";
import Empty from "@/components/Empty";
import NextDutyBar, { useOutOfView } from "@/components/NextDutyBar";
import { ReminderBanner } from "@/components/Reminders";
import { distance, longLabel, monthLabel, parse } from "@/lib/schedule";
import { byDay, byMonth, isMine, missing } from "@/lib/services";

// the roles come in their order: piano first, song leader second
const STYLES = [{ Icon: Piano, pill: "bg-sky-100 text-sky-900" }, { Icon: MicVocal, pill: "bg-violet-100 text-violet-900" }];
const style = (data, role) => STYLES[data.roles.indexOf(role)] ?? { Icon: Music, pill: "bg-zinc-100 text-zinc-800" };

// Wednesday, Friday and Sunday have a colour of their own
const DAYS = { 3: "bg-sky-50 text-sky-950", 5: "bg-violet-50 text-violet-950", 0: "bg-emerald-50 text-emerald-950" };

const PILL = "flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-1 text-[13px] font-medium";

function Pill({ Icon, className, children }) {
  return (
    <span className={`${PILL} ${className}`}>
      <Icon className="size-4 shrink-0" aria-hidden="true" />
      <span className="truncate">{children}</span>
    </span>
  );
}

/* The players of one role at one service; for an editor the whole field is a button. */
function Cell({ service, role, data, onEdit }) {
  if (!onEdit) return <Players service={service} role={role} data={data} />;
  return (
    <button onClick={() => onEdit(service, role)} aria-label={`${longLabel(service.date)} ${service.name}, ${role.name} ändern`}
      className="flex min-h-11 min-w-0 items-center rounded-full text-left">
      <Players service={service} role={role} data={data} editing />
    </button>
  );
}

function Players({ service, role, data, editing }) {
  const { Icon, pill } = style(data, role);
  const assigned = service.assignments.filter((a) => a.role === role.id);
  const open = missing(service).includes(role.id);
  return (
    <span className="flex min-w-0 flex-col items-start gap-1">
      <span className="sr-only">{role.name}:</span>
      {assigned.map((a) => (
        <Pill key={a.player} Icon={Icon} className={a.declined ? "bg-zinc-100 text-zinc-500 line-through" : a.player === data.me ? "bg-primary text-primary-foreground" : pill}>
          {a.player === data.me ? "Du" : data.players.find((p) => p.id === a.player).name}
        </Pill>
      ))}
      {open && <Pill Icon={Icon} className="bg-amber-100 text-amber-900">offen</Pill>}
      {!assigned.length && !open && <Pill Icon={Icon} className={editing ? "border border-dashed text-muted-foreground" : "bg-zinc-100 text-zinc-500"}>{editing ? "+" : "–"}</Pill>}
    </span>
  );
}

/* One service of a day: what and when on top, below it who does which duty. */
function Row({ service, data, ref, onEdit, onOwn }) {
  const mine = isMine(service, data.me);
  const own = onOwn && service.assignments.some((a) => a.player === data.me);
  return (
    <div ref={ref} className={`space-y-2 border-t px-3 py-3 first:border-t-0 ${mine ? "bg-accent" : ""}`}>
      <div className="flex items-center gap-2 leading-tight">
        <span className="min-w-0 grow truncate text-[15px]">{service.name}</span>
        <span className="shrink-0 rounded-full bg-zinc-100 px-2.5 py-0.5 text-[13px] text-zinc-700">{service.time}</span>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {data.roles.map((role) => <Cell key={role.id} service={service} role={role} data={data} onEdit={onEdit} />)}
      </div>
      {own && (
        <div className="flex justify-end">
          <button onClick={() => onOwn(service)} className="flex h-9 items-center whitespace-nowrap rounded-full border border-primary bg-card px-4 text-sm font-medium text-primary">
            {mine ? "Absagen" : "Doch dabei?"}
          </button>
        </div>
      )}
    </div>
  );
}

/* All services of one day in a card of their own. */
function Day({ date, services, data, today, nextId, setNextRow, onEdit, onOwn }) {
  const mine = services.some((s) => isMine(s, data.me));
  const next = services.some((s) => s.id === nextId);
  const days = Math.round((parse(date) - parse(today)) / 864e5);
  // the next own duty says how far it is, today and tomorrow say so for everybody
  const badge = next || days < 2 ? distance(date, today) : "";
  return (
    <section aria-label={longLabel(date)} className={`overflow-hidden rounded-2xl bg-card shadow-xs ${mine ? "border-2 border-primary" : "border"}`}>
      <h3 className={`flex items-center justify-between gap-2 px-3 py-2 text-[15px] font-semibold ${DAYS[parse(date).getDay()] ?? "bg-muted"}`}>
        <span>{parse(date).toLocaleDateString("de-DE", { weekday: "long" })}, {Number(date.slice(8))}.</span>
        {badge && <span className={`rounded-full px-2.5 py-0.5 text-[13px] font-medium ${next ? "bg-primary text-primary-foreground" : "bg-card"}`}>{badge}</span>}
      </h3>
      {services.map((service) => <Row key={service.id} service={service} data={data} onEdit={onEdit} onOwn={onOwn}
        ref={service.id === nextId ? setNextRow : undefined} />)}
    </section>
  );
}

// reminders: for a player; onEdit: for an editor, who has no duties of their own here
export default function Plan({ data, today, reminders, onEdit, onOwn }) {
  // a player shows their own services only, an editor those where somebody is missing
  const [filtered, setFiltered] = useState(false);
  const upcoming = data.services.filter((s) => s.date >= today);
  const duties = upcoming.filter((s) => isMine(s, data.me));
  const open = upcoming.filter((s) => missing(s).length);
  // a cancelled service stays with the own ones, to take it up again
  const narrowed = onEdit ? open : upcoming.filter((s) => s.assignments.some((a) => a.player === data.me));
  const shown = filtered ? narrowed : upcoming;
  const filter = onEdit ? `Offen (${open.length})` : `Meine (${duties.length})`;
  const nextId = duties[0]?.id;
  // kept as state, so that the bar notices when the row is drawn anew
  const [nextRow, setNextRow] = useState(null);
  const bar = useOutOfView(nextRow);

  return (
    <div className="space-y-4">
      {bar && <NextDutyBar service={duties[0]} data={data} today={today} onClick={() => nextRow.scrollIntoView({ block: "center", behavior: "smooth" })} />}
      {reminders && <ReminderBanner reminders={reminders} />}
      <div className="grid grid-cols-2 gap-1 rounded-xl bg-muted p-1">
        {[[false, "Alle"], [true, filter]].map(([value, text]) => (
          <button key={String(value)} onClick={() => setFiltered(value)} aria-pressed={filtered === value}
            className={`h-11 rounded-lg text-sm font-medium ${filtered === value ? "bg-card shadow-xs" : "text-muted-foreground"}`}>{text}</button>
        ))}
      </div>
      {/* says once what the symbols in the pills stand for */}
      <p className="flex gap-4 px-1 text-xs text-muted-foreground">
        {data.roles.map((role) => {
          const { Icon } = style(data, role);
          return <span key={role.id} className="flex items-center gap-1.5"><Icon className="size-4" aria-hidden="true" />{role.name}</span>;
        })}
      </p>
      {shown.length === 0 && <Empty>{!filtered ? "Noch keine kommenden Termine eingetragen." : onEdit ? "Alles besetzt." : "Du hast keine kommenden Einsätze."}</Empty>}
      {byMonth(shown).map(([month, services]) => (
        <div key={month} className="space-y-3">
          <h2 className={`sticky z-10 bg-background px-1 py-2 text-sm font-semibold ${bar ? "top-14" : "top-0"}`}>{monthLabel(month)}</h2>
          {byDay(services).map(([date, list]) => <Day key={date} date={date} services={list} data={data} today={today} nextId={nextId} setNextRow={setNextRow} onEdit={onEdit} onOwn={onOwn} />)}
        </div>
      ))}
    </div>
  );
}
