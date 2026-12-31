#!/usr/bin/env python3
"""Gives channels a TV guide and a logo by their name. What was set by hand is never replaced.
The guides themselves are read by the original crons/epg.php. Rules as in ECHO STREAM."""
import runpy
import csv
import fcntl
import json
import re
import subprocess
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path


BASE = Path("/home/xtreamcodes/iptv_xtream_codes")
CACHE = Path("/var/cache/echo22f-guide")
GUIDES = {  # name -> (address, country, order)
    "EK Turkey": ("https://epgshare01.online/epgshare01/epg_ripper_TR1.xml.gz", "TR", 1),
    "EK Germany": ("https://epgshare01.online/epgshare01/epg_ripper_DE1.xml.gz", "DE", 2),
}
COUNTRIES = "TR|DE|AT|CH|UK|GB|US|FR|IT|ES|NL|BE|PL|GR|RO|BG|AZ|AL|RS|HR|BA|MK|RU|SE|NO|DK|PT"
QUALITY = re.compile(r"(?<!\w)(fhd|uhd|hd|sd|4k|8k|hevc|h\.?26[45]|x26[45]|1080[pi]?|720p?|576[pi]?|50fps|60fps|raw|backup|yedek)(?!\w)")
LETTERS = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ß": "ss", "+": " plus ", "&": " and "})

def connect():
    import pymysql
    c = runpy.run_path(str(BASE / "pytools/config.py"))["decrypt"]()
    if not c:
        raise RuntimeError("Panel veritabanı ayarları okunamadı")
    return pymysql.connect(host=c["host"], user=c["db_user"], password=c["db_pass"], database=c["db_name"],
                           port=int(c["db_port"]), charset="utf8", autocommit=True, cursorclass=pymysql.cursors.DictCursor)

def guide_info(source):
    name = source.get("epg_name") or ""
    if name in GUIDES:
        return GUIDES[name][1:]
    # The installer skips an already registered URL, including renamed sources.
    for url, region, _ in GUIDES.values():
        if source.get("epg_file") == url:
            return region, 0
    return "", 0


def plain(text):
    """'TR: Show TV FHD' -> ('showtv', 'TR')"""
    text, country = re.sub(r"<[^>]*>", "", str(text or "")).strip(), ""
    text = unicodedata.normalize("NFKC", text).replace("_", " ")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    m = re.match(r"^[\s\[(|]*(" + COUNTRIES + r")[\s\])|:.\-–—]+(.+)$", text, re.I)
    if m:
        country, text = m[1].upper(), m[2]
    text = re.sub(r"(?i)(?<!\w)(?:fhd|uhd|hd|sd)\+(?!\w)", " ", text.replace("_", " "))
    text = unicodedata.normalize("NFKD", text.translate(LETTERS).lower())
    text = QUALITY.sub(" ", "".join(ch for ch in text if not unicodedata.combining(ch)))
    return re.sub(r"[\W_]", "", text), "GB" if country == "UK" else country

def other(name):
    """'haberturk' and 'haberturktv': only tried when the plain name is unknown"""
    if name.endswith("tv"):
        return name[:-2] if len(name) >= 6 else ""
    return name + "tv" if len(name) >= 4 else ""

def candidates(name, region):
    if not name:
        return
    yield name
    if region == "DE" and name in ("ard", "daserste", "arddaserste", "dasersteard"):
        for alias in ("daserste", "ard", "arddaserste", "dasersteard"):
            if alias != name:
                yield alias
    if other(name):
        yield other(name)


def seed(db):
    for name, (url, _, _) in GUIDES.items():
        db.execute("SELECT id FROM epg WHERE epg_file=%s OR epg_name=%s", (url, name))
        if not db.fetchone():
            db.execute("INSERT INTO epg (epg_name,epg_file,days_keep,data) VALUES (%s,%s,7,'')", (name, url))

def read_guides():
    subprocess.run([str(BASE / "php/bin/php"), str(BASE / "crons/epg.php")], cwd="/",
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=1800, check=True)

def match_guides(db):
    db.execute("SELECT id,epg_name,epg_file,data FROM epg")
    index, identifiers, countries = {}, {}, {}
    for source in db.fetchall():
        country, order = guide_info(source)
        countries[source["id"]] = country
        try:
            channels = json.loads(source["data"] or "{}")
        except ValueError:
            continue
        for key, channel in (channels.items() if isinstance(channels, dict) else ()):
            if not isinstance(channel, dict) or not key or len(str(key)) > 255:
                continue
            shown, langs = str(channel.get("display_name") or ""), channel.get("langs") or [""]
            if not isinstance(langs, list):
                langs = [""]
            name, prefix = plain(shown)
            suffix = re.search(r"\.(" + COUNTRIES + r")$", key, re.I)
            code = suffix[1].upper() if suffix else ""
            region = country or prefix or ("GB" if code == "UK" else code)
            option = (source["id"], key, str(langs[0]), order, len(shown), region)
            if name:
                index.setdefault(name, []).append(option)
            identifier = plain(key[:suffix.start()] if suffix else key)[0]
            if identifier and not identifier.isdigit():
                identifiers.setdefault(identifier, []).append(option)
    db.execute("SELECT id,stream_display_name,epg_id FROM streams WHERE type=1 AND COALESCE(channel_id,'')=''")
    done = 0
    for row in db.fetchall():
        name, country = plain(row["stream_display_name"])
        region = country or countries.get(row["epg_id"], "")
        options = []
        for catalog in (index, identifiers):
            for candidate in candidates(name, region):
                options = catalog.get(candidate, [])
                if row["epg_id"] not in (None, 0, "0", ""):
                    options = [o for o in options if o[0] == row["epg_id"]]
                if region:
                    options = [o for o in options if o[5] == region] or [o for o in options if not o[5]]
                if options:
                    break
            if options:
                break
        if not options:
            continue
        priority = min(o[3] for o in options)
        options = [o for o in options if o[3] == priority]
        if len({o[0] for o in options}) != 1:
            continue
        if catalog is identifiers and len(options) != 1:
            continue
        epg, key, lang, _, _, _ = min(options, key=lambda o: o[4])
        done += db.execute("UPDATE streams SET epg_id=%s,channel_id=%s,epg_lang=COALESCE(NULLIF(epg_lang,\'\'),%s) WHERE id=%s AND type=1 AND COALESCE(epg_id,0) IN (0,%s) AND COALESCE(channel_id,'')=''",
                           (epg, key, lang, row["id"], epg))
    print("EPG eslesen kanal:", done)
    return done

