# Regenwaldreisen Lizenzmanager 1.4 – vollständige Bestellabwicklung im Testbetrieb

Stand: 01.01.2027. **Keine Zahlungen, keine produktive Lizenzvergabe, kein echter Kundenversand.**

## Windows-Update
- Vor der Umstellung verschlüsselte Sicherung in Version 1.3 erstellen.
- Älteres Konsolenfenster mit Strg+C beenden; ZIP in einen neuen Ordner entpacken.
- Windows-Selbsttest.cmd (28 synthetische Tests), danach Start-Lizenzmanager.cmd starten.
- Bisheriges Passwort verwenden. Vorhandene lokale Datenbank, Schlüssel, Lizenzen, Feed- und SMTP-Konfiguration werden übernommen.
- Neu: Sicherung enthält auch das Bestelljournal; alte Sicherungen sind importierbar, neue nur mit 1.4 oder neuer.

## Vollständiger RR2-Bestelltest
1. «Bestellabwicklung · vollständiger Test» öffnen.
2. TEST-RR2-001 auswählen: bezahlt, Regenwaldreisen Plus (Webador ID 25408729), EUR 19.90, eine Position, ein Stück.
3. Produkt, Zahlung und fiktiven Empfänger bestätigen. Vorbereitungslizenz & E-Mail erstellen.
4. RR2-Vorbereitungscode (kein Ablaufdatum, nur geschützter App-Test) und E-Mail-Vorschau prüfen.
5. Explizit den lokalen Versandtest bestätigen und ausführen. Kein SMTP-Kontakt, keine Kunden-E-Mail.
6. Bestelljournal prüfen. Wiederholung liefert dieselbe Lizenz ohne weiteren Versandtest.
7. TEST-RR2-002 (Zahlung ausstehend) und übrige Fehlerfälle dürfen nicht freigegeben werden.

## Sperren
Realbetrieb, Checkout und Kundenversand bleiben technisch deaktiviert. Reale Webador-Bestellungen können lediglich einzeln auf Status und Gesamtbetrag geprüft werden. Der Feed enthält keine Produktposition; die Produktprüfung bleibt im Webador-Bestelldetail zwingend. Kein Kundendatensatz fliesst in den neuen Testablauf.

28 automatisierte Tests bestanden, zusätzlich Datenbankwechsel und Wiederherstellung eines ursprünglichen v1.3-Backups geprüft. Öffentliche PWA, URL und QR-Code bleiben unverändert.
