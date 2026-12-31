# int_spielplan

Spielplan für Klavier und Vorsänger, gekoppelt an [`int_kalender`](../int_kalender/): Mitglieder und Termine werden hier nur gelesen.

## Benutzung

1. **Spielplan → Spieler:** Spieler mit Namen anlegen. Früher mit einem Mitglied verknüpfte Spieler übernehmen weiter dessen Namen. Die Häkchen **Klavier** und **Vorsänger** bestimmen, in welchem Feld jemand zur Auswahl steht.
2. **Spielplan → Konfiguration:** Wochenvorlage (Wochentag, Uhrzeit, benötigte Rollen) und Rollen prüfen.
3. **Spielplan → Termine → Monat anlegen:** Termine des Monats aus der Wochenvorlage anlegen. Vorhandene Termine bleiben unverändert. Sondertermine legst du in der Liste über **Neu** an.
4. **Spielplan → Termine:** **Spieler** (Klavier) und **Vorsänger** in der Liste oder im Formular wählen, eine Person je Rolle. Fehlende Rollen stehen als „Offen“ da; von Hand angelegte Termine brauchen beide. **Beginn** ist Datum und Uhrzeit in einem; bei früher aus dem Kalender übernommenen Terminen kommt das Datum weiter von dort. Die Uhrzeit gilt in der Zeitzone des Administrators.

Verwalten darf die Gruppe **Spielplan / Editor**. Sie liest dabei die Mitglieder samt Kontaktdaten und die Kalendereinträge.

## App für die Spieler

Jeder Spieler hat einen **persönlichen Link** (`/spielplan/<schlüssel>`). In **Spielplan → Spieler** öffnet **WhatsApp** eine Nachricht mit dem Link, **Link kopieren** legt ihn in die Zwischenablage (nur über `https`). Wer ihn öffnet, sieht ohne Anmeldung, wer wann dran ist: eine Liste aller kommenden Termine je Monat, mit dem Filter „Meine“. Beim Scrollen bleiben die Spaltennamen und der nächste eigene Einsatz oben stehen. Beim eigenen Einsatz führt **Absagen** nach einer Rückfrage zum Absagen; die Gruppe **Spielplan / Editor** wird benachrichtigt, je nach Einstellung im Odoo-Posteingang oder per E-Mail. Zurücknehmen geht, solange niemand anderes eingeteilt ist. Die App zeigt ab dem laufenden Monat alle angelegten Termine, mit Namen und Rollen, ohne Kontaktdaten und Geburtstage. Sie lässt sich auf den Startbildschirm legen und braucht Internet. Eine offene App aktualisiert sich bei Änderungen sofort über den Odoo-Bus (WebSocket); ein vorgeschalteter Proxy muss WebSockets durchlassen.

Wer den Link weitergibt, gibt den Zugriff mit: **Neuer Link** sperrt den alten, ebenso das Archivieren des Spielers. Der Link beginnt mit der Adresse aus dem Systemparameter `web.base.url`.

Die Oberfläche ist in React mit shadcn geschrieben (`app/`), die gebaute Fassung liegt in `static/app/` und wird mit eingecheckt, der Server braucht kein Node.js. Nach Änderungen in `app/`:

```
cd int_spielplan/app
npm ci
npm run build
```

Zum Ausprobieren ohne Einspielen zeigt `npm run dev` jede Änderung sofort, mit den Daten eines laufenden Odoo, dessen Adresse in `app/.env.local` steht (`ODOO_URL=http://…:8069`, wird nicht eingecheckt). Auf dem Handy im selben WLAN: `http://<Adresse des PCs>:5173/spielplan/<Schlüssel des Spielers>`. Weitergereicht wird nur das Lesen; Erinnerungen und das Installieren als App brauchen `https` und gehen dort nicht.

## App für die Verwaltung

`/spielplan` ohne Schlüssel verlangt die Odoo-Anmeldung und die Gruppe **Spielplan / Editor**. Dort ist in derselben Liste jedes Feld antippbar; ein Tipp auf einen Namen speichert sofort. **Offen** zeigt nur die Termine, bei denen jemand fehlt. Termine anlegen, absagen und alles Weitere geschieht in Odoo.

## Erinnerungen

Der Spieler tippt in der App auf **Erinnerungen einschalten**. Er bekommt dann Web-Push:

- bei neuen, geänderten oder entfallenen Einsätzen, gesammelt, sobald fünf Minuten nichts mehr geändert wurde,
- am Vortag ab 17 Uhr (Zeitzone des Administrators).

Das geht nur über `https`, beim iPhone nur mit der App auf dem Startbildschirm (ab iOS 16.4). In **Spielplan → Spieler** zeigt **Erinnerungen an**, bei wem sie eingeschaltet sind; **Testnachricht** prüft den Weg. Die geplante Aktion „Music Schedule: notify players“ verschickt die Meldungen. Verschlüsselt wird mit den Funktionen des Moduls `mail`; ein neuer Link oder das Archivieren meldet die Handys ab.

## Noch nicht gebaut

Zusagen durch die Spieler und PDF-Ausgabe.
