# Clair — explorer les engagements d’un mandat

**[Ouvrir le site](https://lucasiscovici.github.io/cclerc/)**

Clair présente les mesures, bilans, preuves et sources de plusieurs mandats : présidence, mairie ou autre fonction. Choisir un mandat donne accès à son corpus, ses filtres et son assistant documentaire. Le chatbot recherche avec Orama puis peut rédiger avec l’IA locale de Chrome, sans clé API payante.

## Un dossier par mandat, des CSV comme seule référence

Le catalogue `mandats/index.json` décrit chaque mandat : identifiant, titre, personne, fonction, territoire, années et date d’arrêté du bilan. Les données sont dans `mandats/<id>/data/csv/`, avec sept tables UTF-8 séparées par des points-virgules. Les guillemets CSV standards préservent les citations contenant des retours à la ligne.

| Table | Contenu |
| --- | --- |
| `mesures.csv` | Engagements et objectifs |
| `bilans.csv` | Verdicts, justifications et limites |
| `preuves.csv` | Faits établis et références |
| `citations.csv` | Citations exactes |
| `sources.csv` | Documents et provenance |
| `methode.csv` | Conventions d’évaluation |
| `thematiques.csv` | Liens entre thèmes et mesures |

Un identifiant comme `M-001` appartient à **un mandat précis**. Il peut exister dans plusieurs mandats sans désigner la même mesure. Les sources, documents, alias et bilans restent également dans leur mandat ; il n’existe pas de déduplication globale des sources. Le site conserve la recherche, le chatbot et les favoris dans ce même périmètre. Les résultats ne constituent pas un classement automatique entre fonctions ou périodes différentes.

## Modifier les données simplement

**Avec une interface :** sur Mac, ouvrir `ouvrir-editeur.command` avec Python 3.12 installé. Ou installer les dépendances puis lancer `python scripts/editor_server.py`. Choisir le mandat, chercher une ligne, modifier ses champs, prévisualiser puis appliquer. L’éditeur actualise les CSV et les fiches locales. `--demo` permet un essai sur une copie temporaire. Voir [le guide de l’éditeur](docs/edition.md).

**Avec les scripts :**

```sh
pip install -r requirements.txt
python scripts/data_cli.py list
python scripts/data_cli.py --mandat ID_DU_MANDAT schema
python scripts/data_cli.py --mandat ID_DU_MANDAT show mesures --query M-001
```

Remplacer `ID_DU_MANDAT` par un identifiant du catalogue. L’option `--mandat` se place avant la commande. Pour modifier une ligne, préparer `operations.json` :

```json
[
  {"action":"update","table":"mesures","id":"M-001","changes":{"Sous-thème":"Accès territorial aux soins"}}
]
```

```sh
python scripts/data_cli.py --mandat ID_DU_MANDAT edit --operations operations.json
python scripts/data_cli.py --mandat ID_DU_MANDAT edit --operations operations.json --apply --expected-revision REVISION_DE_LA_PREVISUALISATION
```

La première commande prévisualise sans écrire. La seconde applique si la révision est encore actuelle. Utiliser `action: "add"` avec `row` pour ajouter, ou `action: "delete"` avec `id` pour supprimer. Une suppression de mesure peut supprimer ses relations avec `cascade: true`, uniquement si cette suppression des éléments dépendants est voulue. Les sources partagées sont conservées.

| Changement | Traitement |
| --- | --- |
| Nouvelle ligne | Ajout |
| Même identifiant, contenu différent | Modification |
| Ligne retirée | Suppression avec contrôle des dépendances |
| Seul l’identifiant change, correspondance exacte et unique | Renommage reconnu, références réparées et alias conservé |
| Plusieurs correspondances possibles | Erreur explicite, aucune fusion arbitraire |
| Texte inchangé | Fiche inchangée et vecteur réutilisé si disponible en cache |

Conserver les identifiants reste préférable. Modifier l’identifiant et le titre en même temps ne prouve pas qu’il s’agit de la même ligne. Ne pas recycler les anciens identifiants. Les alias restent limités au mandat concerné.

Après une édition directe des CSV, `python scripts/data_cli.py sync` vérifie tous les mandats et reconnaît les renommages exacts. Pour n’en traiter qu’un, ajouter `--mandat ID_DU_MANDAT` avant `sync`. Les écritures utilisent un verrou et un contrôle de révision. Les exports CSV de l’éditeur portent le nom du mandat et contiennent les données enregistrées, sans les brouillons.

## Ajouter un mandat

Préparer un fichier `nouveau-mandat.json` avec les métadonnées réelles :

```json
{
  "id": "exemple-mairie-2026",
  "title": "Mandat municipal 2026–2032",
  "person": "Nom de la personne",
  "office": "Maire",
  "territory": "Nom de la commune",
  "startYear": 2026,
  "endYear": 2032,
  "assessmentDate": "",
  "description": ""
}
```

```sh
python scripts/data_cli.py create --metadata nouveau-mandat.json
```

Cette commande crée un mandat vide, ses sept CSV et son entrée de catalogue. L’identifiant utilise des minuscules, chiffres et tirets ; il doit être unique. `endYear` peut être `null` si la fin est inconnue ; `assessmentDate` est vide ou au format `YYYY-MM-DD`. Les mandats déjà présents conservent leurs données. Ajouter ensuite les lignes dans le nouveau mandat, puis préparer les fiches avant la PR.

## Recherche et chatbot contextuel

Le chatbot en bas à droite montre le mandat et le contexte utilisé : sélection complète, filtres actifs ou mesure ouverte. Chaque fiche propose une question prête à l’emploi. Les filtres acceptent plusieurs valeurs : **OU dans une même famille, ET entre familles**. La recherche restreint ses candidats à ce contexte avant de classer les passages et n’élargit pas silencieusement une sélection vide.

Trois modes sont proposés : **hybride** (Orama lexical + vecteurs, fusion RRF pondérée 35 % texte / 65 % sémantique), **sémantique** et **mots-clés**. Le modèle `Xenova/multilingual-e5-small`, quantifié et figé à une révision, sert à préparer les passages et à rechercher les questions. Ses fichiers sont téléchargés au premier usage puis mis en cache dans le navigateur.

Le build réutilise les vecteurs des textes inchangés si le cache est disponible. Le cache dépend du texte et du modèle ; renommer un identifiant ne suffit pas à imposer un nouveau calcul. L’index courant élimine les lignes supprimées. Un cache évincé peut nécessiter un nouveau calcul.

La génération utilise Gemini Nano via la Prompt API de Chrome sur les appareils compatibles. Sans génération, les passages et références restent consultables. Les réponses peuvent apparaître progressivement ; les discussions et favoris restent séparés par mandat. Changer de mandat ne transmet pas les échanges du précédent à l’assistant du nouveau corpus. Les synthèses restent à vérifier dans les passages cités, avec leurs limites. Les décomptes portent sur la sélection du mandat, sans extrapolation à partir des seuls passages retrouvés.

Voir les [prérequis, replis et coûts](docs/compatibilite.md). Le site public consulte la version publiée ; l’édition se fait dans [l’application locale](docs/edition.md), puis par PR.

## IA et MCP

`AGENTS.md` et les deux procédures de `.agents/skills/` guident une IA qui travaille dans le dépôt. Ils ne sont pas des outils exécutables et ne s’installent pas automatiquement dans tous les assistants. Le connecteur GitHub peut les lire pour préparer une branche et une PR.

`scripts/mcp_server.py` fournit un **MCP local stdio** : catalogue, schéma, lecture, prévisualisation et application avec révision. Chaque modification désigne explicitement son mandat. Voir [la configuration MCP](docs/ai.md). GitHub Pages sert le site statique ; il n’héberge pas ce processus. Le navigateur ne contient aucun token GitHub, et le MCP ne publie rien.

## Pull requests et publication

Travailler dans une branche et ouvrir une PR vers `main`. La règle est : **deux revues approuvées, `clair-validation` réussi, branche à jour avec sa cible et fusion par rebase uniquement**. Le propriétaire `lucasiscovici` dispose d’une exception manuelle dans GitHub : « Merge without waiting for requirements to be met (bypass rules) », puis « Rebase and merge ». Les agents n’utilisent pas cette exception à sa place.

```sh
python scripts/data_cli.py sync
npm run prepare:data
npm test
npm run build
```

Examiner et committer les CSV modifiés, le catalogue et les fichiers produits dans chaque mandat : `data/input-state.json`, `data/aliases.json`, `data/normalized/` et `content/`. Ne pas éditer manuellement les sorties générées. Si la cible avance, rebaser la branche et relancer les contrôles.

La CI s’exécute sur toutes les PR vers `main`, vérifie l’ascendance de la cible courante et refuse les fichiers générés périmés. Elle ne crée aucun commit. La publication Pages intervient après fusion dans `main` ; une PR ne publie pas en production.

## Organisation et développement

| Chemin | Rôle |
| --- | --- |
| `mandats/index.json` | Catalogue et mandat par défaut |
| `mandats/<id>/data/csv/` | Données canoniques du mandat |
| `mandats/<id>/data/input-state.json`, `mandats/<id>/data/aliases.json` | État et alias gérés par les scripts |
| `mandats/<id>/data/normalized/`, `mandats/<id>/content/` | JSON et fiches générés |
| `mandats/<id>/documents/SRC-xxx/` | Copies documentaires facultatives de ce mandat |
| `mandats/<id>/config.json` | Configuration du corpus |
| `config.json` | Titre du site et modèle de recherche partagé |
| `web/`, `editor/` | Consultation publique et édition locale |

Les URL des sources ne sont pas téléchargées automatiquement. La recherche utilise les textes présents et les documents ajoutés au dossier du mandat. Un texte/OCR fourni est préféré au PDF pour la lecture.

```sh
pip install -r requirements.txt -r requirements-mcp.txt
npm ci --onnxruntime-node-install-cuda=skip
npm run prepare:data
npm test
npm run build
python -m http.server 8080 --directory dist
```

`npm run build` prépare la recherche hybride. `npm run build:lexical` sert aux essais rapides. `npm run check:generated` vérifie les fichiers générés. Le dépôt et le site sont publics : y déposer uniquement des données publiables. Composants : Orama et Transformers.js (Apache-2.0), multilingual-e5-small (MIT), MCP Python SDK (MIT). Les documents sources conservent leurs propres droits.
