# int_kalender

Jahreskalender der Gemeinde. Pro Jahr gibt es eine Ausgabe mit Titelblatt, zwölf Monatsseiten und den datierten Einträgen (Termine, Geburtstage, Feiertage). Die Ausgabe lässt sich als PDF, als JSON und als Astro-ZIP mit Bildern exportieren.

Der Grundstock stammt aus dem Modul `gemeindekalender_astro`; Modelle, Rechte und Exportformat (Version 2) sind dieselben, nur die Namen sind `int.kalender.*`.

## Redaktion

1. **Gemeindekalender → Ausgaben → Neu**: Kalenderjahr, Titel, Gemeindename und Titelgrafik erfassen. Beim Speichern entstehen die zwölf Monate.
- **Geburtstage**: Geburtsdatum unter **Mitglieder** pflegen (Familien unter Konfiguration). Die Ausgaben ab dem laufenden Jahr folgen automatisch, von Hand angelegte Einträge bleiben. **Alter bei Geburtstagen** an der Ausgabe bestimmt, wessen Alter gedruckt wird.
- **Mitgliederverzeichnis**: In der Liste **Mitglieder** erzeugt **Download PDF** ein A4-Blatt mit allen nicht archivierten Mitgliedern, nach Nachnamen gruppiert (Familien gleichen Namens nach dem Alter ihrer ältesten Person; in der Familie Mann, Frau, dann Kinder nach Alter, gepflegt im Feld **Stellung in der Familie**), mit Adresse, Telefon und Geburtsdatum. Die Schrift passt sich an, damit es auf eine Seite geht. Es braucht nur Chrome oder Chromium, kein Node.js. Die Schrift Inter (SIL Open Font License, `static/fonts/LICENSE.txt`) liegt im Modul.

2. **Monatsseiten** (eigenes Menü mit der Ausgabe in der Seitenleiste, auch aus der Ausgabe erreichbar): Thema, Leitsatz, Bibelvers, Dank- und Gebetspunkte, Monatsfoto und (wahlweise) Hintergrund. Eine Leerzeile trennt zwei Aufzählungspunkte.
3. Termine, Feiertage und Geburtstage im Monat oder über das Menü **Einträge**, mit Ausgabe und Bereich in der Seitenleiste. Der Kalendertag muss im Monat der Ausgabe liegen.
   - Bei einem Termin wählt man die **Terminart** aus der Liste; der Text wird eingetragen und bleibt änderbar. Fehlt die Art, tippt man den Namen und legt sie direkt an. Die Liste pflegt man unter **Gemeindekalender → Konfiguration → Terminarten**; dort steht auch, ob die Art ein Gemeinde- oder ein Bruderschaftstermin ist. Bruderschaftstermine druckt das Layout „Tageszeilen“ in Blau.
   - Dauert ein Termin mehrere Tage, trägt man ihn am ersten Tag ein und setzt das **Enddatum**. Der Kalender druckt den Zeitraum einmal („13.–15.03.“).
4. In der Ausgabe: **Download PDF**, **Export JSON** oder **Astro ZIP with Images**. Der Export verlangt Titelgrafik sowie Thema und Foto in allen zwölf Monaten; der Hintergrund ist freigestellt. Das Layout „Tageszeilen“ zeigt ihn am Seitenrand und zwischen den Kästen; fehlt er, entsteht er beim PDF-Export weichgezeichnet aus dem Monatsfoto (abschaltbar in der Ausgabe mit „Hintergrund aus dem Monatsfoto“).

Wer die Ausgaben pflegen darf, bestimmt die Gruppe **Gemeindekalender → Editor**.

Die Schulferien stehen im Formular der Ausgabe unter „Schulferien“ (Text, erster und letzter Tag). Das Layout „Tageszeilen“ zeichnet sie als Balken neben die Tage; die anderen Layouts zeigen sie noch nicht. Jeder Zeitraum steht außerdem als Termin unter „Schulferien“ in der Terminliste; geändert wird er in der Ausgabe.

Bei einem Termin zur Zeitumstellung setzt du im Feld „Zeitumstellung“, ob die Uhr vor- oder zurückgestellt wird. Das Layout „Tageszeilen“ druckt dann eine kleine Uhr mit „+1 Std.“ oder „−1 Std.“ statt des Textes.

## PDF-Engine einmalig einrichten

Der PDF-Export setzt die Seiten mit Astro und Vivliostyle. Dafür braucht der Server Node.js ab 22.23.4 und Chrome oder Chromium. Im Modulordner einmal die gepinnten Pakete holen:

```bash
cd /pfad/int_kalender/pdf_renderer
npm ci
```

Der Dienstbenutzer von Odoo braucht Leserechte auf `pdf_renderer` samt `node_modules`, darf `node` und den Browser starten und muss in sein temporäres Verzeichnis schreiben. Beim Export wird nichts nachinstalliert und nichts heruntergeladen. Der Export bricht nach 240 Sekunden ab (auf dem Unraid-Server dauert ein Lauf rund eine Minute) und läuft nur einmal gleichzeitig.

Liegen `node` oder der Browser nicht im PATH des Dienstes, die Pfade in der Umgebung des Dienstes setzen:

```ini
INT_KALENDER_NODE=/usr/bin/node
INT_KALENDER_CHROMIUM=/usr/bin/chromium
```

JSON und ZIP gehen auch ohne Node. Das ZIP enthält `src/data/odoo-export.json` und `public/bilder/<Jahr>/…`; in einem Astro-Projekt erzeugt dann `npm run pdf` das PDF.
