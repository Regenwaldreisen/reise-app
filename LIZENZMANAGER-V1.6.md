# Regenwaldreisen Plus – Verkaufsrelease 1.6

Stand 01.01.2027. Freigabekandidat; kein automatischer Produktions-Deploy.
Die App nimmt keine Zahlungen an. Der Kauf erfolgt im offiziellen Webador-Shop:
https://www.regenwaldreisen.ch/product/25408729/regenwaldreisen-plus-app-freischaltung .
Der Preis beträgt EUR 19.90 einmalig. Das Produkt ist bis zur abgestimmten
Freigabe im Shop ausverkauft. GitHub Pages nur nach Klärung der Nutzungsbedingungen
für den kommerziellen Plus-Betrieb; alternativ kommerziell zugelassenes Hosting.

## Lizenzmanager
ZIP vollständig entpacken; vorher 1.5 sichern und beenden. Windows-Selbsttest.cmd
ausführen (32 synthetische Tests), danach Start-Lizenzmanager.cmd, bisheriges
Passwort. Offiziellen Prüfschlüssel, Feed-Verbindung und SMTP-Verbindung ohne
Versand prüfen. Keine neue Schlüsselgenerierung. Kein Import in bestehende DB.
Die lizenzierte Anwendung akzeptiert nur signierte RR2 plus-paid, keine RR1- und
RR2-Vorbereitungscodes. Persönliche Reisedaten bleiben auf dem Gerät.

Die produktive Freigabe im lokalen Manager erfordert echte, einzeln geprüfte
bezahlte Bestellung, Produkt-ID 25408729, EUR 19.90, eine Position und ein Stück,
geprüften Empfänger. Der Webador-Feed bestätigt Status, Betrag und Adresse, nicht
die Produktposition oder Währung; diese sind im Bestelldetail zu prüfen.
Eigenständige manuelle Bestätigung von Lizenz und E-Mail-Versand, keine Automatik.
Keine Neuversuche nach unklarem SMTP-Ergebnis. Bestelljournal und Backup lokal
aufbewahren. Kein privater Schlüssel, keine Kundenbestellungen oder Passwörter
in GitHub. Offline-Codes sind übertragbar, keine unmittelbare zentrale Sperre.

## Go-live
Erst nach bestätigter Installation, Prüfung von Schlüssel/Feed/SMTP sowie
Hosting- und rechtlicher Abklärung darf der Shopbestand geändert werden.
Bestehende Zahlungsarten (Stripe/PayPal sowie Vorkasse/Rechnung) nicht verändern.
Produktbeschreibung und Landingpage auf tatsächliche Freigabe aktualisieren,
ein Stück pro Bestellung, keine Mischbestellungen. Kein Kauf zu Testzwecken
ohne gesonderte Zustimmung. Bei Störung allein den Plus-Bestand wieder auf 0
setzen und die Kommunikation korrekt anpassen.
