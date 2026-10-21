#!/usr/bin/env bash
#
# claude-clean.sh — Boucle "checkpoint" pour Claude Code.
#
# Lance Claude Code. Quand la session se termine, si la commande /checkpoint a
# déposé un fichier _clear_trigger.txt dans le dossier courant, le script relance
# Claude dans une session NEUVE en lui injectant ce fichier comme prompt initial.
#
# Remote Control : chaque session est lancée avec --remote-control, ce qui la
# rend pilotable depuis l'app Claude sur téléphone ou claude.ai/code. Le nom
# affiché là-bas est celui du dossier courant. CL_NO_RC=1 pour désactiver.
#
# Usage :  cl                 (dans le dossier du projet)
#          cl --model opus    (les arguments sont passés au premier lancement)
#          CL_NO_RC=1 cl      (sans Remote Control)
#          CL_FULL=1 cl       (permissions totales, pour piloter sans écran)
#
# Relance automatique : le hook Stop ~/.claude/hooks/checkpoint-relance.sh ferme
# la session dès que /checkpoint a écrit le trigger ; la boucle ci-dessous la
# relance aussitôt à neuf avec ce prompt (équivaut à /clear + coller le prompt).
# CL_DELAI_RELANCE=<s> règle le délai (5 s par défaut) ; supprimer le trigger
# pendant ce délai annule la relance.

set -uo pipefail

TRIGGER="_clear_trigger.txt"
ARCHIVE_DIR=".claude/checkpoints"
CYCLE=0

# Lus par /checkpoint (où écrire le trigger) et par le hook Stop (quelle session fermer).
export CLAUDE_CLEAN_TRIGGER="$PWD/$TRIGGER"
export CLAUDE_CLEAN_PID=$$

# Remote Control activé par défaut ; le nom de session est celui du dossier.
RC_ARGS=()
if [ -z "${CL_NO_RC:-}" ]; then
  RC_ARGS=(--remote-control "$(basename "$PWD")")
fi

# Permissions totales sur demande seulement : CL_FULL=1 (session pilotée à
# distance, sans personne devant l'écran pour répondre aux prompts). Sans lui,
# le mode de permissions des settings s'applique.
PERM_ARGS=()
if [ -n "${CL_FULL:-}" ]; then
  PERM_ARGS=(--permission-mode bypassPermissions)
fi

# Anti-veille : caffeinate suit ce processus et s'arrête avec lui.
# CL_NO_CAFFEINE=1 pour désactiver.
if [ -z "${CL_NO_CAFFEINE:-}" ] && command -v caffeinate >/dev/null; then
  caffeinate -ims -w $$ &   # sans -d : l'écran peut s'éteindre
fi

# Sécurité : on ne repart jamais sur un trigger périmé laissé par une session passée.
if [ -f "$TRIGGER" ]; then
  printf '\033[33m[claude-clean] Un %s existe déjà, il est archivé et ignoré.\033[0m\n' "$TRIGGER"
  mkdir -p "$ARCHIVE_DIR"
  mv "$TRIGGER" "$ARCHIVE_DIR/stale-$(date +%Y%m%d-%H%M%S).txt"
fi

claude ${RC_ARGS[@]+"${RC_ARGS[@]}"} ${PERM_ARGS[@]+"${PERM_ARGS[@]}"} "$@"

while [ -f "$TRIGGER" ]; do
  CYCLE=$((CYCLE + 1))
  PROMPT="$(cat "$TRIGGER")"

  if [ -z "${PROMPT//[[:space:]]/}" ]; then
    printf '\033[33m[claude-clean] %s est vide, arrêt.\033[0m\n' "$TRIGGER"
    rm -f "$TRIGGER"
    break
  fi

  # On archive plutôt que de supprimer : le fil des checkpoints reste relisible.
  mkdir -p "$ARCHIVE_DIR"
  mv "$TRIGGER" "$ARCHIVE_DIR/$(date +%Y%m%d-%H%M%S).txt"

  # Une session fermée par signal peut laisser le terminal en mode brut.
  stty sane 2>/dev/null || true

  printf '\n\033[36m[claude-clean] Checkpoint #%d — nouvelle session avec contexte propre.\033[0m\n' "$CYCLE"
  printf '\033[2m(Ctrl+C maintenant pour interrompre la boucle)\033[0m\n\n'

  claude ${RC_ARGS[@]+"${RC_ARGS[@]}"} ${PERM_ARGS[@]+"${PERM_ARGS[@]}"} "$PROMPT"
done

printf '\n\033[32m[claude-clean] Terminé (%d checkpoint(s)).\033[0m\n' "$CYCLE"
