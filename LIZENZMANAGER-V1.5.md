# Regenwaldreisen Lizenzmanager 1.5
 
Stand: 01.01.2027. **Vorbereitung; keinerlei produktive Freigabe.**
 
- Neue Karte „Produktive Bestellabwicklung“ zeigt den späteren Einzelbestell- und Versandablauf. Server, Lizenzvergabe und Kunden-SMTP sind hart gesperrt.
- Künftige manuelle Prüfung des Webador-Bestelldetails (Produkt-ID 25408729, EUR 19.90, genau eine Position und ein Stück, Kunde und Zahlung), zusätzlicher frischer lesender Feed-Abgleich von Betrag, Status und exakter E-Mail.
- Eine echte RR2 plus-paid Lizenz je Bestellnummer; personenbezogene Informationen verschlüsselt lokal, keine Kundendaten auf GitHub. Vorschau und Versandentscheidung getrennt.
- Für die spätere SMTP-Freigabe wird der konkrete Empfänger und Lizenzbezug erneut überprüft. Versandversuch vor SMTP-Kontakt gespeichert. Akzeptiert bedeutet Annahme durch Mailserver, nicht garantierte Zustellung. Unsicherer Status sperrt erneuten automatischen Versuch.
- Synthetischer Ablauf 1.4 bleibt verfügbar. 32 automatisierte Tests, inkl. komplett isolierter Simulation der zukünftigen Freigabe über fiktiven Feed und SMTP-Kanal. Keine echte Kundenadresse oder Nachricht verarbeitet.
 
## Installation / Update
Version 1.4 sichern und beenden (Strg+C), v1.5 ZIP vollständig extrahieren, Windows-Selbsttest.cmd starten (32 Tests), Start-Lizenzmanager.cmd starten, bisheriges Passwort. Kein Import erforderlich. Bestehender Schlüssel, Testlizenzen und Journal bleiben. Erneute verschlüsselte Sicherung erstellen. Neue Sicherungen Format 4 nur mit 1.5 oder neuer; alte Sicherungen sind importierbar.
 
**Vorsicht:** Bei einem späteren Livebetrieb und Rücksicherung einer älteren Sicherung muss der Versandstand zunächst mit Webador und Postfach abgeglichen werden. Kein automatisches Nachsenden. Offline-Codes sind übertragbar und nicht sofort zentral widerrufbar.
