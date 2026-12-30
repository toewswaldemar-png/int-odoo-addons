import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { color, dayLabel } from "@/lib/schedule";
import { isMine, missing, title } from "@/lib/services";

export default function ServiceCard({ service, data, big, showDate = true }) {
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
