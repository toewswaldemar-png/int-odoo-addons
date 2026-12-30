import { useCallback, useEffect, useState } from "react";
import { rpc } from "@/lib/schedule";

const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
const isIos = /iPhone|iPad|iPod/.test(navigator.userAgent);
const toBytes = (text) => Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));

async function register() {
  await navigator.serviceWorker.register("/spielplan/sw.js");
  return navigator.serviceWorker.ready;
}

export function useReminders(token, key) {
  // loading | install | unsupported | denied | off | on
  const [state, setState] = useState("loading");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    // an iPhone offers messages only to an app on the home screen
    if (!supported) return setState(isIos && !navigator.standalone ? "install" : "unsupported");
    if (Notification.permission === "denied") return setState("denied");
    register().then(async (worker) => {
      const subscription = await worker.pushManager.getSubscription();
      if (!subscription) return setState("off");
      // tell the server again: the link may be new, or the phone was forgotten there
      const known = await rpc("/int_spielplan/subscribe", { token, subscription: subscription.toJSON() });
      setState(known ? "on" : "off");
    }).catch(() => setState("off"));
  }, [token]);

  const enable = useCallback(async () => {
    setBusy(true);
    setFailed(false);
    try {
      if ((await Notification.requestPermission()) !== "granted") {
        setState(Notification.permission === "denied" ? "denied" : "off");
        return;
      }
      const worker = await register();
      const old = await worker.pushManager.getSubscription();
      if (old) await old.unsubscribe();
      const subscription = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toBytes(key) });
      if (!(await rpc("/int_spielplan/subscribe", { token, subscription: subscription.toJSON() }))) throw new Error("refused");
      setState("on");
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }, [token, key]);

  const disable = useCallback(async () => {
    const worker = await register();
    const subscription = await worker.pushManager.getSubscription();
    if (subscription) {
      await rpc("/int_spielplan/unsubscribe", { token, endpoint: subscription.endpoint });
      await subscription.unsubscribe();
    }
    setState("off");
  }, [token]);

  return { state, busy, failed, enable, disable };
}
