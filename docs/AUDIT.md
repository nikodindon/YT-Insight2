# Audit technique de YT-Insight V1

**13 décembre 2026** · [Révision 2dc448c](https://github.com/nikodindon/YT-Insight/tree/2dc448c) · Python 3.12 · Linux

## Méthode et verdict

Revue statique du parcours CLI, des formats, de la configuration, des modules de traitement et des tests. Exécution de la suite sur une copie de travail. Aucun changement publié dans le dépôt source. La V1 est une bonne base fonctionnelle pour un opérateur en terminal. Les principales limites pour un usage quotidien sont la traçabilité des citations, la gestion des variantes et la reprise après incident.

| Installation de test | Résultat observé |
|---|---|
| requirements-dev.txt avec pytest puis python -m pytest -q | 254 réussites, 3 échecs |
| Même environnement avec json-repair ajouté | 257 réussites, 1 avertissement de compatibilité pytest/anyio |

Les trois cas concernent le JSON tronqué, les sauts de ligne littéraux et les virgules finales dans TestExtractJsonObjectTolerant. Le paquet est déclaré dans pyproject.toml et manque dans requirements.txt inclus par requirements-dev.txt. L’installation par paquet et celle par fichiers de dépendances divergent. Seul cet écart a été reproduit durant la suite. Les risques ci-dessous proviennent de la lecture du code. Pas de mesure de débit GPU, de test YouTube en direct ni de validation scientifique des rapports.

## Parcours et décisions

Les références sont relatives à yt_insight/ dans la révision indiquée. P1 désigne un risque de résultat trompeur, de perte ou de confidentialité. P2 concerne la robustesse, P3 l’ergonomie.

| Priorité | Preuve et conséquence | Réponse dans le studio |
|---|---|---|
| P1 | analyzer/llamacpp_local.py:418–451 utilise transcription.text nettoyé. Les segments temporels ne sont pas transmis à cet endroit. Une citation peut sembler précise sans repère source. | Fournir les temps disponibles, garder la source consultable et proposer des liens par segment. Vérification humaine encore nécessaire. |
| P1 | cli.py:730–763 indexe le JSON par identifiant vidéo seul. Changer de langue ou de modèle ne force pas la transcription. Une écriture interrompue peut aussi laisser un JSON incomplet. | Comparer vidéo, langue, modèle et périphérique demandé. Transactions SQLite. Le remplacement de la piste sur YouTube reste indétectable. |
| P1 | output/file_writer.py:66–126 compose date, titre raccourci et tag, puis écrit directement. Deux exécutions identiques dans la journée partagent le même chemin. | Identifiant unique par dossier et par paire d’exports. |
| P1 | analyzer/llamacpp_local.py:138–159 conserve la réponse brute en cas de problème de parsing sous cache/debug. Le texte peut contenir des passages sensibles. | Pas de journal brut du modèle. La base et les exports restent en clair sur le poste. |
| P2 | analyzer/llamacpp_local.py:537–585 envoie toutes les réponses partielles brutes à une seule fusion. Leur somme n’est pas bornée par le budget initial. | Réduction itérative, contrôle de progression, erreur explicite. Compter les caractères demeure une approximation. |
| P2 | utils/text_utils.py et estimate.py:214–233 utilisent des heuristiques de caractères, mots/minute et vitesse de transcription. L’écart dépend du tokenizer et de la langue, notamment en japonais. | Afficher caractères et extraits pour les imports. Mesures réelles par modèle à prévoir. |
| P2 | transcriber/faster_whisper_transcriber.py:173–193,390–415 inclut tout RuntimeError dans les erreurs mémoire. Le chargement initial est en dehors du bloc de reprise. | Repli CPU sur erreur mémoire CUDA explicite, chargement compris. Conserver le périphérique effectif. |
| P2 | analyzer/llamacpp_local.py:348–366,611–680 teste le délai entre jetons dans la boucle de lecture. En l’absence totale de données, le délai HTTP peut dominer. | Délai de lecture HTTP, délai du processus Codex et sauvegarde avant analyse. L’affichage V2 suit les étapes, sans flux token par token. |
| P2 | analyzer/llamacpp_local.py:462–490 exige un catalogue. Certains proxy permettent les complétions sans exposer les modèles. | Saisie directe possible et modèle LiteLLM obligatoire pour maîtriser le routage. |
| P2 | utils/config.py:172–200, cli.py:789–805 et analyzer/llamacpp_local.py:824–894 répartissent les options entre YAML, variables YT_INSIGHT, LLAMACPP et paramètres. | Réglages du travail inscrits dans le dossier, secrets et URL au niveau du processus. |
| P2 | downloader/ytdlp_downloader.py:127–167,262–284 gère cache audio et identifiant de secours pour URL inconnue. La surface d’entrée est plus large que le besoin du studio. | Reconstruire une URL vidéo canonique, refuser les autres hôtes, isoler les téléchargements temporaires. |
| P3 | cli.py concentre cinq parcours et la présentation Rich. L’utilisateur doit retrouver les fichiers manuellement. docs/ROADMAP.md laisse des critères de profondeur décochés alors que docs/ANALYSIS_DEPTH.md les décrit déjà. | Bibliothèque, file unique et documentation distinguant code livré et recette externe. |

## Ce qu’il faut préserver

Les interfaces séparées de transcription et d’analyse, le découpage des longues sources, l’estimation avant calcul, les huit rubriques, les tests de tolérance et les exports sont particulièrement utiles. La V2 reprend le découpage fonctionnel dans engine.py et app.py. Son JSON contient le rapport Markdown sous forme de chaîne et les segments séparés. Les consommateurs du schéma analytique V1 nécessitent une adaptation. La V2 ne reproduit ni les commandes CLI historiques, ni la conservation MP3, ni la prévision de durée de la V1.

## Recette complémentaire

1. Soumettre une vidéo courte autorisée avec des repères connus en CPU et CUDA. Comparer les temps, la langue détectée et la VRAM avant et après.
2. Relancer avec le même profil puis changer la langue. Vérifier la réutilisation uniquement au premier essai.
3. Couper le serveur après transcription, reprendre avec un autre modèle et comparer les deux dossiers.
4. Essayer une conférence longue en français puis en japonais. Contrôler le début, le milieu et la fin ainsi que dix citations dans la source.
5. Contrôler le routage du proxy, les permissions du fichier de cookies et l’absence de clés dans les exports. Vérifier le refus de Codex déconnecté puis sa réponse après connexion.
