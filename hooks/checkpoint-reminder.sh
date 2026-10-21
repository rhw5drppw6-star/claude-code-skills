#!/usr/bin/env bash
# Rappel /checkpoint : compte les prompts d'une session et, passé un seuil,
# injecte une note pour que Claude propose un checkpoint au bon moment.
# Hook UserPromptSubmit — son stdout est ajouté au contexte de Claude.

set -uo pipefail

SEUIL=40        # premier rappel après N prompts
INTERVALLE=25   # puis tous les N prompts

INPUT="$(cat)"
SESSION="$(printf '%s' "$INPUT" \
  | grep -o '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' \
  | sed 's/.*"\([^"]*\)"$/\1/')"
[ -n "$SESSION" ] || SESSION="default"

DIR="${TMPDIR:-/tmp}/claude-checkpoint-reminder"
mkdir -p "$DIR" 2>/dev/null || exit 0
COMPTEUR="$DIR/$SESSION.count"
DERNIER="$DIR/$SESSION.last"

N=$(( $(cat "$COMPTEUR" 2>/dev/null || echo 0) + 1 ))
printf '%s' "$N" > "$COMPTEUR"

[ "$N" -ge "$SEUIL" ] || exit 0

L=$(cat "$DERNIER" 2>/dev/null || echo 0)
[ $(( N - L )) -ge "$INTERVALLE" ] || exit 0
printf '%s' "$N" > "$DERNIER"

cat <<TXT
[rappel automatique] Cette session compte $N échanges. Si le travail arrive à un
point d'arrêt naturel, propose à l'utilisateur de lancer /checkpoint avant que le
contexte ne se compacte tout seul. Ne l'interromps pas au milieu d'une tâche, et
n'en reparle pas si le sujet vient d'être évoqué.
TXT

# Purge des sessions closes depuis plus de 7 jours.
find "$DIR" -type f -mtime +7 -delete 2>/dev/null || true
exit 0
