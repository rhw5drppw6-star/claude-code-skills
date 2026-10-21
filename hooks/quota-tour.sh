#!/usr/bin/env bash
# Hook UserPromptSubmit : marque le début de chaque tour avec le quota du moment,
# pour que budget-tokens mesure le coût réel d'un tour (écart entre deux marques).
cat >/dev/null
python3 -c '
import json, os, time
Q = os.path.expanduser("~/.claude/quota")
try: s = json.load(open(os.path.join(Q, "claude.json")))
except Exception: raise SystemExit
s["tour"] = int(time.time())
open(os.path.join(Q, "claude.log.jsonl"), "a").write(json.dumps(s) + "\n")
' 2>/dev/null
exit 0
