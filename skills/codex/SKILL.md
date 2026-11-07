---
name: codex
description: >-
  Délègue au CLI Codex (OpenAI, abonnement ChatGPT) une tâche coûteuse en tokens ou un travail de code
  dans un dossier précis : lecture de gros fichiers, audit, recherche, écriture de code ou de tests.
  Même niveau qu'agy : Claude guide, Codex exécute, Claude ne lit que la synthèse et vérifie. Troisième
  famille de modèles, utile quand les quotas agy (Opus, Argon) sont épuisés. À invoquer quand
  l'utilisateur dit « codex », « délègue à codex », « fais bosser codex », ou quand agy est en code 75
  et que la tâche ne peut pas attendre.
---

# Déléguer à Codex (OpenAI Codex CLI)

## Principe

`codex-delegate` (dans `~/.local/bin`) est le jumeau d'`agy-delegate` : même usage, même archive, même code 75
quand le quota est atteint. Claude rédige un prompt autonome et complet, Codex travaille, Claude lit la réponse
compacte et **vérifie lui-même** ce qui compte (fichiers écrits, tests, chiffres).

Installé et connecté par le porteur le 2026-11-01 (Codex CLI 0.166.0, « Logged in using ChatGPT »).
Modèle par défaut des runs délégués : `gpt-6.1-sol`, effort élevé (choisi par l'app ChatGPT le 2026-11-02).

**Isolation (2026-11-02)** : l'app ChatGPT a branché sur `~/.codex` le contrôle de l'ordinateur et du navigateur
et un serveur Roblox Studio. `codex-delegate` lance donc Codex avec `CODEX_HOME=~/.codex-delegue` : config
minimale (modèle, effort, contrôle de l'ordinateur, navigateur et apps coupés), connexion partagée par un lien
vers `~/.codex/auth.json`. Ne jamais lancer un Codex délégué sur `~/.codex`.

## Commande

```bash
codex-delegate [-m MODELE] [-e high] [-d DOSSIER]... [-S MODE] [-n CHARS] [-s schema.json] [-q] -f prompt.md
echo "prompt" | codex-delegate -d "$PWD"
```

- **-d** : le premier dossier est le dossier de travail ; les suivants sont ajoutés en écriture.
- **-S** : bac à sable. `workspace-write` par défaut, donc Codex n'écrit que dans les dossiers de `-d`.
  `read-only` pour une lecture ou un audit. `danger-full-access` seulement si c'est demandé et justifié.
- **-N** : ouvre le réseau. Sans lui, ni réseau dans le bac à sable ni recherche web de Codex
  (`web_search="disabled"`, depuis le 2026-11-07). Une recherche sur le web demande donc `-N`.
- Archive : `~/.claude/codex-runs/<horodatage>-<pid>.{prompt.md,jsonl,json,meta,stderr}`. Le `.json` a le
  format d'agy-runs (status, response, usage).
- Quota : `~/.claude/quota/codex.json` ; code **75**, ne pas relancer en boucle :
  `planifier-reprise --quand <raz> --dossier <dossier> --commande "<même commande>" --cle <nom>`.

## Règles

- **Aucune clé API** : `codex-delegate` retire `OPENAI_API_KEY` de l'environnement. Codex doit répondre sur
  l'abonnement ChatGPT, jamais facturer à l'appel.
- **Code Centaure** : Codex est un codeur du circuit au même titre qu'agy, mais seulement par le harnais
  (fiche → `outils.mission --preparer` → codeur → vérifications → inspection par Claude → commit). Jamais de
  Codex qui écrit dans un bloc Centaure hors de ce circuit.
- Ne jamais lancer `codex` interactif depuis Claude : il attend une saisie au clavier.
- Prompt au format du skill `agy` (contexte, tâche, contraintes, format de sortie compact) : Codex ne voit
  rien de la conversation.
- Mêmes règles qu'agy pour les chiffres : un nombre rapporté par Codex se vérifie avant d'entrer dans une
  décision.
