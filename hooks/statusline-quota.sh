#!/usr/bin/env bash
# Barre d'état Claude Code : affiche le quota (fenêtres 5 h et 7 j) et le contexte,
# et en garde un relevé pour budget-tokens (~/.claude/quota/claude.json + claude.log.jsonl).
# Filet de sécurité : à 98 % d'une fenêtre, pose une reprise automatique de la session
# à l'heure de remise à zéro (planifier-reprise ; clé unique par fenêtre, jamais doublée).

python3 -I -c '
import json, os, sys, time, subprocess, shutil
d = json.load(sys.stdin)
Q = os.path.expanduser("~/.claude/quota"); os.makedirs(Q, exist_ok=True)
rl = d.get("rate_limits") or {}
f5, f7 = rl.get("five_hour") or {}, rl.get("seven_day") or {}
ctx = (d.get("context_window") or {}).get("used_percentage")
now = int(time.time())
snap = {"ts": now, "session": d.get("session_id"), "cwd": d.get("cwd"),
        "cinq_h": f5.get("used_percentage"), "cinq_h_raz": f5.get("resets_at"),
        "sept_j": f7.get("used_percentage"), "sept_j_raz": f7.get("resets_at"), "contexte": ctx}
if rl:
    p = os.path.join(Q, "claude.json")
    try: avant = json.load(open(p))
    except Exception: avant = {}
    open(p + ".tmp", "w").write(json.dumps(snap)); os.replace(p + ".tmp", p)
    if (avant.get("cinq_h"), avant.get("sept_j")) != (snap["cinq_h"], snap["sept_j"]):
        open(os.path.join(Q, "claude.log.jsonl"), "a").write(json.dumps(snap) + "\n")
    for pct, raz in ((snap["sept_j"], snap["sept_j_raz"]), (snap["cinq_h"], snap["cinq_h_raz"])):
        if pct is not None and raz and pct >= 98 and d.get("session_id"):
            cle = "claude-%d" % raz
            if not os.path.exists(os.path.expanduser("~/.claude/quota/reprises/%s/quand" % cle)):
                try:
                    subprocess.Popen([shutil.which("planifier-reprise") or os.path.expanduser("~/.local/bin/planifier-reprise"), "--quand", str(raz + 120),
                        "--dossier", d.get("cwd") or os.getcwd(), "--cle", cle, "--reprendre-session", d["session_id"]],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                except OSError:
                    pass
            break
def h(e, jour):
    if not e:
        return "?"
    t = time.localtime(e)
    return ("lun mar mer jeu ven sam dim".split()[t.tm_wday] + " " if jour else "") + time.strftime("%H:%M", t)
def c(pct):
    return "\033[31m" if pct >= 90 else "\033[33m" if pct >= 70 else "\033[32m"
morceaux = []
if f5.get("used_percentage") is not None:
    morceaux.append("%s5h %d%%\033[0m ↻%s" % (c(f5["used_percentage"]), f5["used_percentage"], h(f5.get("resets_at"), False)))
if f7.get("used_percentage") is not None:
    morceaux.append("%s7j %d%%\033[0m ↻%s" % (c(f7["used_percentage"]), f7["used_percentage"], h(f7.get("resets_at"), True)))
if not morceaux:
    morceaux.append("quota n/d")
if ctx is not None:
    morceaux.append("ctx %d%%" % ctx)
print(" · ".join(morceaux))
' 2>/dev/null || echo "quota n/d"
