#!/usr/bin/env python3
"""Scarica un file dell'archivio MusicBrainz e lo scrive su stdout, in ordine, senza salvarlo su disco.

Uso: fetch.py <cartella dell'archivio> <file>
Quattro connessioni a blocchi; alla fine controlla lo SHA-256 pubblicato da MusicBrainz ed esce con 1 se non torna.
"""
import hashlib, os, sys, time, urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor

BASE = "https://data.metabrainz.org/pub/musicbrainz/data/fullexport"
BLOCK, CONNECTIONS, TRIES = 32 << 20, 4, 10
AGENT = {"User-Agent": "mb-songinfo-builder/1.0"}


def get(url, first=None, last=None):
    headers = dict(AGENT)
    if first is not None:
        headers["Range"] = f"bytes={first}-{last}"
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                data = r.read()
                if first is not None and (r.status != 206 or len(data) != last - first + 1):
                    raise OSError(f"blocco incompleto: stato {r.status}, {len(data)} byte")
                return data
        except OSError as e:
            if attempt == TRIES - 1:
                raise
            print(f"nuovo tentativo ({e})", file=sys.stderr, flush=True)
            time.sleep(min(60, 3 * 2**attempt))


def main():
    dump, name = sys.argv[1:3]
    url = f"{BASE}/{dump}/{name}"
    sums = dict(reversed(line.split(" *")) for line in get(f"{BASE}/{dump}/SHA256SUMS").decode().splitlines() if " *" in line)
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT, method="HEAD"), timeout=60) as r:
        size = int(r.headers["Content-Length"])
    sha, done, started, shown = hashlib.sha256(), 0, time.time(), 0
    blocks = iter(range(0, size, BLOCK))
    with ThreadPoolExecutor(CONNECTIONS) as pool:
        waiting = deque()
        while True:
            while len(waiting) < CONNECTIONS + 2 and (a := next(blocks, None)) is not None:
                waiting.append(pool.submit(get, url, a, min(a + BLOCK, size) - 1))
            if not waiting:
                break
            data = waiting.popleft().result()
            sha.update(data)
            sys.stdout.buffer.write(data)
            done += len(data)
            if done * 20 // size > shown:
                shown = done * 20 // size
                print(f"{shown * 5}% dopo {(time.time() - started) / 60:.0f} minuti", file=sys.stderr, flush=True)
    sys.stdout.buffer.flush()
    if sha.hexdigest() != sums[name]:
        sys.exit("SHA-256 diverso da quello pubblicato")
    print("SHA-256 corretto", file=sys.stderr)


main()
