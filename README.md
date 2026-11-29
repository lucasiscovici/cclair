# Clair — données, recherche et assistant local

**Site : https://lucasiscovici.github.io/cclerc/**

Explorer les mesures, bilans, preuves et sources du programme 2017–2022. Le chatbot en bas à droite recherche dans les documents avec Orama puis rédige avec l’IA locale de Chrome, sans clé API payante.

## Modifier les données : CSV ou Excel

**La référence est maintenant `data/csv/` : un CSV UTF-8 par feuille, séparateur point-virgule.** Les citations contenant des retours à la ligne sont conservées grâce aux guillemets CSV standards. Les colonnes, dates, textes et identifiants sont conservés ; la mise en forme du classeur n’est pas le format de stockage.

Deux parcours possibles :

- **CSV** : modifier `mesures.csv`, `bilans.csv`, `preuves.csv`, etc. dans une branche ou utiliser le script ci-dessous. Les changements sont lisibles dans GitHub.
- **Excel** : importer la nouvelle version complète avec `data_cli.py import-excel … --apply`, puis préparer et committer les CSV et les fiches obtenus dans une branche. Pour repartir des dernières données CSV, exporter un nouveau classeur avant de l’éditer.

Ne pas modifier indépendamment les CSV et le fichier d’import Excel : le système signale ce conflit au lieu d’écraser des changements. Les CSV produits par un import Excel doivent en revanche être committés avec cet import. L’Excel d’import n’est pas réécrit après chaque édition CSV ; utiliser l’export pour obtenir un classeur à jour.

| Changement | Traitement |
| --- | --- |
| Nouvelle ligne | Ajout |
| Même identifiant, contenu modifié | Modification |
| Ligne retirée | Suppression, avec contrôle des dépendances |
| Seul l’identifiant change, correspondance exacte et unique | Renommage reconnu, liens réparés, ancien identifiant conservé comme alias |
| Plusieurs correspondances possibles | Arrêt avec explication, aucune fusion au hasard |
| Ligne identique | Fichier conservé ; vecteur réutilisé |

Conserver les identifiants reste préférable. Changer l’identifiant **et** le contenu ne suffit pas à prouver qu’il s’agit de la même ligne : ce cas reste un ajout/suppression. Les anciens identifiants ne doivent pas être recyclés. Les alias maintiennent les anciennes URL et les références documentaires.

## Ajouter, modifier et supprimer facilement

**Avec une interface :** ouvrir `ouvrir-editeur.command` sur Mac, ou lancer `python scripts/editor_server.py` après installation des dépendances. L’éditeur s’ouvre dans le navigateur : recherche dans les tables, formulaires, éléments liés, brouillon de modifications, prévisualisation et enregistrement. Il écrit les CSV locaux et prépare les fiches, sans publier sur GitHub. Un mode `--demo` permet de l’essayer sur une copie temporaire. Voir [le guide complet](docs/edition.md).

**Avec les scripts :**

Installer Python 3.12 et les dépendances, puis consulter le schéma ou une ligne :

```sh
pip install -r requirements.txt
python scripts/data_cli.py schema
python scripts/data_cli.py show mesures --query M-001
```

Créer un fichier `operations.json` contenant les changements demandés, par exemple :

```json
[
  {"action":"update","table":"mesures","id":"M-001","changes":{"Sous-thème":"Accès territorial aux soins"}}
]
```

```sh
python scripts/data_cli.py edit --operations operations.json
python scripts/data_cli.py edit --operations operations.json --apply --expected-revision REVISION_DE_LA_PREVISUALISATION
```

La première commande valide et prévisualise sans écrire. La seconde applique le lot si les données n’ont pas changé entre-temps.

- Ajouter : `{"action":"add","table":"mesures","row":{"ID mesure":"M-705","Mesure":"Intitulé demandé","Thématique":"Santé"}}`.
- Supprimer : `{"action":"delete","table":"mesures","id":"M-705"}`.
- Supprimer aussi les lignes dépendantes d’une mesure : ajouter `"cascade":true`. Les sources partagées restent conservées.
- Modifier plusieurs tables dans un même lot pour conserver la cohérence des relations.

```sh
python scripts/data_cli.py import-excel mon-nouveau-classeur.xlsx
python scripts/data_cli.py import-excel mon-nouveau-classeur.xlsx --apply
python scripts/data_cli.py export-excel data/exports/programme.xlsx
python scripts/data_cli.py sync
```

