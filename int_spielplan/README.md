# int_spielplan

Spielplan für Klavier und Dirigent, gekoppelt an [`int_kalender`](../int_kalender/): Spieler sind Mitglieder oder Gäste, Kalendertermine lassen sich übernehmen. Die Mitglieder und Termine werden hier nur gelesen.

## Benutzung

1. **Spielplan → Spieler:** Mitglieder wählen oder Gäste mit Namen anlegen.
2. **Spielplan → Konfiguration:** Wochenvorlage (Wochentag, sonntags Vormittag und Nachmittag, benötigte Rollen) und Rollen prüfen.
3. **Spielplan → Monat erzeugen:** Termine des Monats aus der Vorlage anlegen und Kalendertermine auswählen, die auch Spieler brauchen. Vorhandene Termine bleiben unverändert.
4. **Spielplan → Termine:** je Termin Rolle und Spieler eintragen. Fehlende Rollen stehen als „Offen“ da.

Verwalten darf die Gruppe **Spielplan / Editor**. Sie liest dabei die Mitglieder samt Kontaktdaten und die Kalendereinträge.

## App für die Spieler

In **Spielplan → Spieler** hat jeder Spieler einen **persönlichen Link** (`/spielplan/<schlüssel>`). Wer ihn öffnet, sieht ohne Anmeldung, wer wann dran ist: Aktuell, Kalender (Tag, Monat, Liste) und die eigenen Einsätze. Die App zeigt ab dem laufenden Monat alle angelegten Termine, mit Namen und Rollen, ohne Kontaktdaten und Geburtstage. Sie lässt sich auf den Startbildschirm legen und braucht Internet. Eine offene App aktualisiert sich bei Änderungen sofort über den Odoo-Bus (WebSocket); ein vorgeschalteter Proxy muss WebSockets durchlassen.

Wer den Link weitergibt, gibt den Zugriff mit: **Neuer Link** sperrt den alten, ebenso das Archivieren des Spielers. Der Link beginnt mit der Adresse aus dem Systemparameter `web.base.url`.

Die Oberfläche ist in React mit shadcn geschrieben (`app/`), die gebaute Fassung liegt in `static/app/` und wird mit eingecheckt, der Server braucht kein Node.js. Nach Änderungen in `app/`:

```
cd int_spielplan/app
npm ci
npm run build
```

## Erinnerungen

Der Spieler tippt in der App auf **Erinnerungen einschalten**. Er bekommt dann Web-Push:

- bei neuen, geänderten oder entfallenen Einsätzen, gesammelt, sobald fünf Minuten nichts mehr geändert wurde,
- am Vortag ab 17 Uhr (Zeitzone des Administrators).

Das geht nur über `https`, beim iPhone nur mit der App auf dem Startbildschirm (ab iOS 16.4). In **Spielplan → Spieler** zeigt **Erinnerungen an**, bei wem sie eingeschaltet sind; **Testnachricht** prüft den Weg. Die geplante Aktion „Music Schedule: notify players“ verschickt die Meldungen. Verschlüsselt wird mit den Funktionen des Moduls `mail`; ein neuer Link oder das Archivieren meldet die Handys ab.

## Noch nicht gebaut

Zusagen und Absagen durch die Spieler und PDF-Ausgabe.
