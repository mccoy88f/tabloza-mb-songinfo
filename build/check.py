#!/usr/bin/env python3
"""Prove di qualità: se l'archivio non le supera non si pubblica. Se le supera scrive il manifest.

Uso: check.py <file.sqlite> <file.zst> <versione> <manifest precedente> <manifest nuovo>
"""
import hashlib, json, os, re, sqlite3, sys, unicodedata

path, packed, version, old, new = sys.argv[1:6]
db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
info = dict(db.execute("select key,value from info"))


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return re.sub("[^a-z0-9]+", " ", s.lower()).strip()


def find(title, artist):
    return db.execute(
        "select s.y,s.rg,s.len,s.countries,s.mbid from nm join song s on s.aid=nm.aid and s.tk=? where nm.k=? order by nm.p,s.n desc limit 1",
        (norm(title), " ".join(sorted(norm(artist).split()))),
    ).fetchone()


# brani con più opere collegate (originale, traduzione, adattamento): lingua e un autore dell'originale
WORKS = [
    ("Caruso", "Lucio Dalla", "it", "Lucio Dalla"),
    ("Senza una donna", "Zucchero", "it", "Zucchero"),
    ("Mamma Maria", "Ricchi e Poveri", "it", "Cristiano Minellono"),
    ("Diamante", "Zucchero", "it", "Zucchero"),
    ("Bohemian Rhapsody", "Queen", "en", "Freddie Mercury"),
    ("La solitudine", "Laura Pausini", "it", "Federico Cavalli"),
    ("Azzurro", "Adriano Celentano", "it", "Paolo Conte"),
    ("My Way", "Frank Sinatra", "en", "Paul Anka"),
]


def work(title, artist):
    row = db.execute(
        "select w.langs,w.authors from nm join song s on s.aid=nm.aid and s.tk=? left join work w on w.id=s.work where nm.k=? order by nm.p,s.n desc limit 1",
        (norm(title), " ".join(sorted(norm(artist).split()))),
    ).fetchone()
    return row or (None, None)


# nomi di file senza un formato: titolo, parole dell'artista come nella tabella `who`, artista che deve uscire
NAMES = [
    ("stop dimentica", "ferro t", "Tiziano Ferro"),
    ("diamante", "zucchero", "Zucchero"),
    ("azzurro", "celentano", "Celentano"),
    ("albachiara", "rossi v", "Vasco Rossi"),
    ("la canzone del sole", "battisti", "Lucio Battisti"),
    ("come mai", "883", "883"),
    ("felicita", "al bano power romina", "Al Bano"),
    ("bocca di rosa", "andre de", "De André"),
]


def named(title, artist):
    row = db.execute("select a.name from who w join song s on s.aid=w.aid and s.tk=? join ac a on a.id=s.ac where w.k=? order by w.alias,s.n desc limit 1", (title, artist)).fetchone()
    return row and row[0]


def sha256(file):
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


here = os.path.dirname(os.path.abspath(__file__))
songs = [l.rstrip("\n").split("|") for l in open(f"{here}/songs.txt", encoding="utf-8") if l.strip()]
hits = [(s, find(s[0], s[1])) for s in songs]
found = sum(h is not None for _, h in hits)
year = sum(h is not None and h[0] is not None and abs(h[0] - int(s[2])) <= 1 for s, h in hits)
cover = sum(h is not None and h[1] is not None for _, h in hits)
length = sum(h is not None and h[2] is not None and 60 <= h[2] <= 900 for _, h in hits)
wrong = []
for title, artist, lang, author in WORKS:
    langs, authors = work(title, artist)
    if lang not in (langs or "").split(",") or author not in (authors or ""):
        wrong.append(f"{title}: {langs}, {authors}")
print("opere diverse dall'originale:", wrong or "nessuna")
lost = [f"{t}: {named(t, a)}" for t, a, who in NAMES if who not in (named(t, a) or "")]
print("nomi di file non riconosciuti:", lost or "nessuno", "- nomi di artisti noti:", db.execute("select count(*) from who").fetchone()[0])
country = sum(h is not None and h[3] is not None for _, h in hits)
caruso = find("Caruso", "Lucio Dalla")
print("nazioni di Caruso:", caruso and caruso[3])
mbid = sum(h is not None and h[4] is not None and len(h[4]) == 16 for _, h in hits)
total, rows = len(songs), int(info["songs"])
before = json.load(open(old))["songs"] if os.path.exists(old) else 0
print(f"trovati {found}/{total}, anno entro un anno {year}, con codice della copertina {cover}, durata {length}, nazioni {country}, codice del brano {mbid}, brani {rows} (prima {before})")
problems = [
    text
    for bad, text in [
        (found < total * 0.97, "troppi brani noti mancanti"),
        (year < total * 0.93, "troppi anni sbagliati"),
        (cover < total * 0.97, "troppi brani senza codice della copertina"),
        (length < total * 0.9, "durate mancanti o sbagliate"),
        (country < total * 0.95 or not (caruso and caruso[3] or "").startswith("IT"), "nazioni mancanti o sbagliate"),
        (mbid < total * 0.97, "troppi brani senza codice MusicBrainz"),
        (len(wrong) > 2, "lingua o autori presi dall'opera sbagliata"),
        (len(lost) > 1, "nomi di artisti noti mancanti"),
        (rows < max(before * 0.95, 30_000_000), "troppo pochi brani"),
        (db.execute("pragma quick_check").fetchone()[0] != "ok", "file rovinato"),
        (os.path.getsize(packed) >= 2 << 30, "file oltre il limite di 2 GB di una release"),
    ]
    if bad
]
if problems:
    sys.exit("Non pubblico: " + "; ".join(problems))
manifest = {
    "version": version,
    "format": int(info["format"]),
    "dump": info["dump"],
    "dataDate": info["data_date"],
    "songs": rows,
    "license": "CC0-1.0",
    "file": {"name": os.path.basename(packed), "bytes": os.path.getsize(packed), "sha256": sha256(packed)},
    "database": {"bytes": os.path.getsize(path), "sha256": sha256(path)},
}
with open(new, "w") as f:
    json.dump(manifest, f, indent=2)
    f.write("\n")
print(json.dumps(manifest, indent=2))
