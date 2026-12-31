import { useEffect, useState } from "react";
import { ArrowDownUp } from "lucide-react";
import { distance, weekday } from "@/lib/schedule";
import { title } from "@/lib/services";

/* A slim bar at the top, only while the row of the next duty is not on screen: nothing stands there twice. */
export function useOutOfView(element) {
  const [out, setOut] = useState(false);
  useEffect(() => {
    if (!element) return setOut(false);
    // the margin is the height of the bar and the column names, which cover a row before it leaves the screen
    const observer = new IntersectionObserver(([entry]) => setOut(!entry.isIntersecting), { rootMargin: "-96px 0px 0px 0px" });
    observer.observe(element);
    return () => observer.disconnect();
  }, [element]);
  return out;
}

export default function NextDutyBar({ service, data, today, onClick }) {
  const active = service.assignments.filter((a) => !a.declined);
  const roles = data.roles.filter((r) => active.some((a) => a.player === data.me && a.role === r.id)).map((r) => r.name);
  const others = [...new Set(active.filter((a) => a.player !== data.me).map((a) => data.players.find((p) => p.id === a.player).name))];
  return (
    <button onClick={onClick} className="fixed inset-x-0 top-0 z-20 h-14 bg-primary text-primary-foreground shadow-md">
      <span className="mx-auto flex h-full max-w-md items-center gap-3 px-4 text-left">
        <span className="min-w-0 grow leading-tight">
          <span className="block truncate text-sm font-semibold">{weekday(service.date)} {Number(service.date.slice(8))}. {title(service)} · {roles.join(", ")}</span>
          <span className="block truncate text-xs opacity-85">{others.length > 0 && `mit ${others.join(", ")} · `}{distance(service.date, today)}</span>
        </span>
        <ArrowDownUp className="size-5 shrink-0" aria-label="Zur Zeile springen" />
      </span>
    </button>
  );
}
