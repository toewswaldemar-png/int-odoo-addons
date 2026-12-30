import Empty from "@/components/Empty";
import ServiceCard from "@/components/ServiceCard";

export default function Now({ data, today }) {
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
