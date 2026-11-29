# Modifier Clair depuis une interface locale

L’éditeur ouvre une interface dans votre navigateur pour choisir un mandat, chercher une ligne, ajouter une mesure, corriger un bilan et gérer preuves et sources. Il travaille sur les CSV de votre copie du dépôt, gratuitement en local, sans compte supplémentaire ni clé API.

## Démarrer

**Sur Mac**, avec Python 3.12 installé, ouvrir `ouvrir-editeur.command` depuis le dossier du projet. Le lanceur prépare `.venv`, installe les dépendances et ouvre le navigateur. Une connexion Internet est nécessaire pour la première installation.

L’éditeur est prévu pour Mac et Linux. Le verrouillage utilise `fcntl` ; Windows natif n’est pas pris en charge. Pour démarrer manuellement :

```sh
pip install -r requirements.txt
python scripts/editor_server.py
```

Garder le terminal ouvert pendant l’édition ; `Ctrl+C` arrête le serveur. Pour essayer sans modifier les données réelles :

```sh
python scripts/editor_server.py --demo
```

Ce mode utilise une copie temporaire ; ses modifications ne sont pas reportées dans le projet. Autres options : `--no-open` affiche l’adresse sans ouvrir le navigateur, `--root /chemin/vers/cclerc` choisit un checkout et `--port 8765` choisit le port local.

## Choisir ou créer un mandat

Le sélecteur indique le mandat, sa fonction, son territoire, sa période et sa date de bilan. Les tables affichées, les éléments liés et les exports appartiennent uniquement à cette sélection. Une mesure `M-001` peut exister ailleurs sans être la même mesure.

**Nouveau mandat** crée une entrée de catalogue et sept tables vides. Renseigner la personne, la fonction, le territoire et les dates ; vérifier l’identifiant proposé, modifiable avant création. Les données des autres mandats ne sont pas recopiées. En présence d’un lot de modifications en attente, changer de mandat ou en créer un exige son abandon explicite : aucun brouillon n’est transféré à un autre mandat.

## Modifier une ligne

1. Choisir le mandat et la table, puis chercher la ligne par identifiant ou mots. La recherche ignore accents et casse.
2. Ouvrir la ligne et modifier les champs souhaités, ou ajouter une nouvelle ligne.
3. Prévisualiser le lot. Le schéma, les références et les champs obligatoires sont contrôlés avant écriture.
4. Vérifier le récapitulatif, puis appliquer. L’éditeur enregistre les CSV et prépare les fiches du mandat.

La prévisualisation correspond à une révision précise. Si les données changent entre-temps, recharger et prévisualiser à nouveau : l’éditeur refuse d’écraser les changements. Les prévisualisations expirent après 15 minutes.

Si l’éditeur indique que les données sont enregistrées mais que les fiches n’ont pas été régénérées, la modification est conservée. Corriger la cause signalée puis relancer `npm run prepare:data` avant la PR.

Si seul l’identifiant change et que la correspondance avec une ancienne ligne est exacte et unique, le renommage est reconnu et les références du mandat sont réparées. Les cas ambigus sont signalés. Une suppression de mesure exige de choisir explicitement la suppression de ses éléments dépendants ; les sources partagées sont conservées.

## Exporter les CSV

L’export ZIP contient les sept CSV **enregistrés** du mandat sélectionné. Les brouillons non appliqués ne sont pas inclus. Le nom de l’archive rappelle le mandat ; le format est UTF-8 avec séparateur point-virgule. Les guillemets CSV standards conservent les retours à la ligne des citations.

Les CSV sont la seule référence. On peut aussi les modifier directement dans `mandats/<id>/data/csv/`, puis lancer `python scripts/data_cli.py --mandat ID sync` et `npm run prepare:data` pour vérifier les relations et préparer les fiches.

Après une modification externe des CSV, l’éditeur affiche un aperçu des lignes et références rapprochées, sans écrire dans les fichiers. Cliquer sur **Vérifier les changements de fichiers**, examiner l’aperçu, puis choisir **Enregistrer dans les fichiers** pour valider les changements et réparer les références. Si un lot d’édition est déjà en attente, son aperçu inclut aussi ces changements externes. L’export ZIP reste bloqué jusqu’à leur validation pour éviter de télécharger des tables incohérentes.

## Publier ensuite

L’éditeur ne crée ni commit, ni push, ni PR. Examiner les changements locaux, exécuter les contrôles du projet et proposer une PR vers `main`. Deux approbations, `clair-validation` réussi et une branche à jour sont requis avant fusion par rebase. Le site est publié après fusion. Le propriétaire `lucasiscovici` dispose d’une exception manuelle dans GitHub ; une IA ne doit pas l’utiliser à sa place.

GitHub Pages héberge le site de consultation. L’éditeur nécessite ce petit serveur Python local et ne s’exécute pas sur Pages. Il écoute uniquement sur votre ordinateur (`127.0.0.1`) ; il n’est pas destiné à être exposé sur Internet.
