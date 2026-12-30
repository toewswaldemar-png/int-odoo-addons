// shows the messages of the schedule and opens the app of the player when one is tapped
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("push", (event) => {
    const { title, body, url } = event.data.json();
    event.waitUntil(self.registration.showNotification(title, {
        body,
        icon: "/int_spielplan/static/description/icon.png",
        data: { url },
    }));
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const url = new URL(event.notification.data.url, self.location.origin).href;
    event.waitUntil(
        self.clients.matchAll({ type: "window" }).then((windows) => {
            const open = windows.find((w) => w.url === url);
            return open ? open.focus() : self.clients.openWindow(url);
        })
    );
});
