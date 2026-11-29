# Documentation de Clair

[Présentation du projet](../README.md) · [Site public](https://lucasiscovici.github.io/cclerc/)

## Choisir un point de départ

| Je veux… | Guide |
| --- | --- |
| Comprendre le rôle de `web/`, des CSV et des hébergements | [Architecture et publication](architecture.md) |
| Démarrer l’éditeur avec Docker Compose ou Conda | [Installation](installation.md) |
| Ajouter ou corriger une mesure dans un formulaire | [Éditeur local](edition.md) |
| Comprendre les tables, modifier les CSV ou créer un mandat | [Données et mandats](donnees.md) |
| Savoir si la recherche et le chatbot fonctionnent sur mon appareil | [Compatibilité et replis](compatibilite.md) |
| Utiliser une IA avec le dépôt ou les outils MCP | [IA et MCP](ai.md) |
| Installer le projet, vérifier un changement et ouvrir une PR | [Contribuer](../CONTRIBUTING.md) |
| Comprendre les limites d’exposition du serveur local | [Sécurité](../SECURITY.md) |
| Retrouver les changements et préparer une release | [Changelog](../CHANGELOG.md) et [versions](versions.md) |

## Les trois repères essentiels

1. **Un mandat, un corpus.** Le catalogue est dans `mandats/index.json`. Chaque mandat conserve ses propres mesures, preuves, sources et documents.
2. **Les CSV font référence.** Les fiches, JSON et index sont dérivés de ces données. L’éditeur aide à modifier les CSV sans gérer leur format à la main.
3. **Enregistrer n’est pas publier.** Les changements locaux passent par une branche, une PR et les contrôles GitHub avant la publication sur GitHub Pages.
