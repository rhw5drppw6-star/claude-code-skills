---
name: agy
description: >-
  Délègue au CLI Antigravity (agy, Gemini 3.8 Flash 1M ctx) en mode --dangerously-skip-permissions
  toute tâche coûteuse en tokens : lecture de gros fichiers ou de dossiers entiers, recherche
  approfondie multi-sources, audit/inventaire, comparaison de versions, exploration multi-agents
  en parallèle. Claude guide, agy exécute, Claude ne lit que la synthèse. À invoquer dès qu'une
  tâche demanderait de lire plus de ~3 fichiers ou plus de ~500 lignes, ou quand l'utilisateur
  dit « délègue », « agy », « fais bosser le sous-agent », « recherche approfondie ».
---

> **Désactivé le 27/11/2026 (décision du porteur).** Plus aucun appel automatique vers Antigravity : `agy-delegate` sort en code 78,
> les règles de Claude Code et de Codex refusent `agy`. FAQ Google : envelopper agy dans un agent ou une app tiers n'est pas pris en
> charge sur les forfaits grand public. À la place : déléguer à Codex ou Claude (`atelier`), ou préparer une consigne que le porteur
> lance lui-même dans Antigravity (remise manuelle).

# Déléguer à agy (Antigravity CLI)

## Principe

`agy-delegate` (posé dans `~/bin` par `install.sh` ; ce dossier doit être dans le `PATH`) lance `agy` en mode print, permissions auto-approuvées,
workspace = dossier courant, et **n'affiche que la réponse finale** (tronquée à 6000 caractères
par défaut). Les liens `[nom](file:///…#L12-L15)` qu'agy produit à chaque référence sont
dépouillés en `chemin:12-15` (relatif au dossier courant) avant troncature : ~−40 % de volume.
Le JSON complet (non dépouillé) et le prompt sont archivés dans `~/.claude/agy-runs/`.
Claude ne lit jamais les fichiers bruts qu'agy a parcourus : il lit la synthèse.

Coût observé : 50-150 s par appel, 20-140k tokens côté Gemini (pas côté Claude) selon la taille de l'arbre lu.

## Quand déléguer

| Situation | Déléguer ? |
|---|---|
| Lire/résumer > 3 fichiers ou > 500 lignes | Oui |
| Inventaire d'un dossier, audit, cartographie | Oui |
| Recherche web approfondie / veille multi-sources | Oui (agy a accès web) |
| Comparer deux versions, chercher des doublons, tracer un flux dans le code | Oui |
| Plusieurs angles indépendants (multi-agent) | Oui, N appels en `run_in_background` |
| Code soumis à une règle de provenance du projet (voir son CLAUDE.md) | Selon cette règle |
| Un chiffre qui doit venir d'une source vérifiable | **Non** — un LLM n'est jamais la source d'un nombre |
| Une question à laquelle Claude sait déjà répondre | Non |

## Commande

```bash
cd "<dossier de travail>" && agy-delegate [options] "prompt"
agy-delegate -f /chemin/prompt.md          # prompt long : l'écrire d'abord dans le scratchpad
agy-delegate -c <conv_id> "suite…"         # guider le même agent sur plusieurs tours
agy-delegate -m <modèle> "…"               # changer de modèle (identifiant tiré de `agy models`, jamais de mémoire)
agy-delegate -n 2000 "…"                   # tronquer la sortie affichée
agy-delegate -d "/autre/dossier" "…"       # ajouter un dossier au workspace (répétable)
agy-delegate -s schema.json "…"            # sortie structurée JSON
```

**Attention :** `-d` REMPLACE le dossier courant dans le workspace, il ne s'y ajoute pas.
Si l'agent doit aussi lire le dossier courant, le repasser explicitement : `-d "$PWD" -d "/autre"`.

## Avant chaque création d'agent : système à jour, puis choix du modèle

Règle : à chaque fois qu'on crée ou lance un agent, réfléchir au
modèle qu'il doit utiliser et vérifier que le système est à jour. Pas de modèle par défaut
par réflexe.

