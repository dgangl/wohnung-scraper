# Wohnungen Wels

Sucht alle 15 Minuten (6 bis 23 Uhr) Mietwohnungen in den Bezirken Wels, Wels-Land und Grieskirchen (u. a. Bad Schallerbach) auf **willhaben**, **ImmoScout24**, **immowelt**, **weekend.at** (inkl. Genossenschaften wie WAG und Lebensräume), **dibeo.at** (auch die Quelle von bazar.at), **LAWOG** und über die Meta-Suche **immmo.at** (u. a. wohnnet.at, OÖN-Immobilien) und zeigt sie in einer Web-App (filterbar nach Bezirk und Ort), die sich am iPhone wie eine App installieren lässt.

- **Kriterien:** 2–3 Zimmer, gesammelt bis 80 m² und 1.100 € warm. In der App filterbar nach Fläche (Standard 30–65 m²), Warmmiete (Standard 800 €), Entfernung, Bezirk und Ort.
- **Pro Wohnung:** Warmmiete inkl. Heizung, €/m², Entfernung und Fahrzeit (Rad/Auto) zum Büro Adlerstraße 2, Heizungsart, HWB und fGEE, Erstkosten (Kaution + Provision), Küche, Abstellraum, Parkplatz, E-Ladestation, Balkon.
- **Ehrliche Daten:** `~` vor der Miete heißt, dass die Heizkosten geschätzt sind (1,10 €/m²). `?` heißt, dass das Inserat dazu nichts sagt.
- **App:** am Desktop Liste und Karte nebeneinander, am Handy „Durchgehen“ zum Swipen (rechts = merken, links = kein Interesse, hoch = später), dazu Liste, Karte und Merkliste. Neue Funde sind mit „Neu“ markiert.
- **Sync:** Favoriten, „Später“, „Kein Interesse“, „Alle gesehen“ und die Filter werden über eine Datei im Repo (`state/sync.json`) zwischen allen Geräten abgeglichen; die jeweils neuere Änderung gewinnt.

## Einrichten (einmalig, ca. 10 Minuten)

1. **Repo anlegen und hochladen**

   ```bash
   cd ~/Desktop/wohnung-scraper
   git init -b main
   git add .
   git commit -m "Wohnungs-Scraper"
   gh repo create wohnung-scraper --public --source . --push
   ```

   GitHub Pages ist im Gratis-Konto nur für öffentliche Repos verfügbar. Öffentlich sind dann die (ohnehin öffentlichen) Inserate, die Büro-Adresse in `scraper/config.py` und deine Markierungen in `state/sync.json`. Mit GitHub Pro geht auch `--private`.

2. **GitHub Pages einschalten:** Repo → Settings → Pages → Source „Deploy from a branch“, Branch `main`, Ordner `/docs`. Die App ist dann unter `https://<dein-name>.github.io/wohnung-scraper/` erreichbar.

3. **Ersten Lauf starten:** Repo → Actions → „Wohnungen suchen“ → „Run workflow“. Danach startet jeder Lauf selbst den nächsten, 15 Minuten nach seinem Beginn, von 6 bis 23 Uhr österreichischer Zeit; nachts wartet die Kette bis 6 Uhr. GitHubs eigener Zeitplaner lässt Läufe oft stundenlang aus und dient nur als Reserve, falls die Kette einmal reißt. Detailseiten werden 6 Stunden zwischengespeichert, ein Lauf liest also meist nur die Suchseiten.

4. **Aufs iPhone:** die Pages-Adresse in Safari öffnen → Teilen → „Zum Home-Bildschirm“.

5. **Sync einschalten (auf jedem Gerät):** in der App oben „Sync aus“ antippen. Einen [fein-granularen Token](https://github.com/settings/personal-access-tokens/new) erstellen: nur dieses Repo, Berechtigung „Contents: Read and write“, und einfügen. Der Token bleibt nur auf dem jeweiligen Gerät.

6. **Push-Benachrichtigungen (optional):** einmalig zwei Schlüssel als Repo-Secrets anlegen (`VAPID_PRIVATE_KEY`, `PUSH_DECRYPT_KEY`; die passenden öffentlichen Schlüssel stehen in `docs/js/push.js`). Dann in der installierten App auf die Glocke tippen (Sync muss verbunden sein). Sobald ein Lauf eine neue Wohnung findet, die zu deinen Filtern passt, kommt eine Nachricht; ab vier neuen gleichzeitig eine Sammelnachricht. Die Geräte-Anmeldung liegt verschlüsselt in `state/push.json`. Testen: Actions → „Wohnungen suchen“ → „Run workflow“ mit „Nur eine Test-Benachrichtigung“.

## Lokal ausführen

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m scraper.main
```

Die App liegt in `docs/` und braucht nur einen statischen Webserver.

## Kriterien anpassen

Alles in [`scraper/config.py`](scraper/config.py): Zimmer, Fläche, Höchstmiete, geschätzte Heizkosten pro m², Suchregionen und Büro-Koordinaten.

## Grenzen

- **derStandard Immobilien** sperrt automatisierte Abfragen (HTTP 403) und ist deshalb nicht dabei. Viele dieser Inserate stehen aber auch auf immowelt oder ImmoScout24.
- **wohnungsboerse.net** leitet auf eine Bot-Sperre um, **bazar.at** ist eine reine JavaScript-App (die Wohnungen dort kommen von dibeo.at), **Welser Heimstätte** (whg.at) war nicht erreichbar. Facebook-Gruppen brauchen einen Login.
- **immowelt**-Detailseiten sind gegen Bots geschützt. Von immowelt kommen deshalb nur die Daten aus der Trefferliste; die Warmmiete ist dort als geschätzt (`~`) markiert.
- Ausstattung (Küche, Parkplatz, …) wird aus den Inseratstexten erkannt. Steht dort nichts, zeigt die App `?` statt „nein“.
- Dieselbe Wohnung auf mehreren Portalen wird über PLZ, Fläche und Titel zusammengefasst; die Links zu allen Portalen stehen in den Details.
