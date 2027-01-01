# Regenwaldreisen Lizenzmanager 1.2 – Testbetrieb

- Windows 10/11, Node.js 24+, keine npm-Installation.
- Upgrade: vorhandene 1.1 beenden, neue ZIP separat entpacken, Windows-Selbsttest.cmd, anschliessend Start-Lizenzmanager.cmd. Bisheriges Passwort verwenden. Dieselbe verschlüsselte lokale SQLite-Datenbank, keine Datenmigration erforderlich.
- Halbautomatische Freigabe ausschliesslich mit eingebauten synthetischen Bestellfällen. Produkt, Stückzahl, Zahlung, Betrag, Währung und fiktiver Empfänger müssen bestätigt werden. Server prüft unabhängig; nur TEST-REVIEW-002 erzeugt eine 30-Tage-Testlizenz mit genau einem simulierten E-Mail-Ausgang. Wiederholung, Sperre, offene, falsche und erstattete Bestellungen sind geschützt.
- Optionaler manueller, rein lesender HTTPS-Abruf einer konkreten Webador-Bestellnummer. Ausgabe nur Status und Gesamtbetrag; keine Kundendaten, keine Speicherung und keine Freigabe aus dem realen Feed. Die Produktposition fehlt. Gesamtbetrag und Bestellstatus ersetzen keine Produkt- und Zahlungsprüfung im Webador-Bestelldetail.
- Öffentlicher App-Prüfschlüssel fest hinterlegt; Test-E-Mail-Vorschau nennt nur den Freischaltcode. Kein privater Schlüssel oder Zugangsdaten im Paket.
- Produktive Verkaufsfreigabe, Zahlungen, Kunden-E-Mail-Versand bleiben technisch gesperrt. App bleibt kostenlos testbar. Die neue Einzelprüfung muss noch am echten lokalen Feed überprüft werden.