1. **Système à jour** : relever `agy --version` et la liste réelle `agy models`. Un
   identifiant écrit dans un prompt, un skill ou un script doit figurer dans cette liste ;
   sinon il est périmé, à corriger avant de lancer. Si un modèle attendu (nouvelle
   génération annoncée) n'apparaît pas, proposer `agy update` puis relister. Ne jamais
   lancer `agy update` pendant que des agents tournent.
2. **Choisir le modèle selon la tâche** et l'écrire avec sa raison en une ligne :

| Tâche de l'agent | Modèle à privilégier | Pourquoi |
|---|---|---|
| Lecture de masse, inventaire, veille web large | Flash le plus récent, effort high | 1M de contexte, rapide, peu cher |
| Tri simple, extraction, reformatage | Flash le plus récent, effort low/medium | inutile de payer du raisonnement |
| Critique adversariale, synthèse, arbitrage de contradictions | Pro le plus récent (high) ou Claude Opus | raisonnement profond, moins de complaisance |
| Rédaction de code ou de spec soignée | Claude Sonnet (high) | qualité de code |
| Deuxième avis indépendant sur un constat clé | un fournisseur différent du premier agent | évite les angles morts d'un même modèle |

3. Mentionner le modèle choisi dans la provenance du rapport.

**Quota** : agy compte ses quotas par famille de modèles (constaté en octobre 2026 : Flash ;
Claude + gpt-oss ; Pro), chacune avec sa propre remise à zéro. L'effort `-e` doit correspondre
au suffixe du modèle (`-high` avec `-e high`). Quand un quota est atteint, `agy-delegate` sort
avec le code **75** et note l'heure de remise à zéro dans `~/.claude/quota/agy.json` : ne pas
relancer en boucle, poser `planifier-reprise --quand <remise à zéro> --commande "…"`. Pour une
vérification pendant que la famille voulue est épuisée : d'abord un contrôle mécanique sans LLM
(télécharger la page, chercher l'extrait mot pour mot), puis un modèle d'une autre famille, en
signalant l'indépendance moindre.

Toujours passer `timeout: 600000` au Bash tool (agy peut dépasser 2 min).
Pour du multi-agent : plusieurs appels `run_in_background: true`, chacun redirigé vers
`$SCRATCHPAD/agy-<angle>.md`, puis lire les fichiers de sortie.

## Gabarit de prompt (à respecter pour que la réponse reste compacte)

```
Rôle : <analyste / auditeur / chercheur>.
Contexte : <1-3 lignes ; ce que Claude sait déjà, pour éviter les redites>.
Tâche : <une seule tâche, précise>.
Périmètre : <dossiers/fichiers à lire ; ce qu'il faut ignorer>.
Contraintes : ne modifie aucun fichier. Ne recopie pas de fichiers entiers.
Format de réponse attendu :
  - synthèse ≤ N puces
  - chaque affirmation référencée `chemin:ligne`
  - section « Incertitudes » si quelque chose n'a pas pu être vérifié
  - longueur max ≈ <M> mots
```

## Règles

1. **Un prompt = une tâche.** Pour enchaîner, reprendre avec `-c <conv_id>` plutôt que
   de tout réexpliquer.
2. **Exiger des références `chemin:ligne`** puis vérifier soi-même les 1-2 points qui
   comptent (`sed -n 'a,bp'`) avant d'affirmer quoi que ce soit à l'utilisateur.
3. **Ne jamais déléguer une écriture** dans le workspace sans l'accord explicite de
   l'utilisateur : `--dangerously-skip-permissions` signifie qu'agy exécutera sans demander.
4. **Sortie longue attendue** → demander à agy d'écrire son rapport dans un fichier du
   scratchpad et de ne renvoyer qu'un résumé de 10 lignes ; Claude lit le fichier par
   sections si besoin.
5. Restituer à l'utilisateur la synthèse vérifiée, pas le log agy.
