# Regenwaldreisen Plus – Webador-Verbindung

Stand: 01.01.2027. **Nur technischer Testbetrieb; Verkauf und Live-Zahlungen bleiben gesperrt.**

## Webador – vorbereitet und geprüft

- Im vorhandenen Shop (Business, Währung EUR) wurde das Produkt
  **Regenwaldreisen Plus – App-Freischaltung** als **Service** gespeichert.
- Einmaliger Preis: EUR 19.90. Kein Abo, kein Versand, kein Produkt-Widget
  hinzugefügt; Bestand **0**, unbegrenzter Bestand aus, Suchmaschinen-
  Sichtbarkeit aus. Der Shop selbst und seine Zahlungsmethoden wurden nicht
  verändert. Die Beschreibung bezeichnet die App als noch nicht erhältlich.
- Im Bestellbereich ist **Exportieren → Online-Feed (CSV)** vorhanden.
  Der Feed kann sämtliche Shopbestellungen enthalten. Er wurde nicht
  heruntergeladen oder an GitHub übertragen. Das private Feed-Format und
  seine Status-/Produktfelder sind noch nicht anhand eines sicheren Beispiels
  verifiziert. Keine Zugangsdaten im Repository.
- Der interne Schlüssel `RR-APP-PLUS` ist **nur ein normierter Testschlüssel**,
  keine bestätigte Webador-Artikelnummer. Vor Go-live die unveränderliche
  Webador-Produktkennung und die tatsächlichen CSV-Felder verifizieren.

## Testadapter

`webador-connector.mjs` ist ein lokaler, strikt begrenzter Test-Worker für
einen *synthetischen, normierten CSV-Feed* (siehe `webador-fixture.csv`).
Er liest eine Testdatei einmal oder im Intervall von 15 Sekunden. Keine
Netzwerkabfragen, echten Kundendaten, Zahlungen oder E-Mails. Er akzeptiert
nur explizit als synthetisch markierte Testbestellungen mit Test-ID und
Adresse unter example.invalid. Rohdaten von Webador werden absichtlich
abgelehnt, solange das tatsächliche Format nicht geprüft ist.

Die automatische Freischaltung arbeitet mit der bestehenden SQLite-
Testlizenzdatenbank und Signaturprüfung. Sie setzt die exakte Produktkennung
und den Titel, bestätigten Test-Zahlungsstatus `paid`, EUR 19.90 in Cent,
ein Stück, genau eine Position und den korrekten Zahlbetrag voraus.
Andere Produkte bleiben unbeachtet; Mischbestellungen, Abweichungen und
unklare Fälle müssen später manuell geprüft werden. Bestell-ID und
monotone Revision verhindern doppelte Freischaltung; gleichzeitige
Datenbankänderungen werden atomar erledigt. Terminale Stornos, Erstattungen
und Rückbuchungen sperren die Lizenz endgültig; fehlende Zeilen allein
sind kein Widerruf. Bei Abweichungen eines zuvor freigegebenen Datensatzes
wird die Lizenz gesperrt oder ein Konflikt signalisiert. Die Testrevision
ist eine Vertragsvorgabe des Testadapters, kein nachgewiesenes Webador-Feld.

Eine Test-Outbox simuliert die Erstellung der Lizenznachricht, ohne
irgendwohin zu senden. Der persönliche Wiederherstellungscode kann aus
einem separaten serverseitigen Schlüssel erneut erzeugt werden; gespeichert
wird in SQLite nur dessen Hash. Der Testschlüssel muss privat mit der
Lizenzdatenbank gesichert werden. Keine echten Codes in Logs oder GitHub.
Online wird eine gesperrte Lizenz sofort abgelehnt; bei einem Offline-
Nachweis spätestens nach Ablauf seiner maximal 30 Tage.

### Ausführen (Node.js 24+)

```bash
# Im Checkout, separater lokaler Testordner, ausserhalb des Git-Repos.
export RR_STAGE_DATA="$HOME/.regenwaldreisen-webador-test"
node --test webador-connector.test.mjs sales-backend.test.mjs
node webador-connector.mjs once webador-fixture.csv
# Erwartet: issued 1, held 1, ignored 1. Wiederholung: issued 0.
node webador-connector.mjs watch webador-fixture.csv
# Worker beendet sich mit Ctrl-C. Er greift nie auf das Internet zu.
node sales-backend.mjs serve
```

`inspectTestDelivery` dient nur den lokalen Tests; es liefert für eine
gültige Testlizenz die simulierte Nachricht inkl. privatem Testcode.
Die Testdatei enthält ausschliesslich erfundene Bestellungen.

## Vor dem Live-Verkauf noch erforderlich

1. Webador-Feed-Authentifizierung/Schutz und tatsächliches Datenformat
   prüfen, vorzugsweise anhand einer von Webador bereitgestellten anonymen
   Testbestellung. Unveränderliche Produkt-ID, eindeutige Bestell-ID,
   bestätigten Zahlungseingang (nicht nur Bestellung oder Versand),
   Währung, Positionen, Preis, Menge, Gesamtbetrag sowie Stornos/
   Erstattungen/Rückbuchungen verlässlich bestimmen. Falls der Feed keine
   ausreichenden Daten liefert: keine automatische Freischaltung;
   stattdessen einen autorisierten bestätigten Zahlungsprozess auswählen.
2. Dauerhaftes, für kommerzielle Nutzung geeignetes Backend/Hosting
   auswählen und ausdrücklich freigeben. Feed-URL nur im privaten
   Secret-Speicher, Zugriff und Verarbeitung minimieren (andere
   Bestellungen nicht speichern). Kein Feed im PWA-Frontend, keine
   Bestellungen in GitHub Actions-Logs oder Artefakten. Produktionsadapter,
   sichere E-Mail-Zustellung, Abgleich- und Fehlerüberwachung, Rückerstattung,
   Backup/Recovery und Datenschutzprüfung einrichten.
3. Test- und Produktionsdaten/Schlüssel vollständig trennen; Testkauf in
   abgesprochener Sandbox, Offline-/Online-Widerruf und Wiederherstellung
   testen. Sicherheits- und rechtliche Prüfung. Bestehende GitHub-Pages-
   Test-App ist kein kommerzieller Lizenzserver.
4. Erst nach ausdrücklicher Freigabe von René: Produktbestand und
   Produktplatzierung umstellen, Beschreibung aktualisieren, Kaufweg auf
   der App bzw. Installationsseite freischalten. Die bereits bestehende
   Shop-Zahlungskonfiguration nicht ohne ausdrücklichen Auftrag verändern.

Diese Webador-spezifische Vorbereitung ersetzt die frühere offene
Zahlungsanbieter-Auswahl (z. B. direktes Stripe-Checkout) in
`VERKAUFSVORBEREITUNG.md`. Webador soll den Verkauf abwickeln.
**Die produktive Feed-Verbindung und der automatische E-Mail-Versand sind
noch NICHT aktiviert oder implementiert; der Testadapter ist funktionsfähig.**
