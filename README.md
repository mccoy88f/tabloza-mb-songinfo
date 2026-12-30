# tabloza-mb-songinfo

Archivio compatto dei dati liberi di [MusicBrainz](https://musicbrainz.org): dato titolo e artista restituisce titolo e
artista corretti, anno, durata, lingua, autori, nazioni delle edizioni e i codici per chiedere la copertina a [Cover Art Archive](https://coverartarchive.org).
Circa 37 milioni di brani in un solo file SQLite, ricostruito ogni mese da GitHub Actions.

*A compact, monthly SQLite build of the CC0 MusicBrainz core data: song + artist → year, length, language, writers and
Cover Art Archive release-group ids.*

## Scaricare

Nella pagina [Releases](../../releases/latest): `songinfo.sqlite.zst` (circa 1,8 GB, 4,4 GB aperto con `zstd -d`) e `manifest.json`,
con data dei dati, dimensioni e impronte SHA-256. Ogni versione ha per nome la data dei dati di MusicBrainz, per esempio `2026-12-29`;
`2026-12-29.2` è una nuova costruzione degli stessi dati.

## Contenuto

| Tabella | Colonne |
|---|---|
| `info` | `key`, `value`: formato, data dei dati, numero di brani |
| `nm` | `k` nome dell'artista pulito, con le parole in ordine alfabetico; `aid` artista; `p` 0 = nome, 1 = nome alternativo |
| `song` | `aid`, `tk` titolo pulito, `title`, `ac` nome da mostrare, `y` anno, `rg` `rg2` `rg3` dischi per la copertina, `work`, `n` numero di pubblicazioni, `len` durata in secondi della versione più pubblicata (dai dati del 30/12/2026), `countries` nazioni delle edizioni («IT,ES»), `mbid` codice MusicBrainz della registrazione più pubblicata (UUID, 16 byte) |
| `who` | nomi degli artisti noti (almeno 10 pubblicazioni) come si scrivono nei file, per riconoscere «stop dimentica t.ferro.mid»: `k` parole in ordine alfabetico, `aid` artista, `alias` 0 = nome intero, 1 = cognome o iniziale e cognome, 2 = solo il nome (dalla 2026-12-30.3) |
| `ac` | `id`, `name`: artista come scritto sul disco |
| `rg` | `id`, `gid`: codice del disco (UUID, 16 byte) |
| `work` | `id`, `authors`, `langs` |

«Pulito» = senza accenti, minuscolo, ogni gruppo di altri caratteri diventa uno spazio (`norm` in `build/check.py`).

```sql
select s.title, ac.name, s.y, lower(hex(rg.gid)), work.langs, work.authors
from nm join song s on s.aid = nm.aid and s.tk = 'albachiara'
join ac on ac.id = s.ac left join rg on rg.id = s.rg left join work on work.id = s.work
where nm.k = 'rossi vasco' order by nm.p, s.n desc limit 1;
```

Copertina: `https://coverartarchive.org/release-group/<codice>/front-500`. Se manca si prova con `rg2` e `rg3`.

## Come si costruisce

`.github/workflows/build.yml`, il giorno 1 di ogni mese o a mano: `fetch.py` scarica l'archivio e ne controlla l'impronta,
`extract.sh` tiene solo le colonne utili, `build.py` costruisce il file, `check.py` lo prova su un elenco di brani noti.
Se le prove non passano non si pubblica nulla. Restano le ultime 3 versioni.

## Licenza e fonti

- **Dati**: solo l'archivio principale di MusicBrainz (`mbdump.tar.bz2`), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
  Non si usano gli archivi supplementari (generi, voti, annotazioni), che hanno una licenza non commerciale.
- **Copertine**: qui non ce ne sono, solo i codici. Le immagini appartengono ai rispettivi proprietari.
- Progetto indipendente, non affiliato alla MetaBrainz Foundation. Se usi questi dati valuta di
  [sostenerla](https://metabrainz.org/donate).