Les modifications sont validées avant écriture. Le script utilise un verrou local et un contrôle de révision ; l’historique Git permet de revenir en arrière. Sur GitHub, proposer les changements par une **pull request vers `main`** : committer les entrées modifiées ainsi que les CSV, l’état, les alias et les fiches produits par les scripts. La CI vérifie que cette préparation n’introduit aucune différence. Elle ne crée jamais de commit dans `main`. Après les deux approbations et la fusion autorisée, le workflow publie automatiquement le site. En cas d’échec, le site précédent reste en ligne.

## Pull requests et publication

`main` reçoit les changements par PR. La règle de contribution est : **deux revues approuvées, contrôle `clair-validation` réussi, branche à jour avec sa cible, fusion par rebase uniquement**. Le propriétaire `lucasiscovici` dispose d’une exception manuelle : cocher **Merge without waiting for requirements to be met (bypass rules)**, puis **Rebase and merge**. Les collaborateurs restent soumis aux règles ; les agents préparent les PR et n’utilisent pas cette exception à sa place.

```sh
python scripts/data_cli.py sync
npm run prepare:data
npm test
npm run build
python scripts/export_cached.py
```

Examiner et committer les sorties modifiées de `data/csv/`, `data/input-state.json`, `data/aliases.json`, `data/normalized/` et `content/` dans la branche de travail. Ne pas modifier ces sorties générées à la main. Ouvrir ensuite une PR. Si `main` avance, rebaser la branche sur la cible actuelle et laisser la CI vérifier à nouveau ; les approbations requises doivent être présentes au moment de la fusion.

La CI s’exécute sur **toutes les PR vers `main`**, même si seuls des fichiers de documentation changent. Elle vérifie aussi que le HEAD courant de la cible est un ancêtre de la branche PR. La protection GitHub impose de rester à jour au moment de fusionner. La publication Pages n’a lieu qu’après un push résultant d’une fusion dans `main` ; une PR ne publie pas en production.

## Récupérer l’Excel à jour

Chaque exécution réussie fournit un artefact **`programme-excel`** dans GitHub Actions. Après fusion et déploiement, le même classeur est proposé à l’adresse du site `exports/programme.xlsx`. Il est exporté depuis les CSV courants, avec toutes les feuilles et colonnes ; la présentation originale du classeur importé n’est pas reproduite.

Le script `scripts/export_cached.py` vérifie les données et le code d’export : **CSV modifiés ou exporteur modifié → nouvel Excel**. Un simple changement du site réutilise l’Excel en cache. Si GitHub évince le cache, l’export est régénéré. Publier l’artefact à chaque build ne signifie donc pas refaire l’export à chaque fois.

## Chatbot et recherche

Le chatbot affiche son contexte : toute la sélection, les filtres actifs ou la mesure ouverte. Chaque fiche propose une question prête à l’emploi. Le bouton de retour aux filtres retire le contexte épinglé d’une mesure.

Les réponses apparaissent progressivement avec `promptStreaming()` lorsque Chrome le propose. **Nouvelle discussion** ouvre un échange distinct ; le menu **Historique** retrouve jusqu’à 10 discussions de 8 échanges chacune dans la session de cet onglet (`sessionStorage`, y compris après rechargement). Les passages cités et le contexte restent associés à chaque réponse. Cet historique n’est pas synchronisé sur un serveur. Le champ de saisie se vide après une réponse réussie ; un nouveau brouillon saisi entre-temps est conservé. Changer de discussion ou de contexte arrête la réponse en cours.

Les filtres acceptent plusieurs valeurs : **OU dans une même famille, ET entre familles**. Par exemple Santé OU Handicap, combiné avec Tenu OU Partiellement tenu. La recherche limite ses candidats au périmètre avant de classer les passages. Elle n’élargit pas silencieusement une sélection vide.

Chaque liste de filtres propose une recherche de modalités, insensible aux accents. Chercher une autre modalité conserve les cases déjà cochées.

Trois modes :

- **Hybride, par défaut** : recherche lexicale Orama + similarité vectorielle, fusion des classements (RRF, poids 35 % texte / 65 % sémantique).
- **Sémantique** : similarité de sens, même si les mots diffèrent.
- **Mots-clés** : utilisable sans télécharger le modèle sémantique.

