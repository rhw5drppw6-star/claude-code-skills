"""python3 -m unittest discover tests — dossier personnel jetable, aucun modèle appelé."""
import os, subprocess, tempfile, unittest
from pathlib import Path
OUTIL = Path(__file__).resolve().parent.parent / 'bin/skills-modeles'
SOURCE = OUTIL.parent.parent / 'skills'
NOMS = sorted(d.name for d in SOURCE.iterdir() if (d / 'SKILL.md').is_file())

class Interrupteur(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.h = Path(self.t.name)
        for d in ('.claude/skills', '.codex/skills', '.codex-delegue', '.gemini/config'): (self.h / d).mkdir(parents=True)
    def tearDown(self): self.t.cleanup()
    def lancer(self, *a, outil=OUTIL):
        r = subprocess.run([str(outil), *a], env={**os.environ, 'HOME': str(self.h)}, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    def dossiers(self): return [self.h / x for x in ('.claude/skills', '.codex/skills', '.codex-delegue/skills', '.gemini/config/skills')]

    def test_tous_puis_retrait(self):
        self.assertEqual(self.lancer('activer', 'tous')[0], 0)
        for d in self.dossiers():
            for n in NOMS:
                soi = (n == 'codex' and '.codex' in str(d)) or (n == 'agy' and '.gemini' in str(d)) or (n == 'claude' and '.claude' in str(d))
                self.assertEqual((d / n / 'SKILL.md').is_file(), not soi, f'{d} {n}')
        self.assertEqual(self.lancer('retirer', 'tous')[0], 0)
        for d in self.dossiers(): self.assertEqual(os.listdir(d), [])
        for n in NOMS: self.assertTrue((SOURCE / n / 'SKILL.md').is_file(), 'la source ne bouge pas')

    def test_un_skill_un_modele(self):
        self.lancer('activer', 'stagiaire', 'codex')
        self.assertTrue((self.h / '.codex/skills/stagiaire').is_symlink()); self.assertTrue((self.h / '.codex-delegue/skills/stagiaire').is_symlink())
        self.assertFalse((self.h / '.claude/skills/stagiaire').exists()); self.assertEqual(os.listdir(self.h / '.codex/skills'), ['stagiaire'])
        self.lancer('activer', 'codex', 'codex'); self.assertTrue((self.h / '.codex/skills/codex').is_symlink())

    def test_copie_rangee_puis_reprise(self):
        c = self.h / '.claude/skills/agy'; c.mkdir(); (c / 'SKILL.md').write_text('version adaptée')
        self.lancer('activer', 'agy', 'claude'); self.assertFalse(c.is_symlink())
        self.lancer('retirer', 'agy', 'claude'); self.assertFalse(c.exists())
        self.assertEqual((self.h / '.claude/skills-inactifs/agy/SKILL.md').read_text(), 'version adaptée')
        self.lancer('activer', 'agy', 'claude'); self.assertEqual((c / 'SKILL.md').read_text(), 'version adaptée')

    def test_refus_sans_perte(self):
        (self.h / 'autre').mkdir(); l = self.h / '.claude/skills/agy'; l.symlink_to(self.h / 'autre')
        for a in ('activer', 'retirer'): self.assertEqual(self.lancer(a, 'agy', 'claude')[0], 1); self.assertEqual(os.readlink(l), str(self.h / 'autre'))
        for d, t in (('skills/stagiaire', 'neuf'), ('skills-inactifs/stagiaire', 'vieux')):
            p = self.h / '.claude' / d; p.mkdir(parents=True); (p / 'SKILL.md').write_text(t)
        self.assertEqual(self.lancer('retirer', 'stagiaire', 'claude')[0], 1)
        self.assertEqual((self.h / '.claude/skills/stagiaire/SKILL.md').read_text(), 'neuf'); self.assertEqual((self.h / '.claude/skills-inactifs/stagiaire/SKILL.md').read_text(), 'vieux')

    def test_autres_skills_et_arguments(self):
        p = self.h / '.claude/skills/perso'; p.mkdir(); (p / 'SKILL.md').write_text('x')
        self.lancer('activer', 'tous'); self.lancer('retirer', 'tous'); self.assertTrue((p / 'SKILL.md').is_file())
        for a in (('activer', '../x'), ('activer', 'inconnu'), ('retirer', 'tous', 'gpt'), ('activer',), ('effacer', 'tous')): self.assertEqual(self.lancer(*a)[0], 2, a)
        self.assertIn('retiré', self.lancer()[1])

    def test_lance_par_un_lien(self):
        l = self.h / 'skills-modeles'; l.symlink_to(OUTIL)
        self.assertEqual(self.lancer('activer', 'stagiaire', 'agy', outil=l)[0], 0)
        self.assertTrue((self.h / '.gemini/config/skills/stagiaire/SKILL.md').is_file())
if __name__ == '__main__': unittest.main()
