# WattFlow

**Home Energy Management für Home Assistant.** WattFlow zeigt PV, Haushaltslast, Netz, Speicher und Warmwasser in einem Dashboard. Pro Akku gibt es eine lesende OmniBattery-Ansicht. Tarifarchiv und Vorjahresvergleich arbeiten mit lokal gespeicherten Werten.

**Stand: 0.4.5 · Vorschau / Live-Pilot.** Das erste steuerbare Gerät ist die my-PV AC ELWA 2. Die bestehende HA-Integration heißt weiterhin **ELWA Überschuss**; die Domain bleibt `elwa_ueberschuss`, damit vorhandene Entitäten und Archive erhalten bleiben. WattFlow fragt Akkus nicht selbst per Modbus ab.

**Ohne Installation ansehen:** Repository als ZIP herunterladen, entpacken und `Demo-Zwei-Reiter.html` lokal im Browser öffnen. Die Demo nutzt ausschließlich Beispieldaten.

**Beim Installieren, beim HA-Start und nach jedem Reload ist die neue Automatik aus.** In der Vorschau gehen keinerlei Gerätebefehle raus. Die bisherige ELWA-Steuerung und OmniBattery laufen weiter. Das Paket wurde mit Home Assistant Core 2026.12.2 und einem simulierten Gerät getestet, noch nicht mit einer echten ELWA. Keine Änderung von Geräteeinstellungen, Temperaturgrenzen oder Warmwassersicherstellung durch die Integration.

## 1. Installieren und Vorschau ansehen

**Marketplace (ab Home Assistant 2026.12.2):** In **Einstellungen → Marketplace → Aus Link hinzufügen** die URL dieses öffentlichen Repositorys eingeben und als **Integration** installieren. Danach **ELWA Überschuss** unter **Geräte & Dienste → Integration hinzufügen** einrichten. Die einfache Karte braucht keine JavaScript-Datei. Für das ausführliche Dashboard die separaten Anleitungen in Abschnitt 3 und 4 beachten. WattFlow ist nicht im Marketplace-Katalog gelistet.

