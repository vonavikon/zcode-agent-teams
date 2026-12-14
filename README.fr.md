# agent-teams : équipes d'agents pour ZCode

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE) [![VirusTotal: v2.1.0a6 tarball, 0 of 62 flagged](https://img.shields.io/badge/VirusTotal-v2.1.0a6_tarball%3A_0_of_62_flagged-brightgreen)](https://www.virustotal.com/gui/file/bb38aa9e682db4511ca98d058d6d2c8f252c8eb170fd3f61f8dfcf0fd5265a1b)

[English](README.md) · [Русский](README.ru.md) · [中文](README.zh.md) · [Español](README.es.md) · **Français**

Confiez une tâche à une équipe de spécialistes d'IA et gardez-la sous contrôle sans lire de code : décrivez ce que vous voulez en mots simples, confirmez le plan, suivez le tableau de bord et recevez un résultat qui a été vérifié avant d'être accepté, avec un rapport à montrer à un responsable.

Un portage de l'approche [Claude Code Agent Teams](https://code.claude.com/docs/en/agent-teams) vers la mécanique de ZCode où le cycle d'acceptation est imposé par le moteur et non par la discipline des agents : plusieurs agents travaillent dans des worktrees git isolés sur une même base de code et chaque résultat passe la porte d'acceptation avant intégration.

## Ce qu'il fait pour vous

| Votre situation | Ce que fait le moteur |
|---|---|
| Vous avez une tâche et pas de plan | Il pose la seule question qui compte maintenant, montre le plan en mots, et le lead crée l'équipe seulement après votre oui |
| Le travail est en cours | Chaque spécialiste travaille dans son espace isolé et n'écrit que dans les fichiers qui lui ont été donnés. Une écriture en dehors fait échouer la vérification |
| Un spécialiste remet son travail | Quelqu'un d'autre le vérifie : le moteur lance lui-même les commandes des critères et seul le lead donne le verdict. Ce qui a passé entre dans le résultat octet par octet |
| Vous ouvrez le tableau de bord | Vous voyez ce que l'équipe fait maintenant, quelle part est finie, à quoi travaille chaque spécialiste, ce qui attend votre décision et combien du budget est dépensé. En mots simples, en anglais ou en russe, avec un second niveau pour les détails techniques |
| Vous devez intervenir | Depuis le tableau de bord : pause, un essai de plus pour une étape, annuler une étape, arrêter l'équipe (ce qui est accepté est assemblé quand même), relever le budget. Une action avec des conséquences demande d'abord confirmation |
| Un spécialiste cesse de répondre | Aucun travail n'est perdu : l'étape repart dans la file (dans la limite des relances), le dossier de la tentative échouée est conservé et le tableau de bord le montre |
| L'argent s'épuise | Le moteur tient le budget de l'équipe et la limite par étape. Une fois épuisé, aucun nouveau travail ne commence et le tableau de bord dit pourquoi |
| Le travail est fini | Un rapport dans un seul fichier, douze sections, à montrer tel quel à un responsable |

## Pourquoi il est utile

- **Comme outil.** Pour un travail qui se divise en parties indépendantes : un même objet relu sous plusieurs angles (sécurité, performance, couverture), des hypothèses concurrentes sur un même bug, une implémentation par couches. Votre attention va aux décisions, pas au processus.
- **Comme filet de sécurité.** Le tableau de bord ne montre que ce que le moteur a enregistré. Un coût inconnu est dit inconnu.
- **Comme base pour construire.** Un portage de l'approche Claude Code Agent Teams vers ZCode. Licence MIT, sans réseau et sans dépendances : Python 3.10 et git suffisent.

## Ce qui est prouvé, et ce qui ne l'est pas

Prouvé par des exécutions :

- Deux exécutions réelles avec des agents de modèle sont consignées dans le dépôt. Le 25 novembre 2026, deux exécuteurs et deux vérificateurs indépendants ont mené une modification du moteur lui-même jusqu'à l'acceptation et à l'intégration. Le 7 décembre 2026, une équipe de quatre étapes a tourné sur le moteur publié : un vérificateur a attrapé un défaut réel, le lead a repris le travail d'un spécialiste perdu et l'équipe a été arrêtée depuis le tableau de bord avec un exécuteur actif. Ce que la seconde exécution a montré de faux est corrigé depuis 2.1.0a7, chaque constat tenu par un test.
- 1568 tests automatisés sur macOS, avec Python 3.10 à 3.15.
- Le tableau de bord de cent étapes et vingt spécialistes s'ouvre dans un navigateur en environ une demi-seconde.

Pas encore prouvé :

- Que le tableau de bord soit clair pour des personnes sans formation technique : la session avec cinq personnes n'a pas eu lieu. La ligne 2.1 est publiée en versions alpha, et 2.1.0 attend cette session.
- Si deux, trois ou cinq exécuteurs valent la peine face à un seul : la comparaison n'a pas été lancée.
- Windows et Linux : les derniers changements n'ont été lancés que sur macOS.
- Une autre monnaie que le dollar américain.
- Un téléphone en main, et un lecteur d'écran.

## Ce que contient le plugin

- **Machine à états et état SQLite** : chaque changement de statut est une transition protégée à chaîne de hash dans `state.db` ; aucune mise à jour perdue, piste d'audit complète, sauvegardes et migrations automatiques
- **Espaces de travail isolés** : un worktree et une branche git par tentative de tâche, commit de base enregistré, le travail non commité survit aux crashes et aux releases
- **Contrôle des écritures** : le diff réel est comparé au `files_write` de la tâche ; toute écriture hors ensemble fait tomber la porte
- **Exécution immuable** : le submit exige un worktree propre, épingle un instantané immuable (git ref + SQLite) et la vérification porte sur cet instantané ; ce qui est accepté est octet pour octet ce qui est intégré
- **Porte d'acceptation machine** : le moteur exécute lui-même les critères à commande ; un critère obligatoire échoué annule un PASS. Un PASS exige en plus un rapport de vérification structuré (ou un override du lead audité). L'exécutant ne valide jamais son propre travail : les verdicts exigent le token du lead, les soumissions le token d'exécution
- **Porte d'intégration et apply** : les SHA acceptés fusionnent en ordre DAG dans une branche d'intégration avec contrôle facultatif ; apply est une étape séparée en fast-forward qui refuse un projet sale ou une base déplacée
- **Récupération et fencing** : timeouts de lease, de heartbeat et de la tentative entière ; les tentatives perdues sont isolées (token mort, worktree en quarantaine conservé) et remises en file dans les limites
- **Observabilité** : tokens tirés des notifications des sous-agents, coût avec des indicateurs de qualité explicites, métriques de run dont la comparaison équipe contre agent unique, un rapport HTML autonome et un export Langfuse idempotent
- **Tableau de bord en direct pour un responsable non technique** : `team.py ui` sert une page en lecture seule et affiche son adresse (`--open` ouvre aussi le navigateur) : le plan en schéma, comment le temps s'est passé, ce que fait chaque spécialiste, ce qui attend la décision du responsable et pourquoi, la confiance accordée aux résultats, la dépense face au budget, les problèmes et comment chacun s'est terminé, et les fichiers de chaque résultat tels qu'ils ont été acceptés, en mots simples ; seule, elle ne change rien et laisse le responsable agir seulement quand le lead l'a lancée avec cette autorité (point suivant). Il s'ouvre en anglais ; un champ de l'en-tête le passe en russe, et les mots du serveur suivent ce choix
- **Un budget qui tient** : convenez d'un budget pour l'équipe et d'une limite par tâche ; une fois épuisé, aucun nouveau travail ne démarre (code de sortie 2, `BUDGET_LIMIT`), les exécuteurs en cours ne sont pas arrêtés et le tableau de bord dit pourquoi
- **Une tâche en mots simples** : décrivez ce que vous voulez ; le moteur pose la seule question qui compte, montre le plan en mots simples et crée l'équipe seulement après votre oui (`team.py plan --brief`, `init --brief`)
- **Le responsable peut agir depuis le tableau de bord** : quand le lead lui prête son autorité, mettre en pause et reprendre, permettre une nouvelle tentative d'une étape, annuler une étape, arrêter toute l'équipe, demander une vérification, intégrer, appliquer, augmenter le budget, avec une confirmation là où il y a des conséquences ; le jeton du lead n'atteint jamais la page
- **Un rapport pour un responsable** : un seul fichier en mots simples, douze sections, fait pour être montré ; les détails techniques sont repliés à la fin

Rôles : le lead est la session ZCode principale ; teammates et vérificateurs sont des sous-agents (les profils de rôle sont dans `agents/`).

## Installation

Clonez le dépôt (`git clone https://github.com/vonavikon/zcode-agent-teams.git`). Dans ZCode : Plugin Marketplace → Add → Add Plugin Marketplace → indiquer le répertoire du clone (marketplace.json à sa racine). Puis Personal → zcode-agent-teams → agent-teams → Install.

La skill apparaît sous le nom `agent-teams`. Le moteur exige Python 3.10+ et git, et rien d'autre (bibliothèque standard seule). Le tableau de bord n'a pas de connexion et ne répond, par défaut, que sur la machine où il a été lancé. L'export Langfuse requiert en plus `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` et éventuellement `LANGFUSE_HOST` (le self-hosted fonctionne ; les traces passent par le endpoint OTLP, le mode events_only suffit).

## Fonctionnement

```
lead: tasks.json (validated: DAG, paths, write overlaps)
  └─ team.py init                     prints the LEAD TOKEN once
  └─ spawn teammates (Agent tool, background)      ← 2-5 agents
       └─ teammate: claim (execution token, worktree) → work → submit
            └─ lead spawns a verifier (read-only) on each VERIFICATION REQUEST
                 ├─ engine runs command-backed criteria itself
                 ├─ PASS → verify --verdict pass --report report.json --lead-token ...
                 └─ FAIL → verify --verdict fail --feedback "..." --lead-token ... → executor fixes
                      (2nd FAIL by default → blocked: the lead releases it or handles it)
  └─ team.py integrate --lead-token ... [--check CMD] [--apply]
  └─ team.py status → all completed; report --out run.html; metrics; langfuse
  └─ team.py ui → the address of the live read-only board for the owner

```

## Recettes

- **Revue sous N angles** : sécurité, performance et couverture sur un même objet, chaque angle écrit son propre fichier
- **Hypothèses concurrentes** : N enquêteurs indépendants sur un même bug, le débat est une tâche à part. Protège contre l'ancrage sur la première hypothèse
- **Implémentation parallèle par couches** : découpage en fichiers disjoints, `deps` fixe l'ordre des vagues, la porte d'intégration fusionne le résultat

## Quand une équipe n'est pas nécessaire

Tâches séquentielles, modifications d'un seul fichier, beaucoup de dépendances : une session ou un seul sous-agent revient moins cher. Les tokens croissent linéairement avec chaque teammate. `metrics` donne une estimation du gain, la somme des durées des tâches divisée par le temps total, et non une exécution avec un seul agent.

## Structure

```
plugins/agent-teams/
  .zcode-plugin/plugin.json          manifest (skills + agents)
  agents/                            executor and verifier role profiles
  skills/agent-teams/SKILL.md        the lead playbook
  skills/agent-teams/references/     teammate and verifier prompts
  skills/agent-teams/scripts/
    team.py                          engine CLI
    team_v02.py                      legacy v0.2 engine for old teams
    agent_teams/                     the package (engine, storage, locks,
                                     validation, workspaces, quality,
                                     observability, report, langfuse)
                                     + dashboard/ (the board page)
DESIGN.md                           le système visuel du tableau de bord : jetons, composants, règles
PRODUCT.md                          what the product is for and what is proven
SPEC.md                             the contract of the engine
BACKLOG.md                          what is done and what is open
docs/                                architecture, state machine, security,
                                     workspace isolation, verification,
                                     observability, cost model, testing,
                                     troubleshooting, i18n,
                                     usability protocol
schemas/tasks.schema.json            JSON Schema for the task spec
schemas/verification-report.schema.json  JSON Schema for a verification report
tests/                               unit, security, concurrency (real
                                     processes), integration scenarios
marketplace.json                     installation catalog
examples/                            task examples and run artifacts

```

## Compatibilité

Les équipes créées par le moteur v0.2 (fichiers JSON sans `state.db`) continuent de fonctionner via `team_v02.py` (le moteur hérité n'est pas couvert par les tests). Les nouvelles équipes utilisent `team.py` et le moteur SQLite. Les miroirs v0.2 (`tasks.json`, `inbox/`, `events.jsonl`) sont toujours écrits à chaque mutation.

## Licence

MIT
