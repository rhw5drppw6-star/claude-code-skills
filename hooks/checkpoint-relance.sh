#!/usr/bin/env bash
# Relance à neuf après /checkpoint : hook Stop.
# Si la session tourne sous cl (~/bin/claude-clean.sh) et que /checkpoint vient
# d'écrire le trigger, ferme la session après un court délai ; cl la relance
# aussitôt avec le trigger comme prompt initial (équivaut à /clear + coller).
# Hors de cl (variables absentes), ne fait rien.

set -uo pipefail
cat >/dev/null   # entrée JSON du hook, inutile ici

TRIGGER="${CLAUDE_CLEAN_TRIGGER:-}"
PID_CL="${CLAUDE_CLEAN_PID:-}"
DELAI="${CL_DELAI_RELANCE:-5}"

[ -n "$TRIGGER" ] && [ -n "$PID_CL" ] || exit 0
[ -s "$TRIGGER" ] || exit 0
kill -0 "$PID_CL" 2>/dev/null || exit 0

# Détaché : le hook rend la main tout de suite, la fermeture vient après le délai.
# Seul le processus claude enfant de cl est visé (pas caffeinate, son frère).
nohup bash -c '
  sleep "$1"
  [ -s "$2" ] || exit 0   # trigger supprimé pendant le délai : relance annulée
  pkill -TERM -P "$3" -f "^claude( |$)"
' _ "$DELAI" "$TRIGGER" "$PID_CL" >/dev/null 2>&1 &

printf '{"systemMessage": "Checkpoint écrit : la session repart à zéro dans %s s avec ce prompt (supprimer %s pour annuler)."}\n' \
  "$DELAI" "$(basename "$TRIGGER")"
exit 0
