---
name: revue-projet
description: >-
  Revue complète d'un projet par plusieurs agents agy lancés en parallèle, pilotés par Claude :
  audit de code et parité, sécurité, conformité et réglementation (UE, stores), UI/UX et
  accessibilité, dépendances et chaîne de livraison, continuité (documentation et reprise).
  Claude choisit les dimensions utiles au projet, rédige les prompts, lance les agents, vérifie
  leurs constats lui-même, puis rend un plan d'action classé. À invoquer avant une publication,
  une mise en production, une reprise après interruption, ou quand l'utilisateur demande
  « revue complète », « check tout », « où en est le projet », « qu'est-ce qui manque ».
---

> **Désactivé le 27/11/2026 (décision du porteur).** Plus aucun appel automatique vers Antigravity : `agy-delegate` sort en code 78,
> les règles de Claude Code et de Codex refusent `agy`. FAQ Google : envelopper agy dans un agent ou une app tiers n'est pas pris en
> charge sur les forfaits grand public. À la place : déléguer à Codex ou Claude (`atelier`), ou préparer une consigne que le porteur
> lance lui-même dans Antigravity (remise manuelle).

# Revue de projet multi-agents

Claude pilote, agy exécute les lectures lourdes, Claude vérifie et tranche.
Prérequis : le skill `agy` (wrapper `~/.local/bin/agy-delegate`).

## 1. Cadrer (Claude, sans agent)

Avant de lancer quoi que ce soit, établir :

- **le périmètre** : quel dossier, quelles briques, quelle est la prochaine échéance réelle
  (publication ? démo ? reprise ?) — c'est elle qui décide de ce qui compte ;
- **la source de vérité** : `spec.txt`, `STRUCTURE.md`, `CLAUDE.md`, `README.md`, le dernier
  `_clear_trigger.txt`. Les lire *avant* d'écrire les prompts : un agent qui ignore les
  contraintes du projet rapporte des faux positifs (une « violation » qui est une décision) ;
- **l'état git** de chaque dépôt (branche, non committé, non poussé) ;
- **ce qui tourne** : services, tâches planifiées, builds en attente.

## 2. Choisir les dimensions

Prendre celles qui portent un risque réel pour CE projet, pas toutes par réflexe.

| Dimension | Quand | Ce que l'agent cherche |
|---|---|---|
| **Audit code** | toujours | écarts spec ↔ code, code mort, fuites, erreurs avalées, tests manquants, parité entre plateformes |
| **Sécurité** | code livré à des tiers | secrets (dépôt + historique), permissions, stockage local, injections, `npm audit`, surface réseau |
| **Conformité** | produit distribué | RGPD, ePrivacy, accessibilité (EAA), AI Act, DSA, exigences des stores, mentions éditeur |
| **UI/UX** | interface | contrastes WCAG calculés, cibles tactiles, accessibilité, premier lancement, états vides |
| **Livraison** | build/CI | reproductibilité du build, versions figées, signature, canaux de distribution, secrets de CI |
| **Continuité** | après interruption | la doc suffit-elle à reprendre ? décisions non écrites, chantiers ouverts, points de reprise |

Trois à cinq agents suffisent. Au-delà, la synthèse coûte plus que les constats.

## 3. Écrire les prompts (un par dimension)

Gabarit, à adapter — chaque prompt doit être autonome, l'agent n'a aucun contexte :

```
Rôle : <spécialiste de la dimension>, lecture seule.
Contexte : <pile technique, briques, particularités ; où est la source de vérité, à lire d'abord>.
Tâche : <une seule tâche, le verbe précis : audite, établis la liste, compare>.
Cherche : <liste explicite de défauts attendus — c'est la partie qui fait la qualité du rapport>.
Vérifie toi-même : <commandes à exécuter : tests, compilation, audit de dépendances>.
Contraintes : NE MODIFIE AUCUN FICHIER. <recherches web bornées ; jamais recopier un secret>.
Format (≤ N mots) : constats classés par gravité, chacun `chemin:ligne` + symptôme + correctif
  en une phrase ; puis « Conforme » ; puis « Incertitudes ».
```

Règles qui changent tout :
- **« Cherche : … » explicite** — un agent sans liste rend des généralités.
- **Exiger `chemin:ligne`** : c'est ce qui rend la vérification possible.
- **Exiger une section « Incertitudes »** : sans elle, l'agent comble les trous.
- **Borner la longueur** : un rapport de 400 mots vérifié vaut mieux que 3 000 mots crus.
- **Donner les contraintes connues du projet** (décisions déjà prises), sinon elles reviennent
  comme des défauts.

## 4. Lancer en parallèle

```bash
SP=<scratchpad>/agy   # jamais dans le dépôt
cd "<racine du projet>"
for f in audit securite conformite uiux; do
  (agy-delegate -n 3500 -f "$SP/$f.md" > "$SP/$f.out" 2>&1 &)
done
```

Puis attendre en tâche de fond (`run_in_background`), sans lire les fichiers intermédiaires :

```bash
for i in $(seq 1 240); do
  n=$(grep -l "^--- agy:" "$SP"/*.out 2>/dev/null | wc -l)
  [ "$n" = "4" ] && break; sleep 6
done
```

Compter 5 à 20 min par agent ; ceux qui font des recherches web sont les plus lents.

## 5. Vérifier (Claude, obligatoire)

**Aucun constat n'est restitué sans contrôle.** Pour chaque constat qui déclencherait une action :

- ouvrir la ligne citée (`sed -n`) — les agents inventent des numéros de ligne plausibles ;
- rejouer la commande citée (tests, build, audit) ;
- pour la réglementation, vérifier que la source est officielle et à jour ;
- écarter explicitement les faux positifs, et dire pourquoi (ex. une constante qui n'est pas
  ce que l'agent a cru).

## 6. Restituer

Un plan, pas un rapport : **ce qui bloque l'échéance**, puis le reste, chacun avec son coût.
Poser les arbitrages à l'utilisateur en une fois (`AskUserQuestion`), pas au fil de l'eau.
Consigner les décisions dans la source de vérité du projet (spec, journal), pas seulement en chat.

## Règles

1. **Lecture seule par défaut.** Un agent n'écrit que si l'utilisateur l'a autorisé, jamais
   dans `data/`, jamais un commit — c'est Claude qui commite, après vérification.
2. **Un agent = une dimension.** Deux sujets dans un prompt donnent deux demi-rapports.
3. **Ne jamais restituer un constat non vérifié** ; le marquer « non vérifié » s'il est
   conservé quand même.
4. **Les secrets ne se recopient pas** : emplacement et nature, jamais la valeur.
5. **Coût** : les agents consomment le quota Gemini, pas celui de Claude ; le temps de Claude
   part dans la vérification — c'est là qu'il faut le dépenser.
