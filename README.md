# Clair

Explorer le bilan du programme 2017–2022 à partir d’un Excel : fiches, filtres, preuves, sources et réponses documentées dans le navigateur.

## Mettre à jour les données

**Un seul geste : remplacer `data/source/programme.xlsx` par la nouvelle version complète, en gardant ce nom.** Dans GitHub, ouvrir `data/source`, choisir **Add file → Upload files**, déposer le classeur renommé `programme.xlsx`, puis valider le commit sur `main`.

GitHub Actions contrôle les liens, actualise les fiches et publie le site. Voir l’onglet **Actions → Mettre à jour Clair**. Si une validation échoue, la version en ligne précédente reste disponible.

| Dans l’Excel | Résultat |
| --- | --- |
| Nouvel identifiant | Nouvelle fiche et nouveaux passages |
| Identifiant existant, contenu modifié | Fiche et passages actualisés |
| Identifiant absent de la nouvelle version | Fiche supprimée et passages retirés de la recherche |
| Contenu identique | Fichier conservé, embeddings réutilisés si le cache est disponible |
| Simple changement de mise en forme ou d’ordre des lignes | Aucun changement du contenu recherché |

**Garder les identifiants stables** : `M-001`, `P-001`, `SRC-001`, etc. Ne pas renuméroter après suppression et ne pas réutiliser un ancien identifiant pour un autre sujet. Le classeur est un état complet, pas un fichier de seules lignes modifiées. Pour supprimer une mesure, supprimer aussi ses lignes dépendantes (bilan, preuves, citations et liens thématiques) ; sinon le contrôle explique la référence cassée.

Pas de synchronisation complexe : les textes sont comparés, seuls les fichiers différents sont écrits. Le petit index Orama est reconstruit sur l’état courant pour éviter des résultats périmés. Les embeddings optionnels sont mis en cache selon le texte exact et la configuration du modèle. Un cache GitHub évincé impose un recalcul, sans perte de données. L’historique Git conserve les versions précédentes.

## Organisation

- `data/source/programme.xlsx` : **seule source à modifier** pour les données du classeur.
- `data/normalized/*.json` : données structurées générées automatiquement.
- `content/mesures/M-001.md` : une fiche lisible par mesure, avec bilan, preuves et citations.
- `content/sources/SRC-048.md` : une notice par source partagée entre les mesures.
- `documents/SRC-048/` : originaux optionnels, rangés une seule fois par source.
- `web/` : interface du site.

Aucun dossier par preuve : elles sont déjà reliées par identifiants et présentées dans les fiches. Ne pas modifier à la main `content/` et `data/normalized/`.

Le classeur actuel contient 704 mesures, 704 bilans, 1 698 preuves et 1 121 sources. Les données et leurs appréciations viennent du fichier fourni ; le site n’effectue pas de nouvelle vérification factuelle.

## Recherche et IA

Par défaut : **Orama recherche les passages par mots-clés**, puis **Gemini Nano dans Chrome** rédige une réponse à partir de ces passages, avec références. C’est un RAG sans base vectorielle ni serveur. Recherche et navigation fonctionnent même sans IA. L’IA nécessite un Chrome et un matériel compatibles, et le téléchargement initial du modèle. Aucune clé API payante.

Les synthèses restent à vérifier : une citation valide ne prouve pas que l’IA a correctement interprété le passage. Les bilans complets des deux premières mesures retrouvées sont ajoutés au contexte pour conserver les limites et révisions. Les décomptes globaux passent par les filtres et graphiques, calculés sur tout le classeur, jamais par extrapolation de quelques passages.

**Option sémantique, pour plus tard :** lancer le workflow manuellement en cochant `semantic`, ou définir la variable de dépôt `SEMANTIC_SEARCH=true` pour la conserver à chaque publication. Le modèle `Xenova/multilingual-e5-small` est figé à une révision dans `config.json` ; les vecteurs sont préparés une fois, puis réutilisés. Le visiteur active explicitement le modèle local de recherche. La première préparation et le premier téléchargement sont plus longs. Ne pas confondre ce modèle d’embeddings avec le modèle de génération de Chrome.

Les originaux ne sont pas inclus dans le classeur : seuls ses textes sont interrogés tant que les documents n’ont pas été ajoutés. Pour inclure un PDF, placer sa copie autorisée dans `documents/SRC-xxx/`. Un PDF scanné nécessite une transcription/OCR `.txt`. Un texte `.txt` ou `.md` dans ce dossier est préféré au PDF pour éviter le doublon. Les pages/liens sont conservés ; une source supprimée de l’Excel est retirée de la recherche même si son ancien document est conservé dans Git.

L’import Excel depuis le site reste local à l’appareil et permet de prévisualiser un fichier. Il ne publie rien et ne réindexe pas le RAG partagé : la zone de questions est désactivée sur un import local pour éviter de répondre avec l’ancien corpus.

## GitHub Pages (une fois)

Dans **Settings → Pages → Build and deployment**, choisir **GitHub Actions**. Le workflow publie ensuite chaque mise à jour. URL attendue : https://lucasiscovici.github.io/cclerc/.

GitHub Pages et les runners GitHub Actions standards sont utilisables gratuitement pour ce dépôt public, dans leurs limites d’usage. **Le classeur et tous les fichiers de ce dépôt public sont accessibles à tous.** Aucun secret ni document confidentiel ne doit y être ajouté. Pas de backend, pas de MCP, pas de service cloud d’IA facturé.

## Développement

Python 3.12 et Node 22+ :

```sh
pip install -r requirements.txt
npm ci --onnxruntime-node-install-cuda=skip
npm run prepare:data
npm test
npm run build
python -m http.server 8080 --directory dist
```

`npm run build:semantic` ajoute les embeddings (optionnel). `npm run check:generated` vérifie que les fiches correspondent au classeur. `dist/` est un site statique compatible avec un sous-chemin GitHub Pages.

## Composants

Orama (Apache-2.0), Transformers.js (Apache-2.0), modèle multilingual-e5-small (MIT), lecteur SheetJS Community Edition 0.18.5 (Apache-2.0 ; attribution dans le fichier distribué). Les licences des composants n’accordent aucun droit supplémentaire sur les documents sources.
