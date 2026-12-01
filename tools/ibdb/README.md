# IBDB.FDB als durchsuchbare Kopie in PostgreSQL und Odoo

Die Datenbank des alten ERP (`IBDB.FDB`, Firebird 2.5, 437 Tabellen, 12,0 Mio. Zeilen) wird Tabelle für Tabelle nach PostgreSQL
kopiert und in Odoo (Modul `int_ibdb`) nur lesend durchsucht. Das Original wird nie verändert.

```
IBDB.FDB (Kopie der Datei)
   │  ibdb_mirror.py export / load / index        (läuft auf dem Windows-Rechner, schreibt per ssh)
   ▼
PostgreSQL-Server odoo_db, Datenbank "ibdb"      eigene Datenbank neben der von Odoo
   ├─ Schema ibdb           429 Tabellen 1:1, dazu search_index (Suchindex) und _tables (Katalog)
   └─ Schema ibdb_private   Personaldaten, für Odoo nicht sichtbar
   │  odoo_setup.sh                                (Rolle ibdb_ro, postgres_fdw)
   ▼
Odoo-Datenbank (z. B. ibdb_ui)  Schema ibdb mit Fremdtabellen  →  Modul int_ibdb
```

## Ablauf

1. **Kopie der Datei** machen und nur die Kopie öffnen (nie die Datei, die das ERP benutzt).
2. **Firebird 2.5** (die Datei hat die Struktur ODS 11.2, ein neueres Firebird kann sie nicht öffnen): `Firebird-2.5.9.27139-0_x64.zip` und
   `Firebird-2.5.9.27139-0_x64_embed.zip` von <https://github.com/FirebirdSQL/firebird/releases/tag/R2_5_9>. Aus dem Embed-Paket `fbembed.dll` als
   `fbclient.dll` neben `isql.exe` aus dem großen Paket legen (eingebettet, ohne Dienst). Dazu eine Python-Umgebung mit `pip install fdb`.
3. `python ibdb_mirror.py plan --fdb KOPIE.fdb --fb-dir FBEMBED` zeigt, was wohin kommt.
4. `export` schreibt eine gepackte COPY-Datei je Tabelle (rund 250 MB, 10 Minuten), `load` spielt sie in PostgreSQL ein (rund 3 Minuten, jede Tabelle wird
   vorher geleert), `index` baut den Suchindex (rund 2 Minuten), `verify` zählt die Zeilen nach.
5. `tools/ibdb/odoo_setup.sh ODOO_DATENBANK` verbindet eine Odoo-Datenbank mit der Kopie (Fremdtabellen). Das Modul `int_ibdb` prüft das beim Installieren.
6. Zum Ausprobieren: `tools/check/ibdb_instance.sh` (eigene Datenbank `ibdb_ui` und Container `ibdb_ui` auf Port 8090; `reset` beginnt von vorn).

Jeder Lauf kann wiederholt werden, auch mit einer neueren Kopie der Datei.

## Listen im Modul `int_ibdb`

Die allgemeine Suche (2,8 Mio. Zeilen aus 125 Tabellen) findet jede Zeile und zeigt sie so, wie das Original sie hat. Dazu gibt es Listen mit den Beziehungen, die das ERP nur über Spalten kennt:

| Liste | Tabelle(n) | Beziehung |
|---|---|---|
| Artikel | `artikel` | `stueckoid` → Stückliste |
| Stücklisten | `stuecklisten`, `stuecklistenartikel` | `soid` → Stückliste, `artoid` → Artikel |
| Adressen | `adressen` (ohne Bankdaten) | Belege über `beleg.adroid` |
| Belege | `beleg`, `belegpos` | `adroid` → Adresse, `belegpos.soid` → Beleg, `artoid` → Artikel |
| Reparaturen | `repkopf` (Beleg der Art 154), `repkpos` und `reppos`, `repauftrag` | `repkopf.soid` = `beleg.oid`; `repkpos.belegsoid` → Reparatur; `reppos.nummer` und `repauftrag.belegnummer` = `repkopf.belegnummer` |

Die Namen der Belegarten (`beleg.belegart`) stehen nicht in der Datenbank, das ERP hat sie im Programm. Sie sind aus den Titeln der Belege (`belegbez`) gelesen: 72/999 Auftragsbestätigung,
74 Rahmenbestellung, 100 Angebot, 101 Auftrag, 102 Lieferschein, 103 Rechnung (auch Gutschrift), 104 Mahnung, 105 Bestellung, 118 Anfrage, 154 Kostenvoranschlag/Reparatur, 167 Rahmen Reparatur,
107 Lager, 153/156/165 8D-Bericht (Lieferant/intern/Kunde), 168 Warenausgang, 173 Reparaturbestellung, 174 Beistellung. **Die Art 166 hat keinen Titel (33.651 Belege, Lieferanten mit Beträgen,
vermutlich Eingangsrechnungen) und wird nur als Nummer gezeigt**, ebenso 10041 und die wenigen übrigen.
Das Feld `seriennr` der Reparaturgeräte (`repauftrag`) enthält meist den Schlüssel des Gerätetyps (`TKL_BR185-1_`), keine Seriennummer.

## Was nicht oder getrennt kopiert wird

- **Zugangsdaten** (`BENUTZER.PW`, `BENUTZER.EXCHANGEPW`, `ZEITPERSO.APW`, die Spalten zur Passwortänderung): nie.
- **Personaldaten** (`PERSONAL`, `PERSALLG`, Arbeitszeiten `ZEITPERSO`, `ZEITPMONAT`, `ZEITJAHR`, `ZEITEN`, `ZEITDIENSTSOLL`, die Qualifikationszuordnung und die privaten
  Spalten von `BENUTZER`: Bank, Konfession, Familienstand, Geburtsdatum, private Telefon- und Mailadressen, Urlaub, Zulagen): im Schema `ibdb_private`. Die Rolle `ibdb_ro`
  und damit Odoo kommen nicht heran, und der Suchindex enthält sie nicht.
- **Historien und Jahresabzüge** (`DATAHISTORY`, `DATASUBHISTORY`, `LAGERBUCHUNG_HIST`, `PROD0…`, `INVENTUR0…`, `LAGER…_JJMMTT` und ähnliche) sind kopiert, aber nicht im Suchindex
  (sie wiederholen die anderen Tabellen und wären rund 8 Mio. Zeilen mehr).

## Zeichensatz und Typen

Der Zeichensatz des Originals ist `NONE`; gelesen wird als Windows-1252 (Umlaute, ß, °, ² sind geprüft). Text bleibt Text, `DOUBLE` bleibt `double precision` (auch Preise: das Original rechnet
mit Fließkommazahlen), `TIMESTAMP` bleibt `timestamp`. Das Original hat keine Fremdschlüssel; die Beziehungen laufen über Spalten wie `OID`, `SOID` und `ARTOID`
(zum Beispiel `stuecklistenartikel.soid` = `stuecklisten.oid`, `stuecklistenartikel.artoid` = `artikel.oid`).
Die 111 Prozeduren und 47 Views des ERP sind nicht übernommen, nur die Daten.

## Prüfung (21.11.2026)

Alle 437 Tabellen haben in Firebird (`isql`, unabhängig gezählt), im Export und in PostgreSQL dieselbe Zeilenzahl (zusammen 12.030.050; PostgreSQL zählt 169 mehr, weil der private Teil
von `BENUTZER` eine zweite Tabelle ist). Der Suchindex hat 2,8 Mio. Zeilen aus 125 Tabellen (820 MB mit Index), eine Suche dauert 5 bis 150 ms.
