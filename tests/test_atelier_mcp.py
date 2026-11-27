"""Tests d'atelier-mcp sans modèle : faux délégués, dossier de tâches temporaire."""
import json, os, subprocess, tempfile, time, unittest
from pathlib import Path

OUTIL = Path(__file__).resolve().parent.parent / 'bin' / 'atelier-mcp'
FAUX = '''#!/bin/sh
C="$(cat "$(echo "$@" | sed 's/.*-f //; s/ .*//')")"
case "$C" in *QUOTA*) echo "quota atteint" >&2; exit 75;; esac
case "$C" in *DORT*) sleep 30;; esac
echo "nom=$(basename "$0") prof=$ATELIER_PROFONDEUR cle=${ANTHROPIC_API_KEY:-aucune} pwd=$(pwd -P)"
echo "args=$*"
echo "consigne=$(cat "$(echo "$@" | sed 's/.*-f //; s/ .*//')")"
'''
# Faux claude : « agents --json » rend la liste de $FAUX_VIVANTS ; le reste est noté dans $FAUX_LOG (arguments, dossier).
FAUX_CLAUDE = '''#!/bin/sh
if [ "$1" = agents ]; then cat "${FAUX_VIVANTS:-/dev/null}" 2>/dev/null || echo '[]'; exit 0; fi
printf '%s\\n' "pwd=$(pwd -P) cle=${ANTHROPIC_API_KEY:-aucune} prof=${ATELIER_PROFONDEUR:-aucune}" "$@" >> "${FAUX_LOG:-/dev/null}"
echo "backgrounded · faux"
'''
SID = '0123abcd-4567-89ab-cdef-0123456789ab'

