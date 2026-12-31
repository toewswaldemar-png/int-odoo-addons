import { Fragment, useState } from "react";
import Empty from "@/components/Empty";
import NextDutyBar, { useOutOfView } from "@/components/NextDutyBar";
import { ReminderBanner } from "@/components/Reminders";
import { PERIODS, distance, longLabel, monthLabel, weekday } from "@/lib/schedule";
import { byDay, byMonth, isMine, missing } from "@/lib/services";

const columns = (roles) => ({ gridTemplateColumns: `6.5rem repeat(${roles.length}, minmax(0, 1fr))` });

/* The players of one role at one service; for an editor the whole field is a button. */
function Cell({ service, role, data, onEdit }) {
  if (!onEdit) return <Players service={service} role={role} data={data} />;
  return (
    <button onClick={() => onEdit(service, role)} aria-label={`${longLabel(service.date)} ${service.name}, ${role.name} ändern`}
      className="flex min-h-11 min-w-0 items-center rounded-lg border border-dashed border-border px-1.5 text-left">
      <Players service={service} role={role} data={data} editing />
    </button>
  );
}

function Players({ service, role, data, editing }) {
  const assigned = service.assignments.filter((a) => a.role === role.id);
  const open = missing(service).includes(role.id);
  if (!assigned.length && !open) return <span role="cell" className="text-muted-foreground">{editing ? "+" : "–"}</span>;
  return (
    <span role="cell" className="flex min-w-0 flex-col items-start gap-1">
      {assigned.map((a) => {
        const mine = a.player === data.me && !a.declined;
        return (
          <span key={a.player} className={`max-w-full truncate text-[15px] font-semibold ${mine ? "rounded-full bg-primary px-2.5 text-primary-foreground" : ""} ${a.declined ? "text-muted-foreground line-through" : ""}`}>
            {a.player === data.me ? "Du" : data.players.find((p) => p.id === a.player).name}
          </span>
        );
      })}
      {open && <span className="text-[15px] font-semibold text-open">offen</span>}
    </span>
  );
}

function Row({ service, data, today, first, next, ref, onEdit, onOwn }) {
  const mine = isMine(service, data.me);
  const own = onOwn && service.assignments.some((a) => a.player === data.me);
  return (
    <div role="row" ref={ref} style={columns(data.roles)}
      className={`grid items-center gap-2 border-l-4 px-3 py-2.5 ${next ? "border-l-primary" : "border-l-transparent"} ${mine ? "bg-accent" : ""}`}>
      <span role="rowheader" className="min-w-0 leading-tight">
        {first && <span className="block text-base font-semibold">{service.date === today ? "Heute" : `${weekday(service.date)} ${Number(service.date.slice(8))}.`}</span>}
        <span className="block truncate text-xs text-muted-foreground">{service.name}</span>
        {service.period && <span className="block text-xs text-muted-foreground">{PERIODS[service.period]}</span>}
        {next && <span className="block text-xs font-semibold text-primary">{distance(service.date, today)}</span>}
        <span className="sr-only">{longLabel(service.date)}</span>
        {own && (
          <button onClick={() => onOwn(service)} className="-ml-1 mt-1 flex h-9 items-center whitespace-nowrap rounded-lg px-1 text-xs font-medium text-primary underline underline-offset-2">
            {mine ? "Absagen" : "Doch dabei?"}
          </button>
        )}
      </span>
      {data.roles.map((role) => <Cell key={role.id} service={service} role={role} data={data} onEdit={onEdit} />)}
    </div>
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
      {shown.length === 0 && <Empty>{!filtered ? "Noch keine kommenden Termine eingetragen." : onEdit ? "Alles besetzt." : "Du hast keine kommenden Einsätze."}</Empty>}
      {byMonth(shown).map(([month, services]) => (
        <section key={month} role="table" aria-label={monthLabel(month)}>
          <div role="row" style={columns(data.roles)} className={`sticky z-10 grid items-end gap-2 border-l-4 border-l-transparent bg-background px-3 py-2 ${bar ? "top-14" : "top-0"}`}>
            <h2 role="columnheader" className="text-sm font-semibold">{monthLabel(month)}</h2>
            {data.roles.map((role) => <span key={role.id} role="columnheader" className="truncate text-xs text-muted-foreground">{role.name}</span>)}
          </div>
          <div className="overflow-hidden rounded-2xl border bg-card shadow-xs">
            {byDay(services).map(([date, list]) => (
              <Fragment key={date}>
                <div className="border-t first:border-t-0">
                  {list.map((service, i) => <Row key={service.id} service={service} data={data} today={today} first={!i} next={service.id === nextId} onEdit={onEdit} onOwn={onOwn}
                    ref={service.id === nextId ? setNextRow : undefined} />)}
                </div>
              </Fragment>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
