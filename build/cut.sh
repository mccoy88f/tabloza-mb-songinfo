#!/bin/bash
# Chiamato da tar per ogni file: tiene solo le colonne che servono (lo schema è quello di MusicBrainz).
set -euo pipefail
t=${TAR_FILENAME#mbdump/}
case $t in
  TIMESTAMP) cat > "$WORK/$t"; exit;;
  artist) f=1,3,12;; iso_3166_1) f=1,2;; artist_alias) f=2,3;; artist_credit) f=1,2;; artist_credit_name) f=1-4;;
  recording) f=1,3-5;; track) f=3,4;; medium) f=1,2;; release) f=1,5,6;;
  release_country) f=1-5;; release_unknown_country) f=1-4;;
  release_group) f=1-5;; release_group_secondary_type_join) f=1;;
  work_language) f=1,2;; language) f=1,4,5,7;; link) f=1,2;; link_type) f=1,7;;
  l_recording_work|l_artist_work) f=2-4;;
  *) echo "file inatteso: $t" >&2; exit 1;;
esac
cut -f "$f" > "$WORK/$t"