Le modèle d’embeddings `Xenova/multilingual-e5-small`, quantifié et figé à une révision, est partagé entre la préparation et les requêtes. Ses poids sont téléchargés au premier usage puis mis en cache par le navigateur. Les vecteurs du corpus sont distribués en binaire compact ; l’index Orama est construit localement.

**À chaque mise à jour, seuls les textes nouveaux/modifiés nécessitent un nouveau calcul de vecteur** si le cache est disponible. Le cache dépend du texte et de la configuration du modèle, pas de l’identifiant. GitHub peut évincer son cache : dans ce cas le calcul est refait. Le petit index est reconstruit sur l’état courant pour éliminer les résultats supprimés.

La génération utilise Gemini Nano via la Prompt API de Chrome, selon la disponibilité matérielle et navigateur. La recherche fonctionne aussi sans génération. Les synthèses doivent être vérifiées dans les passages cités ; les verdicts, preuves et réserves restent ceux du fichier fourni. Les décomptes globaux sont calculés sur la sélection complète, jamais extrapolés depuis les seuls passages retrouvés.

Le site consulte uniquement la version publiée des données. Il ne propose pas d’import Excel local ; un lien discret en bas de page permet de télécharger le classeur courant. Les modifications passent par les CSV, les scripts et le MCP décrits plus haut. L’éditeur local séparé permet de modifier ces données avec des formulaires ; voir [le guide de l’éditeur](docs/edition.md).

Voir les [prérequis des navigateurs, les modes de secours et les coûts](docs/compatibilite.md).

## Donner accès à une IA

- `AGENTS.md` et `.agents/skills/clair-data/SKILL.md` expliquent comment manipuler les données.
- `.agents/skills/clair-publish/SKILL.md` explique la recherche, les vérifications et la publication.
- `scripts/mcp_server.py` expose un **serveur MCP local stdio** : schéma, lecture, prévisualisation, application avec révision, export Excel. Voir [la configuration MCP](docs/ai.md).

**`AGENTS.md` est un guide lu par une IA ; ce n’est pas un outil MCP exécutable.** Les fichiers `SKILL.md` décrivent les procédures. Les outils réellement appelables sont définis dans `scripts/mcp_server.py`. Ces guides sont dans le dépôt ; ils ne sont pas installés automatiquement dans tous les assistants. Une IA ayant le connecteur GitHub peut les lire et proposer des modifications. Un client MCP local compatible peut lancer le serveur. **GitHub Pages héberge le site statique, pas le processus MCP.** Aucun token GitHub n’est exposé dans le navigateur ; le MCP ne pousse pas de commits.

## Où sont les fichiers ?

- `data/csv/` : données canoniques à éditer.
- `data/source/programme.xlsx` : entrée pour importer un classeur complet.
- `data/input-state.json`, `data/aliases.json` : suivi des versions et identifiants, géré par les scripts.
- `data/normalized/`, `content/mesures/`, `content/sources/` : JSON et fiches générés, ne pas éditer à la main.
- `documents/SRC-xxx/` : originaux facultatifs, une seule copie par source ; un texte/OCR est préféré au PDF si fourni.
- `web/` : interface.
- `build/exports/programme.xlsx` : Excel courant préparé pour les artefacts et le site, non édité à la main.

Les originaux référencés par le classeur ne sont pas inclus automatiquement. La recherche porte sur les textes effectivement présents, complétés par les fichiers ajoutés dans `documents/`. Aucune URL n’est téléchargée automatiquement.

## Développement

```sh
pip install -r requirements.txt -r requirements-mcp.txt
npm ci --onnxruntime-node-install-cuda=skip
npm run prepare:data
npm test
npm run build
python scripts/export_cached.py
python -m http.server 8080 --directory dist
```

`npm run build` prépare la recherche hybride. `npm run build:lexical` sert aux essais rapides sans embeddings. `npm run check:generated` vérifie les sorties. GitHub Pages est déjà configuré pour GitHub Actions.

Le dépôt et le site sont publics : n’y déposer que des données publiables. Composants : Orama et Transformers.js (Apache-2.0), multilingual-e5-small (MIT), MCP Python SDK (MIT). Les documents sources conservent leurs propres droits.
