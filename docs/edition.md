# Modifier Clair depuis une interface locale

L’éditeur ouvre une interface dans votre navigateur pour chercher une ligne, ajouter une mesure, corriger un bilan, gérer les preuves et sources ou importer un classeur complet. Il travaille sur les fichiers de votre copie du dépôt. Il fonctionne gratuitement en local, sans compte supplémentaire ni clé API.

## Démarrer

**Sur Mac**, avec Python 3.12 installé, ouvrir `ouvrir-editeur.command` depuis le dossier du projet. Le lanceur prépare l’environnement `.venv`, installe les dépendances nécessaires au premier lancement, puis ouvre le navigateur. Une connexion Internet est nécessaire pour cette première installation.

L’éditeur est prévu pour Mac et Linux. Le verrouillage des fichiers utilise `fcntl` ; Windows natif n’est pas pris en charge.

Pour lancer manuellement, depuis le dossier du projet :

```sh
pip install -r requirements.txt
python scripts/editor_server.py
```

Le navigateur s’ouvre automatiquement à l’adresse locale indiquée dans le terminal. Garder ce terminal ouvert pendant l’édition ; `Ctrl+C` arrête le serveur.

Pour essayer sans modifier vos données réelles :

```sh
python scripts/editor_server.py --demo
```

La démonstration utilise une copie temporaire. Ses modifications ne sont pas reportées dans les fichiers du projet.

Options utiles :

- `--no-open` : afficher l’adresse sans ouvrir automatiquement le navigateur.
- `--root /chemin/vers/cclerc` : choisir la copie du dépôt à modifier.
- `--port 8765` : choisir un autre port local si celui proposé est occupé.

## Modifier une ligne

1. Choisir la table et chercher la ligne par son identifiant ou quelques mots. La recherche ignore les accents et la casse.
2. Ouvrir la ligne, modifier les champs souhaités ou ajouter une nouvelle ligne.
3. Prévisualiser les changements. Les références et les champs obligatoires sont contrôlés avant l’écriture.
4. Vérifier le récapitulatif, puis appliquer. L’éditeur actualise les CSV et les fiches locales.

Une prévisualisation correspond à une révision précise du fichier. Si les données ont changé entre la prévisualisation et l’application, l’éditeur refuse d’écraser les changements : recharger, puis prévisualiser à nouveau. Les prévisualisations expirent après 15 minutes ; elles doivent alors être refaites.

Si l’éditeur indique que les données sont enregistrées mais que les fiches n’ont pas été régénérées, la modification est bien conservée. Corriger la cause signalée puis relancer `npm run prepare:data` avant de préparer la PR.

Si seul l’identifiant d’une ligne change et que la correspondance avec l’ancienne ligne est exacte et unique, le renommage est reconnu et ses références sont adaptées. Les cas ambigus sont signalés.

Une suppression de mesure ne supprime pas automatiquement ses preuves, citations, bilan ou liens thématiques. L’option de suppression des éléments dépendants doit être choisie explicitement. Une source partagée avec d’autres mesures est conservée.

## Importer et exporter

**Import Excel** : sélectionner une version complète du classeur, contenant les sept feuilles attendues. Examiner la prévisualisation avant d’appliquer. Un import remplace l’état courant : ne pas importer un fichier contenant seulement quelques lignes modifiées. Les colonnes et les relations sont contrôlées ; les cellules sont des données et ne déclenchent aucune action.

**Export Excel** : télécharger un classeur correspondant aux données locales **enregistrées**. Les brouillons non appliqués ne sont pas exportés. Les textes, feuilles et colonnes sont conservés ; la mise en forme originale n’est pas reproduite.

**Export CSV** : télécharger une archive ZIP contenant les sept CSV enregistrés, sans les brouillons non appliqués. Le format est UTF-8, séparateur point-virgule ; les citations avec des retours à la ligne sont conservées.

## Publier ensuite

L’éditeur **ne publie rien automatiquement** : il ne crée ni commit, ni push, ni PR. Examiner les changements locaux, lancer les contrôles du projet et proposer une PR vers `main`. Les deux approbations, la CI réussie et une branche à jour sont requises avant la fusion par rebase. La publication du site intervient après cette fusion. Le propriétaire `lucasiscovici` dispose d’une exception manuelle dans GitHub ; une IA ne doit pas utiliser ce contournement à sa place.

GitHub Pages héberge le site de consultation. Cet éditeur nécessite le petit serveur Python local et ne s’exécute pas comme serveur sur GitHub Pages. Il écoute uniquement sur votre ordinateur (`127.0.0.1`) ; il n’est pas conçu pour être exposé sur Internet.
