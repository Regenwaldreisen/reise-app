# Checkliste vor der Verkaufsfreigabe
Stand: 1. Januar 2027. **Verkauf gesperrt. Keine Zahlungen, keine Kundenlizenzen, kein Kundenversand.**

## Abgeschlossen
- [x] Windows-Lizenzmanager 1.3 mit bestehendem Schlüssel erfolgreich gestartet.
- [x] Synthetische Bestellungen, Doppeleinträge und unbezahlte Bestellungen geprüft.
- [x] 24 automatisierte Tests für Signaturen, Schlüssel, verschlüsselte Datensicherung, lokale API, Testbestellungen und SMTP bestanden.
- [x] Webador-Feed-Schema geprüft; der Feed enthält keine Produktposition.
- [x] SMTP-Anmeldung und ausdrücklich ausgelöste Testnachricht an das eigene Postfach erfolgreich.
- [x] Offiziell signierter RR2-Vorbereitungscode in der veröffentlichten App geprüft; Plus-Funktion und Favorit nach Neustart erhalten (Bestätigung des Betreibers).
- [x] Öffentliche kostenlose App und geschützter Vorbereitungstest getrennt.

## Vor einem Entscheid über die Verkaufsfreigabe
- [ ] Neue verschlüsselte Datensicherung im Lizenzmanager 1.3 erstellen; Passwort getrennt aufbewahren. Sicherung nicht in GitHub ablegen.
- [ ] Zweites Gerät (Smartphone): App installieren, geschützten Verkaufsmodus auswählen, Vorbereitungscode eingeben, Favorit speichern. Offline öffnen und gespeicherte Daten sowie Lizenz prüfen. Externe Karten, Webseiten oder Wetter können Internet benötigen.
- [ ] Preis und Währung im Webador-Produkt abgleichen (geplant: EUR 19.90 einmalig); Rechts- und Produktinformationen für die tatsächliche Zielgruppe prüfen. Shop unverändert lassen, bis die verantwortliche Person die Freigabe ausdrücklich erteilt.
- [ ] Echtes Bestelldetail vor einer späteren Kundenfreigabe einzeln überprüfen: Produkt, Stückzahl, Währung, bestätigter Zahlungseingang, Betrag und Empfänger. Der reine Webador-Feed genügt nicht.
- [ ] Kunden-E-Mail-Vorlage, Support- und Wiederherstellungsablauf prüfen. Kein Versand an Kunden in der Vorbereitung.
- [ ] Gesonderte Freigabeentscheidung: produktiver App-Modus, produktive Lizenzvergabe, Checkout und tatsächlicher Kundenversand werden separat kontrolliert. Nicht gemeinsam oder automatisch einschalten.

## Grenzen des lokalen Modells
Der private Signaturschlüssel bleibt beim Betreiber. RR2-Vorbereitungscodes sind keine produktiven Kundenlizenzen. RR2-Dauerlizenzen sind offline prüfbar, aber kopierbar und nicht sofort zentral widerrufbar. Die App bleibt auch bei ausgeschaltetem Windows-PC verfügbar; eine spätere lokale Bestellprüfung benötigt den gestarteten Manager. Die App speichert persönliche Reisedaten auf dem jeweiligen Gerät; es gibt keine automatische geräteübergreifende Synchronisation.
