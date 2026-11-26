"""Tests de bin/codex-delegate avec un faux « codex » : aucun appel de modèle ni réseau."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "codex-delegate"

# Le faux CLI note ses arguments et son entrée, puis rejoue ce que le test a préparé.
FAUX_CODEX = """#!/bin/sh
printf '%s\\n' "$@" > "$FAUX_DIR/args"
cat > "$FAUX_DIR/stdin"
cat "$FAUX_DIR/flux"
cat "$FAUX_DIR/erreur" >&2
exit "$(cat "$FAUX_DIR/rc")"
"""


class CodexDelegateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        racine = Path(tmp.name)
        self.home = racine / "home"
        self.faux = racine / "faux"
        binaires = racine / "bin"
        for dossier in (self.home / ".codex-delegue", self.home / ".codex", self.faux, binaires):
            dossier.mkdir(parents=True)
        (self.home / ".codex-delegue" / "config.toml").write_text("")
        (self.home / ".codex" / "auth.json").write_text("{}")
        codex = binaires / "codex"
        codex.write_text(FAUX_CODEX)
        codex.chmod(0o755)
        self.quota = self.home / ".claude" / "quota" / "codex.json"
        # Environnement reconstruit : ni CODEX_* ni clé de l'appelant ne passent dans les tests.
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{binaires}{os.pathsep}{os.environ['PATH']}",
            "TMPDIR": str(racine),
            "FAUX_DIR": str(self.faux),
            "LANG": "en_US.UTF-8",
        }
        self.preparer("Bonjour du faux codex")

    def preparer(self, reponse=None, rc=0, erreur="", evenements=()):
        flux = [{"type": "thread.started", "thread_id": "fil-test"}]
        if reponse is not None:
            flux.append({"type": "item.completed", "item": {"type": "agent_message", "text": reponse}})
            flux.append({"type": "turn.completed", "usage": {
                "input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 7}})
        flux.extend(evenements)
        (self.faux / "flux").write_text("".join(json.dumps(e) + "\n" for e in flux), encoding="utf-8")
        (self.faux / "erreur").write_text(erreur, encoding="utf-8")
        (self.faux / "rc").write_text(str(rc))

    def lancer(self, *args):
        return subprocess.run(
            [str(SCRIPT), *args], env=self.env, cwd=self.faux, stdin=subprocess.DEVNULL,
            capture_output=True, encoding="utf-8", timeout=30)

    def appele(self):
        return (self.faux / "args").exists()

    def noter_quota(self, raz, modele="defaut"):
        self.quota.parent.mkdir(parents=True, exist_ok=True)
        self.quota.write_text(json.dumps({modele: {"raz": raz}}))

    def test_reponse_normale(self):
        r = self.lancer("dis bonjour")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("Bonjour du faux codex\n"), r.stdout)
        self.assertIn("--- codex: status=SUCCESS thread=fil-test", r.stdout)
        self.assertEqual((self.faux / "stdin").read_text(), "dis bonjour")
        [log] = (self.home / ".claude" / "codex-runs").glob("*.json")
        resume = json.loads(log.read_text())
        self.assertEqual(resume["status"], "SUCCESS")
        self.assertEqual(resume["usage"]["input_tokens"], 60)
        self.assertEqual(resume["usage"]["cache_read_tokens"], 40)
        self.assertFalse(self.quota.exists())

    def test_troncature(self):
        self.preparer("abcdefghijKLMNOP")
        r = self.lancer("-n", "10", "prompt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("abcdefghij\n…[tronqué : 16 caractères au total", r.stdout)
        self.assertNotIn("KLMNOP", r.stdout)

    def test_silencieux(self):
        r = self.lancer("-q", "prompt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "Bonjour du faux codex\n")

    def test_quota_deja_note(self):
        self.noter_quota(int(time.time()) + 3600)
        r = self.lancer("prompt")
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertIn("rien lancé", r.stderr)
        self.assertFalse(self.appele())

    def test_quota_expire(self):
        self.noter_quota(int(time.time()) - 60)
        r = self.lancer("prompt")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.appele())

    def test_quota_signale_pendant_le_run(self):
        self.preparer(rc=1, evenements=[{"type": "turn.failed", "error": {
            "message": "You've hit your usage limit, try again in 2 hours 5 minutes."}}])
        avant = int(time.time())
        r = self.lancer("-m", "modele-test", "prompt")
        apres = int(time.time())
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertTrue(self.appele())
        raz = json.loads(self.quota.read_text())["modele-test"]["raz"]
        self.assertGreaterEqual(raz, avant + 7500)
        self.assertLessEqual(raz, apres + 7500)
        # Le lancement suivant sur le même modèle n'appelle plus la CLI.
        (self.faux / "args").unlink()
        self.assertEqual(self.lancer("-m", "modele-test", "prompt").returncode, 75)
        self.assertFalse(self.appele())

    def test_quota_sur_stderr_sans_duree(self):
        self.preparer(rc=1, erreur="rate limit exceeded\n")
        avant = int(time.time())
        r = self.lancer("prompt")
        apres = int(time.time())
        self.assertEqual(r.returncode, 75, r.stderr)
        raz = json.loads(self.quota.read_text())["defaut"]["raz"]
        self.assertGreaterEqual(raz, avant + 3600)
        self.assertLessEqual(raz, apres + 3600)

    def test_echec_ordinaire(self):
        self.preparer(rc=3, erreur="panne quelconque\n")
        r = self.lancer("prompt")
        self.assertEqual(r.returncode, 3)
        self.assertIn("panne quelconque", r.stderr)
        self.assertFalse(self.quota.exists())


if __name__ == "__main__":
    unittest.main()
