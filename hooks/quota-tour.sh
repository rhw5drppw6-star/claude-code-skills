#!/usr/bin/env bash
# Hook UserPromptSubmit : marque le début de chaque tour avec le quota du moment,
# pour que budget-tokens mesure le coût réel d'un tour (écart entre deux marques).
# Un relevé de plus de 15 min n'est pas « du moment » (barre d'état absente, p. ex. dans l'app de bureau) :
# le recopier ferait croire à des tours gratuits. On n'écrit alors rien.
cat >/dev/null
python3 -I -c '
import json, os, time
Q = os.path.expanduser("~/.claude/quota")
try: s = json.load(open(os.path.join(Q, "claude.json")))
except Exception: raise SystemExit
if time.time() - s.get("ts", 0) > 900: raise SystemExit
s["tour"] = int(time.time())
open(os.path.join(Q, "claude.log.jsonl"), "a").write(json.dumps(s) + "\n")
' 2>/dev/null
exit 0
