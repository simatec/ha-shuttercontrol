[English version](../en/README.md)

# ShutterControl für Home Assistant – Dokumentation

ShutterControl fährt Rollläden, Jalousien und Markisen automatisch: nach Uhrzeit, Sonnenstand, Temperatur und Helligkeit und mit Rücksicht auf offene Fenster und Wetteralarme. Du stellst alles auf einer eigenen Seite in der Seitenleiste von Home Assistant ein.

**Fett** gedruckte Namen sind die Namen aus der Oberfläche.

![Seite Übersicht mit Zusammenfassung, den nächsten Fahrten von heute und den Bereichen mit ihren Geräten](../img/de/overview.png)

## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Einrichtung](#einrichtung)
- [Schnellstart: der erste Rollladen in 5 Minuten](#schnellstart-der-erste-rollladen-in-5-minuten)
- [Die Seite Rollladensteuerung](#die-seite-rollladensteuerung)
- [Einstellungen eines Geräts](#einstellungen-eines-geräts)
- [Bereiche](#bereiche)
- [Einstellungen](#einstellungen)
- [So entscheidet die Automatik](#so-entscheidet-die-automatik)
- [Sonnenschutz](#sonnenschutz)
- [Fenster und Türen](#fenster-und-türen)
- [Jalousien](#jalousien)
- [Markisen](#markisen)
- [Feiertage, Schulferien und Urlaub](#feiertage-schulferien-und-urlaub)
- [Alarme](#alarme-1)
- [Manueller Modus](#manueller-modus)
- [Pause, Schlaf und Neustart](#pause-schlaf-und-neustart)
- [Entitäten](#entitäten)
- [Grund einer Fahrt, Ereignis und Logbuch](#grund-einer-fahrt-ereignis-und-logbuch)
- [Beispiele für Automationen und Dashboards](#beispiele-für-automationen-und-dashboards)
- [Export, Import und Backup](#export-import-und-backup)
- [Fehlersuche und häufige Fragen](#fehlersuche-und-häufige-fragen)
- [Hilfe](#hilfe)

## Voraussetzungen

- Home Assistant 2025.9.0 oder neuer. Für die Installation über den Marketplace brauchst du Home Assistant 2026.11 oder neuer, mit älteren Versionen nimmst du HACS
- Rollläden, Jalousien oder Markisen, die es in Home Assistant als Entität vom Typ `cover`, `number` oder `input_number` gibt
- Administratorrechte. Andere Benutzer sehen die Seite in der Seitenleiste nicht

Alles andere ist optional: Fensterkontakte, Temperatursensoren, Helligkeitssensoren, ein Kalender mit Feiertagen und Sensoren für Wind, Regen, Frost oder Feuer. Sie können aus jeder Integration stammen, solange es sie in Home Assistant als Entität gibt.

## Installation

### Installation über den Marketplace

Der Marketplace ist Teil von Home Assistant ab Version 2026.11. ShutterControl ist dort offiziell gelistet: [ShutterControl im Marketplace öffnen](https://my.home-assistant.io/redirect/marketplace_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration).

1. Öffne **Einstellungen** > **Marketplace**. Lies beim ersten Öffnen die Warnung zu Inhalten aus der Community und akzeptiere sie
2. Suche nach **ShutterControl** und wähle **Installieren**
3. Nach der Installation öffnet sich die Einrichtung der Integration. Fordert dich eine Reparatur vorher zum Neustart von Home Assistant auf, starte neu und mache mit der [Einrichtung](#einrichtung) weiter

### Installation über HACS

Diesen Weg nimmst du, wenn dein Home Assistant älter als 2026.11 ist: [ShutterControl in HACS öffnen](https://my.home-assistant.io/redirect/hacs_repository/?owner=simatec&repository=ha-shuttercontrol&category=integration).

1. Öffne **HACS** in Home Assistant
2. Suche nach **ShutterControl** und wähle **Herunterladen**
3. Starte Home Assistant neu und mache mit der [Einrichtung](#einrichtung) weiter

### Manuelle Installation

Diesen Weg nimmst du, wenn du weder den Marketplace noch HACS verwendest.

1. Lade `shuttercontrol.zip` aus dem [neuesten Release](https://github.com/simatec/ha-shuttercontrol/releases/latest) herunter
2. Lege im Konfigurationsordner von Home Assistant (dem Ordner mit `configuration.yaml`) den Ordner `custom_components/shuttercontrol` an
3. Entpacke die Zip-Datei in diesen Ordner. Die Datei `manifest.json` muss unter `config/custom_components/shuttercontrol/manifest.json` liegen
4. Starte Home Assistant neu

### Update

- **Marketplace und HACS:** Neue Versionen erscheinen unter **Einstellungen** > **Updates**. Installiere das Update und starte Home Assistant neu
- **Manuell:** Lösche den Inhalt des Ordners `custom_components/shuttercontrol`, entpacke die neue Zip-Datei hinein und starte Home Assistant neu

Die Konfiguration bleibt in beiden Fällen erhalten. Lade die Seite im Browser neu, falls sie noch wie vorher aussieht.

### Nach dem Update auf 0.8.0

Alle neuen Funktionen sind ausgeschaltet. Einige Fehler sind behoben, dadurch verhält sich eine bestehende Einrichtung an diesen Stellen anders:

- Fahrten, die noch warten (Pause zwischen den Geräten, Verzögerung beim Fenster, Lüftungsposition), überschreiben keinen Alarm, keinen Button und keine manuelle Fahrt mehr
- Öffnet oder schließt sich ein Fenster während eines Wind-, Regen- oder Feueralarms, bleibt das Gerät auf der Position des Alarms
- Die Buttons zum Schließen und für den Sonnenschutz schließen bei offenem Fenster nicht mehr, wenn der **Aussperrschutz** das Schließen nicht erlaubt. Kein Button bewegt ein Gerät während eines Wind- oder Regenalarms, der bei ihm eingeschaltet ist. Beides wird nachgeholt, siehe [Was hat Vorrang](#was-hat-vorrang)
- Ein Öffnen am Morgen, das ein offenes Fenster verhindert hat, wird beim Schließen des Fensters nachgeholt, wenn beim Gerät **Position nach dem Schließen des Fensters anfahren** an ist (das ist der Standard)
- Nach einem Alarm fährt das Gerät auf das, was zuletzt entschieden wurde, vor oder während des Alarms
- Für die gemeldete Position gilt eine **Erlaubte Abweichung** von 2 %. Sie zählt nicht als Bedienung von Hand
- Es gibt neue Schalter **Pause**, für ShutterControl und für jedes Gerät. Sie sind aus

### Deinstallation

1. Exportiere die Konfiguration, wenn du sie vielleicht noch brauchst, siehe [Export, Import und Backup](#export-import-und-backup)
2. Öffne **Einstellungen** > **Geräte & Dienste** > **ShutterControl** und lösche den Eintrag über das Drei-Punkte-Menü. Damit werden die Konfiguration und alle Entitäten von ShutterControl entfernt
3. Deinstalliere es im Marketplace oder in HACS (Seite des Repositorys, Drei-Punkte-Menü, „Uninstall“) oder lösche den Ordner `custom_components/shuttercontrol`
4. Starte Home Assistant neu

## Einrichtung

1. Öffne **Einstellungen** > **Geräte & Dienste** > **Integration hinzufügen** und suche nach **ShutterControl**
2. Fülle die beiden Felder aus oder lass sie, wie sie sind. Du kannst beide später ändern

| Feld | Bedeutung |
|---|---|
| **Feiertage** | Kalender mit Feiertagen oder eine Entität, die an Feiertagen an ist |
| **Die Entität ist ein Arbeitstag-Sensor** | Einschalten, wenn du den Sensor der Integration Arbeitstag (Workday) ausgewählt hast (an = Arbeitstag) |

In der Seitenleiste gibt es jetzt den Eintrag **Rollladensteuerung**. ShutterControl kann nur einmal eingerichtet werden.

Einige allgemeine Einstellungen findest du auch unter **Einstellungen** > **Geräte & Dienste** > **ShutterControl** > **Konfigurieren**: Feiertage, Standort, Samstag, manueller Modus, Prüfung der Position und Runden. Es sind dieselben Einstellungen wie auf der Seite [Einstellungen](#einstellungen), teilweise mit etwas anderem Namen.

## Schnellstart: der erste Rollladen in 5 Minuten

In diesem Beispiel öffnet der Rollladen in der Küche an Arbeitstagen um 07:00 Uhr und am Wochenende um 08:30 Uhr und schließt bei Sonnenuntergang.

1. Öffne **Rollladensteuerung** in der Seitenleiste und wähle **Bereiche**
2. Öffne den **Wohnbereich**. Stelle **Art der Automatik** auf **Sonnenauf- und -untergang**
3. Stelle **Frühestens öffnen** und **Spätestens öffnen** für die Arbeitswoche beide auf `07:00` und für das Wochenende beide auf `08:30`. Stelle **Spätestens schließen** auf `22:00`
4. Wähle **Speichern**, dann **Geräte** und **Gerät hinzufügen**. Wähle **Mit dem Assistenten**
5. Wähle den Rollladen aus. Der Name wird übernommen, du kannst ihn ändern. Wähle **Weiter**
6. Wähle in den nächsten beiden Schritten jeweils **Wohnbereich** und dann **Weiter**. In allen weiteren Schritten kannst du die Vorschläge lassen und nur **Weiter** wählen
7. Prüfe die Zusammenfassung und wähle **Speichern**
8. Wähle **Zur Übersicht**. Beim Wohnbereich stehen die Zeiten von heute, zum Beispiel ↑ 07:00 ↓ 21:15. Fahre den Rollladen einmal mit **Öffnen**, damit ShutterControl seine Position kennt

Der Rollladen folgt jetzt dem Wohnbereich. Er schließt 30 Minuten nach Sonnenuntergang, weil die **Verzögerung beim Schließen** standardmäßig 30 Minuten beträgt.

## Die Seite Rollladensteuerung

Oben findest du die vier Seiten **Übersicht**, **Geräte**, **Bereiche** und **Einstellungen** und ein Menü mit drei Punkten.

![Menü mit Export, Import und Dokumentation](../img/de/menu.png)

**Speichern:** Änderungen werden erst aktiv, wenn du **Speichern** wählst. Der Button erscheint unten rechts, sobald etwas geändert ist. Das Symbol daneben verwirft die Änderungen. Ist ein Wert nicht erlaubt, kannst du nicht speichern und die Seite springt zum Feld. Ein Hinweis wie „Empfohlenes Maximum“ ist nur eine Warnung.

Beim Speichern startet die Steuerung neu. Der Zustand der Geräte bleibt erhalten.

### Übersicht

Die Karte ganz oben ist eine Zusammenfassung:

| Teil | Bedeutung |
|---|---|
| Großer Text | Wie viele Geräte offen, geschlossen, im Sonnenschutz, nicht verfügbar oder deaktiviert sind |
| **Als Nächstes** | Die nächsten Fahrten von heute, höchstens zwei Uhrzeiten. Sind alle erledigt: „Für heute sind alle geplanten Fahrten erledigt“ |
| Tageslinie | Der Verlauf des heutigen Tages mit Sonnenaufgang, Sonnenuntergang und der aktuellen Uhrzeit. Gelb ist das Tageslicht, der Kreis ist die aktuelle Uhrzeit. Ein Pfeil nach oben ist eine Fahrt zum Öffnen, ein Pfeil nach unten eine zum Schließen. Zeigst du mit der Maus auf einen Teil der Linie, erscheint seine Beschreibung. Wähle die Linie aus, um den ganzen Tagesablauf als Liste und die übrigen Werte der Sonne zu sehen: goldene Stunde, Sonnenhöhe und Azimut |
| **Öffnen**, **Schließen**, **Sonnenschutz**, **Automatik** | Aktionen für alle Geräte |
| **Urlaub**, **Schulferien**, **Weihnachtszeit** | Schalter für die Art des Tages, siehe [Feiertage und Urlaub](#feiertage-schulferien-und-urlaub) und [Weihnachten](#weihnachten-1) |
| **Pause** | Hält die Automatik aller Geräte an, siehe [Pause](#pause) |
| Rote Hinweise | Alarme, die gerade aktiv sind |
| Hinweis zur Pause | Zum Beispiel „Automatik pausiert“ oder welche Geräte pausiert sind |

Die Linie und **Als Nächstes** zeigen nur Fahrten mit fester Uhrzeit: Bereiche, Sonnenaufgang, Sonnenuntergang und goldene Stunde. Fahrten nach Helligkeitssensor stehen dort nur, wenn [**Spätestens öffnen**](#helligkeitssensor) eingestellt ist. Fahrten nach Sonnenhöhe, der Sonnenschutz, das späte Schließen und der zweite Schritt der Zwischenposition fehlen dort. Ein offenes Fenster, ein Alarm oder die Einstellung **Nur öffnen, wenn die letzte Bewegung so lange her ist** kann eine angezeigte Fahrt noch verhindern.

Darunter gibt es eine Karte für jeden Bereich, zu dem mindestens ein Gerät gehört:

- Unter dem Namen stehen die Öffnungs- und Schließzeit von heute. Bei einem [Bereich ohne Fahrzeiten](#bereich-ohne-fahrzeiten) steht dort **Nur Sonnenschutz** und der Button für die Automatik fehlt
- Der erste Button schaltet die Automatik des Bereichs ein und aus. Mit den Pfeilen und der Sonne öffnest du die Geräte, fährst sie in den Sonnenschutz und schließt sie
- Wähle den Namen des Bereichs aus, um die Zeiten und eine Erklärung zu sehen. „Geräte: 1 von 3“ bedeutet zum Beispiel, dass die Automatik nur eines von drei Geräten schaltet, siehe [Bereich oder Bereich (Automatik)](#bereich-oder-bereich-automatik)
- **Weitere Geräte** enthält die Geräte, die zu keinem Bereich gehören. Bereiche ohne Geräte zeigt die Übersicht nicht an, du findest sie auf der Seite **Bereiche**

![Dialog des Wohnbereichs mit den Zeiten von heute und dem Schalter für die Automatik](../img/de/area-dialog.png)

Jedes Gerät hat eine eigene Zeile mit einem kleinen Bild des Fensters, seinem Zustand und einem Schieberegler. Geräte ohne Position haben stattdessen zwei Buttons. Während ein Gerät fährt, erscheint ein Button zum Stoppen, wenn das Gerät das unterstützt. Fahren und Stoppen zählen hier als [manuelle Fahrt](#manueller-modus). Eine kleine durchgestrichene Uhr neben dem Namen bedeutet, dass eine Automatik dieses Geräts ausgeschaltet ist. Weitere Zeichen zeigen **Pausiert**, „Jemand schläft“ und „Das Schließen ist gesperrt“.

Wähle den Namen eines Geräts aus, um seine Details zu sehen. Dort schaltest du automatisches Öffnen, Schließen, den Sonnenschutz und die **Pause** ein und aus. Bei Jalousien und Markisen mit Neigung gibt es dort auch einen Schieberegler dafür:

![Dialog eines Rollladens mit den Schaltern für automatisches Öffnen, Schließen und Sonnenschutz](../img/de/shutter-dialog.png)

### Geräte

![Liste der Geräte mit der Art der Steuerung für Öffnen und Schließen](../img/de/shutters.png)

- **Gerät hinzufügen** richtet einen neuen Rollladen, eine Jalousie oder eine Markise ein, mit dem [Assistenten](#assistent-für-neue-geräte) oder manuell
- Wähle den Namen eines Geräts, um seine Einstellungen zu öffnen
- Mit dem Schalter in der Spalte **Aktiv** nimmst du ein Gerät ganz aus der Steuerung
- Über das Drei-Punkte-Menü einer Zeile kopierst, verschiebst oder löschst du das Gerät. Eine Kopie übernimmt alle Einstellungen, du musst nur Entität und Name ändern
- In der Reihenfolge der Liste fahren die Geräte. Ziehe eine Zeile am Griff, um sie zu ändern

### Assistent für neue Geräte

Nach **Gerät hinzufügen** wählst du, wie du das Gerät einrichten möchtest:

- **Mit dem Assistenten** führt dich Schritt für Schritt durch alle Einstellungen
- **Manuell anlegen** öffnet sofort alle [Einstellungen eines Geräts](#einstellungen-eines-geräts)

![Assistent mit der Frage, wann der Rollladen öffnen soll](../img/de/wizard-open.png)

| Schritt | Das legst du fest |
|---|---|
| **Gerät** | Welche Entität gesteuert wird und wie das Gerät heißt. Geräte, die noch nicht eingerichtet sind, werden direkt vorgeschlagen. Bei einer [Markise](#markisen) wechselt der Gerätetyp von selbst, sonst wählst du ihn hier, zum Beispiel **Jalousie** |
| **Öffnen** und **Schließen** | Einen Bereich, den Sonnenstand, einen Helligkeitssensor, nur manuell oder gar nicht, dazu die Position |
| **Fensterkontakt** | Ob es einen Kontakt gibt. **Fenster** und **Tür** stellen ein passendes Verhalten ein, das du ändern kannst |
| **Sonnenschutz** | Wann das Gerät vor der Sonne schützt. Die Richtung des Fensters oder der Markise wählst du auf einem Kompass. Es erscheinen nur die Sensoren, die nötig sind |
| **Weitere Einstellungen** | Spätes Schließen, Sommer, Zwischenposition und Weihnachten |
| **Alarme** | Auf welche Alarme das Gerät reagiert |
| **Zusammenfassung** | Alle Angaben auf einen Blick. Wähle eine Zeile, um sie zu ändern |

![Auswahl der Himmelsrichtung auf dem Kompass](../img/de/wizard-sun.png)

Gut zu wissen:

- Erst **Speichern** in der Zusammenfassung legt das Gerät an. Andere noch nicht gespeicherte Änderungen werden dabei mitgespeichert. Brichst du vorher ab, bleibt alles, wie es war
- Ohne deine Auswahl bleibt der Sonnenschutz aus. Beim manuellen Anlegen ist er wie bisher auf **Innen- und Außentemperatur/Helligkeit und Himmelsrichtung** voreingestellt
- **Tür** stellt ein: Der Rollladen öffnet mit der Tür, die Automatik darf bei offener Tür nur öffnen, und nach dem Schließen der Tür wartet er 30 Sekunden
- Auf dem Kompass endet der markierte Bereich im Norden: Der Sonnenschutz rechnet mit Werten von 0° bis 360° und nicht darüber hinaus
- Die Positionen passen sich an: Änderst du **Position geöffnet** oder **Position geschlossen**, folgen alle anderen Positionen, solange du sie nicht selbst geändert hast. So stimmen sie auch bei Geräten, die andersherum arbeiten
- Bei einer Markise passen sich die Fragen an: „Öffnen“ und „Schließen“ fahren sie ein, der Sonnenschutz fährt sie aus. Die Neigung findest du bei **Weitere Einstellungen**. Arbeitet das Gerät andersherum, ändere nur die eingefahrene Position, die übrigen folgen
- Bei einer [Jalousie](#jalousien), deren Lamellen sich verstellen lassen, schlägt der Assistent für den Sonnenschutz die geschlossene Position mit halb offenen Lamellen vor
- Wählst du einen Helligkeitssensor mit der Einheit Lux, schlägt der Assistent 20000 Lux als Schwellwert für den Sonnenschutz vor

## Einstellungen eines Geräts

Die Einstellungen eines Geräts haben drei Tabs: **Allgemein**, **Sonnenschutz** und **Weitere Einstellungen**.

### Tab Allgemein

![Einstellungen des Rollladens Küche, Tab Allgemein](../img/de/shutter-general.png)

**Gerät**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität des Rollladens** | – | Die `cover`-, `number`- oder `input_number`-Entität, die den Rollladen fährt |
| **Name** | Name der Entität, dazu ihr Bereich in Home Assistant, falls er noch nicht darin steht | Muss eindeutig sein. Aus ihm entstehen die Namen der Entitäten. Änderst du später den Namen oder die Entität, bleiben das Gerät in Home Assistant, seine Entitäts-IDs, der Verlauf und die Schalterstellungen erhalten |
| **Gerätetyp** | Rollladen | **Rollladen**, **Jalousie** (siehe [Jalousien](#jalousien)) oder **Markise** (siehe [Markisen](#markisen)). Zwischen Rollladen und Jalousie bleiben alle Einstellungen, mit der Markise ändern sich die Positionen |
| **Aktiv** | an | Aus: Das Gerät wird gar nicht gesteuert, auch nicht bei Alarmen |

**Automatik**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Öffnen nach** | Sonnenaufgang | Was den Rollladen öffnet, siehe [Arten der Steuerung](#arten-der-steuerung) |
| **Schließen nach** | Sonnenuntergang | Was den Rollladen schließt |
| **Bereich** | Ohne Bereich | Nur wenn **Öffnen nach** oder **Schließen nach** kein Bereich ist: ordnet das Gerät einem Bereich zu, siehe [Gerät einem Bereich zuordnen](#gerät-einem-bereich-zuordnen) |
| **Helligkeit zum Öffnen** | globaler Wert | Nur bei der Art **Helligkeitssensor**. Leer: Es gilt der Wert der Seite Einstellungen |
| **Helligkeit zum Schließen** | globaler Wert | Nur bei der Art **Helligkeitssensor**. Leer: Es gilt der Wert der Seite Einstellungen |
| **Position geöffnet** | 100 % | Position des offenen Rollladens |
| **Position geschlossen** | 0 % | Position des geschlossenen Rollladens |
| **Sonnenhöhe (Elevation)** | 8° | Gilt nur, wenn **Schließen nach** auf **Sonnenhöhe (Elevation)** steht: Höhe der Sonne, bei der der Rollladen am Nachmittag schließt |

Arbeitet dein Gerät andersherum (0 = offen, 100 = geschlossen), vertausche die beiden Positionen: geöffnet 0, geschlossen 100. Auch alle anderen Positionen sind dann Werte des Geräts.

Bei einer [Jalousie](#jalousien) folgt hier die Karte **Lamellen**.

**Fensterkontakt** – siehe auch [Fenster und Türen](#fenster-und-türen)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität des Fensterkontakts** | – | Kontakt oder Griffsensor des Fensters oder der Tür. Leer: Fenster werden nicht beachtet |
| **Zustand bei geschlossenem Fenster** | geschlossen, falls eindeutig | Pflichtfeld. Nur mit einem Kontakt sichtbar. Siehe [Kontakt einrichten](#kontakt-einrichten) |
| **Zustand bei gekipptem Fenster** | Nicht verwendet | Nur sichtbar, wenn der Kontakt mehr als zwei Zustände haben kann und kein zweiter Kontakt gewählt ist |
| **Zweiter Kontakt für „gekippt“** | – | Nur nötig, wenn ein eigener Kontakt das gekippte Fenster meldet, siehe [Zweiter Kontakt](#zweiter-kontakt-für-gekippt) |
| **Zustand bei gekipptem Fenster** (zum zweiten Kontakt) | an, falls passend | Pflichtfeld, nur mit dem zweiten Kontakt sichtbar: der Zustand, der „gekippt“ bedeutet |
| **Rollladen bei Änderung am Fenster bewegen**, bei Markisen **Markise bei Änderung am Fenster bewegen** | Aus | Ob sich der Rollladen bewegt, wenn das Fenster geöffnet oder geschlossen wird |
| **Automatik auch bei offenem Fenster oder offener Tür (Aussperrschutz)** | Aus | Was die Automatik bei offenem Fenster darf: nichts (**Aus**), nur öffnen, nur schließen oder beides |
| **Entität, die das Schließen sperrt** | – | Zum Beispiel eine Garagentür oder ein Türschloss. Solange sie an ist (Schloss: nicht verriegelt), schließt die Automatik nicht, siehe [Schließen sperren](#schließen-sperren) |
| **Position bei offenem Fenster** | 100 % | Position für das offene Fenster |
| **Position bei gekipptem Fenster** | 50 % | Position für das gekippte Fenster. Nur sichtbar, wenn ein Zustand für das gekippte Fenster gewählt ist |
| **Diese Positionen auch verwenden, wenn eine Automatik bei offenem oder gekipptem Fenster schließt** | aus | Lüftungsposition am Abend, siehe [Lüften](#lüften) |

### Tab Sonnenschutz

![Einstellungen des Rollladens Wohnzimmer, Tab Sonnenschutz](../img/de/shutter-sun.png)

Wie die Werte zusammenwirken, zeigt ein Beispiel im Kapitel [Sonnenschutz](#sonnenschutz).

Die Schwellwerte werden mit der reinen Zahl des Sensors verglichen. Das Feld zeigt die Einheit des ausgewählten Sensors. Wählst du einen Sensor mit einer anderen Einheit aus, passe den Wert an. Bei neuen Rollläden sind die Temperaturen schon umgerechnet, wenn Home Assistant °F verwendet.

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Sonnenschutz abhängig von** | Innen- und Außentemperatur/Helligkeit und Himmelsrichtung (mit dem Assistenten: Aus) | Welche Bedingungen erfüllt sein müssen, siehe [Arten des Sonnenschutzes](#arten-des-sonnenschutzes) |
| **Position im Sonnenschutz** | 30 % | Position während des Sonnenschutzes |
| **Himmelsrichtung des Fensters** | 120° | Richtung, in die das Fenster zeigt: 90 = Osten, 180 = Süden, 270 = Westen |
| **Bereich um die Himmelsrichtung (+/-)** | 50° | Der Sonnenschutz ist möglich, solange die Sonne zu beiden Seiten in diesem Bereich steht |
| **Schwellwert Außentemperatur** | 23 °C | Draußen muss es wärmer sein. Der Wert hat die Einheit des ausgewählten Sensors, zum Beispiel °F |
| **Hysterese Außentemperatur** | 5 % | Um so viel liegt der Endwert unter dem Schwellwert |
| **Entität des Außentemperatursensors** | – | Nötig für alle Arten mit Außentemperatur |
| **Schwellwert Helligkeit** | 15 lux | Es muss heller sein. Der Standardwert ist sehr niedrig. Trage einen Wert ein, der zu deinem Sensor passt, zum Beispiel 20000 Lux. Der Wert hat die Einheit des Sensors |
| **Hysterese Helligkeit** | 5 % | Um so viel liegt der Endwert unter dem Schwellwert. Bei wechselnder Bewölkung sind 20 bis 40 % sinnvoll |
| **Entität des Helligkeitssensors** | – | Leer: Die Helligkeit wird nicht beachtet |
| **Schwellwert Innentemperatur** | 23 °C | Drinnen muss es wärmer sein. Der Wert hat die Einheit des ausgewählten Sensors |
| **Hysterese Innentemperatur** | 5 % | Um so viel liegt der Endwert unter dem Schwellwert |
| **Entität des Innentemperatursensors** | – | Nötig für alle Arten mit Innentemperatur |

Im Tab **Sonnenschutz** findest du außerdem die beiden Sonnenhöhen und die Karte **Weitere Bedingungen**:

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Niedrigste Sonnenhöhe** | leer (**Sonnenschutz beenden bei Sonnenhöhe**) | Eigener Wert dieses Geräts. Steht die Sonne tiefer, beginnt der Sonnenschutz nicht. Abends endet er dann |
| **Höchste Sonnenhöhe** | leer (keine Grenze) | Steht die Sonne höher, ist kein Sonnenschutz nötig, zum Beispiel weil ein Balkon Schatten wirft. Muss höher sein als die niedrigste |
| **Entität für eine zusätzliche Bedingung** | – | Der Sonnenschutz beginnt nur, wenn sie an ist, zum Beispiel „jemand ist zu Hause“ oder „Hochsommer“ |
| **Wartezeit vor dem Beginn** | 0 min | So lange müssen alle Bedingungen ohne Unterbrechung erfüllt sein |

Wie sie wirken, steht unter [Zusätzliche Bedingungen](#zusätzliche-bedingungen).

### Tab Weitere Einstellungen

![Einstellungen des Rollladens Wohnzimmer, Tab Weitere Einstellungen](../img/de/shutter-more.png)

**Verhalten**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Rollladen spät schließen** | an | Der Rollladen nimmt am [späten Schließen](#spätes-schließen) teil, wenn es auf der Seite Einstellungen eingeschaltet ist |
| **Im Sommer nicht schließen** | aus | Kein automatisches Schließen während des Sommers |
| **Position nach dem Schließen des Fensters anfahren** | an | Eine Fahrt, die wegen eines offenen Fensters nicht möglich war, wird nach dem Schließen des Fensters nachgeholt, siehe [Fenster und Türen](#fenster-und-türen) |
| **Beim automatischen Schließen nie höher fahren** | aus | Steht das Gerät schon tiefer als die Position zum Schließen, bleibt es stehen. Nicht bei Markisen |

Mit **nie höher fahren** ändert sich trotzdem der Modus: Alles, was danach kommt (zum Beispiel das Ende des Frosts oder eines Alarms), arbeitet, als wäre das Gerät geschlossen worden. Höher fahren dürfen weiterhin die Position bei Frost, die Lüftungsposition und Alarme. Bei einer Jalousie werden die Lamellen trotzdem verstellt. Das funktioniert auch bei Geräten, die andersherum arbeiten.

**Weihnachten** – siehe [Weihnachten](#weihnachten-1)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Zur Weihnachtszeit eine eigene Position verwenden** | an | In der Weihnachtszeit schließt die Automatik bis zur folgenden Position |
| **Position zur Weihnachtszeit** | 0 % | Zum Beispiel 20 %, damit die Dekoration am Fenster sichtbar bleibt |

**Sonnenschutz**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Rollladen im Sonnenschutz halten**, bei Markisen **Markise bis zum Schließen ausgefahren lassen** | an, bei Markisen aus | An: Der Sonnenschutz endet **nicht** von selbst. Der Rollladen bleibt in dieser Position, bis er am Abend schließt. Aus: Er öffnet wieder, wenn die Bedingungen nicht mehr erfüllt sind |
| **Hitzeschutz (Rollladen bei Hitze ganz schließen)** | aus | Schließt bei großer Hitze ganz, statt in die Position für den Sonnenschutz zu fahren |
| **Sonnenschutz erst beenden, wenn es so lange dunkler ist** | 0 min | Wartezeit, bevor der Sonnenschutz wegen Wolken endet. Gilt nur für den Helligkeitssensor |
| **Außentemperatur, ab der der Hitzeschutz aktiv wird** | 30 °C | Nur mit Hitzeschutz sichtbar. In der Einheit des Außensensors |

**Weitere Einstellungen**

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Bei Änderung am Fenster auch bei ausgeschalteter Automatik fahren** | aus | Gilt für das Öffnen und das Schließen des Fensters: Der Rollladen fährt dann auch, wenn seine Schalter für automatisches Öffnen oder Schließen aus sind |
| **Erst in Zwischenposition fahren und später ganz schließen** | aus | Schließt in zwei Schritten, siehe [Zwischenposition](#zwischenposition) |
| **Position in der Zwischenposition** | 50 % | Position des ersten Schritts |
| **Verzögerung beim Öffnen des Fensters** | 0 s | Wartezeit, bevor der Rollladen auf das geöffnete Fenster reagiert |
| **Verzögerung beim Schließen des Fensters** | 0 s | Wartezeit, bevor der Rollladen auf das geschlossene Fenster reagiert |

| **Erlaubte Abweichung der Position** | 2 %, bei Jalousien 3 % | Hält das Gerät nach einer Fahrt von ShutterControl etwas neben der gewünschten Position, zählt das als angekommen und nicht als Bedienung von Hand. 0: aus. Nicht bei Markisen |

Die Abweichung gilt nur für das Ende einer Fahrt, die ShutterControl gestartet hat, nie für eine Bedienung von Hand. Eine angeforderte Endposition (0 oder 100 %), die zum Beispiel als 2 % gemeldet wird, gilt als erreicht. Bewegungen innerhalb der Abweichung werden deshalb nicht als manuell erkannt. Die Abweichung wirkt zusammen mit **Aktuelle Positionen runden**.

**Manueller Modus** – siehe [Manueller Modus](#manueller-modus)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Im manuellen Modus nicht automatisch öffnen** | aus | Die Automatik öffnet ein von Hand bedientes Gerät nicht. Bei Markisen heißt „öffnen“ einfahren; Alarme fahren sie trotzdem ein |
| **Im manuellen Modus nicht automatisch schließen** | aus | Die Automatik schließt es nicht. Das späte Schließen und Alarme gelten trotzdem |
| **Manuellen Modus beenden nach** | 0 min | So lange nach der letzten Bewegung von Hand endet der manuelle Modus. 0: aus |

**Pause und Schlaf** – siehe [Pause, Schlaf und Neustart](#pause-schlaf-und-neustart). Bei Markisen heißt die Karte **Pause** und es gibt kein Feld für den Schlaf.

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für die Pause** | – | Solange sie an ist, bewegt die Automatik dieses Gerät nicht. Alarme und die Bedienung von Hand funktionieren weiter |
| **Entität für „Jemand schläft“** | – | Solange sie an ist, öffnet die Automatik nicht |

**Alarme** – standardmäßig alle aus. Schalte die Alarme ein, auf die dieser Rollladen reagieren soll, siehe [Alarme](#alarme-1).

| Einstellung | Bedeutung |
|---|---|
| **Windalarm 1** | Reagiert auf den ersten Windalarm |
| **Windalarm 2** | Reagiert auf den zweiten Windalarm, zum Beispiel mit einem anderen Grenzwert für Markisen |
| **Regenalarm** | Reagiert auf den Regenalarm |
| **Frostalarm** | Schließt bei Frost nicht ganz |
| **Feueralarm** | Öffnet bei Feueralarm |

## Bereiche

Ein Bereich ist eine Gruppe von Geräten mit gemeinsamen Zeiten oder [ohne Fahrzeiten](#bereich-ohne-fahrzeiten). Wohnbereich, Schlafbereich und Kinderbereich sind fest eingebaut. Ein Gerät gehört zu einem Bereich, wenn du den Bereich bei **Öffnen nach** oder **Schließen nach** auswählst oder es ihm [zuordnest](#gerät-einem-bereich-zuordnen). Es kann für das Öffnen einen anderen Bereich verwenden als für das Schließen.

![Seite Bereiche mit den Einstellungen des Wohnbereichs](../img/de/areas.png)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Name** | – | Eingebaute Bereiche: leer = Standardname. Höchstens 50 Zeichen |
| **Symbol** | – | Steht auf den Seiten **Übersicht** und **Bereiche** neben dem Bereich. Durchsuche alle Symbole von Home Assistant, zum Beispiel „sofa“ oder „desk“ (auf Englisch), oder gib den Namen eines Symbols aus einem anderen Symbolpaket ein. Das Kreuz stellt das Standardsymbol wieder her |
| **Art der Automatik** | Sonnenauf- und -untergang | **Feste Uhrzeiten**, **Sonnenauf- und -untergang**, **Goldene Stunde** oder **Nur Sonnenschutz (keine Fahrzeiten)**, siehe [Bereich ohne Fahrzeiten](#bereich-ohne-fahrzeiten) |
| **Frühestens öffnen** | siehe unten | Nicht bei **Feste Uhrzeiten**. Geht die Sonne früher auf, wartet der Bereich bis zu dieser Uhrzeit |
| **Spätestens öffnen** | siehe unten | Spätestens um diese Uhrzeit öffnet der Bereich. Bei **Feste Uhrzeiten** heißt das Feld **Öffnen** und ist die Uhrzeit zum Öffnen |
| **Frühestens schließen** | leer | Nicht bei **Feste Uhrzeiten**. Geht die Sonne früher unter, schließt der Bereich trotzdem erst zu dieser Uhrzeit. Leer: keine Grenze |
| **Spätestens schließen** | siehe unten | Spätestens um diese Uhrzeit schließt der Bereich. Bei **Feste Uhrzeiten** heißt das Feld **Schließen** und ist die Uhrzeit zum Schließen |
| **Pause zwischen den einzelnen Geräten** | 10 s | Zeit zwischen zwei Geräten. 0: praktisch alle gleichzeitig |
| **Schulferien berücksichtigen** | Kinderbereich an, sonst aus | Die Zeiten des Wochenendes gelten auch in den Schulferien |
| **Entität, die die Automatik ein- und ausschaltet (z. B. Anwesenheit)** | – | Eine Entität mit an / aus, keine Person. Schaltet die Automatik des Bereichs, wenn sich die Entität ändert, siehe [Bereich oder Bereich (Automatik)](#bereich-oder-bereich-automatik) |

Für die Zeiten gibt es eine Spalte **Arbeitswoche** und eine Spalte **Wochenende**. Welche an welchem Tag gilt, steht unter [Feiertage und Urlaub](#feiertage-schulferien-und-urlaub).

| Zeiten im Auslieferungszustand | Arbeitswoche | Wochenende |
|---|---|---|
| Wohnbereich | öffnet 05:00–06:00, schließt 22:00 | öffnet 05:00–06:00, schließt 22:00 |
| Schlafbereich, Kinderbereich, eigene Bereiche | öffnet 06:00–06:30, schließt 20:00 | öffnet 06:00–06:30, schließt 21:00 |

**Beispiel:** **Frühestens öffnen** steht auf 06:30, **Spätestens öffnen** auf 07:30 und die **Verzögerung beim Öffnen** auf 30 Minuten.

| Sonnenaufgang | Sonnenaufgang + 30 min | Der Bereich öffnet um |
|---|---|---|
| 05:10 | 05:40 | 06:30 |
| 06:20 | 06:50 | 06:50 |
| 08:00 | 08:30 | 07:30 |

**Frühestens schließen** darf nicht nach **Spätestens schließen** liegen. Kommt die früheste Uhrzeit trotzdem später, zum Beispiel durch Änderungen von außen, gilt **Spätestens schließen**. Die Übersicht und die Sensoren der Runterfahrzeit zeigen die Uhrzeit, die dann wirklich gilt.

### Eigene Bereiche

- **Bereich hinzufügen** legt einen eigenen Bereich an, zum Beispiel „Büro“. Es sind bis zu 20 möglich. Ein eigener Bereich hat dieselben Funktionen, Buttons und Entitäten wie ein eingebauter. Wie jeder Bereich erscheint er in der Übersicht, sobald ein Gerät ihn verwendet
- Über das Drei-Punkte-Menü eines eigenen Bereichs verschiebst oder löschst du ihn
- Verwenden Geräte den Bereich, den du löschst, wählst du aus, zu welchem Bereich sie danach gehören
- Eingebaute Bereiche kannst du umbenennen und ihnen ein eigenes Symbol geben, aber nicht löschen
- Benennst du einen Bereich um, bleiben die IDs seiner Entitäten gleich. Löschst du ihn, werden seine Entitäten entfernt

Fahren mehrere Bereiche zur gleichen Zeit, fahren sie nacheinander: Wohnbereich, Schlafbereich, Kinderbereich, dann die eigenen Bereiche in ihrer Reihenfolge. Innerhalb eines Bereichs fahren die Geräte mit dem Zusatz **(Automatik)** zuletzt.

### Gerät einem Bereich zuordnen

Ein Gerät kann auch dann zu einem Bereich gehören, wenn es nicht nach dessen Zeiten fährt, zum Beispiel nach **Helligkeitssensor**, **Sonnenhöhe (Elevation)**, **Sonnenaufgang** oder bei **Aus**. Wähle dafür in den Einstellungen des Geräts unter **Automatik** den **Bereich**.

- Das Gerät steht in der Übersicht unter diesem Bereich
- Die Buttons des Bereichs fahren es mit. Ausnahme: Eine Richtung mit **Nur manuell** wird nicht gefahren
- Wann es öffnet und schließt, ändert sich nicht. Auch der Schalter **Automatik** des Bereichs wirkt nicht auf diese Fahrten
- Fährt nur eine Richtung nach einem Bereich, gilt die Zuordnung für die andere. Die Übersicht zeigt das Gerät in dem Bereich, der es öffnet
- Fährt kein Gerät nach den Zeiten des Bereichs, zeigt die Übersicht dort keine Zeiten und keinen Button für die Automatik

### Bereich ohne Fahrzeiten

Mit der Art **Nur Sonnenschutz (keine Fahrzeiten)** ist ein Bereich nur eine Gruppe. Seine Geräte öffnen und schließen nicht nach Zeit. Sonnenschutz, die Buttons des Bereichs, Fenster und Alarme funktionieren wie immer. Die Einstellungen zu den Zeiten sind ausgeblendet, gespeicherte Zeiten bleiben erhalten. Nur beim Wohnbereich bleibt die **Pause zwischen den einzelnen Geräten** sichtbar, weil sie auch für die Buttons aller Bereiche und das späte Schließen gilt.

**Beispiel:** Eine Markise auf der Terrasse soll nur den Sonnenschutz übernehmen. Lege den eigenen Bereich „Terrasse“ an und stelle **Art der Automatik** auf **Nur Sonnenschutz (keine Fahrzeiten)**. Wähle in den Einstellungen der Markise bei **Öffnen nach** (Einfahren) und **Schließen nach** (Ausfahren) „Terrasse“ und stelle den [Sonnenschutz](#sonnenschutz) ein.

### Bereich oder Bereich (Automatik)

Jeder Bereich steht zweimal in der Liste der Steuerungsarten:

| Auswahl | Verhalten |
|---|---|
| **Wohnbereich** | Der Rollladen folgt immer den Zeiten des Bereichs |
| **Wohnbereich (Automatik)** | Der Rollladen folgt den Zeiten nur, solange der Schalter **Automatik** des Bereichs an ist. **Am Anfang ist der Schalter aus** |

Das passt zum Beispiel für Rollläden, die nur fahren sollen, wenn du nicht da bist. Wähle eine Entität bei **Entität, die die Automatik ein- und ausschaltet (z. B. Anwesenheit)**, dann folgt der Schalter dieser Entität. Das passiert bei jeder Änderung der Entität. Wählst du eine Entität neu aus, wird ihr aktueller Zustand noch nicht übernommen. Du kannst den Schalter weiterhin von Hand bedienen, bis sich die Entität das nächste Mal ändert.

## Einstellungen

![Seite Einstellungen mit allen Karten](../img/de/settings.png)

### Sonnenauf- und -untergang

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Verzögerung beim Öffnen** | 30 min | Wird zu Sonnenaufgang oder Ende der goldenen Stunde addiert. Negative Werte: früher. Gilt auch für Bereiche |
| **Verzögerung beim Schließen** | 30 min | Wird zu Sonnenuntergang oder goldener Stunde addiert. Negative Werte: früher. Gilt auch für Bereiche |
| **Pause zwischen den einzelnen Geräten** | 10 s | Zeit zwischen zwei Geräten bei allen Fahrten ohne Bereich: Sonnenaufgang, Sonnenuntergang, goldene Stunde, Sonnenhöhe, Helligkeitssensor, Sonnenschutz und Alarme |
| **Sonnenschutz beenden bei Sonnenhöhe** | 10° | Unter dieser Sonnenhöhe endet der Sonnenschutz. Er beginnt darunter auch nicht, auch nicht am Morgen |

### Helligkeitssensor

Für Rollläden mit der Steuerungsart **Helligkeitssensor**. Den Helligkeitssensor für den Sonnenschutz wählst du beim Rollladen aus.

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Helligkeit zum Schließen** | 400 lux | Schließt bei diesem Wert oder darunter. In der Einheit des Sensors |
| **Helligkeit zum Öffnen** | 500 lux | Öffnet über diesem Wert. In der Einheit des Sensors |
| **Frühestens öffnen** | 05:00 | Vorher wird nicht geöffnet |
| **Spätestens öffnen** | leer | Ist es bis dahin nicht hell genug geworden, öffnen die Geräte, die noch in der Nachtposition stehen, trotzdem. Alle üblichen Prüfungen (Fenster, Pause, Schlaf, Alarme) gelten. Muss nach **Frühestens öffnen** liegen. Leer: Sie warten auf das Licht |
| **Frühestens schließen** | 16:00 | Vorher wird nicht geschlossen. Danach wird nicht mehr geöffnet |
| **Entität des Helligkeitssensors** | – | Jede Entität mit einer Zahl als Zustand. Ohne Auswahl fahren Rollläden mit dieser Art nicht |

Der Button **Für alle Geräte übernehmen** schreibt beide Helligkeitswerte in alle Geräte. Eigene Werte der Geräte werden überschrieben.

### Urlaub und Feiertage

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Gesetzliche Feiertage berücksichtigen** | an | An Feiertagen gelten die Zeiten des Wochenendes |
| **Entität für gesetzliche Feiertage (heute)** | – | Kalender, Arbeitstag-Sensor oder eine andere Entität mit an / aus |
| **Entität für gesetzliche Feiertage (morgen, optional)** | – | Nur nötig, wenn der morgige Tag nicht automatisch ermittelt werden kann. Ein Kalender und die Integration Arbeitstag (Workday) brauchen sie nicht |
| **Die Entität ist ein Arbeitstag-Sensor (an = Arbeitstag)** | aus | Einschalten für den Sensor der Integration Arbeitstag (Workday) |
| **Entität für Urlaub** | – | Schaltet den Urlaub ein und aus, zum Beispiel ein `input_boolean` |

### Schulferien

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für Schulferien verwenden (z. B. einen Kalender)** | aus | An: Die Schulferien kommen aus einem Kalender oder einer anderen Entität. Aus: Es gilt der Schalter **Schulferien** |
| **Entität für Schulferien (heute)** | – | Nur wenn eingeschaltet: Kalender oder Entität mit an / aus |
| **Entität für Schulferien (morgen, optional)** | – | Nur wenn eingeschaltet: bei einem Kalender nicht nötig |
| **Entität für Schulferien** | – | Nur wenn ausgeschaltet: Diese Entität stellt den Schalter **Schulferien** |

### Sonderzeiten

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Bestimmte Geräte später schließen (beim jeweiligen Gerät aktivieren)** | aus | Schaltet das [späte Schließen](#spätes-schließen) ein |
| **Uhrzeit für das späte Schließen** | 22:15 | Zeitpunkt des späten Schließens |
| **Uhrzeit, zu der Rollläden aus der Zwischenposition ganz schließen** | 22:00 | Siehe [Zwischenposition](#zwischenposition) |
| **Nur öffnen, wenn die letzte Bewegung so lange her ist** | 0 min | Ein Bereich öffnet einen Rollladen nicht, wenn er innerhalb dieser Zeit bewegt wurde. Beispiel: Bei 60 Minuten öffnet ein Rollladen, den du um 06:30 Uhr wieder geschlossen hast, um 07:00 Uhr nicht. Das Öffnen fällt aus und wird nicht nachgeholt. Gilt nur für Bereiche |
| **Samstag zählt zur Arbeitswoche** | aus | Siehe [Feiertage und Urlaub](#feiertage-schulferien-und-urlaub) |

### Sommer

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Beginn des Sommers** | 01.03. | Erster Tag des Zeitraums für **Im Sommer nicht schließen** |
| **Ende des Sommers** | 30.09. | Letzter Tag des Zeitraums |

Beide Angaben haben das Format Tag.Monat. mit einem Punkt am Ende. Der Zeitraum darf über den Jahreswechsel gehen.

### Weihnachten

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Beginn der Weihnachtszeit** | 01.12. | An diesem Tag geht der Schalter **Weihnachtszeit** an |
| **Ende der Weihnachtszeit** | 06.01. | Nach diesem Tag geht der Schalter aus |

### Alarme

Die Entität schaltet den Alarm ein und aus. Sie muss an oder aus melden, siehe [Welche Entitäten du auswählen kannst](#welche-entitäten-du-auswählen-kannst). Die Position gilt für alle Rollläden, die auf diesen Alarm reagieren. Markisen haben eine eigene **Position bei einem Alarm**, siehe [Markisen](#markisen).

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für Windalarm 1** | – | Entität mit an / aus |
| **Position bei Windalarm 1** | 100 % | Position während des Alarms |
| **Entität für Windalarm 2** | – | Entität mit an / aus |
| **Position bei Windalarm 2** | 100 % | Position während des Alarms |
| **Entität für Regenalarm** | – | Entität mit an / aus |
| **Position bei Regenalarm** | 100 % | Position während des Alarms |
| **Entität für Frostalarm** | – | Entität mit an / aus |
| **Position bei Frostalarm** | 80 % | Position statt ganz geschlossen |
| **Entität für Feueralarm** | – | Entität mit an / aus |
| **Position bei Feueralarm** | 100 % | Position während des Alarms |

### Pause und Neustart

Siehe [Pause, Schlaf und Neustart](#pause-schlaf-und-neustart).

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für die Pause** | – | Solange sie an ist, bewegt die Automatik kein Gerät. Alarme und die Bedienung von Hand funktionieren weiter |
| **Verpasste Fahrten nach der Pause nachholen** | aus | Aus: Nach der Pause bleiben die Geräte stehen, bis die nächste Fahrt ansteht. Nur der Sonnenschutz arbeitet sofort weiter |
| **Verpasste Fahrten nach einem Neustart nachholen** | aus | Siehe [Nach einem Neustart](#nach-einem-neustart) |

### Weitere Einstellungen

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Position nach einer Fahrt prüfen** | aus | Wartet nach einer Bewegung, bevor die Position bewertet wird. Für Geräte, die ihre Position spät melden |
| **Wartezeit bis zur Prüfung** | 60 s | Muss länger sein als eine ganze Fahrt des langsamsten Geräts. Nur sichtbar, wenn die Prüfung an ist. Das [Lüften](#lüften) verwendet diese Zeit immer |
| **Manuellen Modus bei bekannten Positionen nicht auslösen** | aus | Fährst du einen Rollladen genau auf seine Position für geöffnet, geschlossen oder Sonnenschutz, bleibt er im Automatikmodus |
| **Aktuelle Positionen runden** | Aus | Rundet die gemeldete Position auf 5 oder 10. Hilft zum Beispiel, wenn ein Rollladen bei 29 statt 30 anhält |
| **Fahrten ins Logbuch schreiben** | aus | Siehe [Grund einer Fahrt](#grund-einer-fahrt-ereignis-und-logbuch) |

### Standort

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Breitengrad** | leer | Leer: Es gilt der Standort von Home Assistant |
| **Längengrad** | leer | Leer: Es gilt der Standort von Home Assistant |

Die Buttons **Position von Home Assistant übernehmen** und **Position des Browsers übernehmen** füllen beide Felder aus. Aus dem Standort werden alle Zeiten der Sonne berechnet.

## So entscheidet die Automatik

### Arten der Steuerung

| Art | Öffnet | Schließt |
|---|---|---|
| **Aus** | nicht nach Zeitplan | nicht nach Zeitplan |
| **Bereich** | zur Zeit des Bereichs | zur Zeit des Bereichs |
| **Bereich (Automatik)** | wie der Bereich, aber nur, solange der Schalter **Automatik** des Bereichs an ist | ebenso |
| **Sonnenaufgang** / **Sonnenuntergang** | bei Sonnenaufgang + **Verzögerung beim Öffnen** | bei Sonnenuntergang + **Verzögerung beim Schließen** |
| **Ende der goldenen Stunde** / **Goldene Stunde** | wenn die Sonne am Morgen höher als etwa 6° steht, + Verzögerung | wenn die Sonne am Abend unter etwa 6° sinkt, + Verzögerung |
| **Sonnenhöhe (Elevation)** | – | wenn die Sonne am Nachmittag auf den Wert des Rollladens gesunken ist |
| **Helligkeitssensor** | wenn es heller als der Wert ist, ab **Frühestens öffnen** | wenn es dunkler als der Wert ist, ab **Frühestens schließen** |
| **Nur manuell** | nicht nach Zeitplan, auch nicht mit dem Button „Öffnen“ für alle Geräte oder einen Bereich | nicht nach Zeitplan, auch nicht mit dem Button „Schließen“ für alle Geräte oder einen Bereich |

Bitte beachte:

- **Aus** und **Nur manuell** schalten nur das Öffnen und Schließen nach Zeitplan ab. Sonnenschutz, Alarme und das späte Schließen arbeiten weiter. Möchtest du das nicht, stelle **Sonnenschutz abhängig von** auf **Aus** und schalte **Rollladen spät schließen** aus. Um einen Rollladen ganz herauszunehmen, schalte **Aktiv** aus
- **Sonnenaufgang**, **Sonnenuntergang** und **Goldene Stunde** haben keine früheste oder späteste Uhrzeit. Verwende dafür einen Bereich
- **Sonnenhöhe (Elevation):** Geprüft wird alle 5 Minuten. Ist der Wert höher, als die Sonne an diesem Tag steigt, schließt der Rollladen nicht. Im Winter passiert das schnell: In Berlin erreicht die Sonne Ende Dezember nur 14°
- **Helligkeitssensor:** Es gibt keine späteste Uhrzeit für das Schließen. Verwende das späte Schließen als Absicherung. Der Sensor öffnet nur geschlossene Rollläden und nur einmal am Tag
- Hat ein Rollladen die Position schon erreicht, bewegt er sich nicht. Nur sein Modus ändert sich

### Was hat Vorrang

Vom höchsten zum niedrigsten Vorrang:

1. **Feueralarm.** Er fährt auf seine Position, meist offen. Während er läuft, schließt kein Button
2. **Wind- und Regenalarm.** Kein Button und keine Automatik bewegt ein betroffenes Gerät. Frost ändert nur die Position beim Schließen. Bei Markisen zählt jeder Alarm
3. **Offenes Fenster oder offene Tür.** Solange der **Aussperrschutz** das Schließen nicht erlaubt, schließen weder die Automatik noch die Sammelbuttons (alle oder ein Bereich)
4. **Bedienung von Hand.** Der Schieberegler oder Befehl für ein einzelnes Gerät, die Fernbedienung, das Dashboard und die Buttons. Ein einzelner Schieberegler wird bei Rollläden nie gesperrt
5. **Pause.** Die Automatik bewegt nichts
6. **Manueller Modus** mit den Einstellungen **nicht automatisch öffnen** oder **schließen**. Das späte Schließen gilt trotzdem
7. **Schlaf** und **Entität, die das Schließen sperrt.** Der Schlaf verhindert nur das Öffnen, die Sperre nur das Schließen
8. **Fenster.** Fahrten durch Öffnen und Schließen des Fensters und die Lüftungsposition
9. **Zeitplan.** Bereiche, Sonnenaufgang und Sonnenuntergang, goldene Stunde, Sonnenhöhe, Helligkeitssensor, Zwischenposition und spätes Schließen. Es gilt, was zuletzt kommt. **Sommer**, **Weihnachtsposition** und **Zwischenposition** ändern, ob und wohin beim Schließen gefahren wird. Das späte Schließen beachtet weder den Schalter für automatisches Schließen noch Sommer und Weihnachten
10. **Sonnenschutz.** Beginnt nur aus der offenen Position und nicht im manuellen Modus

Eine Fahrt, die schon beschlossen ist, aber noch wartet (Pause zwischen den Geräten, Verzögerung beim Fenster, Lüftungsposition, Wartezeit des Sonnenschutzes), wird kurz vor dem Befehl noch einmal geprüft. Eine neuere Fahrt, eine Bedienung von Hand, ein Alarm oder eine Pause verwirft sie.

Was die Buttons betrifft:

- Sie beachten weder die Schalter der Automatik noch Sommer, Weihnachten, Pause, Schlaf und manuellen Modus. Beim Schließen beachten sie Frost
- Die Buttons zum Öffnen beachten das Fenster nicht. Die Buttons zum Schließen und für den Sonnenschutz schließen nicht bei offenem Fenster. Ist **Position nach dem Schließen des Fensters anfahren** an, wird das Schließen nachgeholt, sonst entfällt es (mit einem Eintrag im Protokoll)
- Während eines Wind- oder Regenalarms, der beim Gerät eingeschaltet ist, bewegen sie das Gerät nicht. Die gewünschte Position wird nach dem Alarm angefahren. Bei einem Feueralarm geht das Öffnen weiterhin

> **Warnung:** Der Schieberegler eines einzelnen Geräts, die Fernbedienung und eigene Befehle bewegen den Rollladen auch bei offener Tür oder während eines Alarms. Achte vor dem Schließen darauf, dass niemand draußen auf der Terrasse ist.

### Zeiten im Laufe des Tages

- Die Zeiten des Tages werden beim Start, jede Nacht um 02:30 Uhr und bei jeder Änderung von Feiertag oder Urlaub berechnet
- Um 02:30 Uhr werden außerdem alle Geräte zurückgesetzt: Der manuelle Modus endet
- Läuft Home Assistant zum Zeitpunkt einer Fahrt nicht, wird diese Fahrt nur nachgeholt, wenn [**Verpasste Fahrten nach einem Neustart nachholen**](#nach-einem-neustart) an ist

### Zwischenposition

Mit **Erst in Zwischenposition fahren und später ganz schließen** schließt der Rollladen in zwei Schritten. Beispiel: Er schließt bei Sonnenuntergang um 18:00 Uhr auf 50 % und um 22:00 Uhr ganz.

- Der Zeitpunkt für den zweiten Schritt ist **Uhrzeit, zu der Rollläden aus der Zwischenposition ganz schließen**. Er gilt für alle Rollläden
- Schließt der Rollladen erst nach diesem Zeitpunkt, schließt er sofort ganz
- Ist die Weihnachtsposition aktiv, gibt es keine Zwischenposition

### Spätes Schließen

Das späte Schließen schließt Rollläden, die zu einer bestimmten Uhrzeit noch offen sind, zum Beispiel weil der Helligkeitssensor nicht reagiert hat. Du schaltest es auf der Seite Einstellungen unter **Sonderzeiten** ein. Bei jedem neuen Rollladen ist es schon eingeschaltet (**Rollladen spät schließen**).

Das späte Schließen fährt immer auf **Position geschlossen**. Es schließt auch Rollläden mit der Art **Aus** oder **Nur manuell** und solche, die im Sommer nicht schließen sollen oder in der Weihnachtsposition stehen. Schalte bei ihnen **Rollladen spät schließen** aus. Offene Fenster und Alarme werden beachtet.

### Weihnachten

Der Schalter **Weihnachtszeit** geht am Anfang des Zeitraums an und am Ende aus. Du kannst ihn auch von Hand bedienen. Das gilt dann bis zum nächsten Anfang oder Ende.

Solange er an ist, fahren Rollläden mit **Zur Weihnachtszeit eine eigene Position verwenden** beim Schließen nach Zeitplan auf **Position zur Weihnachtszeit** statt auf **Position geschlossen**. Buttons und das späte Schließen sind davon nicht betroffen.

Während eines Frostalarms gilt auch in der Weihnachtszeit die **Position bei Frostalarm**. Danach fährt der Rollladen auf die Weihnachtsposition.

## Sonnenschutz

### Arten des Sonnenschutzes

Alle Bedingungen einer Art müssen gleichzeitig erfüllt sein.

| Art | Richtung der Sonne | Außentemperatur | Helligkeit | Innentemperatur |
|---|---|---|---|---|
| **Aus** | – | – | – | – |
| **Innen- und Außentemperatur/Helligkeit** | – | ja | falls ausgewählt | ja |
| **Himmelsrichtung** | ja | – | – | – |
| **Innen- und Außentemperatur/Helligkeit und Himmelsrichtung** | ja | ja | falls ausgewählt | ja |
| **Außentemperatur/Helligkeit und Himmelsrichtung** | ja | ja | falls ausgewählt | – |
| **Außentemperatur/Helligkeit** | – | ja | falls ausgewählt | – |
| **Innentemperatur** | – | – | – | ja |

- „ja“ bei einer Temperatur bedeutet: **Der Sensor muss ausgewählt sein.** Ohne ihn beginnt der Sonnenschutz nie
- „falls ausgewählt“ bedeutet: Die Helligkeit zählt nur, wenn ein Helligkeitssensor ausgewählt ist
- Soll nur die Helligkeit entscheiden, wähle eine Art mit Außentemperatur, einen Temperatursensor und einen sehr niedrigen Schwellwert

### Beispiel: Wohnzimmer nach Süden

| Einstellung | Wert |
|---|---|
| **Sonnenschutz abhängig von** | Außentemperatur/Helligkeit und Himmelsrichtung |
| **Position im Sonnenschutz** | 30 % |
| **Himmelsrichtung des Fensters** | 180° |
| **Bereich um die Himmelsrichtung (+/-)** | 60° |
| **Schwellwert Außentemperatur** / Hysterese | 23 °C / 5 % |
| **Schwellwert Helligkeit** / Hysterese | 20000 lux / 30 % |
| **Sonnenschutz erst beenden, wenn es so lange dunkler ist** | 20 min |
| **Rollladen im Sonnenschutz halten** | aus |

**Beginn:** Der Rollladen fährt auf 30 %, wenn alles davon zutrifft:

- Die Sonne steht zwischen 120° und 240° (180 − 60 und 180 + 60)
- Draußen sind es mehr als 23 °C
- Es ist heller als 20000 Lux
- Die Sonne steht höher als 10° (**Sonnenschutz beenden bei Sonnenhöhe** oder **Niedrigste Sonnenhöhe** des Geräts), und falls eingestellt nicht höher als die **Höchste Sonnenhöhe**
- Die zusätzliche Bedingung ist an, falls eine gewählt ist
- Der Rollladen ist ganz offen und nicht im manuellen Modus
- Das Fenster ist geschlossen oder die Automatik darf auch bei offenem Fenster schließen
- Der Schalter **Automatischer Sonnenschutz** des Rollladens ist an

**Ende:** Der Rollladen öffnet wieder, sobald eines davon zutrifft:

- Die Sonne hat 240° überschritten
- Die Außentemperatur liegt unter 21,85 °C (23 °C minus 5 %)
- Es war 20 Minuten lang dunkler als 14000 Lux (20000 Lux minus 30 %). Wird es zwischendurch heller als 20000 Lux, beginnt die Zeit von vorn
- Die Sonne steht tiefer als 10° (bzw. tiefer als die **Niedrigste Sonnenhöhe**)
- Die Sonne steht höher als die **Höchste Sonnenhöhe**
- Die zusätzliche Bedingung ist ausgegangen

Die Bedingungen werden alle 5 Minuten und bei Änderungen der Sensoren geprüft. Eine kleine Wolke bewegt den Rollladen deshalb nicht.

### Zusätzliche Bedingungen

**Entität für eine zusätzliche Bedingung**

- Sie muss für den **Beginn** an sein. Geht sie aus, während das Gerät im Sonnenschutz ist, endet er wie bei den anderen Bedingungen (mit **Rollladen im Sonnenschutz halten** also nicht)
- Änderungen werden sofort ausgewertet
- Ist sie nicht verfügbar, gilt ihr letzter Wert. War er nie bekannt, wird die Bedingung ignoriert

**Niedrigste und höchste Sonnenhöhe**

- **Niedrigste:** ersetzt für dieses Gerät **Sonnenschutz beenden bei Sonnenhöhe**. Am Morgen beendet das Erreichen nie etwas, abends endet der Sonnenschutz, wenn die Sonne darunter sinkt
- **Höchste:** Steigt die Sonne darüber, endet der Sonnenschutz (nicht mit **Rollladen im Sonnenschutz halten**). Sinkt sie am Nachmittag wieder darunter, kann er erneut beginnen

**Wartezeit vor dem Beginn**

- Alle Bedingungen müssen so lange ohne Unterbrechung erfüllt sein. Fällt eine weg, beginnt die Zeit von vorn
- Sie wird auch abgebrochen durch das Fenster (wenn es zählt), das Schließen, das Zurücksetzen in der Nacht, den manuellen Modus und das Speichern von Einstellungen
- Für den Hitzeschutz gilt dieselbe Wartezeit

### Gut zu wissen

- **Rollladen im Sonnenschutz halten** ist standardmäßig **an**. Dann gilt keine der Bedingungen für das Ende, und der Rollladen bleibt bis zum Abend im Sonnenschutz
- Der Bereich um die Himmelsrichtung kann nicht über Norden (0°/360°) hinausgehen
- Ist der Rollladen beim Beginn des Sonnenschutzes noch geschlossen, zum Beispiel am Wochenende, fährt er beim nächsten automatischen Öffnen gleich in die Position für den Sonnenschutz
- Einen neuen Rollladen muss ShutterControl erst einmal bewegt haben, oder es muss eine Nacht vergehen. Vorher kennt ShutterControl seine Position nicht und der Sonnenschutz beginnt nicht
- Schaltest du **Automatischer Sonnenschutz** aus, bleibt der Rollladen, wo er ist. Der Sonnenschutz beginnt nicht und endet nicht
- Der Button für den Sonnenschutz fährt den Rollladen unabhängig von den Bedingungen. Der Modus ist dann „Sonnenschutz (manuell)“. Er endet mit der nächsten Fahrt oder am Abend, wenn die Sonne unter **Sonnenschutz beenden bei Sonnenhöhe** sinkt und **Rollladen im Sonnenschutz halten** aus ist

### Hitzeschutz

Ist **Hitzeschutz (Rollladen bei Hitze ganz schließen)** an und ist es draußen wärmer als **Außentemperatur, ab der der Hitzeschutz aktiv wird**, schließt der Rollladen ganz.

- Die Bedingungen des Sonnenschutzes müssen ebenfalls erfüllt sein
- Wird es wieder kühler, fährt der Rollladen nicht zurück in die Position für den Sonnenschutz. Er öffnet, wenn der Sonnenschutz endet
- Bei den Arten **Himmelsrichtung** und **Innentemperatur** gibt es keinen Hitzeschutz

## Fenster und Türen

### Kontakt einrichten

1. Wähle den Kontakt bei **Entität des Fensterkontakts** aus
2. Prüfe **Zustand bei geschlossenem Fenster**. Die Liste enthält die Zustände des Kontakts so, wie Home Assistant sie anzeigt. Der Zustand, den er gerade hat, ist mit „(aktuell)“ markiert
3. Meldet der Kontakt auch ein gekipptes Fenster, wähle diesen Zustand bei **Zustand bei gekipptem Fenster** aus

![Einstellungen des Rollladens Schlafzimmer mit einem Fenstergriff, der geschlossen, gekippt und offen meldet](../img/de/shutter-window.png)

| Kontakt | Zustand geschlossen | Zustand gekippt |
|---|---|---|
| `binary_sensor` (Fenster, Tür) | **Geschlossen** (`off`), schon ausgewählt | wird nicht angeboten, er hat nur zwei Zustände |
| Griffsensor mit Text | zum Beispiel `closed`, schon ausgewählt, wenn der Sensor seine Zustände nennt und einer davon `closed` ist | zum Beispiel `tilted` |
| Griffsensor mit Zahlen | zum Beispiel `0`, bitte auswählen | zum Beispiel `1` |
| `cover` für ein Fenster, zum Beispiel ein Dachfenster | **Geschlossen**, schon ausgewählt. Geschlossen ist nur die Position 0. Jede andere Position bedeutet offen | wird nicht angeboten |

- Nennt dein Sensor seine möglichen Zustände nicht, steht nur der aktuelle in der Liste. Schließe das Fenster und wähle den Zustand mit „(aktuell)“, oder wähle **Anderer Zustand** und gib ihn ein. Groß- und Kleinschreibung zählen
- Jeder Zustand, der weder „geschlossen“ noch „gekippt“ ist, bedeutet „offen“
- Der Zustand für das geschlossene Fenster ist nötig. **Ohne ihn gilt das Fenster immer als offen**
- Erscheint der Hinweis „Die ausgewählte Entität kennt diesen Zustand nicht“, wähle den Zustand neu aus

**Nach einem Update von Version 0.3 oder älter:** Bestehende Einstellungen funktionieren weiter. Es gibt eine Ausnahme: Hattest du bei einem `binary_sensor` 0, 1 oder 2 gewählt, wähle den Zustand neu aus. Diese Werte haben nie gepasst, das Fenster galt deshalb immer als offen.

### Zweiter Kontakt für „gekippt“

Meldet ein eigener Sensor das gekippte Fenster, wähle ihn bei **Zweiter Kontakt für „gekippt“** und dazu den Zustand, der „gekippt“ bedeutet (bei einem `binary_sensor` meist an). Er darf nicht derselbe wie der erste Kontakt sein.

| Erster Kontakt | Zweiter Kontakt | ShutterControl sieht |
|---|---|---|
| nicht geschlossen | egal | offen |
| geschlossen | im Zustand „gekippt“ | gekippt |
| geschlossen | anderer Zustand | geschlossen |

- Du kannst auch nur den zweiten Kontakt verwenden. Dann gibt es „gekippt“ und „geschlossen“
- Ändern sich beide innerhalb einer Sekunde, zählt das als eine Änderung
- Ist ein Kontakt nicht verfügbar, gilt sein letzter Wert

### Schutz vor dem Aussperren

Mit **Automatik auch bei offenem Fenster oder offener Tür (Aussperrschutz)** legst du fest, was die Automatik bei offenem Fenster darf:

| Auswahl | Automatisches Öffnen | Automatisches Schließen und Sonnenschutz |
|---|---|---|
| **Aus** | nein | nein |
| **Öffnen** | ja | nein |
| **Schließen** | nein | ja |
| **Öffnen und Schließen** | ja | ja |

Für eine Terrassentür ist **Aus** oder **Öffnen** richtig. Bitte beachte:

- Ein **gekipptes** Fenster gilt hier als geschlossen. Die Automatik fährt normal
- Wind-, Regen- und Feueralarm bewegen den Rollladen auch bei offenem Fenster
- Die Sammelbuttons zum Schließen und für den Sonnenschutz sind wie die Automatik gesperrt. Der Schieberegler oder Befehl für ein einzelnes Gerät und die Fernbedienung nicht

### Fahrt nach dem Schließen nachholen

Mit **Position nach dem Schließen des Fensters anfahren** (Standard) holt das Gerät die letzte gesperrte Fahrt nach, sobald das Fenster geschlossen ist: ein verpasstes Schließen am Abend ebenso wie ein verpasstes Öffnen am Morgen. Das gilt bei jeder Einstellung von **Rollladen bei Änderung am Fenster bewegen**. Ein gekipptes Fenster gilt dabei für **Aus** als geschlossen.

- Die Schalter **Automatisch öffnen** und **Automatisch schließen** werden beachtet
- Solange die Pause läuft, jemand schläft (nur beim Öffnen) oder ein Alarm aktiv ist, wartet die Fahrt, siehe [Pause, Schlaf und Neustart](#pause-schlaf-und-neustart) und [Alarme](#alarme-1)
- Eine neuere Fahrt, ein Button oder eine Bedienung von Hand ersetzt die gemerkte Fahrt. Hat der Tag begonnen und der Rollladen ist offen, verfällt ein Schließen vom Vorabend
- Ist die Option aus, wird nichts nachgeholt. Hat das Fenster den Rollladen bewegt, fährt er bei **Schließen** und **Öffnen und Schließen** trotzdem zurück

### Rollladen mit dem Fenster bewegen

Mit **Rollladen bei Änderung am Fenster bewegen** bewegt sich der Rollladen, wenn jemand das Fenster öffnet oder schließt:

| Auswahl | Fenster wird geöffnet oder gekippt | Fenster wird geschlossen |
|---|---|---|
| **Aus** | nichts | nichts, außer bei einer verpassten Fahrt |
| **Öffnen** | fährt hoch auf die Position für das offene oder gekippte Fenster | bleibt dort |
| **Schließen** | nichts | fährt auf die Position, die jetzt gilt |
| **Öffnen und Schließen** | fährt hoch auf die Position für das offene oder gekippte Fenster | fährt zurück oder auf die Position, die inzwischen gilt |

- Beim Öffnen fährt der Rollladen nur, wenn er weiter geschlossen ist als die Position für das Fenster
- Ist der Schalter **Automatisch öffnen** des Rollladens aus, fährt er nicht hoch. Ist **Automatisch schließen** aus, fährt er nicht zurück. Mit **Bei Änderung am Fenster auch bei ausgeschalteter Automatik fahren** änderst du das
- **Verzögerung beim Öffnen des Fensters** und **Verzögerung beim Schließen des Fensters** verhindern Fahrten, wenn das Fenster nur kurz offen ist. Nach der Wartezeit wird das Fenster noch einmal geprüft

### Lüften

Mit **Diese Positionen auch verwenden, wenn eine Automatik bei offenem oder gekipptem Fenster schließt** läuft ein automatisches Schließen bei gekipptem Fenster so ab: Der Rollladen schließt zuerst ganz, wartet und fährt dann hoch auf **Position bei gekipptem Fenster**. Die Lamellen sind dann etwas geöffnet.

- Die Wartezeit ist **Wartezeit bis zur Prüfung**, standardmäßig 60 Sekunden
- Bei offenem Fenster und **Position bei offenem Fenster** funktioniert es genauso, wenn **Automatik auch bei offenem Fenster oder offener Tür (Aussperrschutz)** das Schließen erlaubt
- Es gilt nicht für Buttons und nicht während eines Frostalarms

### Schließen sperren

Wähle bei **Entität, die das Schließen sperrt** etwas, das unabhängig vom Fensterkontakt des Rollladens offen sein kann, zum Beispiel die Garagentür, durch die noch jemand ins Haus kommt. Solange sie an ist, schließen weder Zeitplan, Sonnenhöhe und Helligkeitssensor noch spätes Schließen, Zwischenposition, das Schließen des Fensters oder das Ende eines Alarms.

- Geht sie aus und war inzwischen ein Schließen fällig (und danach kein Öffnen), wird es jetzt nachgeholt
- Öffnen, Sonnenschutz, Buttons, die Bedienung von Hand und Alarme funktionieren weiter
- Bei einem Schloss (`lock`) gilt alles außer „verriegelt“ als an
- Ist die Entität nicht verfügbar, gilt ihr letzter Wert. War er nie bekannt, gilt sie als aus
- Markisen haben das Feld nicht

### Beispiel: Terrassentür

Der Rollladen soll nicht schließen, solange die Tür offen ist. Ist er geschlossen und jemand öffnet die Tür, soll er öffnen und danach wieder schließen.

| Einstellung | Wert |
|---|---|
| **Zustand bei geschlossenem Fenster** | Geschlossen |
| **Rollladen bei Änderung am Fenster bewegen** | Öffnen und Schließen |
| **Automatik auch bei offenem Fenster oder offener Tür (Aussperrschutz)** | Öffnen |
| **Position bei offenem Fenster** | 100 % |
| **Position nach dem Schließen des Fensters anfahren** | an |
| **Verzögerung beim Schließen des Fensters** | 30 s |

## Jalousien

Eine Jalousie (Gerätetyp **Jalousie**) verhält sich in allem wie ein Rollladen: Positionen, Fenster, Aussperrschutz, Alarme, Pause, Schlaf, manueller Modus, Nachholen und Abweichung der Position. Zusätzlich verstellt ShutterControl ihre Lamellen. Vorhandene Geräte bleiben Rollläden, bis du den Typ änderst, auch wenn ihre Entität Lamellen hat.

### Voraussetzung

Die Lamellen müssen sich auf eine Position stellen lassen: die Neigung der Jalousie-Entität selbst oder eine eigene Entität (`cover`, `number` oder `input_number`). Kann eine Entität die Lamellen nur ganz öffnen oder schließen, gilt die Jalousie als ohne Lamellen. Sie fährt dann wie ein Rollladen. Im Protokoll steht einmal eine Warnung, und die Seite zeigt einen Hinweis.

### Einstellungen der Lamellen

Karte **Lamellen** im Tab Allgemein. Die Werte sind 0 bis 100 %, bei `number` und `input_number` der Bereich der Entität. Leer: Die Lamellen bleiben, wie sie sind.

![Karte Lamellen einer Jalousie](../img/de/blind-slats.png)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für die Lamellen** | leer | Nur wenn die Lamellen eine eigene Entität haben. Leer: Lamellen der Jalousie-Entität |
| **Lamellen nach dem Öffnen** | leer | Gilt auch, wenn ein Alarm die Jalousie öffnet |
| **Lamellen nach dem Schließen** | 0 % | Zeitplan, spätes Schließen, Zwischenposition, Weihnachten, Frost, Button zum Schließen |
| **Lamellen im Sonnenschutz** | 50 % | Während des Sonnenschutzes |
| **Lamellen bei offenem oder gekipptem Fenster** | leer | Lüftungsposition und Fahrten durch das Fenster |
| **Längste Wartezeit auf das Ende der Fahrt** | 60 s | Nur wichtig, wenn die Jalousie ihre Bewegung nicht meldet. Dann muss die Zeit länger sein als eine ganze Fahrt |

### So fährt eine Jalousie

1. Zuerst fährt sie auf die Position, denn eine Fahrt verstellt bei den meisten Motoren die Lamellen
2. Die Lamellen werden gestellt, sobald die Jalousie steht. Meldet das Gerät am Ende der **Längsten Wartezeit** noch eine Bewegung, wartet ShutterControl weiter auf den Stillstand, höchstens fünfmal so lange. Meldet es keine Bewegung, entscheidet diese Zeit. Ist sie dann kürzer als die Fahrt, kommt der Befehl zu früh
3. Ein neuer Befehl ersetzt die Folge. Ein Stopp oder eine Bedienung von Hand während der Fahrt verwirft das Stellen der Lamellen

Dieselbe Position mit anderen Lamellen ist üblich: geschlossen am Abend mit geschlossenen Lamellen und Sonnenschutz mit halb offenen Lamellen. Beginn und Ende des Sonnenschutzes, das Schließen am Abend und das Ende eines Alarms stellen dann nur die Lamellen.

- Das Stellen der Lamellen ändert die gemeldete Position oft um einige Prozent. Das zählt nicht als Bedienung von Hand. Dasselbe gilt deshalb, wenn du die Jalousie um höchstens 10 % bewegst und sich dabei die Lamellen drehen. Die **Erlaubte Abweichung** ist bei neuen Jalousien 3 %
- Die Lamellen kannst du im Dialog der Jalousie in der Übersicht verstellen. Das startet nicht den manuellen Modus und bleibt bis zur nächsten automatischen Fahrt
- Startet Home Assistant während einer Folge neu, stellt ShutterControl die Lamellen noch, wenn die Jalousie auf der Position steht und das Speichern höchstens 15 Minuten zurückliegt

![Dialog einer Jalousie mit dem Schieberegler für die Lamellen](../img/de/blind-dialog.png)

## Markisen

Eine Markise richtest du ein wie einen Rollladen. Wähle im Tab Allgemein als **Gerätetyp** die **Markise**; fügst du eine Entität mit der Geräteklasse Markise (awning) hinzu, passiert das von selbst. Mit dem Typ ändern sich auch die Positionen und einige Optionen, denn mit den Werten eines Rollladens würde die Markise nachts oder bei Sturm ausfahren.

### Eingefahren und ausgefahren

Home Assistant kennt nur offen und geschlossen, und die Geräte sind sich nicht einig, was das bei einer Markise heißt. Bei den meisten ist sie bei 0 % (geschlossen) eingefahren und bei 100 % (offen) ausgefahren, bei manchen ist es umgekehrt. Bewege die Markise einmal in Home Assistant, sieh dir ihre Position an und passe die Positionen bei Bedarf an:

| Einstellung | Standard | Bedeutung | Umgekehrtes Gerät |
|---|---|---|---|
| **Position eingefahren (geöffnet)** | 0 % | „Öffnen“ fährt die Markise ein: morgens, mit den Buttons, am Ende des Sonnenschutzes | 100 % |
| **Position beim Schließen am Abend** | 0 % | „Schließen“ am Abend, mit den Buttons und beim späten Schließen. Lass hier die eingefahrene Position stehen, sonst ist die Markise nachts draußen | 100 % |
| **Position ausgefahren im Sonnenschutz** (Tab Sonnenschutz) | 100 % | Nur der Sonnenschutz und seine Buttons fahren die Markise aus | z. B. 0 % |
| **Position bei offenem Fenster** und **Position bei gekipptem Fenster** | 0 % | Position bei offenem Fenster, falls sich die Markise mit dem Fenster bewegen soll | 100 % |
| **Position bei einem Alarm** | leer | Position bei allen Alarmen. Leer: die eingefahrene Position | leer |
| **Wartezeit nach einem Alarm** | 15 min | So lange fährt der Sonnenschutz die Markise nach einem Alarm nicht wieder aus. Das schont sie bei böigem Wind | 15 min |

„Öffnen“ und „Schließen“ fahren die Markise also beide ein. Damit die Markise genutzt wird, richte den [Sonnenschutz](#sonnenschutz) ein.

### Neigung

Lässt sich die Markise neigen, fährt sie nur mit der **Mittelstellung**. Jede Fahrt, die ShutterControl startet – Zeitplan, Sonnenschutz, Fenster, Alarm, Buttons, Schieberegler in der Übersicht – hat dieselben Schritte:

1. In die Mittelstellung neigen. Ist sie schon gemeldet, fährt die Markise sofort los
2. Warten, bis das Gerät die Mittelstellung meldet
3. Zur Position fahren und warten, bis die Markise dort steht
4. Auf den Wert für die Situation neigen

Ist nur die Neigung anders, fährt die Markise nicht. Ein neuer Befehl ersetzt den alten sofort: Bei einem Windalarm fährt die Markise nicht erst noch aus.

| Einstellung | Standard | Bedeutung |
|---|---|---|
| **Entität für die Neigung** | leer | Nur wenn die Neigung eine eigene Entität hat (cover, number oder input_number). Leer: die Neigung der Markisen-Entität, falls sie eine hat |
| **Mittelstellung der Neigung** | 50 % | Die einzige Neigung, mit der die Markise fährt |
| **Neigung eingefahren (nach dem Öffnen)** | leer | Leer: Mittelstellung |
| **Neigung nach dem Schließen am Abend** | leer | Leer: Mittelstellung |
| **Neigung im Sonnenschutz** | leer | Leer: Mittelstellung. Werte auf beiden Seiten der Mitte sind möglich |
| **Längste Zeit für das Neigen** | 30 s | So lange wird höchstens auf die Mittelstellung gewartet. Meldet das Gerät seine Neigung nicht, vergeht diese Zeit vor jeder Fahrt. Das gilt auch bei number und input_number, denn sie zeigen nur den gewünschten Wert |
| **Längste Zeit für eine ganze Fahrt** | 120 s | Meldet das Gerät keine Position, vergeht diese Zeit, bevor die Markise geneigt wird. Ist sie nach dieser Zeit nicht angekommen, bleibt die Mittelstellung |

Lässt sich die Entität nur ganz und nicht auf eine Position neigen, kann ShutterControl die Mittelstellung nicht einstellen. Die Markise fährt dann nur, wenn sie schon in der Mitte steht; nur Wind, Regen und Feuer fahren sie auf jeden Fall ein. Meldet eine solche Entität ihre Neigung gar nicht, kann ShutterControl die Mittelstellung nicht prüfen.

Mit einer Entität number oder input_number haben die Werte den Bereich und die Einheit dieser Entität, z. B. -45 bis 45.

Während eines Alarms, bei offenem Fenster und nach einer Fahrt mit dem Schieberegler hat die Markise die Mittelstellung. In der Übersicht neigst du die Markise in ihrem Dialog (auf den Namen tippen). Während sie fährt, folgt die Neigung am Ende. Das Neigen startet nicht den manuellen Modus, und die Automatik behält deine Neigung bis zur nächsten Fahrt bei.

**Erreicht die Neigung die Mittelstellung nicht**, versucht es ShutterControl ein zweites Mal. Danach gilt:

- **Normale Fahrten entfallen**, im Protokoll steht eine Warnung. Die Markise bleibt, wo sie ist, die Automatik versucht es bei der nächsten Gelegenheit erneut
- **Wind-, Regen- und Feueralarm fahren die Markise trotzdem ein**, mit einer Warnung im Protokoll. Eine ausgefahrene Markise im Sturm ist die größere Gefahr. Das dauert bis zu zweimal die **längste Zeit für das Neigen**, stell sie also nicht länger ein als nötig
- **Der Frostalarm erzwingt nichts**, denn die Markise kann festgefroren sein

> **Wichtig:** ShutterControl kann nur bei seinen eigenen Fahrten für die Mittelstellung sorgen. Bewegst du die Markise mit einer Fernbedienung, der App des Herstellers, dem Dialog der Entität in Home Assistant oder einer eigenen Automation, fährt das Gerät so, wie es gerade steht. Nimm stattdessen den Schieberegler in der Übersicht.

### Alarme und andere Unterschiede

- **Alle Alarme fahren die Markise ein**, auf ihre **Position bei einem Alarm**. Die Alarmpositionen auf der Seite Einstellungen gelten nur für Rollläden. Die Alarme für Wind, Regen und Frost werden mit der Wahl des Typs eingeschaltet, ihre Entitäten musst du aber noch auf der Seite [Einstellungen](#alarme) auswählen
- **Nach dem Alarm bleibt die Markise eingefahren.** Ausgefahren wird sie wieder vom Sonnenschutz, wenn nach der **Wartezeit nach einem Alarm** seine Bedingungen noch erfüllt sind, oder jederzeit von dir. Weicht die **Position bei einem Alarm** von der eingefahrenen Position ab, beginnt der Sonnenschutz erst nach dem nächsten Öffnen wieder. Nach einem Feueralarm pausiert die Automatik wie bei einem Rollladen, siehe [Alarme](#alarme-1)
- **Während eines Alarms fährt nichts die Markise aus**, auch kein Button und kein Schieberegler. Kommt der Befehl zum Einfahren nicht an, wird er wiederholt. Auch ein Alarm, der beim Start von Home Assistant schon aktiv ist, fährt die Markise ein
- Ist die Entität bei Wind-, Regen- oder Feueralarm nicht verfügbar, fährt die Markise ein, sobald sie wieder da ist
- **Stopp** in der Übersicht beendet auch die restlichen Schritte. Startet Home Assistant während einer Fahrt neu oder speicherst du Einstellungen, behält die Markise bis zur nächsten Fahrt die Mittelstellung. Während eines Alarms fährt die Markise spätestens nach fünf Minuten wieder ein
- Bei einer neu angelegten Markise beginnt der Sonnenschutz nach dem ersten Öffnen. Soll er sofort arbeiten, drücke in der Übersicht einmal auf „Öffnen“
- Nach dem Schließen am Abend fährt der Sonnenschutz die Markise erst wieder aus, wenn sie am Morgen geöffnet wurde
- Hitzeschutz, die Position zur Weihnachtszeit, das Offenbleiben im Sommer, die Lüftungsposition und die Zwischenposition gibt es bei Markisen nicht: Die Markise bliebe damit ausgefahren oder sie ergeben bei ihr keinen Sinn
- **Markise bis zum Schließen ausgefahren lassen** ist am Anfang aus. Schaltest du es ein, bleibt die Markise ausgefahren, bis sie geschlossen wird

> **Warnung:** ShutterControl ersetzt keinen Windsensor an der Markise selbst. Fallen Home Assistant, das Netzwerk oder der Sensor aus, fährt die Markise nicht ein.

## Feiertage, Schulferien und Urlaub

An Feiertagen, im Urlaub und in den Schulferien gelten die Zeiten des Wochenendes. Für den Abend zählt der **nächste** Tag: Kannst du morgen ausschlafen, gelten schon heute beim Schließen die Zeiten des Wochenendes.

| Tag | Öffnen | Schließen |
|---|---|---|
| Montag bis Donnerstag | Arbeitswoche | Arbeitswoche |
| Freitag | Arbeitswoche | Wochenende |
| Samstag | Wochenende | Wochenende |
| Sonntag | Wochenende | Arbeitswoche |
| Tag vor einem Feiertag | wie sonst an diesem Tag | Wochenende |
| Feiertag | Wochenende | hängt vom nächsten Tag ab |
| Schalter Urlaub ist an | Wochenende | Wochenende |
| **Samstag zählt zur Arbeitswoche**: Freitag | Arbeitswoche | Arbeitswoche |
| **Samstag zählt zur Arbeitswoche**: Samstag | Arbeitswoche | Wochenende |

Das ist nur für Bereiche wichtig. Sonnenaufgang, Sonnenuntergang, goldene Stunde, Sonnenhöhe und Helligkeitssensor arbeiten jeden Tag gleich.

### Gesetzliche Feiertage

| Quelle | Was du tun musst |
|---|---|
| Kalender, zum Beispiel aus der Integration Feiertag (Holiday) | Wähle den Kalender für heute aus. Der morgige Tag wird aus demselben Kalender gelesen |
| Integration Arbeitstag (Workday) | Wähle ihren `binary_sensor` aus und schalte **Die Entität ist ein Arbeitstag-Sensor (an = Arbeitstag)** ein. Der morgige Tag wird automatisch abgefragt |
| Andere Entität mit an / aus | Wähle sie für heute aus. Für den Abend davor ist eine zweite Entität für morgen nötig |

Bei einem Kalender zählt jeder Termin des Tages. Verwende einen Kalender, der nur Feiertage enthält. Die Entitäten werden jede Stunde und bei Änderungen gelesen.

### Schulferien im Kalender

Schalte **Entität für Schulferien verwenden (z. B. einen Kalender)** ein und wähle einen Kalender mit den Schulferien aus, oder verwende den Schalter **Schulferien**. Zusätzlich muss beim Bereich **Schulferien berücksichtigen** an sein.

### Urlaub

Schalte auf der Seite Übersicht **Urlaub** ein. Alle Bereiche verwenden dann die Zeiten des Wochenendes. Soll das automatisch gehen, wähle bei **Entität für Urlaub** eine Entität aus, zum Beispiel ein `input_boolean` oder einen Kalender.

## Alarme

Für einen Alarm brauchst du drei Dinge:

1. Eine Entität mit an / aus auf der Seite Einstellungen unter **Alarme**
2. Die Position für diesen Alarm. Bei einer Markise stellst du sie in ihren eigenen Einstellungen ein
3. Den Schalter für diesen Alarm bei jedem Gerät, das reagieren soll

Meldet deine Wetterstation nur eine Windgeschwindigkeit, lege unter **Einstellungen** > **Geräte & Dienste** > **Helfer** einen Helfer vom Typ **Schwellenwertsensor** an und wähle ihn hier aus. Eine Windgeschwindigkeit selbst eignet sich nicht als Alarm.

| Alarm | Am Anfang | Am Ende |
|---|---|---|
| Wind 1, Wind 2, Regen | Fährt auf die Position des Alarms, auch bei offenem Fenster oder im manuellen Modus | Fährt auf die Position, die inzwischen gilt |
| Frost | Fährt einen ganz geschlossenen Rollladen bei geschlossenem Fenster auf die Position bei Frost, damit er nicht festfriert. Auch beim Schließen während des Frosts fährt er nur auf diese Position | Schließt ganz oder bis zur Weihnachtsposition, wenn er geschlossen sein soll |
| Feuer | Fährt auf die Position des Alarms. Hat Vorrang vor allen anderen Alarmen und automatischen Fahrten | **Bleibt dort.** Die Automatik des Rollladens pausiert, bis du einen Button verwendest oder ihn von Hand bewegst oder bis 02:30 Uhr |

- Ein Alarm reagiert, wenn sich die Entität **ändert**
- Sind Wind und Regen gleichzeitig aktiv, gilt der Alarm, der zuletzt begonnen hat. Endet einer davon, fährt der Rollladen auf die Position des Alarms, der noch aktiv ist
- Automatische Fahrten und Buttons während eines Alarms gehen nicht verloren. Am Ende fährt der Rollladen auf das, was zuletzt entschieden wurde. Ausnahmen: Nach einem Feueralarm wird nur ein Button nachgeholt, den du während des Alarms gedrückt hast, und das Öffnen mit dem Helligkeitssensor folgt mit dem nächsten Helligkeitswert
- Öffnet oder schließt sich ein Fenster während eines Wind-, Regen- oder Feueralarms, bleibt der Rollladen auf der Position des Alarms. Das Fenster wird beim Ende berücksichtigt
- Ist das Fenster am Ende eines Wind- oder Regenalarms noch offen, fährt der Rollladen auf **Position bei offenem Fenster** und holt den Rest nach, wenn das Fenster geschlossen wird. Ist **Position nach dem Schließen des Fensters anfahren** aus, bleibt er bis zur nächsten Fahrt auf der Position des Alarms
- Ein Alarm bewegt nur Rollläden, bei denen er eingeschaltet ist
- Während eines Feueralarms schließt kein Button einen Rollladen und keiner fährt ihn in den Sonnenschutz. Das gilt für alle Rollläden, auch ohne eingeschalteten Feueralarm. Rollläden mit eingeschaltetem Feueralarm holen den Button nach dem Alarm nach. Den Schieberegler eines einzelnen Rollladens kannst du weiter verwenden

> **Warnung:** ShutterControl ist kein Sicherheitssystem. Verlass dich beim Brandschutz oder beim Schutz von Markisen vor Wind nicht allein darauf.

## Manueller Modus

Wird ein Rollladen mit dem Wandschalter, der Fernbedienung, der App oder dem Schieberegler bewegt, bemerkt ShutterControl, dass die Position nicht der erwarteten entspricht. Der Rollladen ist dann im **manuellen Modus**.

| Im manuellen Modus | |
|---|---|
| Sonnenschutz | pausiert, er beginnt nicht und endet nicht |
| Öffnen und Schließen nach Zeitplan | läuft weiter, außer mit **Im manuellen Modus nicht automatisch öffnen** oder **schließen** |
| Spätes Schließen, Fenster, Alarme | laufen weiter |

Der manuelle Modus endet

- mit der nächsten automatischen Fahrt
- mit jedem Button von ShutterControl für diesen Rollladen
- nachts um 02:30 Uhr
- nach der Zeit bei **Manuellen Modus beenden nach**, falls eingestellt

### Automatik im manuellen Modus anhalten

Mit **nicht automatisch öffnen** oder **schließen** unterbleiben die Fahrten des Zeitplans (auch Helligkeit, Sonnenhöhe, goldene Stunde, Zwischenposition), solange das Gerät im manuellen Modus ist. Das späte Schließen, Fahrten durch das Fenster und Alarme gelten weiter.

### Manuellen Modus beenden

Ist **Manuellen Modus beenden nach** größer als 0, endet er so lange nach der letzten Bewegung von Hand. Dann fährt das Gerät auf die Position, die jetzt gilt, auch in den Sonnenschutz. Ist sie nicht bekannt, bleibt es stehen, aber die Automatik arbeitet wieder. Die Zeit läuft auch über einen Neustart weiter. Das Zurücksetzen um 02:30 Uhr bleibt. Bei Geräten, die nur in eine Richtung automatisch fahren (die andere **Aus** oder **Nur manuell**), fährt es nur, wenn der Zeitplan in der Zwischenzeit etwas wollte.

Bitte beachte:

- Öffnest du einen Rollladen am Morgen von Hand ganz, bevor die Automatik es tut, geht er nicht in den manuellen Modus. Der Sonnenschutz bleibt möglich
- Eine Abweichung innerhalb der **Erlaubten Abweichung der Position** nach einer eigenen Fahrt zählt nicht als manuell
- Mit **Manuellen Modus bei bekannten Positionen nicht auslösen** zählt eine Fahrt genau auf die Position für geöffnet, geschlossen oder Sonnenschutz nicht als manuell
- Der Button **Automatik** für alle Geräte beendet den manuellen Modus. **Achtung:** Einen Rollladen, der weder offen noch geschlossen noch in der Position für den Sonnenschutz ist, öffnet er
- Soll ein Rollladen nicht nach Zeitplan fahren, schalte bei ihm **Automatisch öffnen** und **Automatisch schließen** aus

## Pause, Schlaf und Neustart

### Pause

Eine Pause hält die Automatik an, ohne etwas abzuschalten. Sie gilt, sobald eines davon an ist:

| Weg | Gilt für |
|---|---|
| Schalter **Pause** des Geräts ShutterControl (auch auf der Übersicht) | alle Geräte |
| **Entität für die Pause** auf der Seite Einstellungen | alle Geräte |
| Schalter **Pause** des Geräts (auch in seinem Dialog) | dieses Gerät |
| **Entität für die Pause** in den Einstellungen des Geräts | dieses Gerät |

- Während der Pause bewegt weder der Zeitplan noch das späte Schließen, der Helligkeitssensor, die Sonnenhöhe, der Sonnenschutz, das Fenster, die Lüftungsposition oder das Nachholen das Gerät. Wartende Fahrten entfallen
- Alarme bewegen es weiterhin, am Ende kehrt es auf die Position von vor dem Alarm zurück
- Buttons, Panel und Fernbedienung funktionieren
- Am Ende der Pause passiert ohne **Verpasste Fahrten nach der Pause nachholen** nichts bis zur nächsten Fahrt. Nur der Sonnenschutz beginnt und endet wieder normal. Mit der Option fährt jedes Gerät, bei dem eine Fahrt verpasst wurde, auf die Position, die jetzt gilt. Ein Gerät, das du in der Pause selbst bewegt hast, bleibt stehen

### Schlaf

Wähle bei einem Gerät **Entität für „Jemand schläft“**, zum Beispiel einen Schlafmodus. Solange sie an ist, öffnet weder der Zeitplan noch der Helligkeitssensor, das Ende des Sonnenschutzes, das Schließen des Fensters oder das Nachholen. Schließen, Alarme, Buttons und das Öffnen des Fensters funktionieren.

- Geht sie aus und war inzwischen ein Öffnen fällig (und danach kein Schließen), wird es jetzt nachgeholt, bei Sonnenschutz in seine Position. Wer vor der Öffnungszeit aufsteht, bewirkt nichts
- Ist die Entität nicht verfügbar, gilt ihr letzter Wert. War er nie bekannt, gilt sie als aus
- Markisen haben das Feld nicht: Ihr Öffnen fährt sie ein

### Nach einem Neustart

Ist **Verpasste Fahrten nach einem Neustart nachholen** an, holt ShutterControl nach einem Neustart von Home Assistant, einem Neuladen oder dem Speichern der Einstellungen die **letzte** verpasste Fahrt jedes Geräts nach, auch eine, die wegen der Pausen zwischen den Geräten noch nicht an der Reihe war. Das gilt für Bereiche, Sonnenaufgang, Sonnenuntergang, goldene Stunde, spätes Schließen, Zwischenposition und **Spätestens öffnen** beim Helligkeitssensor. Auch ein Alarm, der in der Zwischenzeit endete, wird berücksichtigt.

- **Fahrten zum Schließen nach Sonnenhöhe oder Helligkeitssensor werden nicht nachgeholt**
- ShutterControl wartet bis zu 5 Minuten, bis Rollladen, Fenster und Alarme Werte haben
- Wurde das Gerät inzwischen von jemandem bewegt, bleibt es stehen und gilt als manuell
- Pause, Schlaf, Fenster, Alarme und **Nur öffnen, wenn die letzte Bewegung so lange her ist** werden beachtet
- Ist nichts verpasst, wird nichts gesendet. Eine ausgeführte Fahrt wird nie wiederholt

## Entitäten

ShutterControl legt das Gerät **ShutterControl** und für jeden Rollladen und jede Markise ein eigenes Gerät an. Die IDs entstehen aus den Namen in der Sprache von Home Assistant. Die IDs hier stammen von einem deutschen System. Deine findest du unter **Einstellungen** > **Geräte & Dienste** > **ShutterControl**. Seit Version 0.7.1 haben die Buttons kürzere Namen. Wurde ShutterControl vorher eingerichtet, behalten sie ihre alten IDs, zum Beispiel `button.shuttercontrol_alle_rollladen_offnen`.

### Gerät ShutterControl

| Entität | Beispiel für eine ID | Bedeutung |
|---|---|---|
| Pause | `switch.shuttercontrol_pause` | Hält die Automatik aller Geräte an, siehe [Pause](#pause) |
| Feiertag / Urlaub | `switch.shuttercontrol_feiertag_urlaub` | Urlaub, siehe [Feiertage](#feiertage-schulferien-und-urlaub) |
| Schulfrei | `switch.shuttercontrol_schulfrei` | Schulferien |
| Weihnachtsmodus | `switch.shuttercontrol_weihnachtsmodus` | Der Schalter **Weihnachtszeit** der Übersicht |
| Automatik eines Bereichs | `switch.shuttercontrol_automatik_wohnbereich` | Der Schalter **Automatik** des Bereichs |
| Alle öffnen / Alle schließen | `button.shuttercontrol_alle_offnen` `button.shuttercontrol_alle_schliessen` | Fährt alle Geräte, außer denen mit **Nur manuell** |
| Bereich öffnen / schließen, zum Beispiel „Wohnbereich öffnen“ | `button.shuttercontrol_wohnbereich_offnen` `button.shuttercontrol_wohnbereich_schliessen` | Fährt die Geräte des Bereichs |
| Sonnenschutz für alle / für einen Bereich | `button.shuttercontrol_sonnenschutz_fur_alle` `button.shuttercontrol_sonnenschutz_wohnbereich` | Fährt in die Position für den Sonnenschutz |
| Alle auf Automatik | `button.shuttercontrol_alle_auf_automatik` | Beendet den manuellen Modus, siehe [Manueller Modus](#manueller-modus) |
| Hochfahrzeit / Runterfahrzeit eines Bereichs | `sensor.shuttercontrol_hochfahrzeit_wohnbereich` `sensor.shuttercontrol_runterfahrzeit_wohnbereich` | Zeiten von heute, zum Beispiel `06:30` |
| Sonnenaufgang, Sonnenuntergang | `sensor.shuttercontrol_sonnenaufgang` `sensor.shuttercontrol_sonnenuntergang` | Zeiten von heute ohne Verzögerung |
| Goldene Stunde, Ende goldene Stunde | `sensor.shuttercontrol_goldene_stunde` `sensor.shuttercontrol_ende_goldene_stunde` | Abends und morgens |
| Aktuelle Sonnenhöhe / aktueller Sonnenstand (Azimut) | `sensor.shuttercontrol_aktuelle_sonnenhohe` `sensor.shuttercontrol_aktueller_sonnenstand_azimut` | In Grad, alle 5 Minuten |
| Weihnachtszeit aktiv | `binary_sensor.shuttercontrol_weihnachtszeit_aktiv` | Heute liegt im eingestellten Zeitraum |

Die IDs eines eigenen Bereichs enthalten seinen Namen, zum Beispiel `button.shuttercontrol_buro_offnen`.

### Gerät eines Rollladens, einer Jalousie oder einer Markise

| Entität | Beispiel für eine ID | Bedeutung |
|---|---|---|
| Automatisch hoch | `switch.kuche_automatisch_hoch` | Erlaubt das automatische Öffnen |
| Automatisch runter | `switch.kuche_automatisch_runter` | Erlaubt das automatische Schließen, außer dem späten Schließen |
| Automatischer Sonnenschutz | `switch.kuche_automatischer_sonnenschutz` | Erlaubt den Sonnenschutz |
| Pause | `switch.kuche_pause` | Hält die Automatik dieses Geräts an, Alarme nicht |
| Letzte automatische Aktion | `sensor.kuche_letzte_automatische_aktion` | Modus des Rollladens, siehe nächste Tabelle. Das Attribut **Grund** nennt den [Grund der letzten Fahrt](#grund-einer-fahrt-ereignis-und-logbuch) |
| Aktuelle Position | `sensor.kuche_aktuelle_position` | Position in %, wie ShutterControl sie sieht |

### Zustände von „Letzte automatische Aktion“

| Zustand | Anzeige | Bedeutung |
|---|---|---|
| `none` | Keine Aktion | Keine Fahrt seit 02:30 Uhr |
| `up` | Geöffnet | Geöffnet |
| `down` | Geschlossen | Geschlossen |
| `middle` | Zwischenposition | Erster Schritt beim Schließen |
| `Xmas` | Weihnachtsposition | Bis zur Weihnachtsposition geschlossen |
| `sunProtect` | Sonnenschutz | Sonnenschutz durch die Automatik |
| `manu_sunProtect` | Sonnenschutz (manuell) | Sonnenschutz durch einen Button |
| `OpenInSunProtect` | Offen im Sonnenschutz | Das nächste automatische Öffnen fährt in die Position für den Sonnenschutz |
| `Manu_Mode` | Manueller Modus | Von Hand bewegt |
| `triggered` | Fenster/Tür offen | Wegen des Fensters bewegt |
| `wind1` `wind2` `rain` `frost` `fire` | Name des Alarms | Wegen eines Alarms bewegt |

### Welche Entitäten du auswählen kannst

| Einstellung | Passende Entitäten |
|---|---|
| Rollladen, Jalousie, Markise | `cover`, `number`, `input_number`. Ein `cover` verwendet Positionen von 0 (geschlossen) bis 100 (offen). Eine `number` darf andere Werte verwenden, zum Beispiel 0 bis 255 |
| Fensterkontakt | Eine Entität mit festen Zuständen: `binary_sensor`, ein Griffsensor, `input_select`, `select`, `input_boolean`, `switch` oder ein `cover` für ein Fenster oder eine Tür. Zahlen werden als Zahlen verglichen (`0` und `0.0` sind gleich), Texte genau so, wie sie sind |
| Lamellen | `cover` mit einstellbarer Neigung (oder dessen Position), `number` oder `input_number` |
| Alarme, Urlaub, Automatik eines Bereichs, Pause, Schlaf, Sperre des Schließens (auch `lock`), zusätzliche Bedingung | Nur Entitäten mit den Zuständen an / aus: `binary_sensor`, `input_boolean`, `switch`, `calendar` oder `schedule` |
| Temperatur, Helligkeit | Jede Entität mit einer Zahl als Zustand |
| Feiertage, Schulferien | `calendar` oder eine Entität mit den Zuständen an / aus |

Die Liste zeigt zuerst nur passende Entitäten. **Alle Entitäten anzeigen** zeigt auch die anderen. Liefert die ausgewählte Entität nicht die richtige Art von Wert, erscheint ein Hinweis unter dem Feld.

Entitäten mit anderen Zuständen, zum Beispiel eine `person` (`home` / `not_home`) oder ein Sensor mit einer Windgeschwindigkeit, funktionieren als Entität mit an / aus nicht zuverlässig. Lege unter **Einstellungen** > **Geräte & Dienste** > **Helfer** einen Helfer an und wähle ihn stattdessen aus:

| Du hast | Helfer |
|---|---|
| Eine Zahl, zum Beispiel Windgeschwindigkeit oder Regen | **Schwellenwertsensor**: an über oder unter einem Grenzwert |
| Eine Person oder einen Text | **Template** > **Binärsensor** mit einem Template wie `{{ is_state('person.anna', 'home') }}` |

Ist eine Entität nicht verfügbar, gilt ihr letzter Zustand weiter. Nach einem Neustart lösen nur echte Änderungen eine Fahrt aus.

## Grund einer Fahrt, Ereignis und Logbuch

Bei jeder Fahrt, die ShutterControl sendet, löst es das Ereignis `shuttercontrol_moved` aus. Das Ereignis bedeutet, dass der Befehl gesendet wurde, nicht, dass das Gerät angekommen ist. Verstellt ShutterControl nur die Lamellen, gibt es ebenfalls ein Ereignis.

| Feld | Bedeutung |
|---|---|
| `entity_id` | Entität des Geräts |
| `name` | Name in ShutterControl |
| `device_id` | Gerät in Home Assistant, falls bekannt |
| `position` | Gewünschte Position |
| `tilt` | Lamellen oder Neigung, nur wenn es sie gibt |
| `reason` | Grund, siehe unten |
| `action` | Modus, zum Beispiel `up` oder `sunProtect` |

| `reason` | Bedeutung |
|---|---|
| `schedule` | Zeitplan (Bereich, Sonnenaufgang, -untergang, goldene Stunde) |
| `light_sensor` / `elevation` | Helligkeitssensor / Sonnenhöhe |
| `intermediate_position` / `late_closing` | Ende der Zwischenposition / spätes Schließen |
| `sun_protection_start` / `sun_protection_end` / `heat_protection` | Sonnenschutz und Hitzeschutz |
| `window_open` / `window_closed` / `ventilation` | Fenster und Lüftungsposition |
| `alarm_wind` / `alarm_rain` / `alarm_frost` / `alarm_fire` / `alarm_end` | Alarme |
| `button` / `panel` | Button / Schieberegler im Panel |
| `catch_up` / `pause_end` / `sleep_end` / `lock_end` / `manual_end` | Nachgeholt / Ende von Pause, Schlaf, Sperre des Schließens, manuellem Modus |

Denselben Grund zeigt der Sensor **Letzte automatische Aktion** im Attribut **Grund**, dort zusätzlich `manual` (von Hand bewegt).

Mit **Fahrten ins Logbuch schreiben** (Seite Einstellungen) steht bei jedem Gerät im Logbuch, warum es gefahren ist, zum Beispiel „fährt auf 0 % (Zeitplan)“. Die Texte gibt es auf Deutsch und Englisch, andere Sprachen erhalten Englisch.

## Beispiele für Automationen und Dashboards

Ersetze die IDs durch deine eigenen.

### Wohnbereich schließen, wenn der Fernseher angeht

```yaml
alias: Wohnbereich für den Fernseher schließen
triggers:
  - trigger: state
    entity_id: media_player.fernseher
    from: "off"
    to: "on"
conditions:
  - condition: sun
    after: sunset
actions:
  - action: button.press
    target:
      entity_id: button.shuttercontrol_wohnbereich_schliessen
mode: single
```

### Meldung, wenn ein Rollladen auf Wind oder Regen reagiert

```yaml
alias: Meldung bei Wetteralarm
triggers:
  - trigger: state
    entity_id:
      - sensor.kuche_letzte_automatische_aktion
      - sensor.wohnzimmer_letzte_automatische_aktion
    to:
      - wind1
      - wind2
      - rain
actions:
  - action: persistent_notification.create
    data:
      title: Rollläden
      message: "{{ trigger.to_state.name }}: {{ trigger.to_state.state }}"
mode: queued
```

### Kein Sonnenschutz während einer Videokonferenz

Solange der Schalter aus ist, bleibt der Rollladen in seiner Position. Der Button öffnet vorher den ganzen Bereich.

```yaml
alias: Kein Sonnenschutz in der Videokonferenz
triggers:
  - trigger: state
    entity_id: input_boolean.videokonferenz
    to:
      - "on"
      - "off"
actions:
  - if:
      - condition: state
        entity_id: input_boolean.videokonferenz
        state: "on"
    then:
      - action: switch.turn_off
        target:
          entity_id: switch.buro_automatischer_sonnenschutz
      - action: button.press
        target:
          entity_id: button.shuttercontrol_buro_offnen
    else:
      - action: switch.turn_on
        target:
          entity_id: switch.buro_automatischer_sonnenschutz
mode: single
```

### Dashboard

Füge eine Karte hinzu, wähle **Manuell** und füge diesen Code ein:

```yaml
type: vertical-stack
cards:
  - type: tile
    entity: cover.kueche
    name: Küche
    features:
      - type: cover-open-close
      - type: cover-position
  - type: entities
    title: Rollläden
    show_header_toggle: false
    entities:
      - entity: switch.shuttercontrol_feiertag_urlaub
      - entity: switch.shuttercontrol_automatik_wohnbereich
      - entity: sensor.shuttercontrol_hochfahrzeit_wohnbereich
      - entity: sensor.shuttercontrol_runterfahrzeit_wohnbereich
      - entity: sensor.kuche_letzte_automatische_aktion
  - type: horizontal-stack
    cards:
      - type: button
        entity: button.shuttercontrol_alle_offnen
        name: Öffnen
        icon: mdi:window-shutter-open
        tap_action:
          action: perform-action
          perform_action: button.press
          target:
            entity_id: button.shuttercontrol_alle_offnen
      - type: button
        entity: button.shuttercontrol_alle_schliessen
        name: Schließen
        icon: mdi:window-shutter
        tap_action:
          action: perform-action
          perform_action: button.press
          target:
            entity_id: button.shuttercontrol_alle_schliessen
```

## Export, Import und Backup

**Backup:** Die Konfiguration ist in jedem Backup von Home Assistant enthalten. Zusätzlich kannst du sie in eine Datei exportieren.

**Export:** Wähle im Drei-Punkte-Menü **Konfiguration exportieren**. Die Konfiguration wird als JSON angezeigt. Du kannst sie kopieren oder als `shuttercontrol-JJJJ-MM-TT.json` herunterladen. Noch nicht gespeicherte Änderungen sind enthalten.

**Import:** Du kannst nur Dateien importieren, die mit **Konfiguration exportieren** erstellt wurden, auch aus einer älteren Version.

1. Wähle im Drei-Punkte-Menü **Konfiguration importieren**
2. Wähle die Datei aus oder füge ihren Inhalt ein und wähle **Importieren**
3. Die importierte Konfiguration ersetzt die angezeigte. Gespeichert ist noch nichts
4. Gibt es eine Entität nicht mehr, zum Beispiel nach dem Umzug auf ein neues System, nennt eine Meldung die Felder. Wähle dort eine vorhandene Entität aus
5. Prüfe alles und wähle **Speichern**. Zum Abbrechen verwirfst du die Änderungen

## Fehlersuche und häufige Fragen

### Ein Rollladen bewegt sich nicht

Prüfe in dieser Reihenfolge:

1. Bewegt sich der Rollladen, wenn du seine Entität direkt in Home Assistant bedienst? Wenn nicht, liegt es nicht an ShutterControl
2. Ist der Rollladen **Aktiv**, und sind die Änderungen gespeichert?
3. Sind die Schalter **Automatisch öffnen**, **Automatisch schließen** und **Automatischer Sonnenschutz** an? Wähle dazu den Namen des Rollladens auf der Seite Übersicht aus
4. Ist ein Bereich mit dem Zusatz **(Automatik)** gewählt? Dann muss der Schalter **Automatik** des Bereichs an sein
5. Gibt es einen Fensterkontakt, und stimmt **Zustand bei geschlossenem Fenster**? Bei einem falschen Zustand ist das Fenster für ShutterControl immer offen
6. Stimmen die Zeiten des Bereichs auf der Seite Übersicht? Denk daran, dass am Freitag beim Schließen die Zeiten des Wochenendes gelten
7. Ist gerade Sommer und **Im Sommer nicht schließen** an?
8. Wurde der Rollladen kurz vorher bewegt? Siehe **Nur öffnen, wenn die letzte Bewegung so lange her ist**
9. Ist ein Feueralarm aktiv, oder war heute einer aktiv?
10. Ist eine [Pause](#pause) aktiv, schläft laut Entität jemand (nur Öffnen), ist das [Schließen gesperrt](#schließen-sperren), oder steht das Gerät im manuellen Modus mit **nicht automatisch öffnen** oder **schließen**?

### Der Sonnenschutz beginnt nicht

- Ist für jede Temperatur, die die Art braucht, ein Sensor ausgewählt?
- Ist der Rollladen ganz offen, genau auf **Position geöffnet**? Meldet er 99 statt 100, verwende **Aktuelle Positionen runden**
- Ist er im manuellen Modus? Das siehst du auf der Seite Übersicht
- Ist eine zusätzliche Bedingung aus, die Sonne höher als die **Höchste Sonnenhöhe** oder die **Wartezeit vor dem Beginn** noch nicht abgelaufen?
- Vergleiche Azimut und Sonnenhöhe mit dem Bereich des Rollladens und mit **Sonnenschutz beenden bei Sonnenhöhe**. Du siehst beide auf der Seite Übersicht, wenn du die Tageslinie auswählst
- Hat der Schwellwert die Einheit des Sensors? 23 ist für einen Sensor in °F viel zu niedrig
- Ist der Rollladen neu? Fahre ihn einmal mit einem Button von ShutterControl

### Der Sonnenschutz endet nicht

Schalte **Rollladen im Sonnenschutz halten** aus. Es ist standardmäßig an.

### Der Rollladen geht in den manuellen Modus, obwohl ihn niemand bewegt hat

Der Rollladen meldet eine andere Position als die, die ShutterControl angefordert hat.

- **Er hält neben dem Ziel an**, zum Beispiel bei 27 statt 30: Vergrößere beim Gerät **Erlaubte Abweichung der Position** oder stelle **Aktuelle Positionen runden** auf 5 oder 10. Verwende beim Runden Positionen, die durch diese Zahl teilbar sind
- **Er meldet seine Position spät oder in Schritten:** Schalte **Position nach einer Fahrt prüfen** ein und stelle eine Wartezeit ein, die länger als eine ganze Fahrt ist

Solange ein `cover` `opening` oder `closing` meldet, wartet ShutterControl auf den Stillstand, höchstens 180 Sekunden. Ein Rollladen, der länger braucht, geht in den manuellen Modus. Dasselbe passiert, wenn ein Gerät die Bewegung nicht meldet und länger als 10 Sekunden auf derselben Zwischenposition bleibt.

### Mein Rollladen hat keine Position, nur auf und zu

Du kannst ihn trotzdem verwenden. ShutterControl fährt ihn an das nächste Ende: Positionen ab 50 % öffnen ihn, kleinere schließen ihn. Eine Position von 30 % im Sonnenschutz schließt ihn also ganz.

### Auf und zu sind vertauscht

Stelle **Position geöffnet** auf 0 und **Position geschlossen** auf 100. Passe auch die Positionen für Sonnenschutz, Fenster, Weihnachten und Zwischenposition an. Die Positionen der Alarme gelten für alle Rollläden und lassen sich nicht für einen einzelnen umdrehen. Kannst du die Richtung im Gerät selbst umstellen, ist das der bessere Weg.

### Die Rollläden fahren nicht alle gleichzeitig

Das ist Absicht, weil viele Motoren auf einmal eine hohe Last sind. Die Zeit dazwischen ist **Pause zwischen den einzelnen Geräten**. Es gibt sie in jedem Bereich und auf der Seite Einstellungen. Alle Buttons und das späte Schließen verwenden den Wert des Wohnbereichs.

### Die Seite fehlt in der Seitenleiste

Die Seite ist nur für Administratoren sichtbar. Fehlt sie auch dort, prüfe unter **Einstellungen** > **Geräte & Dienste**, ob ShutterControl eingerichtet ist und läuft. Lade nach einem Update die Seite im Browser neu.

### Debug-Protokoll

Öffne **Einstellungen** > **Geräte & Dienste** > **ShutterControl** und wähle im Drei-Punkte-Menü **Debug-Protokoll aktivieren**. Wenn du es wieder ausschaltest, wird das Protokoll heruntergeladen.

Für längere Zeit fügst du das in die `configuration.yaml` ein und startest Home Assistant neu:

```yaml
logger:
  default: warning
  logs:
    custom_components.shuttercontrol: debug
```

Das Protokoll findest du unter **Einstellungen** > **System** > **Protokolle**. Es enthält die Fahrten und den Grund dafür.

## Hilfe

Fehler und Ideen meldest du unter [Issues auf GitHub](https://github.com/simatec/ha-shuttercontrol/issues). Bitte gib an:

- die Version von ShutterControl und von Home Assistant
- was du erwartet hast und was passiert ist, mit Uhrzeit
- das Debug-Protokoll aus dieser Zeit
- die exportierte Konfiguration. Entferne vorher Breiten- und Längengrad daraus
