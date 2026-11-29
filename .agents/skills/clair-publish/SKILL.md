---
name: clair-publish
description: Modifier, tester et publier le site Clair et sa recherche sémantique/hybride depuis le dépôt GitHub cclerc. Utiliser pour un changement de code, de filtres, du chatbot contextuel, du modèle d’embeddings ou du workflow GitHub Pages.
---

# Publier Clair

1. Lire `AGENTS.md`, `package.json`, `config.json` et `.github/workflows/publish.yml`. Vérifier `git status` et le HEAD distant avant toute écriture ; préserver le travail existant. Travailler dans une branche dédiée, jamais directement sur `main`.
2. Pour les données, suivre `clair-data`. Pour l’interface, modifier `web/`. Ne pas modifier à la main `dist/`, les index ou les fiches générées.
3. Exécuter `python scripts/data_cli.py sync`, `npm run prepare:data` et `npm test`, puis le build sémantique/hybride défini dans `package.json`. Préparer `build/exports/programme.xlsx` avec `python scripts/export_cached.py`. Réutiliser `.cache/` : les embeddings dépendent du texte/modèle, l’Excel des CSV/exporteur. Committer dans la branche les CSV, état, alias, JSON et fiches modifiés par la préparation ; la CI exige que ces sorties soient déjà cohérentes.
4. Vérifier que l’index publié et les données ont la même version de corpus. Tester une recherche sémantique, une hybride, une question sans résultat et le contexte de mesure/filtres. Ne jamais annoncer la génération Chrome comme testée si seule la recherche a fonctionné.
5. Examiner le diff et ouvrir une PR vers `main`. Vérifier que la branche contient la dernière version de sa cible ; si elle avance, rebaser et relancer la CI. Obtenir deux revues approuvées et le contrôle `clair-validation` réussi avant toute fusion. S’arrêter avant de fusionner tant que ces conditions manquent ; ne pas s’auto-approuver ni contourner la protection.
6. Effectuer uniquement la fusion par rebase autorisée. Le push issu de cette fusion déclenche le déploiement ; vérifier les jobs et l’URL retournée. Une PR ne déploie jamais en production.

## Règles techniques

- GitHub Pages sert des fichiers statiques. Le RAG fonctionne dans le navigateur ; le MCP d’édition fonctionne localement dans un client compatible stdio.
- Ne pas ajouter de token GitHub, clé API ou mot de passe au code navigateur ou au dépôt.
- En cas de changements distants, relire le nouveau HEAD avant de rebaser les modifications. Ne jamais forcer `main`. La CI n’effectue aucun commit/push et fonctionne avec `contents: read` ; elle refuse les sorties générées périmées.
- Exécuter le contrôle sur toutes les PR vers `main`, sans filtre de chemins qui laisserait une vérification requise absente. Conserver la vérification explicite de l’ascendance de la cible courante et la protection GitHub qui exige une branche à jour au moment de fusionner.
- Fournir l’artefact Excel de chaque build réussi ; sa présence n’implique pas une régénération si le cache correspond déjà aux données. Publier cet export dans `dist/exports/programme.xlsx` seulement avec la version fusionnée.
- Le modèle, sa révision, sa dimension, son pooling et ses préfixes sont une seule configuration partagée entre préparation et recherche. Un changement de modèle invalide le cache correspondant.
- La recherche filtrée doit exclure les mesures hors contexte avant de sélectionner les passages. Le chatbot doit montrer son contexte et conserver les limites du bilan avec les extraits.
- Les valeurs multiples d’un même filtre s’unissent ; les familles de filtres se cumulent. Vérifier les résultats vides sans élargir silencieusement le contexte.
- Conserver un repli explicite par mots-clés lorsque le modèle local n’est pas disponible ; ne pas appeler cette recherche « sémantique ».