def table(name):
    path = CACHE / (name + ".csv")
    if not path.is_file() or time.time() - path.stat().st_mtime > 86400:
        try:
            url = "https://raw.githubusercontent.com/iptv-org/database/master/data/" + name + ".csv"
            body = urllib.request.urlopen(url, timeout=60).read(60_000_000)
            if len(body) > 100_000 and len(body)<60_000_000 and b"," in body[:200]:
                tmp = path.with_suffix(".new")
                tmp.write_bytes(body)
                tmp.replace(path)
            else:
                print("Eksik logo kataloğu:", name)
        except OSError as exc:
            print("Logo listesi indirilemedi:", exc)
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)

def match_logos(db):
    db.execute("SELECT s.id,s.stream_display_name,e.epg_name,e.epg_file FROM streams s LEFT JOIN epg e ON e.id=s.epg_id "
               "WHERE s.type=1 AND COALESCE(s.stream_icon,'')=''")
    rows = db.fetchall()
    if not rows:
        return
    logos, names = {}, {}
    for l in table("logos"):
        if not l.get("channel") or not l.get("url") or not re.fullmatch(r"https://(?!encrypted-tbn)[^\s\"'<>]+", l["url"], re.I):
            continue
        score = (0 if l.get("in_use") == "TRUE" else 10) + (20 if l.get("feed") else 0) + {"PNG": 0, "JPEG": 1}.get(l.get("format"), 5)
        if l["channel"] not in logos or score < logos[l["channel"]][0]:
            logos[l["channel"]] = (score, l["url"])
    for c in table("channels"):
        if c.get("id") in logos:
            rank = 2 if c.get("closed") else 0
            labels = [(0, c["name"])]
            labels.extend((1, alt) for alt in (c.get("alt_names") or "").split(";") if alt)
            if c["id"].lower().endswith("." + c["country"].lower()):
                labels.append((2, c["id"].rsplit(".", 1)[0]))
            for n, label in labels:
                name = plain(label)[0]
                if name:
                    ids = names.setdefault(name, {}).setdefault(c["country"], {})
                    ids[c["id"]] = min(ids.get(c["id"], 9), rank + n)
    done = 0
    for row in rows:
        name, country = plain(row["stream_display_name"])
        options = names.get(name, {})
        region = country or guide_info(row)[0]
        ids = {}
        for candidate in candidates(name, region):
            found = names.get(candidate, {})
            for code in ([region] if region else ["TR", "DE", "AT"]):
                ids = found.get(code, {})
                if ids:
                    break
            if ids:
                break
        if not ids and not region and len(options) == 1:
            ids = next(iter(options.values()))
        best = [i for i, r in ids.items() if r == min(ids.values())]
        if len(best) == 1:
            done += db.execute("UPDATE streams SET stream_icon=%s WHERE id=%s AND type=1 AND COALESCE(stream_icon,'')=''", (logos[best[0]][1], row["id"]))
    print("Logo eklenen kanal:", done)
    return done

def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    guard = open(CACHE / "lock", "w")
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    with connect().cursor() as db:
        seeded = CACHE / "sources-v1"
        if "--seed" in sys.argv and not seeded.exists():
            seed(db)
            seeded.touch()
        db.execute("SELECT COUNT(*) AS n FROM epg WHERE COALESCE(data,'')='' OR data IN ('[]','{}')")
        fresh = db.fetchone()["n"]
        done = match_guides(db)
        match_logos(db)
        db.execute("SELECT COUNT(*) AS total, SUM(COALESCE(channel_id,'')='') AS missing_epg, SUM(COALESCE(stream_icon,'')='') AS missing_logo FROM streams WHERE type=1")
        print("Canlı kanal durumu:", db.fetchone(), flush=True)
    if not (BASE / "crons/epg.php").is_file():
        print("crons/epg.php eksik, yalnızca mevcut kataloglar kullanıldı")
        return
    stamp = CACHE / "rehber"
    age = time.time() - stamp.stat().st_mtime if stamp.exists() else float('inf')
    if done or age > (21600 if fresh else 86400):
        try:
            read_guides()
        except (OSError, subprocess.SubprocessError):
            print("EPG aktarımı başarısız. crons/epg.php dosyasını kontrol edin.", flush=True)
            stamp.touch()
            raise
        with connect().cursor() as db:
            added = match_guides(db)
        if added:
            read_guides()
        stamp.touch()

if __name__ == "__main__":
    main()

