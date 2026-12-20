# Paperless-ngx (optional)

Statt Verträge von Hand einzutragen, kannst du Tarifdokumente in Paperless pflegen. Die Integration liest sie einmal täglich und auf Knopfdruck (`paperless_sync`).

1. In den Optionen URL und API-Token hinterlegen.
2. Aktion **Paperless-Felder anlegen** (`paperless_felder_anlegen`) ausführen. Sie legt die Felder an und ergänzt fehlende Optionen der Sparte.
3. An den Dokumenten die Felder ausfüllen.

## API-Token in Paperless erzeugen

1. In Paperless oben rechts auf deinen Benutzer klicken → **Mein Profil**.
2. Bei **API-Auth-Token** auf das Pfeil-Symbol (Token erzeugen) klicken und den Token kopieren.
3. In Home Assistant bei der Integration unter **Konfigurieren → Paperless** die Adresse von Paperless eintragen, so wie du sie im Browser aufrufst (z. B. `http://paperless.local:8000`, ohne `/api`), und den Token einfügen.

Wird der Token später ungültig (z. B. neu erzeugt), meldet Home Assistant das unter **Einstellungen → Geräte & Dienste** mit „Erneute Authentifizierung erforderlich“. Dort den neuen Token eintragen, fertig.

Der Benutzer braucht Leserechte auf die Energie-Dokumente. Für **Paperless-Felder anlegen** muss er außerdem benutzerdefinierte Felder anlegen dürfen, und damit Handeingaben zurückgeschrieben werden können, Dokumente bearbeiten dürfen. Ein Tag ist nicht nötig: Die Integration erkennt ihre Dokumente an den `Energie: `-Feldern.

## Beispiel: neuen Vertrag hinzufügen

1. Die Vertragsbestätigung als PDF in Paperless hochladen.
2. Das Dokument öffnen → **Benutzerdefinierte Felder** → nacheinander hinzufügen und ausfüllen:
   - `Energie: Sparte` = Strom
   - `Energie: Anbieter` = Name des Versorgers, `Energie: Tarif` = Tarifname
   - `Energie: Gültig ab` = 01.01.2027, `Energie: Gültig bis` = 31.12.2027
   - `Energie: Arbeitspreis ct/kWh` = 28,5, `Energie: Grundpreis €/Monat` = 12,90
   - optional: Abschlag, Bonus, Kündigen bis, angenommener Verbrauch
3. Speichern.
4. Im Dashboard unter **Verträge & Dokumente** auf **Tarife aus Paperless laden** tippen (oder bis zum nächsten täglichen Abgleich warten). Der Vertrag erscheint im Zeitstrahl. Ein Tipp auf „Vertrag“ öffnet das Dokument in Paperless.

Die Schlussrechnung später genauso: PDF hochladen, `Sparte`, `Gültig bis`, `Verbrauch kWh` und `Kosten effektiv €` (bzw. `Kosten vor Bonus €`) ausfüllen. Dann rechnet die Integration für dieses Jahr mit den tatsächlichen Kosten statt mit der Schätzung.

Zeigt die Kachel **Tarife aus Paperless laden** „unvollständig“, fehlt an einem Dokument ein Pflichtfeld (siehe Tabellen unten).

Alle Felder tragen das Präfix **`Energie: `** (z. B. `Energie: Anbieter`):

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| Sparte | Auswahl | Strom, Gas, PV, Wärmepumpe |
| Anbieter, Tarif | Text | Versorger und Tarifname |
| Gültig ab, Gültig bis | Datum | Vertragslaufzeit |
| Arbeitspreis ct/kWh | Zahl | Preis je kWh |
| Grundpreis €/Monat | Zahl | Monatlicher Grundpreis |
| Abschlag €/Monat | Zahl | Monatlicher Abschlag |
| Bonus € | Zahl | Zugesagter Bonus |
| Verbrauch kWh | Ganzzahl | Angenommener Jahresverbrauch (Vertrag) bzw. tatsächlicher Verbrauch (Rechnung) |
| Kündigungsfrist | Text | z. B. „4 Wochen“ |
| Kündigen bis | Datum | Spätester Kündigungstermin |
| Gekündigt | Ja/Nein | Kündigung ist raus |
| Bonus ausgezahlt €, Bonus ausgezahlt am | Zahl, Datum | Erhaltener Bonus |
| Kosten vor Bonus €, Kosten effektiv € | Zahl | Werte der Schlussrechnung |
| MaLo-ID, Zählernummer | Text | Identifikation (wird in Diagnosen geschwärzt) |
| Vergütung € | Zahl | EEG-Vergütung (PV-Abrechnung) |

Welche Felder Pflicht sind, hängt von der Art des Dokuments ab:

| Dokumentart | Erkannt an | Pflichtfelder |
| --- | --- | --- |
| Vertrag | weder Kosten-Feld noch Sparte PV | Sparte, Gültig ab, Gültig bis, Arbeitspreis ct/kWh, Grundpreis €/Monat |
| Abrechnung (Schlussrechnung) | Kosten effektiv € oder Kosten vor Bonus € ausgefüllt | Sparte, Gültig bis, Verbrauch kWh, Kosten effektiv € **oder** Kosten vor Bonus € |
| EEG-Abrechnung | Sparte PV | Sparte (PV), Gültig bis, Verbrauch kWh (eingespeist), Vergütung € |

Dokumente, bei denen ein Pflichtfeld fehlt oder ein Wert ungültig ist, werden beim Sync übersprungen. Sie stehen mit ID, Titel und fehlenden Feldern im Attribut `unvollstaendig` des Sensors **Paperless-Sync** (Entwicklerwerkzeuge → Zustände). Der Zustand dieses Sensors ist der Zeitpunkt des letzten erfolgreichen Syncs; die Attribute `ok` und `fehler` zeigen, ob der letzte Lauf geklappt hat.

Wird ein Dokument in Paperless gelöscht oder seine Energie-Felder geleert, löst der nächste Sync die Verknüpfung; der Datensatz bleibt im internen Speicher und ist danach von Hand änderbar.

**Regel „Paperless gewinnt“:** Hat ein Vertrag ein Paperless-Dokument, ist Paperless maßgeblich. Handeingaben an einem solchen Vertrag werden dorthin zurückgeschrieben, damit der nächste Sync sie nicht überschreibt. Aus Paperless stammende Werte lassen sich nicht im internen Speicher ändern. Ohne Dokument gilt der interne Speicher. Ist Paperless nicht (mehr) konfiguriert, werden Änderungen nur lokal gespeichert. Schlägt der Abruf fehl, bleiben die gespeicherten Daten unverändert und eine Reparatur-Meldung erscheint.

**Zählernummer und MaLo-ID** ändern sich beim Anbieterwechsel meist nicht. Fehlen sie in einem Vertragsdokument, nimmt der Sync den Wert aus Home Assistant bzw. vom vorherigen Vertrag derselben Sparte und trägt ihn in das Paperless-Dokument nach. So bleibt Paperless vollständig. Steht dort ein Wert, gilt dieser. Klappt das Nachtragen nicht (z. B. fehlende Bearbeiten-Rechte), steht eine Warnung im Log, der Sync läuft trotzdem durch und versucht es beim nächsten Mal erneut.

Der Token liegt im Config Entry und wird nie geloggt. In Diagnose-Downloads sind Token, URL, MaLo-ID und Zählernummer geschwärzt.
