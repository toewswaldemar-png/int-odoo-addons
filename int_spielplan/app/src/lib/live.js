import { useEffect } from "react";

// Odoo's bus, spoken directly: the web client's own service is built for Owl
const CHANGED = "int_spielplan/changed";
const MAX_WAIT = 30000;

export function useLiveUpdates(token, version, refresh) {
  useEffect(() => {
    let socket, timer;
    let wait = 1000;
    let last = 0;
    let connected = false;
    let stopped = false;

    function connect() {
      clearTimeout(timer);
      const scheme = window.location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${window.location.host}/websocket?version=${encodeURIComponent(version)}`);
      socket.onopen = () => {
        wait = 1000;
        // Odoo 20 requires check_outdated; the app reloads its data on every reconnect itself, so the server need not check
        socket.send(JSON.stringify({ event_name: "subscribe", data: { channels: [`int_spielplan:${token}`], last, check_outdated: false } }));
        // what changed while there was no connection
        if (connected) refresh();
        connected = true;
      };
      socket.onmessage = (event) => {
        const notifications = JSON.parse(event.data);
        last = Math.max(last, ...notifications.map((n) => n.id));
        if (notifications.some((n) => n.message.type === CHANGED)) refresh();
      };
      socket.onclose = () => {
        if (stopped) return;
        // not all phones at the same moment after a restart of the server
        timer = setTimeout(connect, wait + Math.random() * 1000);
        wait = Math.min(wait * 2, MAX_WAIT);
      };
    }

    // a phone drops the connection of an app in the background: connect at once when it comes back
    const onShow = () => {
      if (document.visibilityState === "visible" && socket.readyState === WebSocket.CLOSED) connect();
    };

    connect();
    document.addEventListener("visibilitychange", onShow);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onShow);
      socket.close();
    };
  }, [token, version, refresh]);
}
