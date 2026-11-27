"""Tests de bin/openrouter-delegate avec un faux OpenRouter local : ni réseau, ni vraie clé, ni dépense."""
import json, os, subprocess, sys, tempfile, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "openrouter-delegate"
CLE_FACTICE = "cle-factice-de-test-0123456789"
MODELES = {"data": [
    {"id": "gratuit/modele:free", "pricing": {"prompt": "0", "completion": "0"}},
    {"id": "piege/payant-deguise:free", "pricing": {"prompt": "0.000002", "completion": "0.000004"}},
    {"id": "payant/modele", "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
]}


class Faux(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def repondre(self, code, corps, entetes=None):
        b = json.dumps(corps).encode()
        self.send_response(code)
        for k, v in (entetes or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self.server.appels.append(("GET", self.path, self.headers.get("Authorization"), None))
        self.repondre(200, MODELES)

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.appels.append(("POST", self.path, self.headers.get("Authorization"), corps))
        mode = self.server.mode
        if mode == "402":
            return self.repondre(402, {"error": {"message": "Insufficient credits"}})
        if mode == "429":
            return self.repondre(429, {"error": {"message": "Rate limit"}}, {"Retry-After": "120"})
        self.repondre(200, {"model": corps["model"], "choices": [{"message": {"content": "Réponse PAPILLON"}}],
                            "usage": {"prompt_tokens": 12, "completion_tokens": 3}})


class OpenRouterDelegate(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.home = Path(self.t.name)
        (self.home / ".config" / "cles-api").mkdir(parents=True)
        self.cle = self.home / ".config" / "cles-api" / "atelier-openrouter.env"
        self.cle.write_text(f"# test\nOPENROUTER_API_KEY={CLE_FACTICE}\n")
        self.srv = HTTPServer(("127.0.0.1", 0), Faux); self.srv.appels = []; self.srv.mode = "ok"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.shutdown)

    def lancer(self, *args, env=None):
        e = {"HOME": str(self.home), "PATH": os.environ["PATH"], "LANG": "fr_FR.UTF-8",
             "OPENROUTER_BASE_URL": f"http://127.0.0.1:{self.srv.server_port}/api/v1", **(env or {})}
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, env=e, timeout=60)

    def posts(self):
        return [a for a in self.srv.appels if a[0] == "POST"]

    def test_reponse_et_archive_sans_la_cle(self):
        r = self.lancer("-m", "gratuit/modele:free", "Résume : le ciel est bleu.")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Réponse PAPILLON", r.stdout); self.assertIn("tokens in=12 out=3", r.stdout)
        (meth, chemin, auth, corps), = self.posts()
        self.assertEqual((chemin, auth), ("/api/v1/chat/completions", f"Bearer {CLE_FACTICE}"))
        self.assertEqual(corps["model"], "gratuit/modele:free")
        runs = list((self.home / ".claude" / "openrouter-runs").iterdir())
        self.assertEqual(len(runs), 2)
        for f in runs:
            self.assertNotIn(CLE_FACTICE, f.read_text(), "la clé n'est jamais archivée")
            self.assertEqual(oct(f.stat().st_mode & 0o777), "0o600")
        self.assertNotIn(CLE_FACTICE, r.stdout + r.stderr)
        self.assertEqual(json.loads((self.home / ".claude/quota/openrouter.json").read_text())["appels"], 1)

    def test_modeles_payants_refuses_sans_appel(self):
        r = self.lancer("-m", "payant/modele", "Bonjour")
        self.assertEqual(r.returncode, 78)
        self.assertEqual(self.srv.appels, [], "sans « :free », refus avant même de consulter OpenRouter")
        for m in ("payant/modele", "piege/payant-deguise:free", "inconnu/absent:free"):
            r = self.lancer("-m", m, "Bonjour")
            self.assertEqual(r.returncode, 78, (m, r.stderr)); self.assertIn("modèle refusé", r.stderr)
        self.assertEqual(self.posts(), [], "aucun appel facturable n'est parti")

    def test_402_refuse(self):
        self.srv.mode = "402"
        r = self.lancer("-m", "gratuit/modele:free", "Bonjour")
        self.assertEqual(r.returncode, 78); self.assertIn("402", r.stderr)

    def test_429_bloque_jusqu_a_la_remise(self):
        self.srv.mode = "429"
        r = self.lancer("-m", "gratuit/modele:free", "Bonjour")
        self.assertEqual(r.returncode, 75)
        self.srv.mode = "ok"
        r = self.lancer("-m", "gratuit/modele:free", "Bonjour")
        self.assertEqual(r.returncode, 75, "bloqué tant que la remise n'est pas passée"); self.assertEqual(len(self.posts()), 1)

    def test_plafond_journalier(self):
        for i in range(2):
            self.assertEqual(self.lancer("-m", "gratuit/modele:free", f"m{i}", env={"OPENROUTER_MAX_JOUR": "2"}).returncode, 0)
        r = self.lancer("-m", "gratuit/modele:free", "de trop", env={"OPENROUTER_MAX_JOUR": "2"})
        self.assertEqual(r.returncode, 75); self.assertEqual(len(self.posts()), 2)

    def test_contenu_sensible_refuse_sans_appel(self):
        for c in ("voici sk-or-v1-0123456789abcdef0123456789abcdef", "lis One Objectif/5 - Personnel/x", "~/.config/cles-api/atelier"):
            self.assertEqual(self.lancer("-m", "gratuit/modele:free", c).returncode, 78, c)
        self.assertEqual(self.srv.appels, [])

    def test_cle_absente_et_adresse_distante(self):
        self.cle.unlink()
        r = self.lancer("-m", "gratuit/modele:free", "Bonjour")
        self.assertEqual(r.returncode, 78); self.assertIn("clé absente", r.stderr)
        self.cle.write_text(f"OPENROUTER_API_KEY={CLE_FACTICE}\n")
        r = self.lancer("Bonjour", env={"OPENROUTER_BASE_URL": "https://attaquant.example/api/v1"})
        self.assertEqual(r.returncode, 2); self.assertIn("refusée", r.stderr)
        self.assertEqual(self.posts(), [])

    def test_options_des_autres_delegues_acceptees(self):
        f = self.home / "consigne.md"; f.write_text("Trie ces mots : b, a.")
        r = self.lancer("-q", "-d", str(self.home), "-S", "read-only", "-N", "-e", "low", "-m", "gratuit/modele:free", "-f", str(f))
        self.assertEqual(r.returncode, 0, r.stderr); self.assertNotIn("--- openrouter", r.stdout)


if __name__ == "__main__":
    unittest.main()
