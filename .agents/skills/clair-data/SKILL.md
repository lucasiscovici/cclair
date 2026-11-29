---
name: clair-data
description: Lire, ajouter, corriger, supprimer ou importer les mesures, bilans, preuves, citations et sources de Clair. Utiliser pour modifier les CSV canoniques, importer/exporter Excel ou comprendre les relations et les renommages d’identifiants du dépôt cclerc.
---

# Modifier les données de Clair

1. Lire `AGENTS.md`, puis le schéma courant avec le CLI (`python scripts/data_cli.py --help`) ou `clair_schema` via MCP. Consulter les lignes concernées et leurs dépendances avant de construire une modification.
2. Préparer un lot JSON. Employer les slugs du schéma et les noms exacts des colonnes :

```json
[
  {"action":"update","table":"mesures","id":"M-001","changes":{"Mesure":"Intitulé demandé"}}
]
```

Pour ajouter, utiliser `action: "add"` et `row: {...}`. Pour supprimer, utiliser `action: "delete"` et `id`. La cascade est une option explicite sur une mesure, pas un comportement implicite. Les tables `citations`, `thematiques` et `methode` ont leurs propres clés : les lire dans le schéma.

3. Prévisualiser avec `clair_preview_changes` ou le CLI sans application. Examiner ajouts, modifications, suppressions et alias. Corriger les erreurs de références avant toute écriture.
4. Appliquer le lot autorisé avec la révision retournée par la prévisualisation (`clair_apply_changes`). En cas de révision périmée, relire et prévisualiser ; ne pas réessayer aveuglément avec une révision fraîche.
5. Exécuter `python scripts/data_cli.py sync`, `npm run prepare:data` et les tests, puis examiner `git diff`. Committer dans une branche les entrées, CSV, état, alias et fiches générées modifiés. Ne jamais pousser directement sur `main` ; pour ouvrir la PR et respecter ses deux revues, suivre `clair-publish`.

## Identifiants et données

- Conserver les IDs autant que possible. Si seul l’ID change et que la ligne correspond exactement à une seule ancienne ligne, laisser le synchroniseur réparer les références et conserver l’alias.
- Ne pas fusionner des lignes sur une simple ressemblance, ni recycler un ancien ID. Un changement de titre en même temps qu’un changement d’ID n’est pas une preuve d’identité.
- Les fichiers CSV forment un état complet. Une nouvelle version Excel doit aussi être complète. Ne pas appliquer une feuille partielle comme remplacement du corpus.
- Pour une nouvelle version Excel, utiliser `python scripts/data_cli.py import-excel chemin.xlsx`, puis la même commande avec `--apply` après examen. Synchroniser et préparer les fiches, puis committer ensemble le fichier d’import et les CSV/état/alias/fiches qui en résultent. Ne pas modifier indépendamment les CSV et l’Excel avant la synchronisation.
- Pour le livrable de la PR et du site, lancer `python scripts/export_cached.py` : il produit `build/exports/programme.xlsx` et réutilise le cache quand les données et l’exporteur sont identiques. Pour un export local ad hoc, utiliser `data_cli.py export-excel data/exports/programme.xlsx`. Les données sont conservées ; la mise en forme originale ne constitue pas le format d’édition canonique.
- Conserver citations exactes, limites, révisions, provenance et état des preuves. Ne pas transformer une absence de preuve en verdict « Non tenu ».

Lire `docs/ai.md` pour configurer le serveur MCP local. Le connecteur GitHub peut aussi lire ce guide et modifier les CSV dans une branche ; aucun MCP hébergé n’est nécessaire.
