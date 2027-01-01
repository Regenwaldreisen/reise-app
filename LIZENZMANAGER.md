# Regenwaldreisen – lokaler Windows-Lizenzmanager

Stand 01.01.2027. **Testbetrieb. Kein Verkauf, keine Zahlungen, keine E-Mails.**

## Installation

`Regenwaldreisen-Lizenzmanager-Windows.zip` herunterladen und vollständig
entpacken. Node.js 24 LTS oder neuer von [nodejs.org](https://nodejs.org/)
installieren, falls nicht ohnehin vorhanden. Danach
`Start-Lizenzmanager.cmd` doppelklicken. Der lokale Browser öffnet
http://127.0.0.1:8788. Keine Portfreigabe, keine externen Serverkosten.
Siehe README.txt im Paket für die Einrichtung und Wiederherstellung.

## Funktionalität dieser Version

- Lokale SQLite-Lizenzübersicht und manuelle Testcode-Erstellung.
- Lokal erzeugtes ECDSA-P-256-Schlüsselpaar; privater Schlüssel,
  Testcodes, E-Mail-Vorschauen und Feed-Adresse bleiben lokal.
  Verschlüsselte private Werte (scrypt, AES-256-GCM), separate
  verschlüsselte Sicherungsdatei. Kein privates Schlüsselmaterial im Repo.
- Webador-Produkt-ID: 25408729, Test-Artikelkennung RR-APP-PLUS,
  geplante EUR 19.90 einmalig. Test-CSV-Bestellabgleich im Intervall,
  Prüfung auf exakten Zahlungseingang/Produkt/Preis/Menge/Währung,
  Deduplizierung und lokale Sperre bei Widerruf. Test-E-Mail-Vorschau
  (kein Versand). Testcode gültig für 30 Tage.
- Webador-Online-Feed: verschlüsselt hinterlegbare URL, optionaler
  direkter HTTPS-Abruf auf www.regenwaldreisen.ch alle 5 Minuten bei
  laufendem und entsperrtem Manager. Nur Schema-/Leseprüfung: Anzahl
  Zeilen und Spaltennamen, keine Originalbestellungen gespeichert.
  Unbekannte Formate werden abgelehnt. Keine produktive Bestellauswertung
  bis die echten Felder sicher bestätigt sind.
- PWA: Basic & Plus → Lokalen Testcode prüfen. Öffentliches Schlüssel-
  JSON und Testcode lokal prüfen; kein Netzwerk nötig. Keine Änderung
  an Test-Plus-Zugang, kein Zahlungslink. Nutzerimportierte Schlüssel
  sind ausschliesslich in der ausdrücklich bezeichneten Testprüfung
  zulässig. Der Produktionsschlüssel muss später fest in die App
  eingebunden werden. Einmalige Offline-Freischaltung und Widerrufsmodell
  müssen noch endgültig beschlossen und umgesetzt werden.
- Automatische Sperre nach 30 Minuten ohne Bedienung. Feed-Abgleich
  stoppt während der Sperre oder wenn PC/Programm ausgeschaltet sind.
- Backend, kryptografische Verifikation, Simulation, Backup und
  Regressionstests unter Node.js 24 erfolgreich. Ein vollständiger
  physischer Windows-/Smartphone-Test steht noch aus.

## Vor Live-Verkauf

Webador-CSV-Felder und Statussemantik anhand eines sicheren anonymisierten
Musters verifizieren, eigenen Produktionsmodus und Gepinning des
offiziellen Prüfschlüssels implementieren, Geschäfts-Mail-Transport
mit Freigabe einrichten, komplette Verkaufsstrecke testen und ausdrücklich
freigeben. Produkt bleibt Bestand 0, keine Zahlungsmethoden geändert.
Die vorherigen serverbasierten Testadapter bleiben historische
Testwerkzeuge. Der lokale Manager ist die gewählte Alternative; keine
Kosten für externes Hosting.

Der Manager darf ausschliesslich lokal betrieben werden. Keine
tatsächliche Feed-Adresse, Datenbank, Schlüssel, Sicherung oder
Kundendaten in dieses öffentliche Repository laden.