class Atelier(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); r = Path(os.path.realpath(self.t.name))
        self.bin, self.taches, self.projet = r / 'bin', r / 'taches', r / 'projets' / 'p1'
        self.bin.mkdir(); self.projet.mkdir(parents=True)
        (r / 'projets' / 'secret').mkdir(); self.interdits = r / 'interdits.txt'
        self.interdits.write_text(f"# test\n{r / 'projets' / 'secret'}\n")
        self.parent = r / 'projets'
        self.repart, self.quota = r / 'atelier' / 'repartition.json', r / 'quota'; self.quota.mkdir()
        for n in ('claude-delegate', 'codex-delegate', 'agy-delegate', 'openrouter-delegate'):
            f = self.bin / n; f.write_text(FAUX); f.chmod(0o755)
        f = self.bin / 'claude'; f.write_text(FAUX_CLAUDE); f.chmod(0o755)
        self.log, self.vivants = r / 'claude.log', r / 'vivants.json'
        self.agy_ok = r / 'agy-auto-autorise'; self.agy_ok.write_text('test\n')
    def tearDown(self):
        for t in self.taches.glob('*/meta.json'):
            m = json.loads(t.read_text())
            try: os.killpg(m['pid'], 9)
            except OSError: pass
        self.t.cleanup()

    def session(self, *msgs, **env):
        e = dict(os.environ, ATELIER_BIN=str(self.bin), ATELIER_TACHES=str(self.taches), ATELIER_INTERDITS=str(self.interdits),
                 ATELIER_REPARTITION=str(self.repart), ATELIER_QUOTA_DIR=str(self.quota), ATELIER_AGY_AUTORISATION=str(self.agy_ok),
                 ANTHROPIC_API_KEY='cle-de-test', **env)
        for k in ('ATELIER_PROFONDEUR', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_CODE_ENTRYPOINT'): e.pop(k, None)
        e.update(FAUX_LOG=str(self.log), FAUX_VIVANTS=str(self.vivants)); e.update(env)
        entree = [{'jsonrpc': '2.0', 'id': 0, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18'}},
                  {'jsonrpc': '2.0', 'method': 'notifications/initialized'}]
        entree += [{'jsonrpc': '2.0', 'id': i + 1, **m} for i, m in enumerate(msgs)]
        r = subprocess.run([str(OUTIL)], input='\n'.join(json.dumps(m) for m in entree) + '\n', capture_output=True, text=True, env=e, timeout=120)
        reps = [json.loads(l) for l in r.stdout.splitlines()]
        self.assertEqual(reps[0]['result']['serverInfo']['name'], 'atelier')
        self.assertEqual(len(reps), len(msgs) + 1, 'une réponse par requête, aucune pour la notification')
        return reps[1:]
    def appel(self, nom, **args):
        return {'method': 'tools/call', 'params': {'name': nom, 'arguments': args}}
    def texte(self, rep):
        return rep['result']['content'][0]['text'], rep['result'].get('isError', False)
    def lancer(self, **a):
        t, err = self.texte(self.session(self.appel('deleguer', **a))[0])
        self.assertFalse(err, t); return json.loads(t)['id']
    def suivre(self, tid, att=20):
        t, err = self.texte(self.session(self.appel('suivre', id=tid, attendre_secondes=att))[0])
        return json.loads(t)

    def test_outils(self):
        r = self.session({'method': 'tools/list'})[0]
        self.assertEqual({o['name'] for o in r['result']['tools']}, {'deleguer', 'choisir', 'suivre', 'lister', 'annuler', 'quotas'})

    def test_agy_coupe_par_defaut(self):
        self.agy_ok.unlink()
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='agy', consigne='Explore le dossier.', dossier=str(self.projet)))[0])
        self.assertTrue(err); self.assertIn('appels automatiques désactivés', t)
        self.assertFalse(self.taches.exists() and any(self.taches.iterdir()), 'aucune tâche créée, aucun processus lancé')
        c, err = self.choix(role='exploration'); self.assertFalse(err, c)
        self.assertNotEqual(c['fournisseur'], 'agy'); self.assertIn('agy écarté', c['pourquoi'][0])
        self.bloquer('claude-delegue'); self.bloquer('codex', 'defaut')
        t, err = self.choix(role='cadrage', accepter_repli=True); self.assertTrue(err); self.assertNotIn('Remplaçant disponible : agy', t)

    def test_openrouter_lecture_seule_et_role_simple(self):
        s = self.suivre(self.lancer(fournisseur='openrouter', consigne='Reformule cette phrase simple.', dossier=str(self.projet), web=True))
        self.assertEqual(s['etat'], 'terminee'); self.assertIn('nom=openrouter-delegate', s['reponse'])
        self.assertNotIn('-S ', s['reponse']); self.assertNotIn(' -N', s['reponse']); self.assertIn('fournisseur tiers', s['avertissement'])
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='openrouter', mode='ecriture', consigne='Écris un fichier.', dossier=str(self.projet)))[0])
        self.assertTrue(err); self.assertIn('lecture seulement', t)
        c, err = self.choix(role='simple'); self.assertFalse(err, c); self.assertEqual(c['fournisseur'], 'openrouter')
        (self.quota / 'openrouter.json').write_text(json.dumps({'jour': time.strftime('%Y-%m-%d'), 'appels': 45}))
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='openrouter', consigne='Encore une fois.', dossier=str(self.projet)))[0])
        self.assertTrue(err); self.assertIn('appels gratuits', t)
        t, err = self.choix(role='simple'); self.assertTrue(err); self.assertIn('Remplaçant disponible : claude', t)

    def test_claude_lecture(self):
        s = self.suivre(self.lancer(fournisseur='claude', consigne='Relis ce projet et dis-moi tout.', dossier=str(self.projet)))
        self.assertEqual(s['etat'], 'terminee'); r = s['reponse']
        self.assertIn('nom=claude-delegate prof=1 cle=aucune', r)
        self.assertIn(f'pwd={self.projet}', r); self.assertIn('-S read-only', r); self.assertIn(f'-d {self.projet}', r)

    def test_codex_ecriture_et_options(self):
        s = self.suivre(self.lancer(fournisseur='codex', consigne='Écris les tests manquants.', dossier=str(self.projet),
                                    mode='ecriture', modele='gpt-x', effort='low', web=True))
        for x in ('nom=codex-delegate', '-S workspace-write', '-m gpt-x', '-e low', '-N'): self.assertIn(x, s['reponse'])

    def test_agy_avertit(self):
        t, _ = self.texte(self.session(self.appel('deleguer', fournisseur='agy', consigne='Explore le dossier.', dossier=str(self.projet)))[0])
        d = json.loads(t); self.assertIn('pas de bac à sable', d['avertissement'])
        s = self.suivre(d['id']); self.assertIn('ne modifie, ne crée et ne supprime aucun fichier', s['reponse'])
        self.assertNotIn('-S ', s['reponse'])

    def test_refus_dossiers(self):
        c = 'Une consigne assez longue.'
        cas = [('claude', 'relatif/x'), ('claude', '/'), ('claude', str(Path.home())), ('claude', str(self.projet / 'absent')),
               ('claude', str(self.parent / 'secret')), ('codex', str(self.parent)), ('agy', str(self.parent)),
               ('claude', str(Path.home() / '.ssh'))]
        reps = self.session(*[self.appel('deleguer', fournisseur=f, consigne=c, dossier=d) for f, d in cas])
        for (f, d), r in zip(cas, reps):
            self.assertTrue(self.texte(r)[1], f'{f} {d} aurait dû être refusé')
        # claude bloque lui-même les chemins interdits : le dossier parent lui est permis
        self.lancer(fournisseur='claude', consigne=c, dossier=str(self.parent))
        self.assertFalse(list(self.taches.glob('*/meta.json'))[1:], 'une seule tâche lancée')

    def test_refus_divers(self):
        reps = self.session(self.appel('deleguer', fournisseur='gemini', consigne='Une consigne longue.', dossier=str(self.projet)),
                            self.appel('deleguer', fournisseur='claude', consigne='court', dossier=str(self.projet)),
                            self.appel('deleguer', fournisseur='claude', consigne='Une consigne longue.', dossier=str(self.projet), mode='tout'),
                            self.appel('suivre', id='../x'), self.appel('inexistant'))
        for r in reps[:4]: self.assertTrue(self.texte(r)[1])
        self.assertIn('error', reps[4])
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='claude', consigne='Une consigne longue.', dossier=str(self.projet)),
                                         ATELIER_PROFONDEUR='2')[0])
        self.assertTrue(err); self.assertIn('trop profonde', t)

    def test_quota(self):
        s = self.suivre(self.lancer(fournisseur='codex', consigne='QUOTA simulé, consigne longue.', dossier=str(self.projet)))
        self.assertEqual(s['code'], 75); self.assertEqual(s['etat'], 'quota'); self.assertIn('quota atteint', s['erreurs'])

    def test_suivre_plusieurs_rend_la_main_au_premier_fini(self):
        lent = self.lancer(fournisseur='claude', consigne='DORT longtemps, consigne.', dossier=str(self.projet))
        vite = self.lancer(fournisseur='codex', consigne='Écris les tests manquants.', dossier=str(self.projet))
        debut = time.time()
        t, err = self.texte(self.session(self.appel('suivre', ids=[lent, vite], attendre_secondes=40))[0])
        self.assertFalse(err, t); r = json.loads(t)
        self.assertLess(time.time() - debut, 30, 'suivre a attendu la tâche lente')
        etats = {x['id']: x['etat'] for x in r['taches']}
        self.assertEqual(etats[lent], 'en_cours'); self.assertNotEqual(etats[vite], 'en_cours')
        self.assertEqual(r['en_cours'], [lent]); self.assertIn('Ne termine pas ton tour', r['suite'])
        self.assertIn('reponse', next(x for x in r['taches'] if x['id'] == vite))
        self.assertIn('Ne termine pas ton tour', self.suivre(lent, 0)['suite'])
        self.session(self.appel('annuler', id=lent))
        t, err = self.texte(self.session(self.appel('suivre', ids=['inconnue-1']))[0]); self.assertTrue(err)

    def deleguer_brut(self, env, **a):
        t, err = self.texte(self.session(self.appel('deleguer', **a), **env)[0]); self.assertFalse(err, t); return json.loads(t)
    def attendre_reveil(self, tid):
        f = self.taches / tid / 'reveil.txt'
        for _ in range(100):
            if f.exists(): return f.read_text()
            time.sleep(0.1)
        self.fail('reveil.txt jamais écrit')

    def test_reveil_session_cli_fermee(self):
        r = self.deleguer_brut({'CLAUDE_CODE_SESSION_ID': SID, 'CLAUDE_CODE_ENTRYPOINT': 'cli'},
                               fournisseur='codex', consigne='Écris les tests manquants.', dossier=str(self.projet), titre='Tests X')
        self.assertIn('relancée', r['reveil'])
        self.assertIn('relance de ' + SID + ' : code 0', self.attendre_reveil(r['id']))
        l = self.log.read_text().splitlines()
        self.assertEqual(l[1:5], ['--bg', '--resume', SID, '--'])
        self.assertIn(r['id'], l[5]); self.assertIn('Tests X', l[5]); self.assertIn('suivre', l[5]); self.assertIn(str(self.taches / r['id'] / 'sortie.txt'), l[5])
        self.assertIn('pwd=' + os.path.realpath(os.getcwd()), l[0]); self.assertIn('cle=aucune prof=aucune', l[0])

    def test_reveil_jamais_une_session_ouverte(self):
        self.vivants.write_text(json.dumps([{'sessionId': SID, 'status': 'idle'}]))
        r = self.deleguer_brut({'CLAUDE_CODE_SESSION_ID': SID, 'CLAUDE_CODE_ENTRYPOINT': 'cli'},
                               fournisseur='codex', consigne='Écris les tests manquants.', dossier=str(self.projet))
        self.assertIn('encore ouverte', self.attendre_reveil(r['id'])); self.assertFalse(self.log.exists())

    def test_pas_de_reveil_app_de_bureau_ni_desactive_ni_delegue(self):
        cas = [({'CLAUDE_CODE_SESSION_ID': SID, 'CLAUDE_CODE_ENTRYPOINT': 'claude-desktop'}, {}, 'app de bureau'),
               ({'CLAUDE_CODE_SESSION_ID': SID, 'CLAUDE_CODE_ENTRYPOINT': 'cli'}, {'reveiller': False}, 'désactivé'),
               ({'CLAUDE_CODE_SESSION_ID': SID, 'CLAUDE_CODE_ENTRYPOINT': 'cli', 'ATELIER_PROFONDEUR': '1'}, {}, 'délégué'),
               ({'CLAUDE_CODE_SESSION_ID': 'pas-un-id; rm -rf', 'CLAUDE_CODE_ENTRYPOINT': 'cli'}, {}, 'inconnue')]
        for env, plus, raison in cas:
            r = self.deleguer_brut(env, fournisseur='claude', consigne='Relis ce projet et dis-moi tout.', dossier=str(self.projet), **plus)
            self.assertIn(raison, r['reveil']); self.suivre(r['id'])
        time.sleep(0.5)
        self.assertFalse(self.log.exists()); self.assertEqual(list(self.taches.glob('*/reveil.txt')), [])

    def test_reveiller_refuse_un_dossier_hors_taches(self):
        e = dict(os.environ, ATELIER_TACHES=str(self.taches)); self.taches.mkdir(exist_ok=True)
        r = subprocess.run([str(OUTIL), '--reveiller', str(self.projet)], env=e, capture_output=True)
        self.assertEqual(r.returncode, 2)

    def test_plafond_et_annulation(self):
        a = self.lancer(fournisseur='claude', consigne='DORT longtemps, consigne.', dossier=str(self.projet))
        b = self.lancer(fournisseur='codex', consigne='DORT longtemps, consigne.', dossier=str(self.projet))
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='agy', consigne='Une troisième consigne.', dossier=str(self.projet)))[0])
        self.assertTrue(err); self.assertIn('plafond 2', t)
        self.assertEqual(self.suivre(a, 0)['etat'], 'en_cours')
        for x in (a, b):
            t, err = self.texte(self.session(self.appel('annuler', id=x))[0]); self.assertFalse(err, t)
        time.sleep(1)
        self.assertEqual({self.suivre(a, 0)['etat'], self.suivre(b, 0)['etat']}, {'annulee'})
        l = json.loads(self.texte(self.session(self.appel('lister'))[0])[0]); self.assertEqual(len(l), 2)

    # ---- revue de sécurité du 2026-11-26 ----
    def test_ecriture_refusee_dans_les_zones_protegees(self):
        c = 'Une consigne assez longue.'
        cas = [('claude', str(Path.home() / '.local' / 'bin'), 'ecriture'), ('codex', str(Path.home() / '.claude'), 'ecriture'),
               ('claude', str(self.bin), 'ecriture'), ('claude', str(self.bin.parent), 'ecriture'), ('claude', str(self.taches.parent), 'ecriture'),
               ('agy', str(Path.home() / '.claude'), 'lecture')]
        self.taches.mkdir(parents=True, exist_ok=True)
        cas = [x for x in cas if Path(x[1]).is_dir()]
        reps = self.session(*[self.appel('deleguer', fournisseur=f, consigne=c, dossier=d, mode=m) for f, d, m in cas])
        for (f, d, m), r in zip(cas, reps):
            t, err = self.texte(r); self.assertTrue(err, f'{f} {m} {d} aurait dû être refusé'); self.assertRegex(t, 'zone protégée|chemin interdit|dossier interdit')
        self.lancer(fournisseur='claude', consigne=c, dossier=str(self.projet), mode='ecriture')

    def test_sortie_en_lien_symbolique_jamais_lue(self):
        secret = self.projet / 'secret.txt'; secret.write_text('SECRET-NE-DOIT-PAS-SORTIR')
        tid = self.lancer(fournisseur='claude', consigne='Une consigne assez longue.', dossier=str(self.projet))
        self.suivre(tid)
        s = self.taches / tid / 'sortie.txt'; s.unlink(); s.symlink_to(secret)
        self.assertNotIn('SECRET', self.suivre(tid, 0)['reponse'])

    def test_plafond_quotidien(self):
        for _ in range(2): self.suivre(self.lancer(fournisseur='claude', consigne='Une consigne assez longue.', dossier=str(self.projet)))
        t, err = self.texte(self.session(self.appel('deleguer', fournisseur='claude', consigne='Une consigne assez longue.',
                                                    dossier=str(self.projet)), ATELIER_MAX_JOUR='2')[0])
        self.assertTrue(err); self.assertIn('24 h', t)

    # ---- étape 3 : répartition par rôle ----
    def choix(self, **a):
        t, err = self.texte(self.session(self.appel('choisir', **a))[0])
        return (t if err else json.loads(t)), err
    def bloquer(self, nom, cle=None, dans=3600):
        v = {'raz': int(time.time()) + dans}
        (self.quota / f'{nom}.json').write_text(json.dumps(v if cle is None else {cle: v}))

    def test_repartition_creee_et_listee(self):
        r, err = self.choix()
        self.assertFalse(err); self.assertTrue(self.repart.is_file())
        self.assertEqual(r['roles']['code']['ordre'][0], 'codex'); self.assertEqual(r['roles']['cadrage']['ordre'][0], 'claude (opus)')

    def test_premier_choix_et_auteur(self):
        self.assertEqual(self.choix(role='code')[0]['fournisseur'], 'codex')
        c = self.choix(role='revue', auteur='claude')[0]
        self.assertEqual(c['fournisseur'], 'codex'); self.assertIn("c'est l'auteur", c['pourquoi'][0])
        t, err = self.choix(role='inconnu'); self.assertTrue(err); self.assertIn('rôle inconnu', t)

    def test_quota_bloque_repli_sur_accord(self):
        self.bloquer('claude-delegue')
        t, err = self.choix(role='cadrage'); self.assertTrue(err)
        self.assertIn('Remplaçant disponible : codex', t); self.assertIn('accepter_repli', t)
        self.assertEqual(self.choix(role='cadrage', accepter_repli=True)[0]['fournisseur'], 'codex')
        self.bloquer('codex', 'defaut')
        self.assertEqual(self.choix(role='cadrage', accepter_repli=True)[0]['fournisseur'], 'agy')
        self.bloquer('agy', 'gemini-3.8-flash-high')
        t, err = self.choix(role='cadrage', accepter_repli=True); self.assertTrue(err); self.assertIn('Aucun fournisseur', t)
        self.bloquer('claude-delegue', dans=-10)
        self.assertEqual(self.choix(role='cadrage')[0]['fournisseur'], 'claude', 'quota passé : de nouveau disponible')

    def test_releve_claude_frais_ou_perime(self):
        n = int(time.time())
        (self.quota / 'claude.json').write_text(json.dumps({'ts': n, 'cinq_h': 95, 'cinq_h_raz': n + 600, 'sept_j': 10}))
        t, err = self.choix(role='redaction'); self.assertTrue(err); self.assertIn('cinq_h à 95', t)
        (self.quota / 'claude.json').write_text(json.dumps({'ts': n - 30000, 'cinq_h': 95, 'cinq_h_raz': n + 600}))
        self.assertEqual(self.choix(role='redaction')[0]['fournisseur'], 'claude')

    def test_deleguer_par_role(self):
        s = self.suivre(self.lancer(role='redaction', consigne='Une petite question simple.', dossier=str(self.projet)))
        self.assertIn('nom=claude-delegate', s['reponse']); self.assertIn('-m sonnet', s['reponse'])
        s = self.suivre(self.lancer(role='code', modele='gpt-x', consigne='Corrige le bogue décrit.', dossier=str(self.projet)))
        self.assertIn('nom=codex-delegate', s['reponse']); self.assertIn('-m gpt-x', s['reponse'], 'le modèle explicite prime')
        s = self.suivre(self.lancer(fournisseur='agy', role='code', consigne='Le fournisseur explicite prime.', dossier=str(self.projet)))
        self.assertIn('nom=agy-delegate', s['reponse'])
        self.bloquer('codex', 'defaut')
        t, err = self.texte(self.session(self.appel('deleguer', role='code', consigne='Corrige le bogue.', dossier=str(self.projet)))[0])
        self.assertTrue(err); self.assertIn('claude (sonnet)', t)

    def test_repartition_invalide(self):
        self.repart.parent.mkdir(parents=True, exist_ok=True); self.repart.write_text('{"roles": {"code": {"ordre": [{"fournisseur": "gemini"}]}}}')
        t, err = self.choix(role='code'); self.assertTrue(err); self.assertIn('invalide', t)

if __name__ == '__main__':
    unittest.main()
