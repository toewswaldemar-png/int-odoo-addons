import { PERIODS } from "@/lib/schedule";

export const coming = (service, roleId) => service.assignments.filter((a) => a.role === roleId && !a.declined);
export const missing = (service) => service.roles.filter((r) => !coming(service, r).length);
export const isMine = (service, me) => service.assignments.some((a) => a.player === me && !a.declined);
export const title = (service) => [service.name, PERIODS[service.period]].filter(Boolean).join(" · ");