**Alternativ manuell:**
1. Erst ein [Home-Assistant-Backup](https://www.home-assistant.io/common-tasks/general/backups/) erstellen. Falls eine frühere Vorschau schon installiert ist, den alten Integrationsordner separat als Rückweg sichern. Keine der bisherigen Automationen ausschalten.
2. ZIP entpacken und den enthaltenen Ordner `custom_components/elwa_ueberschuss` in den HA-Konfigurationsordner kopieren, sodass `/config/custom_components/elwa_ueberschuss/manifest.json` existiert. Kein bestehendes `configuration.yaml`, `automations.yaml` oder `scripts.yaml` ersetzen.
3. Home Assistant neu starten. **Einstellungen → Geräte & Dienste → Integration hinzufügen → ELWA Überschuss**. Ein vorhandener Vorschau-Eintrag bleibt bestehen. Der Assistent fragt Netz, ELWA und Akkus ab, dann Profil und optional die Tageszähler.
4. Eine neue Dashboard-Ansicht anlegen. **Karte hinzufügen → Manuell → `Karte-Einfach.yaml`** einfügen. Dafür ist keine zusätzliche Webressource nötig. Wenn Home Assistant eine Entität anders benannt hat, die IDs über **Geräte & Dienste → ELWA Überschuss (Vorschau) → Entitäten** abgleichen.

Für die Vorschau den rohen, saldierten Netzsensor, eine echte ELWA-Istleistungsmessung und die AC-Leistung jedes Akkus einzeln wählen. Vorzeichen an der eigenen Anlage abgleichen. PV, Puffertemperatur und eine zusätzliche Mindest-SOC-Sperre sind optional. Für einen ersten Vergleich die Vorschau bei Sonne und Wolken beobachten.

## 2. Optionale Live-Übergabe: nur vorhandener Pilotaufbau
**Nicht für den ersten Test erforderlich.** Der Live-Modus ist bewusst auf einen vorhandenen Pilotaufbau mit dem Hub `elwa_modbus`, Geräteadresse 1, und dessen Sollwert-Rückmeldung `ELWA Modbus Leistungsvorgabe` zugeschnitten. Die sieben geprüften Altregler-IDs sind pilotspezifisch. Auf anderen Installationen ist die Vorschau der Einstieg; die Live-Sperre nicht umgehen. Live ist ein Pilot; nur beaufsichtigt ausprobieren. Wir empfehlen anfangs **500 W Pilotlimit und 150 W Einspeisereserve**. Bei optionaler Ladezustandsfreigabe alle relevanten Akkus auswählen.

- Am Gerät prüfen: AC ELWA 2 für PV-Überschuss, Fremdansteuerung **Modbus TCP** und wirksamer **Power Timeout** von 10–30 s. Vor einer längeren Benutzung den sicheren Stopp bei Ausfall der Ansteuerung separat am konkreten Gerät bestätigen. Der Heizstab muss Schutz und Temperaturregelung selbst behalten. Die Integration schreibt nur die Leistung in Register 1000, nie Timeouts, Boost oder Temperaturregister. Screenshots und Anleitung: [my-PV AC ELWA 2](https://www.my-pv.com/de/manuals/ac-elwa-2/), [Register-Dokumentation](https://download.my-pv.com/acelwa2/AC_ELWA_2_Documentation-Controls_EN241205.pdf).
- Unter **Geräte & Dienste → ELWA Überschuss (Vorschau) → Konfigurieren** die vorhandene Sollwert-Rückmeldung wählen, den am Gerät bestätigten Timeout eintragen und die ausschließliche Zuständigkeit bestätigen. Das Konfigurieren startet die Automatik **nicht**.
- Die alte Steuerung kontrolliert zum Stillstand bringen, bis am Gerät **0 W Sollwert** zurückgemeldet werden und die gemessene Istleistung wieder im Standby ist. Erst dann ihre **sieben schreibenden Automationen** in der Automationsliste ausschalten und deren laufende Aktionen stoppen. Nicht nur den alten Schalter „Keep-Alive“ ausschalten: Der alte „Reapply nach Hold“ prüft ihn nicht. Auch manuelle oder andere externe Modbus-Schreiber dürfen nicht parallel laufen.
  1. ELWA – Stop (Leistung 0, Keep-Alive bleibt an)
  2. ELWA – Regler (fester 3-s-Modbus-Takt, Ramp + Throttle + Hold)
  3. ELWA – Guard: Import > Limit (soft stop)
  4. ELWA – Guard: Batterie-Entladung (stop)
  5. ELWA – Guard: Low-Export (stop)
  6. ELWA – Modbus Keep-Alive während Hold
  7. ELWA – Reapply Target nach Hold

  Die Software prüft diese sieben hinterlegten YAML-IDs beim Start **und während des Betriebs**. Sie müssen als Entitäten vorhanden, aus und ohne laufende Aktionen sein. Sie werden nicht automatisch verändert.
- Erst dann **Neue Automatik** bewusst einschalten. Ein Regler hält das PV-Budget mit langsamem Hochregeln und schnellerem Absenken. Er zieht aktuelle AC-Entladung der beiden Akkus einzeln ab; Akkuladung steckt bereits im Netzsaldo. Eine kurze kleine Bezugsspitze wird nicht sofort verfolgt. Kein Feed-Forward, dynamischer Offset oder eigener Hold-Schreiber. Der Regler schreibt mit 3-s-Takt; fehlende Messwerte lösen bereits beim nächsten Prüftakt eine Abschaltung aus. Die Leistungsrückmeldung wird zum Abgleich verwendet; ein gesendeter Wert im Dashboard beweist noch keine gemessene Heizleistung.
- Bei Aus oder einem erkannten Fehler wird **0 W angefordert**, solange kein Altregler übernommen hat. Wenn die Modbus-Verbindung weg ist, kann HA die 0 W nicht garantieren; die lokale Timeout-Funktion des Geräts ist dann entscheidend. Bei erfasster Reaktivierung eines Altreglers stellt die neue Integration eigene Befehle ein, um nicht dagegen zu schreiben. Nach Ausschalten, Störung oder HA-Neustart muss sie ausdrücklich neu freigegeben werden. Vor dem Rückweg die neue Automatik ausschalten, 0 W bzw. Stillstand **am Gerät verifizieren**, dann erst die alte Regelung wieder freigeben. Die anderen Automationen (z. B. Klima und OmniBattery-Alarm) bleiben unverändert.

## 3. Optional: ausführliche Energieansicht
`www/elwa-energie-seite.js` bzw. `www/elwa-ueberschuss-card.js` nach `/config/www/` kopieren. Entsprechende Dashboard-Ressource als JavaScript-Modul hinzufügen (z. B. `/local/elwa-energie-seite.js?v=0.4.5`). `Ansicht-Beispiel.yaml` oder `Karte-Beispiel.yaml` übernehmen. Die App-Navigation sowie die alte Karte nicht ersetzen, solange du vergleichst. `Demo-offline.html` zeigt ausschließlich Beispieldaten.

## Prüfungen
Die beigepackten Einheitstests simulieren Messausfall, verspätete Modbus-Rückmeldung, Leistungsgrenze, entladenden zweiten Akku, Rückkehr eines Altreglers und Stopp. Der HA-Test benutzt einen simulierten Modbus-Dienst und keine Netzwerkverbindung zum Gerät.

## 4. Zweiter Reiter: Archiv und Tarifhistorie

1. **Geräte & Dienste → ELWA Überschuss (Vorschau) → Konfigurieren → Tarifarchiv aktivieren**. Wähle die fortlaufenden Summenzähler (Wh, kWh oder MWh). Das sind **nicht** die Tageszähler aus dem ersten Assistenten. Vorhandene Zähler für Netzbezug, Einspeisung, PV, ELWA, Haus und Akkus werden, wenn erkannt, vorgeschlagen. Bevorzugt die echten kumulativen Zähler verwenden. Die schon vorhandenen aus W integrierten Zähler sind nutzbar, aber geschätzt.
2. **Aktueller Tarif:** z. B. ein Zahlenhelfer wie `input_number.electricity_price_eur_kwh` für einen von Hand eingestellten Tarif, oder ein aktueller Tarif-Sensor für automatische Viertelstunden-/Stundenpreise. EUR/kWh und ct/kWh werden unterschieden. Der Zahlenhelfer kann jederzeit geändert werden; die Änderung gilt nur ab diesem Zeitpunkt. Für einen dynamischen Tarif den tatsächlich berechneten Gesamtarbeitspreis verwenden, nicht nur den Börsenpreis, falls Zuschläge hinzukommen.
3. In einem **neuen Dashboard** `Dashboard-Zwei-Reiter.yaml` im Raw-Konfigurationseditor einsetzen. `www/elwa-archiv.js` und `www/elwa-energie-seite.js` nach `/config/www/` kopieren; als Ressourcen `/local/elwa-archiv.js?v=0.4.5` und `/local/elwa-energie-seite.js?v=0.4.5` (JavaScript-Modul) registrieren. Man kann den Reiter auch in eine bestehende Ansicht übernehmen, ohne die restlichen Ansichten zu ersetzen. Der Archiveinblick braucht einen HA-Admin.
4. **Heute / Tag / Monat / Jahr** wählen oder einen früheren Tag im Kalender öffnen. Dargestellt sind Energie und die aufsummierten Bezugskosten, nach Tag und beim Tagesblick zusätzlich nach Preis. Tage ohne Messwerte sind keine 0-kWh-Tage. Das Archiv schreibt lokal, kein Cloud-Dienst und kein Modbus-Zugriff über diesen Reiter.

**Die letzten x kWh werden nicht mit dem aktuellen Preis multipliziert.** Ist ein Zähler um 1 kWh bei 28 ct und später erneut um 1 kWh bei 33 ct gestiegen, bleibt der erste Teil bei 28 ct; zusammen sind es **0,61 €**. Wenn ein Messintervall über den Wechsel geht, wird die Differenz nach abgelaufener Zeit aufgeteilt und die Schätzung markiert. Zeiten ohne Tarif und größere Zählerlücken erscheinen in der Energiebilanz, aber **ohne geschätzte Eurokosten**. Fehlende Daten werden nicht rückwirkend zum letzten Preis abgerechnet. Das Archiv startet mit dem aktuellen Zählerstand. Es importiert keine alten Tages- oder Monatskosten und ändert bestehende Sensoren nicht. Die lokalen Archivdaten bleiben über Reloads bestehen; für einen nahtlosen Versionswechsel den vorhandenen Integrationseintrag behalten und wie üblich den HA-Konfigurationsordner sichern. Es sind Arbeitskosten ohne Grundgebühr, keine Stromrechnung. Einspeisung wird in kWh separat erfasst, hier ohne Erlöse.

**Mit Vorjahr vergleichen** stellt denselben Kalenderzeitraum nebeneinander. Bei laufendem Monat oder Jahr endet auch der Vorjahreszeitraum am entsprechenden Datum. Der heutige Tag ist noch offen; eine Differenz wird nur bei vollständiger Abdeckung angezeigt. Die Netzkosten beider Zeiträume stammen aus den historisch gebuchten Tarifen. Fehlen Daten, zeigt der Vergleich „Keine Archivdaten“ oder markiert vorhandene Summen als Teilwerte.

## 5. Manuell und Status-LED

In der Ansicht **Solarwärme** auf den gezeichneten Heizstab klicken. Der Klick öffnet die eigene ELWA-Ansicht im Dashboard, ohne einen Befehl zu senden. Oben steht, ob Automatik, Manuell oder Vorschau aktiv ist. Die Animation bleibt in der Geräteansicht sichtbar. Nach der geprüften Live-Übergabe, bei beendetem Automatikbetrieb, lassen sich **Leistungsobergrenze und Laufzeit (1–30 Min.)** wählen und mit **Manuell starten** bestätigen. Manuell bedeutet hier selbst gewähltes Limit, **weiterhin nur im Rahmen des aktuell verfügbaren PV-Überschusses**. Dieselbe Modbus-Regelung behält den Akkuschutz und prüft das Live-Testlimit, Messwertalter und die Rückmeldung. Es gibt keinen zweiten Schreiber und keinen direkten Netz-Boost. **Steuerung ausschalten** oben in der ELWA-Ansicht beendet sowohl Automatik als auch Manuell. Nach Ablauf, Stopp oder Störung wird bei eigener Zuständigkeit 0 W angefordert; die Integration bleibt anschließend aus, bis du sie wieder freigibst. Das Menü unterscheidet „Rückmeldung steht aus“ und „Modbus bestätigt 0 W Sollwert“. Die tatsächliche Heizleistung steht separat im Display. Wenn die Verbindung weg ist, kann HA kein zugestelltes 0-W-Signal zusichern. Dann muss der am Gerät eingestellte **Zeitablauf Ansteuerung (Power Timeout)** greifen. Bei wieder aktiver Altregelung sendet diese Integration bewusst nichts, um zwei Schreiber zu vermeiden. Geräte-Boost und Warmwassersicherung bleiben davon unberührt.

Sobald am Netz Einspeisung gemessen wird, die ELWA aber nicht erkennbar heizt, steht der bekannte Grund in der Übersicht und im Untermenü. Die Anzeige trennt ausgeschaltete Steuerung, Startwartezeit, Freigabe, fehlende Istleistung und einen noch nicht umgesetzten Sollwert. Ohne verlässliche Rückmeldung wird keine Ursache am Heizstab behauptet. In der Demo **ELWA wartet** bzw. **Störung** ausprobieren.

Zum Ausprobieren ohne Gerätezugriff: `Demo-Zwei-Reiter.html` lokal im Browser öffnen. **Akkus im Wechsel** zeigt aktive Automatik. Unter **Sonne → ELWA öffnen** lassen sich Watt und Dauer mit Beispieldaten ausprobieren.

Die LED oben rechts am Gerätedisplay: Grün = gemessene Heizleistung, Gelb = freigegeben/wartet, Rot = Reglerstörung, Grau = aus bzw. kein laufender Betrieb. Maßgeblich für tatsächliches Heizen ist immer die gemessene Istleistung, nicht der Sollwert. Die LED ist ein Dashboard-Hinweis und kein Ersatz für die Geräteanzeige. Der Hausverbrauch ohne ELWA erscheint in der detaillierten Ansicht in Watt, sofern die benötigten gleichzeitig gültigen Messwerte vorliegen.


## 6. Marstek-Geräteansicht

In der Übersicht sind die ELWA- und Speicherkacheln gleich groß. Der Energiefluss am Akku zeigt die Richtung der gemessenen AC-Leistung: Grün von Haus zu Akku, Orange von Akku zu Haus. Im Leerlauf bleibt die Spur still. Tippe auf einen Speicher für die Einzelansicht, nicht auf den gesamten Speicherbereich.

Je nach verfügbaren OmniBattery-Entitäten werden zusätzlich zu Ladezustand und AC-Leistung Akkutemperatur, Betriebszustand, Energie im Speicher, Kapazität sowie Laden und Entladen seit Mitternacht angezeigt. **Akku und Zellen** sammelt die vorhandenen Diagnosewerte. Eine unbekannte oder veraltete Messung wird als Strich angezeigt, nicht als Null. Die neue Ansicht liest ausschließlich Zustände. Sie schreibt weder in OmniBattery noch in den Speicher.

Ist die gewählte Akkuleistung bereits eine Entität aus demselben OmniBattery-Gerät, erscheinen die Zusatzwerte automatisch. Wenn die ELWA stattdessen einen vorhandenen Modbus-Leistungssensor liest, unter **Geräte & Dienste → ELWA Überschuss → Konfigurieren → OmniBattery zuordnen (optional, nur Anzeige)** den Leistungssensor jedes Akkus einmal mit der zugehörigen OmniBattery-AC-Leistung verbinden. Diese Zuordnung ändert weder die Regelquelle noch legt sie eine neue Modbus-Verbindung an. Welche optionalen Werte zur Verfügung stehen, hängt vom jeweiligen Akku und Treiber ab ([OmniBattery-Entitäten](https://ffunes.github.io/Omnibattery/reference/entities/)).

Zum Ausprobieren: Offline-Demo öffnen und oben **Akkus im Wechsel** wählen. Dann lädt der simulierte L1 und L3 entlädt gleichzeitig. Die echte Anlagenkonfiguration bleibt davon unberührt.
