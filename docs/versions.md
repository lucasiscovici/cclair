# Versions et journal des changements

[Documentation](README.md) · [Journal des changements](../CHANGELOG.md) · [Contribuer](../CONTRIBUTING.md)

Clair utilise **une seule version pour le projet**, déclarée dans `package.json` et reportée dans `package-lock.json`. Les mandats n’ont pas de versions applicatives séparées : leurs empreintes de corpus servent à vérifier la cohérence des données et de la recherche.

La première release prévue est **1.0.0**. Ce numéro est déjà présent dans les fichiers ; aucun tag ni aucune release ne sont créés par l’ajout de ce guide. Une mise en ligne sur Pages et une GitHub Release sont deux actions distinctes.

## Choisir le numéro

| Changement | Niveau | Exemple après 1.0.0 |
| --- | --- | --- |
| Correction compatible, ajustement documentaire ou correction de données | `patch` | 1.0.1 |
| Fonctionnalité nouvelle compatible avec les usages et formats existants | `minor` | 1.1.0 |
| Changement incompatible qui impose une migration ou modifie les contrats existants | `major` | 2.0.0 |

Pour une release regroupant plusieurs changements, retenir le niveau le plus élevé. Chaque PR complète **Non publié** dans `CHANGELOG.md`, sous Ajouts, Modifications, Corrections ou Suppressions selon le besoin. Décrire les effets utiles ; un historique de commits n’est pas nécessaire. Une correction documentaire n’impose pas une release immédiate : plusieurs PR peuvent être regroupées.

## Préparer une release dans une branche

Pour la première release, conserver **1.0.0**, déjà déclarée. Pour les suivantes, exécuter **une seule** des commandes selon le changement :

```sh
npm version patch --no-git-tag-version
npm version minor --no-git-tag-version
npm version major --no-git-tag-version
```

Ces commandes mettent à jour les fichiers de version sans créer de commit ni de tag. Vérifier ensemble `package.json` et `package-lock.json` dans le diff.

Lorsque la release est prête, déplacer les entrées concernées de **Non publié** sous un titre daté, par exemple `## 1.0.0 — YYYY-MM-DD`, en remplaçant la date par celle retenue pour la publication. Conserver une section **Non publié** pour les changements suivants et retirer sa mention de version prévue. Ne pas inventer de date tant que la publication n’est pas planifiée.

Inclure la version et le journal dans la même PR, puis suivre les [contrôles et règles de contribution](../CONTRIBUTING.md#préparer-et-faire-relire-la-pr). Le fait de préparer cette section ne publie rien : tant que le tag et la release ne sont pas créés, il s’agit d’une version préparée.

## Publier après la fusion

1. Attendre la fusion dans `main` et vérifier le succès de la CI pour **le commit exact à publier**. Vérifier aussi le déploiement Pages si l’on annonce cette version comme disponible sur le site.
2. Retenir le SHA du commit de `main` contenant la version et le changelog approuvés. Une fusion par rebase change les SHA : ne pas reprendre celui de la branche PR. Si `main` a avancé, conserver le SHA validé pour cette release.
3. Depuis [GitHub Releases](https://github.com/lucasiscovici/cclerc/releases), créer le tag `v1.0.0` et la release **Clair 1.0.0** sur ce commit. Copier la section correspondante du changelog dans les notes et relire avant publication. Pour une version suivante, remplacer le numéro.

Avec le CLI GitHub, la même opération permet de préciser explicitement le SHA :

```sh
gh release create v1.0.0 --repo lucasiscovici/cclerc --target SHA_DU_COMMIT_VALIDE --title "Clair 1.0.0" --notes-file NOTES_DE_VERSION.md
```

Remplacer les deux valeurs de substitution ; `NOTES_DE_VERSION.md` est un fichier local contenant les notes relues de cette version. Si le tag existe déjà, vérifier qu’il pointe sur le SHA retenu. Ne pas déplacer un tag publié : corriger dans une nouvelle version.

La création d’une release est manuelle ; aucun nouveau workflow ne la déclenche. GitHub Pages reste publié par le workflow de `main`, indépendamment des tags. La publication distincte dans ChatGPT nécessite son propre déploiement, comme expliqué dans [l’architecture](architecture.md#github-github-pages-et-le-site-créé-dans-chatgpt).
