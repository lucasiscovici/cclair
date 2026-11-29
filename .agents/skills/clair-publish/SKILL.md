---
name: clair-publish
description: Modifier, tester et publier le site Clair et sa recherche sémantique/hybride depuis le dépôt GitHub cclerc. Utiliser pour un changement de code, de filtres, du chatbot contextuel, du modèle d’embeddings ou du workflow GitHub Pages.
---

# Publier Clair

1. Lire `AGENTS.md`, `package.json`, `config.json` et `.github/workflows/publish.yml`. Vérifier `git status` et le HEAD distant avant toute écriture ; préserver le travail existant.
2. Pour les données, suivre `clair-data`. Pour l’interface, modifier `web/`. Ne pas modifier à la main `dist/`, les index ou les fiches générées.
3. Exécuter `npm run prepare:data` et `npm test`, puis le build sémantique/hybride défini dans `package.json`. Réutiliser `.cache/` ; ne pas recalculer les embeddings si texte et configuration du modèle sont identiques.
4. Vérifier que l’index publié et les données ont la même version de corpus. Tester une recherche sémantique, une hybride, une question sans résultat et le contexte de mesure/filtres. Ne jamais annoncer la génération Chrome comme testée si seule la recherche a fonctionné.
5. Examiner le diff et les fichiers qui seront publiés. Effectuer le commit/push autorisé, sans `--force`, puis vérifier les jobs build et deploy de GitHub Actions et l’URL retournée par le déploiement.

## Règles techniques

- GitHub Pages sert des fichiers statiques. Le RAG fonctionne dans le navigateur ; le MCP d’édition fonctionne localement dans un client compatible stdio.
- Ne pas ajouter de token GitHub, clé API ou mot de passe au code navigateur ou au dépôt.
- En cas de changements distants, relire le nouveau HEAD avant de réappliquer les modifications. Ne pas écraser les données générées par un workflow plus récent.
- Le modèle, sa révision, sa dimension, son pooling et ses préfixes sont une seule configuration partagée entre préparation et recherche. Un changement de modèle invalide le cache correspondant.
- La recherche filtrée doit exclure les mesures hors contexte avant de sélectionner les passages. Le chatbot doit montrer son contexte et conserver les limites du bilan avec les extraits.
- Les valeurs multiples d’un même filtre s’unissent ; les familles de filtres se cumulent. Vérifier les résultats vides sans élargir silencieusement le contexte.
- Conserver un repli explicite par mots-clés lorsque le modèle local n’est pas disponible ; ne pas appeler cette recherche « sémantique ».
