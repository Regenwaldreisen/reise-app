# Regenwaldreisen-App – Verkaufs­vorbereitung (Stand 01.01.2027)

**Status: öffentliche kostenlose Testversion. Verkauf und Zahlungen sind gesperrt.**
Keine Registrierung, kein Kauf, keine Zahlungsdaten, keine Anbieter-Schlüssel.
Die Preise sind die vom Betreiber bestätigten geplanten Endkundenpreise.

| Produkt | Preis | Modell |
| --- | --- | --- |
| Basic | CHF/EUR 0.00 | kostenlos |
| Plus | CHF 19.90 oder EUR 19.90 | einmalig, kein Abonnement |

Basic enthält öffentliche Reiseinformationen, Unterkunfts- und Campingübersichten,
Naturgebiete, Originalseiten, Kataloge, Übersichtskarten, Checkliste, GPS auf Wunsch,
Wetter und Währungsrechner. Plus ergänzt Favoriten, persönliche Planung/Karte,
Reiseassistent, Reisebuch, Live-Tagesplan/Umgebung/Offline-Paket, Reisekasse und Tresor.
Keine garantierten ewigen Updates, Buchungsbestätigungen oder Offline-Onlinekarten.

## Öffentlicher Stand

- `index.html`: Preise und vollständiger Funktionsvergleich, explizite
  Testkennzeichnung, weiterhin frei wählbarer Plus-Test. Kein Zahlungsbutton.
- Verschlüsselte lokale Datensicherung: Favoriten, Reiseplan, Reisecheckliste,
  persönliche Kontakte, Tagebuch inkl. Fotos, Reisekasse inkl. Belege und
  verschlüsselte Tresordaten. Keine Test-/Lizenzschalter, Wetter- oder Kurscaches.
  AES-256-GCM, PBKDF2-SHA256 mit zufälligem Salt und 600'000 Iterationen.
  Die Datei ist kein serverseitiges Backup. Sicherungspasswort und ursprüngliches
  Tresorpasswort aufbewahren. Nur auf leerem Zielprofil wiederherstellen, andere
  App-Fenster zuvor schliessen. Max. 128 MiB serialisierte Daten; auf älteren
  Smartphones können Speichergrenzen früher erreicht werden. Für grosse Daten
  zusätzlich PDFs und Originaldokumente separat sichern.
- Die Wiederherstellung über mehrere Browser-Datenbanken ist nicht global atomar.
  Bestehende Einträge werden nicht überschrieben. Ein Speicherfehler kann eine
  teilweise Wiederherstellung verursachen. In diesem Fall die Sicherungsdatei
  aufbewahren und die Wiederherstellung auf einem frischen Profil erneut testen.
- GitHub Actions synchronisiert weiter die öffentlichen Daten. Kein Verkauf über
  GitHub Pages. Der Backend-Code ist im Repository, nicht im Pages-Artefakt.

## Lokaler technischer Testbetrieb (noch NICHT öffentlich bereitgestellt)

Node.js 24 oder neuer, ohne npm-Pakete. Repository im Terminal öffnen.
```bash
# Vertragliche und technische Staging-Freigabe abwarten, vorerst nur lokal prüfen.
# Nicht ins Repository einchecken; nur ein Arbeitsverzeichnis für Testdaten.
export RR_STAGE_DATA="$HOME/.regenwaldreisen-stage"
node --test sales-backend.test.mjs
node sales-backend.mjs issue-test
node sales-backend.mjs serve
# Browser: http://127.0.0.1:8787
# Im Menü Basic & Plus: "Testlizenz wiederherstellen" – ausgegebenen Code eingeben.
# Sperren:
node sales-backend.mjs revoke-test TEST_LICENCE_ID
```

- Server bindet ausschliesslich an Loopback. Testcode zufällig (256 Bit),
  serverseitig nur Hash in SQLite; ECDSA-P-256-signierter, maximal 30 Tage
  gültiger Lizenznachweis, online erneuerbar und durch privaten Code an einem
  anderen Gerät wiederherstellbar. Die Lizenz ist ein Testnachweis, kein Kauf.
- Widerruf wird beim nächsten Online-Abgleich oder Ablauf des Offline-Nachweises
  wirksam. Einzelne lokale Daten sind nicht an die Lizenz gebunden und bleiben
  sicherbar. Demo-Plus-Bools gelten im Staging nicht als Lizenz.
- Keine Zahlungsbibliothek, keine Provider-Zugangsdaten, kein Checkout.
  `POST /api/checkout` antwortet stets 503 / payments_disabled.
- Staging-Schlüssel und Datenbank ausschliesslich ausserhalb des Repos speichern.
  Bei öffentlichem Hosting ist TLS, vertrauenswürdiger Proxy mit korrekter
  Origin, persistente Datenbank, Schlüsselrotation, Monitoring, Backup sowie
  ein geprüftes Rate-Limit erforderlich. Der lokale Testserver ist keine
  gehärtete Produktionsplattform. Öffentlich zugänglicher Frontend-Code ist
  kein absoluter Kopierschutz; serverseitige Lizenzprüfung für alle künftigen
  serverseitigen Plus-Dienste zwingend.

## Noch vor dem tatsächlichen Verkaufsstart

1. Kommerzielles Hosting und stabile Domain (z. B. app.regenwaldreisen.ch)
   gemeinsam wählen; Bedingungen und Kosten prüfen. GitHub bleibt
   Quellcode- und Synchronisationsplattform. Keine Kosten ohne Genehmigung.
2. Zahlungsanbieter auswählen (z. B. Stripe mit gehostetem Checkout, sofern
   vom Betreiber bestätigt). Noch KEINE Registrierung, Zugangsdaten oder
   Transaktionen. Test- und Live-Konfiguration strikt trennen. Kein
   Kartendatenformular auf der App.
3. Produktionskauf erst implementieren, wenn Anbieter/Preise und
   Geschäftsbedingungen bestätigt sind: CHF/EUR 1990 Rappen/Cent serverseitig,
   Preis aus Katalog statt Browser, Einmalzahlung, Provider-Signatur prüfen,
   verifizierter bezahlter Status und Betrag/Währung prüfen, idempotente
   Zuordnung Kauf → Lizenz; Erstattungen/Rückbuchungen/Widerrufe berücksichtigen.
   Nur serverseitig freigeben, niemals aufgrund eines Navigations- oder
   "Erfolg"-Parameters. Wiederherstellungsweg und Support für verloren
   gegangene Codes festlegen (keine E-Mail-Adressen im öffentlichen Repo).
4. Preisangaben/Steuern, Anbieterkennzeichnung, Datenschutzinformation,
   Bedingungen und Rückerstattungsregeln für CH/DE/AT fachlich prüfen.
   Die in der App gezeigte Datenschutzerklärung ist eine Funktionsinformation,
   keine abschliessende juristische Prüfung.
5. Datenmigration: vor Domainwechsel lokale verschlüsselte Datei exportieren,
   auf neuer Domain in frischem Profil importieren. Keine automatischen
   Cross-Origin-Transfers. QR-Code bei Bedarf auf stabile Installationsseite
   statt alte GitHub-Adresse verweisen.
6. Physische iOS-/Android-Tests, Installation, Flugmodus, Fotoimport,
   grosse Datensicherung und Wiederherstellung, Verlust-/Widerrufstest,
   Checkout-Sandbox und Sicherheitsreview. Anschliessend erst nach
   ausdrücklichem Go-live durch René Zahlungen aktivieren.

**Keine Live-Zahlungen werden durch dieses Repository ermöglicht.**
