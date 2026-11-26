# Skills & commandes perso pour Claude Code

Ce que j'utilise au quotidien dans [Claude Code](https://claude.com/claude-code) :
cinq commandes (`~/.claude/commands/`), cinq skills (`~/.claude/skills/`), quatre scripts
(`bin/`) et quatre hooks (`hooks/`) : le cycle de mémoire, la délégation à un second agent,
et un budget de tokens qui reprend seul le travail quand un quota revient.
Écrites en français, testées sur des dépôts réels.

## Ce qu'il y a dedans

### Le cycle de mémoire — `ancrer` · `checkpoint` · `reprise`

Une session finit toujours par saturer son contexte. Ces trois commandes séparent ce qui
doit survivre de ce qui doit disparaître.

| Commande | Ce qu'elle fait |
|---|---|
| `/ancrer [règle]` | Écrit dans le `CLAUDE.md` du dépôt ce qui sera **encore vrai dans trois mois** : commandes de test, conventions, pièges. Fusionne, n'écrase jamais, et vérifie chaque chemin contre le dépôt avant de l'écrire. |
| `/checkpoint [aspect]` | Écrit un `_clear_trigger.txt` : un prompt destiné à un Claude sans aucun souvenir. Sa section la plus importante est celle des **impasses** — ce qui a été essayé et qui ne marche pas, avec la raison. |
| `/reprise [nom]` | Relit le dernier checkpoint, le **confronte au dépôt** (les fichiers existent-ils encore ? l'étape suivante a-t-elle déjà été faite ?), résume les écarts, puis attend une confirmation. |

**Durable → `CLAUDE.md` · éphémère → checkpoint · redémarrage → reprise.**

#### `cl` — la boucle qui referme le cycle

`bin/claude-clean.sh` lance Claude Code et, quand la session se termine, regarde si
`/checkpoint` a laissé un `_clear_trigger.txt` dans le dossier courant. Si oui, il
l'archive dans `.claude/checkpoints/` et **relance Claude dans une session neuve** avec
ce fichier comme prompt initial — le contexte est propre, l'acquis est conservé. Il
recommence tant qu'un nouveau checkpoint apparaît.

```bash
cl                  # dans le dossier du projet
cl --model opus     # les arguments passent au premier lancement
```

Avec le hook Stop `hooks/checkpoint-relance.sh`, il n'y a même plus à quitter : dès que
`/checkpoint` a écrit le trigger, le hook ferme la session après 5 s et `cl` la relance à
neuf. Supprimer `_clear_trigger.txt` pendant ce délai annule la relance.

| Variable | Effet |
|---|---|
| `CL_NO_RC=1` | sans Remote Control (activé par défaut : la session se pilote depuis l'app Claude ou claude.ai/code, sous le nom du dossier) |
| `CL_FULL=1` | permissions totales (`--permission-mode bypassPermissions`), pour une session pilotée à distance sans personne devant l'écran. **Désactivé par défaut** : à n'utiliser que sur une machine et des dossiers de confiance |
| `CL_NO_CAFFEINE=1` | laisse le Mac se mettre en veille (par défaut, `caffeinate` le garde éveillé tant que `cl` tourne ; l'écran peut s'éteindre) |
| `CL_DELAI_RELANCE=<s>` | délai avant la relance automatique (5 s par défaut) |

Un trigger périmé laissé par une session passée est archivé et ignoré, jamais rejoué.
Le fil des checkpoints reste relisible dans `.claude/checkpoints/` — c'est là que
`/reprise` va chercher.

### Skills amovibles, pour tous les modèles — `skills-modeles`

Un interrupteur par skill et par modèle (Claude, Codex, agy) : un lien vers ce dépôt, posé ou enlevé.

```bash
skills-modeles                               # état
skills-modeles activer tous                  # les trois modèles
skills-modeles retirer scan-secrets codex    # un skill, un modèle
```

Rien n'est effacé : une copie adaptée déjà en place est rangée dans `skills-inactifs`, puis reprise à la réactivation.
« tous » n'active pas un skill de délégation dans le modèle qu'il appelle. Effet dans les sessions ouvertes ensuite.
Tests : `python3 -m unittest discover tests`.

### Délégation et budget de tokens — `agy` · `budget-tokens` · `planifier-reprise`

Claude pilote, un second agent ([Antigravity CLI](https://antigravity.google), `agy`) fait les
lectures lourdes, et rien ne s'arrête bêtement quand un quota tombe.

| Élément | Ce qu'il fait |
|---|---|
| skill `agy` + `bin/agy-delegate` | Délègue à `agy` en mode non interactif et ne rend que la réponse finale (liens dépouillés, sortie tronquée) ; le JSON complet de chaque run est archivé dans `~/.claude/agy-runs/`. Quota atteint → code de sortie **75** et heure de remise à zéro notée, sans relancer en boucle. Le skill dit quand déléguer, comment choisir le modèle, et impose de vérifier soi-même les points qui comptent. |
| skill `codex` + `bin/codex-delegate` | Le jumeau d'`agy-delegate` pour [Codex CLI](https://github.com/openai/codex) (OpenAI, connexion par l'abonnement ChatGPT) : même usage, archive dans `~/.claude/codex-runs/`, quota noté dans `~/.claude/quota/codex.json` et code **75**. Bac à sable `workspace-write` par défaut (Codex n'écrit que dans les dossiers donnés par `-d`), et aucune clé API transmise. |
| skill `claude` + `bin/claude-delegate` | Le même contrat pour Claude Code (abonnement Claude), pour que Codex et agy puissent rendre une tâche à Claude : archive dans `~/.claude/claude-runs/`, code **75** sur quota (refus d'avance si la barre d'état relève 5 h ou 7 j ≥ 90 %). `workspace-write` par défaut : modifications limitées aux dossiers de `-d`, Bash dans le bac à sable de Claude Code (réseau coupé), lectures sensibles bloquées (clés, connexions, et les chemins de `~/.claude/claude-delegue-interdits.txt`). Ni hooks, ni réglages, ni serveurs MCP. Délégations en chaîne plafonnées par `ATELIER_PROFONDEUR`. |
| `bin/atelier-mcp` | **Connecteur MCP commun** aux trois interfaces (Claude Code, Codex, Antigravity) : outils `deleguer` (à claude, codex ou agy, en arrière-plan ; ou par **rôle** : cadrage, revue, code, tests, exploration, interface, redaction, simple), `choisir`, `suivre`, `lister`, `annuler`, `quotas`. La répartition des rôles vit dans `~/.claude/atelier/repartition.json` (créé au premier usage, modifiable) : premier fournisseur disponible qui n'est pas l'auteur ; un repli sur le suivant quand un quota bloque demande `accepter_repli` (accord du porteur). Python sans dépendance. Dossier de travail obligatoire et contrôlé (ni racine, ni dossier personnel entier, ni chemin interdit ; pour codex et agy, ni un dossier qui en contient un), mode `lecture` par défaut, jamais « tout permis », 2 tâches en parallèle au plus, chaînes plafonnées. Tâches dans `~/.claude/atelier-taches/`. Installé en lien ; à déclarer dans chaque application (`claude mcp add --scope user atelier -- ~/.local/bin/atelier-mcp`, `[mcp_servers.atelier]` de `~/.codex/config.toml`, `mcpServers` de `~/.gemini/config/mcp_config.json`). |
| `bin/budget-tokens` | Prévision **mesurée** avant un travail : `--tours N` (coût médian et p90 d'un tour Claude, relevé par la barre d'état) `--agy N` (tokens réels des derniers runs agy) et `--codex N` (même chose pour codex-delegate), comparés à ce qui reste dans chaque fenêtre. Dit « TIENT » ou « BLOQUÉ, planifier la reprise ». |
| `bin/planifier-reprise` | Reprend un travail à l'heure de remise à zéro (ou au réveil du Mac) : session Claude neuve sur un prompt de reprise, session existante rouverte, ou simple commande. Clé unique, jamais doublée ; `--lister`, `--annuler`. **macOS** (LaunchAgent à usage unique). |
| `hooks/statusline-quota.sh` | Barre d'état : fenêtres 5 h et 7 j avec leur heure de remise à zéro, contexte utilisé. Garde un relevé pour `budget-tokens` et, à 98 % d'une fenêtre, pose seul la reprise de la session. |
| `hooks/quota-tour.sh` | Marque le quota au début de chaque tour, pour mesurer le coût réel d'un tour. |
| `hooks/checkpoint-reminder.sh` | Au-delà de 40 prompts dans une session, puis tous les 25, rappelle à Claude de proposer un `/checkpoint`. |

### Cadrage et construction

| Commande | Ce qu'elle fait |
|---|---|
| `/plan-directeur [périmètre]` | Rapport d'audit, veille et cadrage. Le principe est la **symétrie** : l'existant interne et le benchmark concurrentiel s'évaluent sur la même grille, dans le même ordre, avec les mêmes colonnes — le rapport ne vaut que par l'écart qu'il rend visible. Aucun chiffre sans sa provenance entre crochets. Livré en Artifact. |
| `/feuille-de-route [projet]` | Compte les briques du projet et tranche entre **tunnel A** (solo-agent, ≤ 3 briques) et **tunnel B** (multi-agents, ≥ 4). Règle d'or du tunnel A : rien n'audite son propre travail dans le contexte qui l'a produit. Règle d'or du tunnel B : des garde-fous budgétaires **avant** la première exécution. |

### Skills multi-fichiers

| Skill | Ce qu'il fait |
|---|---|
| `scan-secrets` | Barrière anti-fuite de secrets : TruffleHog dans Docker + un hook `pre-commit` **fail-closed**. La règle centrale : un code de sortie non nul sans résultats ne veut pas dire « propre », il veut dire *« je n'ai rien regardé »*. Le hook ne scanne que ce qui part au commit (2–4 s), l'audit `/scan-secrets` scanne le disque. |
| `prompt-studio-optimizer` | Idée brute → spécification limpide + prompts atomiques testables. Sa première règle est de **savoir se taire** : une demande déjà précise ne reçoit aucune question. |
| `agy` | Délégation au CLI Antigravity — voir plus haut. |
| `codex` | Délégation au CLI Codex (OpenAI) — voir plus haut. |
| `revue-projet` | Revue complète avant une publication ou une reprise : plusieurs agents lancés en parallèle (audit de code, sécurité, conformité UE et stores, UI/UX et accessibilité, dépendances, continuité). Claude choisit les dimensions utiles, rédige les prompts, **vérifie lui-même chaque constat** et rend un plan d'action classé. Demande le CLI Antigravity et `bin/agy-delegate`. |
| `stagiaire` | Mode « stagiaire » : base théorique solide, zéro expérience terrain, zéro improvisation. Chaque demande passe par trois étapes — **recherche des sources**, **justification soumise à validation** (aucune écriture avant le « oui »), puis **exécution stricte** du cadre validé, sans extrapolation. Une validation ne couvre que la démarche pour laquelle elle a été donnée. |

## Installation

```bash
git clone https://github.com/rhw5drppw6-star/claude-code-skills.git
cd claude-code-skills
./install.sh
```

Le script copie `commands/*.md` dans `~/.claude/commands/`, `skills/*` dans
`~/.claude/skills/`, les scripts de `bin/` dans `~/bin/` (à mettre dans le `PATH`) et les
hooks de `hooks/` dans `~/.claude/hooks/`. Il refuse d'écraser un fichier existant sauf avec `--force`,
et `--link` pose des liens symboliques plutôt que des copies (pratique pour suivre
les mises à jour du dépôt). Redémarre Claude Code ensuite : les commandes apparaissent
avec `/`.

Installation manuelle, si tu préfères choisir :

```bash
cp commands/ancrer.md ~/.claude/commands/
cp -R skills/scan-secrets ~/.claude/skills/
cp bin/claude-clean.sh ~/bin/ && chmod +x ~/bin/claude-clean.sh
```

Pour l'alias `cl`, ajoute à ton `~/.zshrc` (ou `~/.bashrc`) :

```bash
alias cl='~/bin/claude-clean.sh'
```

### Windows

Ce dépôt est écrit et testé sur macOS. Sous Windows, **les commandes et les skills
marchent tels quels** : ce sont des fichiers Markdown, que Claude Code lit dans
`%USERPROFILE%\.claude\commands\` et `%USERPROFILE%\.claude\skills\`. Ce qui coince
d'habitude, c'est l'installation : `install.sh` est un script Unix, PowerShell ne l'exécute pas.

**Installation (PowerShell)** :

```powershell
git -c core.autocrlf=false clone https://github.com/rhw5drppw6-star/claude-code-skills.git
cd claude-code-skills
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

`install.ps1` copie les commandes et les skills, refuse d'écraser un fichier existant sauf avec
`-Force`, puis redémarre Claude Code. `-ExecutionPolicy Bypass` ne vaut que pour ce lancement :
la politique de la machine n'est pas modifiée.

**Pièges connus :**

| Symptôme | Cause | Remède |
|---|---|---|
| `install.sh` ne fait rien, ou s'ouvre dans un éditeur | script Unix | utiliser `install.ps1` |
| « l'exécution de scripts est désactivée sur ce système » | politique d'exécution PowerShell | lancer avec `-ExecutionPolicy Bypass`, comme ci-dessus |
| accents illisibles dans les messages de l'installeur | ancien PowerShell 5.1 qui lit mal l'UTF-8 | sans gravité ; `install.ps1` est enregistré en UTF-8 avec BOM pour l'éviter |
| les commandes n'apparaissent pas avec `/` | Claude Code pas redémarré, ou fichiers copiés au mauvais endroit | redémarrer ; vérifier `dir $env:USERPROFILE\.claude\commands` |
| `$'\r': command not found` dans un script bash | fins de ligne converties en CRLF au clonage | recloner avec `git -c core.autocrlf=false clone …` (le `.gitattributes` du dépôt l'impose aussi) |
| un hook ne se déclenche pas, ou tourne dans le mauvais shell | Claude Code lance les hooks avec Git Bash s'il le trouve, sinon PowerShell | installer [Git for Windows](https://git-scm.com/download/win) ; au besoin, définir `CLAUDE_CODE_GIT_BASH_PATH` vers son `bash.exe` |

**Ce qui marche, et ce qui ne marche pas, sous Windows :**

| Élément | Windows |
|---|---|
| commandes `/ancrer`, `/checkpoint`, `/reprise`, `/plan-directeur`, `/feuille-de-route` | oui |
| skills `prompt-studio-optimizer`, `stagiaire` | oui |
| skill `scan-secrets` | avec Docker Desktop ; hooks Git par Git Bash (non testé) |
| skills `agy`, `revue-projet` et `bin/agy-delegate` | avec Git Bash, `python3` et le CLI Antigravity (non testé ; l'affichage de l'heure de remise à zéro utilise `date -r` de macOS) |
| `cl` (`bin/claude-clean.sh`) | avec Git Bash, la boucle relance après une sortie manuelle (non testé) ; pas d'anti-veille |
| relance automatique après `/checkpoint` (`hooks/checkpoint-relance.sh`) | **non** : demande `pkill`, absent de Git Bash |
| `bin/planifier-reprise` | **non** : repose sur launchd, propre à macOS |
| `bin/budget-tokens`, barre d'état et hooks de quota | avec `python3` dans le `PATH` de Git Bash (non testé) |

Pour poser aussi les scripts et les hooks (avec Git Bash installé) :
`powershell -ExecutionPolicy Bypass -File .\install.ps1 -AvecScripts`. Dans `settings.json`,
les chemins s'écrivent alors en style Unix, par exemple `"~/.claude/hooks/quota-tour.sh"`.

**À donner au Claude Code d'un PC Windows :**

```
Installe les commandes et skills de https://github.com/rhw5drppw6-star/claude-code-skills
sous Windows : clone-le avec « git -c core.autocrlf=false clone », lis la section Windows
du README, puis lance « powershell -ExecutionPolicy Bypass -File .\install.ps1 » (sans
-Force : signale-moi les fichiers qui existent déjà). N'utilise pas install.sh. Ne touche
pas à settings.json sans me montrer le changement. Dis-moi ensuite de redémarrer Claude Code.
```

### Hooks

Un hook n'agit qu'une fois déclaré dans `~/.claude/settings.json` (le script d'installation ne
touche pas à ce fichier). Garde ceux dont tu veux :

```json
"statusLine": { "type": "command", "command": "~/.claude/hooks/statusline-quota.sh", "padding": 0 },
"hooks": {
  "UserPromptSubmit": [
    { "hooks": [ { "type": "command", "command": "~/.claude/hooks/checkpoint-reminder.sh", "timeout": 5 } ] },
    { "hooks": [ { "type": "command", "command": "~/.claude/hooks/quota-tour.sh", "timeout": 5 } ] }
  ],
  "Stop": [
    { "hooks": [ { "type": "command", "command": "~/.claude/hooks/checkpoint-relance.sh", "timeout": 5 } ] }
  ]
}
```

### Portée

- `~/.claude/commands/` et `~/.claude/skills/` → toutes tes sessions, tous tes projets.
- `<projet>/.claude/commands/` et `<projet>/.claude/skills/` → ce projet seulement.

### Dépendances

`agy` et `revue-projet` demandent le CLI Antigravity (`agy`) ; `agy-delegate` est fourni dans `bin/`.
`budget-tokens` et les hooks demandent `python3`. `planifier-reprise` et l'anti-veille de `cl` sont propres à macOS.
`scan-secrets` demande **Docker** (il exécute l'image officielle
`trufflesecurity/trufflehog`). Son serveur MCP optionnel demande en plus le paquet Python
`mcp`. Les cinq commandes, `prompt-studio-optimizer` et `stagiaire` n'ont besoin de rien d'autre que Claude Code.

## Écrire la sienne

Un fichier `~/.claude/commands/<nom>.md`, un en-tête YAML, puis le prompt.
`$ARGUMENTS` reçoit ce qui est tapé après la commande.

```markdown
---
description: ce que fait la commande, en une ligne
argument-hint: [ce qu'on peut lui passer, optionnel]
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
---

Le prompt. $ARGUMENTS
```

Pour un skill multi-fichiers : un dossier `~/.claude/skills/<nom>/` avec un `SKILL.md`
(en-tête `name` + `description`), et autant de `references/` et `assets/` que nécessaire —
ils ne sont chargés que lorsque le modèle en a besoin.

## Licence

MIT — voir [LICENSE](LICENSE). Prends, modifie, republie.
