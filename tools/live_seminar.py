#!/usr/bin/env python3
"""Schreibt den Termin des Live-Seminars aus assets/live-seminar-termin.json
ins HTML und erzeugt die Kalenderdatei.

Betroffen sind /live-seminar/ und /live-seminar/bestaetigt/. Gepflegt wird
der Termin nur in der JSON-Datei. Im HTML tragen die Elemente ein Attribut:

    <span data-termin="datum">Freitag, 15. Januar 2027</span>
    <span data-termin="datum-kurz">Freitag, 15. Januar</span>
    <span data-termin="uhrzeit">17:00 bis 18:30 Uhr</span>
    <span data-termin="zone">MEZ</span>
    <span data-termin="sprache">Deutsch</span>

Dazu setzt das Skript
- data-modus am body-Element ("geplant" oder "einladungsliste"),
- den Datenblock <script type="application/json" id="ls-termin">,
  aus dem die Seite nach Beginn des Termins selbst auf die
  Einladungsliste umschaltet,
- die Adresse des MailerLite-Formulars (action des Formulars),
- die Kalenderdatei live-seminar/termin.ics.

Die Werte stehen damit fertig im HTML, auch ohne JavaScript.

Aufruf:
    python3 tools/live_seminar.py            schreibt Termin, Formular und Kalender
    python3 tools/live_seminar.py --pruefen  aendert nichts, meldet Abweichungen

--pruefen endet mit Status 1, wenn eine Seite nicht zur JSON-Datei passt,
die Kalenderdatei fehlt oder abweicht, die Formular-ID ein Platzhalter ist
oder ein geplanter Termin schon begonnen hat. Vor jedem Merge auf main
laufen lassen.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

WURZEL = Path(__file__).resolve().parent.parent
QUELLE = WURZEL / "assets" / "live-seminar-termin.json"
SEITEN = [WURZEL / "live-seminar" / "index.html",
          WURZEL / "live-seminar" / "bestaetigt" / "index.html"]
KALENDER = WURZEL / "live-seminar" / "termin.ics"
PLATZHALTER = "platzhalter"

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]

TERMIN_RE = re.compile(r'(<(\w+)\b[^>]*\bdata-termin="([^"]+)"[^>]*>)(.*?)(</\2>)', re.S)
BODY_RE = re.compile(r'(<body\b[^>]*\bdata-modus=")([^"]*)(")')
BLOCK_RE = re.compile(r'(<script type="application/json" id="ls-termin">)(.*?)(</script>)', re.S)
FORM_RE = re.compile(r'(<form\b[^>]*\bid="ls-form"[^>]*\baction=")([^"]*)(")')


def laden():
    daten = json.loads(QUELLE.read_text(encoding="utf-8"))
    t = daten["termin"]
    zone = ZoneInfo(t["zeitzone"])
    start = datetime.fromisoformat(t["start"]).replace(tzinfo=zone)
    ende = datetime.fromisoformat(t["ende"]).replace(tzinfo=zone)
    if ende <= start:
        raise SystemExit("Fehler: ende liegt nicht nach start.")
    if t["status"] not in ("geplant", "einladungsliste"):
        raise SystemExit("Fehler: status muss 'geplant' oder 'einladungsliste' sein.")
    return daten, t, start, ende


def werte(t, start, ende):
    zone_kurz = {"CET": "MEZ", "CEST": "MESZ"}.get(start.tzname(), start.tzname())
    kurz = f"{WOCHENTAGE[start.weekday()]}, {start.day}. {MONATE[start.month - 1]}"
    return {
        "datum": f"{kurz} {start.year}",
        "datum-kurz": kurz,
        "uhrzeit": f"{start:%H:%M} bis {ende:%H:%M} Uhr",
        "zone": zone_kurz,
        "sprache": t["sprache"],
    }


def block(t, start, ende):
    inhalt = {
        "id": t["id"],
        "status": t["status"],
        "start": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ende": ende.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return json.dumps(inhalt, ensure_ascii=False)


def formular_adresse(daten):
    ml = daten["mailerlite"]
    return f"https://assets.mailerlite.com/jsonp/{ml['konto']}/forms/{ml['formular_id']}/subscribe"


def kalender(t, start, ende):
    utc = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    zeilen = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//David Liebnau//Live-Seminar//DE",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:live-seminar-{t['id']}@davidliebnau.com",
        f"DTSTAMP:{utc(start)}",
        f"DTSTART:{utc(start)}",
        f"DTEND:{utc(ende)}",
        "SUMMARY:Live-Seminar mit David Liebnau: Dein nächster Schritt",
        "DESCRIPTION:Online in Microsoft Teams. Den Link bekommst du per Mail.",
        "LOCATION:Online (Microsoft Teams)",
        "URL:https://davidliebnau.com/live-seminar/",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return "\r\n".join(zeilen)


def anwenden(html, w, blk, adresse, status):
    html = TERMIN_RE.sub(lambda m: m.group(1) + w.get(m.group(3), m.group(4)) + m.group(5), html)
    html = BODY_RE.sub(lambda m: m.group(1) + status + m.group(3), html)
    html = BLOCK_RE.sub(lambda m: m.group(1) + blk + m.group(3), html)
    html = FORM_RE.sub(lambda m: m.group(1) + adresse + m.group(3), html)
    return html


def main():
    pruefen = "--pruefen" in sys.argv
    daten, t, start, ende = laden()
    w = werte(t, start, ende)
    blk = block(t, start, ende)
    adresse = formular_adresse(daten)
    ics = kalender(t, start, ende)
    fehler = []

    for seite in SEITEN:
        if not seite.exists():
            fehler.append(f"fehlt: {seite.relative_to(WURZEL)}")
            continue
        alt = seite.read_text(encoding="utf-8")
        for m in TERMIN_RE.finditer(alt):
            if m.group(3) not in w:
                fehler.append(f"{seite.relative_to(WURZEL)}: unbekannter Schluessel data-termin=\"{m.group(3)}\"")
        neu = anwenden(alt, w, blk, adresse, t["status"])
        if neu != alt:
            if pruefen:
                fehler.append(f"weicht ab: {seite.relative_to(WURZEL)}")
            else:
                seite.write_text(neu, encoding="utf-8")
                print(f"geschrieben: {seite.relative_to(WURZEL)}")

    alt_ics = KALENDER.read_bytes().decode("utf-8") if KALENDER.exists() else None
    if alt_ics != ics:
        if pruefen:
            fehler.append("weicht ab oder fehlt: live-seminar/termin.ics")
        else:
            KALENDER.write_text(ics, encoding="utf-8", newline="")
            print("geschrieben: live-seminar/termin.ics")

    if PLATZHALTER in daten["mailerlite"]["formular_id"]:
        fehler.append("MailerLite-Formular-ID ist noch ein Platzhalter")
    if t["status"] == "geplant" and datetime.now(timezone.utc) >= start:
        fehler.append(f"Termin {t['id']} hat schon begonnen: neuen Termin eintragen oder status 'einladungsliste'")

    if fehler:
        for f in fehler:
            print("PRUEFUNG:", f)
        if pruefen:
            sys.exit(1)
    elif pruefen:
        print("ok: Termin, Formular und Kalender passen")


if __name__ == "__main__":
    main()
