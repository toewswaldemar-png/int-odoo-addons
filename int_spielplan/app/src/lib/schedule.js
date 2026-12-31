import { useCallback, useEffect, useState } from "react";

export const PERIODS = { am: "Vormittag", pm: "Nachmittag" };

export const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const parse = (s) => new Date(`${s}T00:00:00`);
export const dayLabel = (s) => `${parse(s).toLocaleDateString("de-DE", { weekday: "short" })} ${s.slice(8)}.${s.slice(5, 7)}.`;
export const monthLabel = (s) => parse(`${s}-01`).toLocaleDateString("de-DE", { month: "long", year: "numeric" });

// the colour indexes of Odoo's colour picker
const COLORS = ["#a1a1aa", "#ef4444", "#f97316", "#eab308", "#0ea5e9", "#7e22ce", "#f87171", "#0d9488", "#1e40af", "#be185d", "#10b981", "#8b5cf6"];
export const color = (player) => COLORS[player.color || (player.id % 11) + 1];

export async function rpc(url, params) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", method: "call", params }),
  });
  const body = await response.json();
  // the login ran out: the page asks for it again
  if (body.error?.data?.name === "odoo.http.SessionExpiredException") window.location.reload();
  if (body.error) throw new Error(body.error.data?.message || body.error.message);
  return body.result;
}

// token: the key of a player, or nothing for an editor, who is logged in to Odoo
export function useSchedule(token) {
  const [state, setState] = useState({ data: null, error: null });
  const refresh = useCallback(() => {
    rpc(token ? "/int_spielplan/data" : "/int_spielplan/admin/data", token ? { token } : {}).then(
      (result) => setState(result ? { data: result, error: null } : { data: null, error: "invalid" }),
      // keep what is on screen if the phone is offline for a moment
      () => setState((s) => ({ ...s, error: "offline" })),
    );
  }, [token]);
  useEffect(() => {
    refresh();
    // an app left open on the phone shows the current plan when it comes back
    const onShow = () => document.visibilityState === "visible" && refresh();
    document.addEventListener("visibilitychange", onShow);
    return () => document.removeEventListener("visibilitychange", onShow);
  }, [refresh]);
  return { ...state, refresh };
}

const format = (s, options) => parse(s).toLocaleDateString("de-DE", options);
export const longLabel = (s) => format(s, { weekday: "long", day: "numeric", month: "long" });
export const dayMonth = (s) => format(s, { day: "2-digit", month: "long" });
export const weekday = (s) => format(s, { weekday: "short" }).replace(".", "");
export const distance = (s, today) => {
  const days = Math.round((parse(s) - parse(today)) / 864e5);
  return days === 0 ? "Heute" : days === 1 ? "Morgen" : `In ${days} Tagen`;
};
