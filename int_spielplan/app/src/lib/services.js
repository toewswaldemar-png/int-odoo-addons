import { PERIODS } from "@/lib/schedule";

export const coming = (service, roleId) => service.assignments.filter((a) => a.role === roleId && !a.declined);
export const missing = (service) => service.roles.filter((r) => !coming(service, r).length);
export const isMine = (service, me) => service.assignments.some((a) => a.player === me && !a.declined);
export const title = (service) => [service.name, PERIODS[service.period]].filter(Boolean).join(" · ");

const groupBy = (list, key) => [...new Set(list.map(key))].map((k) => [k, list.filter((item) => key(item) === k)]);
export const byDay = (services) => groupBy(services, (s) => s.date);
export const byMonth = (services) => groupBy(services, (s) => s.date.slice(0, 7));
// the roles a service needs, and any other that somebody has on that day
export const rolesOf = (service, roles) => roles.filter((r) => service.roles.includes(r.id) || service.assignments.some((a) => a.role === r.id));
