"""Tests de bin/agy-delegate avec un faux « agy » : ni modèle ni réseau."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "agy-delegate"
MODELE = "modele-de-test"

# Le faux agy note chaque appel puis rejoue la sortie préparée par le test.
FAUX_AGY = """#!/bin/sh
printf '%s\\n' "$@" >> "$FAUX_DIR/appels"
cat "$FAUX_DIR/stdout"
cat "$FAUX_DIR/stderr" >&2
exit "$(cat "$FAUX_DIR/rc")"
"""


class AgyDelegateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        racine = Path(tmp.name)
        self.home = racine / "home"
        self.faux = racine / "faux"
        self.travail = racine / "travail"
        for dossier in (self.home, self.faux, self.travail):
            dossier.mkdir()
        agy = self.faux / "agy"
        agy.write_text(FAUX_AGY, encoding="utf-8")
        agy.chmod(0o755)
        self.quota = self.home / ".claude" / "quota" / "agy.json"
        self.autorisation = self.home / ".claude" / "atelier" / "agy-auto-autorise"
        self.autorisation.parent.mkdir(parents=True)
        self.autorisation.write_text("test\n", encoding="utf-8")
        self.preparer("Bonjour")

    def preparer(self, reponse, stderr="", rc=0, stdout=None):
        if stdout is None:
            stdout = json.dumps({
                "response": reponse,
                "status": "SUCCESS",
                "conversation_id": "conv-123",
                "duration_seconds": 2,
                "usage": {"input_tokens": 11, "output_tokens": 7},
            }) + "\n"
        (self.faux / "stdout").write_text(stdout, encoding="utf-8")
        (self.faux / "stderr").write_text(stderr, encoding="utf-8")
        (self.faux / "rc").write_text(str(rc), encoding="utf-8")

    def lancer(self, *options, env_en_plus=None):
        # Environnement reconstruit : aucune variable AGY_* de l'appelant.
        env = {
            "HOME": str(self.home),
            "PATH": f"{self.faux}{os.pathsep}{os.environ.get('PATH', os.defpath)}",
            "FAUX_DIR": str(self.faux),
            "TMPDIR": tempfile.gettempdir(),
            "LANG": "en_US.UTF-8",
            **(env_en_plus or {}),
        }
        return subprocess.run(
            ["bash", str(SCRIPT), "-m", MODELE, *options, "la consigne"],
            cwd=self.travail, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, encoding="utf-8", timeout=60,
        )

    def noter_quota(self, raz, modele=MODELE):
        self.quota.parent.mkdir(parents=True, exist_ok=True)
        self.quota.write_text(json.dumps({modele: {"raz": raz}}), encoding="utf-8")

    def agy_appele(self):
        return (self.faux / "appels").exists()

    def test_coupe_sans_autorisation_du_porteur(self):
        self.autorisation.unlink()
        r = self.lancer()
        self.assertEqual(r.returncode, 78, r.stderr)
        self.assertIn("appels automatiques vers Antigravity désactivés", r.stderr)
        self.assertFalse(self.agy_appele(), "agy ne doit pas être lancé")
        r = self.lancer(env_en_plus={"AGY_IGNORER_QUOTA": "1", "AGY_AUTORISATION": "/etc/hosts"})
        self.assertEqual(r.returncode, 78, "aucune variable ne lève le verrou")

    def test_reponse_normale(self):
        r = self.lancer()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[0], "Bonjour")
        self.assertIn("--- agy: status=SUCCESS conv=conv-123", r.stdout)
        self.assertIn("tokens in=11 out=7", r.stdout)
        appels = (self.faux / "appels").read_text(encoding="utf-8").splitlines()
        self.assertIn(MODELE, appels)
        self.assertIn("-p=la consigne", appels)
        archives = self.home / ".claude" / "agy-runs"
        consigne, = archives.glob("*.prompt.md")
        self.assertEqual(consigne.read_text(encoding="utf-8"), "la consigne\n")
        self.assertFalse(self.quota.exists())

    def test_troncature_par_n(self):
        self.preparer("abcdefghij" + "KLMNOP")
        r = self.lancer("-n", "10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[0], "abcdefghij")
        self.assertIn("[tronqué : 16 caractères au total", r.stdout)
        self.assertNotIn("KLMNOP", r.stdout)

    def test_q_supprime_le_pied_de_page(self):
        r = self.lancer("-q")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "Bonjour\n")

    def test_quota_deja_note_sans_appeler_agy(self):
        raz = int(time.time()) + 3600
        self.noter_quota(raz)
        r = self.lancer()
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertIn(f"raz={raz}", r.stderr)
        self.assertIn("rien lancé", r.stderr)
        self.assertFalse(self.agy_appele())

    def test_quota_note_ignore_sur_demande(self):
        self.noter_quota(int(time.time()) + 3600)
        r = self.lancer(env_en_plus={"AGY_IGNORER_QUOTA": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.agy_appele())

    def test_quota_perime_ou_autre_modele_ne_bloque_pas(self):
        for raz, modele in ((int(time.time()) - 60, MODELE),
                            (int(time.time()) + 3600, "autre-modele")):
            with self.subTest(modele=modele, raz=raz):
                self.noter_quota(raz, modele)
                (self.faux / "appels").unlink(missing_ok=True)
                r = self.lancer()
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertTrue(self.agy_appele())

    def test_quota_signale_pendant_le_run(self):
        self.noter_quota(1, "autre-modele")
        self.preparer("", stderr="Error: quota reached. Resets in 1h2m3s\n",
                      rc=1, stdout="")
        avant = int(time.time())
        r = self.lancer()
        apres = int(time.time())
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertTrue(self.agy_appele())
        donnees = json.loads(self.quota.read_text(encoding="utf-8"))
        delai = 3600 + 2 * 60 + 3
        self.assertGreaterEqual(donnees[MODELE]["raz"], avant + delai)
        self.assertLessEqual(donnees[MODELE]["raz"], apres + delai)
        self.assertIn(f"raz={donnees[MODELE]['raz']}", r.stderr)
        self.assertEqual(donnees["autre-modele"], {"raz": 1})

    def test_echec_de_agy_propage_le_code(self):
        self.preparer("", stderr="panne simulée\n", rc=3, stdout="")
        r = self.lancer()
        self.assertEqual(r.returncode, 3)
        self.assertIn("panne simulée", r.stderr)
        self.assertFalse(self.quota.exists())


if __name__ == "__main__":
    unittest.main()
