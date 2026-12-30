#!/bin/bash
# Legge mbdump.tar.bz2 da stdin e lascia in $WORK solo tabelle e colonne utili.
set -euo pipefail
export WORK
tables="artist artist_alias artist_credit artist_credit_name recording track medium release release_country release_unknown_country release_group release_group_secondary_type_join work_language language iso_3166_1 link link_type l_recording_work l_artist_work"
lbzip2 -dc | tar -x --to-command="$(cd "$(dirname "$0")" && pwd)/cut.sh" TIMESTAMP $(printf 'mbdump/%s ' $tables)
for t in TIMESTAMP $tables; do [ -s "$WORK/$t" ] || { echo "manca $t" >&2; exit 1; }; done
