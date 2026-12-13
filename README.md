# YT-Insight 2

**Un studio local pour passer d’une vidéo YouTube à un rapport vérifiable.**

Transcrivez une conférence, comparez les arguments d’un débat ou transformez un cours en notes. Recherchez un passage dans la transcription et ouvrez la vidéo à la seconde correspondante. Relancez l’analyse avec un autre modèle tout en conservant la première version.

[Installation](#installation) · [Moteurs](#moteurs) · [Audit de la V1](docs/AUDIT.md) · [Roadmap](#roadmap)

![Studio YT-Insight 2, capture réelle du formulaire](docs/studio.jpg)

> **2.0 · Candidate à la publication** — Interface française et traitement en local. Tests automatisés et parcours navigateur vérifiés. La recette YouTube, GPU et fournisseurs réels reste ouverte.

## Installation

Cible de référence : Linux Mint, Python 3.12 avec venv. Prévoir Deno dans le PATH pour les défis JavaScript de YouTube. FFmpeg est recommandé pour les traitements multimédias. Les imports de texte fonctionnent sans Deno, compte ni GPU.

~~~bash
git clone https://github.com/nikodindon/YT-Insight2.git
cd YT-Insight2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
~~~

Ouvrir [127.0.0.1:8765](http://127.0.0.1:8765). Pour un premier essai hors ligne, cliquer sur **Essayer un exemple**, puis **Enregistrer la transcription**. Rechercher « musée », télécharger le JSON et choisir **Reprendre / modifier** pour tester un modèle. Arrêter le serveur avec Ctrl+C.

Pour une machine sans écran, démarrer le studio sur cette machine et ouvrir depuis le poste client un tunnel avec `ssh -N -L 8765:127.0.0.1:8765 niko@mon-serveur`. Remplacer le nom d’hôte puis ouvrir la même adresse locale. Garder le service sur la boucle locale.

## Accès réseau local

Le fichier facultatif `.env` se place à côté de `app.py`. Sans fichier, le studio écoute sur 127.0.0.1. Pour activer toutes les interfaces IPv4 sur un réseau de confiance, lancer depuis la racine du dépôt après installation des dépendances :

~~~bash
cp -n .env.example .env
python app.py
~~~

Si le fichier existe déjà, y régler `YT_HOST=0.0.0.0` et `YT_PORT=8765`. Redémarrer puis ouvrir http://IP_DU_SERVEUR:8765 depuis le client. Pour un nom DNS, renseigner YT_ALLOWED_HOSTS avec les noms autorisés séparés par des virgules. Les variables du terminal sont prioritaires. Le fichier .env est ignoré par Git.

**Attention** — Tout client pouvant joindre le service peut consulter ou supprimer des dossiers et lancer des analyses avec les moteurs configurés. Restreindre le port au réseau de confiance avec le pare-feu. Ne pas exposer sur Internet.

## Moteurs

| Choix dans le studio | Destination | Modèle |
|---|---|---|
| Local | Serveur compatible OpenAI, par défaut http://127.0.0.1:8080/v1 | Premier modèle du catalogue ou identifiant saisi |
| LiteLLM | Proxy défini par LITELLM_URL | Alias requis, bouton ↻ pour charger le catalogue |
| ChatGPT | OpenAI, via la connexion ChatGPT de Codex CLI | Modèle Codex par défaut ou identifiant autorisé |
| Transcription | Extraction et Whisper uniquement | Aucun LLM |

### llama.cpp, Ollama ou LM Studio

Les réglages se trouvent dans `.env` à la racine. Si le fichier existe déjà, ajouter uniquement les nouvelles lignes de .env.example. Protéger les secrets avec `chmod 600 .env`.

Pour un serveur déjà lancé, renseigner sa racine API et laisser LOCAL_MODEL_PATH vide. LOCAL_MODEL préremplit le champ du studio et reste modifiable. Si le champ est vide, le studio prend le premier modèle du catalogue local.

~~~dotenv
LOCAL_URL=http://127.0.0.1:8080/v1
LOCAL_MODEL=
LOCAL_KEY=
LOCAL_MODEL_PATH=
~~~

Pour démarrer automatiquement un GGUF avec le studio, installer llama-server et compléter ces valeurs. Conserver une URL locale de la forme http://127.0.0.1:PORT/v1. Le modèle est chargé dès le démarrage, même si le premier travail utilise LiteLLM. Le studio attend sa disponibilité jusqu’à cinq minutes et arrête son processus à la fermeture normale.

~~~dotenv
LOCAL_MODEL_PATH="/mnt/data/modeles/mon-modele.gguf"
LLAMA_SERVER_BIN=/opt/llama.cpp/build/bin/llama-server
LOCAL_MODEL=mon-modele
LLAMA_SERVER_ARGS="-ngl 99 -cmoe -c 8192"
~~~

### LiteLLM sur le réseau

Utiliser le nom du modèle exposé par le proxy. La clé virtuelle LITELLM_KEY est prioritaire. Si elle est vide, le studio utilise LITELLM_MASTER_KEY pour les requêtes vers le proxy. Préférer une clé virtuelle limitée, surtout si le studio est accessible sur le réseau. Utiliser HTTPS et, pour une autorité privée, définir YT_CA vers son fichier PEM.

~~~dotenv
LITELLM_URL=https://litellm.maison.example/v1
LITELLM_MODEL=mon-alias
LITELLM_KEY=
LITELLM_MASTER_KEY="remplacer-par-la-cle-du-proxy"
~~~

Les deux configurations HTTP coexistent. Redémarrer après une modification des variables. Le proxy peut router vers un fournisseur externe selon son propre paramétrage.

### OpenAI avec OAuth ChatGPT

Installer une version récente de [Codex CLI](https://developers.openai.com/codex/cli/) sous le même utilisateur que le studio. Choisir la connexion ChatGPT.

~~~bash
npm install -g @openai/codex
codex login
codex login status
~~~

Codex conserve les identifiants. Le studio vérifie le statut ChatGPT puis appelle codex exec en mode éphémère, dans un répertoire temporaire, avec sandbox en lecture seule, shell et recherche web désactivés. Il exige les options --ignore-user-config et --ephemeral. Une session par clé API seule est refusée. Les modèles disponibles et les limites dépendent du compte. Chaque extrait et chaque synthèse peuvent consommer du quota. Aucun basculement automatique vers un fournisseur distant.

## Travailler avec une vidéo

1. Coller un lien YouTube individuel, y compris youtu.be, Shorts ou une rediffusion. Utiliser uniquement des contenus dont le traitement est autorisé. Le premier lancement de Whisper télécharge les poids.
2. Choisir la langue ou laisser la détection automatique. Pour une GTX 1050 ou 1650 Super de 4 Go qui héberge déjà le LLM, commencer par **small, CPU INT8**. CUDA FP16 nécessite un environnement CTranslate2 compatible. Une erreur de mémoire CUDA reconnue déclenche une nouvelle transcription CPU.
3. Choisir la profondeur et ajuster les rubriques indépendamment. Ajouter un angle, par exemple « sépare les résultats mesurés des hypothèses ». Les rapports sont demandés en français.
4. Suivre la progression dans la bibliothèque. La file traite un travail à la fois. Après une erreur d’analyse, reprendre le dossier et modifier le moteur. Pour une même vidéo, le cache compare modèle Whisper, langue et périphérique demandés.
5. Contrôler les citations dans l’onglet **Transcription**. Les liens sont construits depuis les segments de la source. Les repères proposés par le LLM peuvent être inexacts.

| Profondeur | Points clés demandés au maximum | Plafond de sortie HTTP en tokens | Rubriques initiales |
|---|---:|---:|---:|
| Express | 4 | 600 | 1 |
| Standard | 8 | 1 500 | 3 |
| Approfondie | 15 | 3 000 | 6 |
| Exhaustive | 30 | 6 000 | 8 |

Les huit axes sont les forces, concepts, implications, faiblesses, contradictions, biais, limites et éléments de contexte manquants. Le plafond HTTP ne s’applique pas à Codex. Le budget par extrait est exprimé en **caractères**. Les sources longues sont résumées par blocs puis fusionnées sur plusieurs niveaux si nécessaire. Pour un petit contexte, réduire le budget et choisir Express. Les coupures peuvent scinder une phrase et les synthèses peuvent perdre des détails.

## Imports, données et sauvegarde

- **Migration V1** — importer un fichier *.transcript.json, un export contenant transcription.segments ou du texte UTF-8. Un rapport sans transcription ne suffit pas. L’import reprend le texte et les débuts de segments. Le lien original et l’ancien rapport ne sont pas repris.
- **Exports** — Markdown pour la lecture, JSON pour le dossier complet, avec réglages, segments et rapport Markdown. Le schéma diffère de la V1. Traiter le contenu généré comme non fiable dans les lecteurs Markdown externes.
- **Confidentialité** — interface sans CDN, sur 127.0.0.1 par défaut, sans authentification applicative. Réserver à un poste de confiance. SQLite en clair dans ~/.yt-insight2/studio.db. Copier la base serveur arrêté. Supprimer un dossier ne supprime pas ses autres variantes ou les exports téléchargés.
- **Exploitation** — YT_HOME change le dossier de données et YT_PORT le port. Une seule instance par base. Au démarrage, les travaux en attente repartent et ceux interrompus sont signalés pour reprise manuelle. L’audio temporaire est supprimé à la sortie normale du traitement.

## Dépannage

| Symptôme | Action |
|---|---|
| Accès YouTube refusé | Actualiser yt-dlp avec python -m pip install -U 'yt-dlp[default]', vérifier Deno et les droits. Si nécessaire, YT_COOKIES peut désigner un fichier Netscape privé accessible à yt-dlp. Ne jamais le commiter. |
| Catalogue vide ou HTTP 401 | Contrôler la racine /v1 et la clé du moteur sélectionné. Saisir l’alias manuellement. |
| Réponse tronquée ou contexte dépassé | Réduire les caractères par extrait, vérifier la réserve de sortie et le mode de raisonnement du modèle. |
| Erreur CUDA au chargement | Sélectionner CPU. Les erreurs de bibliothèque CUDA ne déclenchent pas le repli mémoire. |
| Import refusé | Limite de 4 Mo par requête JSON, fichier limité à 3,5 Mo dans l’interface. Vérifier la présence de texte. |

## Validation

~~~bash
python -m unittest -v
~~~

17 tests couvrent les entrées, la conservation des variantes, la reprise, la réduction, les protections HTTP, les deux routes de modèles sur serveur de test et les simulations Codex et Whisper. Pour le parcours graphique, lancer une instance sur le port par défaut avec un dossier YT_HOME vide, installer Playwright pour Node et exécuter `CHROMIUM=/chemin/vers/chromium node smoke.cjs` sous Linux. Ce test crée puis supprime un dossier d’exemple.

## Roadmap

| Jalon | Critère de sortie | État |
|---|---|---|
| 01 · Diagnostic | Audit de la V1, reproduction des tests, décisions de migration | Livré |
| 02 · Sources | URL canonique, audio temporaire, CPU/CUDA, imports V1 et texte | Implémenté |
| 03 · Analyse | Trois moteurs, quatre profondeurs, huit rubriques, fusion hiérarchique | Implémenté |
| 04 · Studio | Interface adaptative, deux thèmes, recherche, file, reprise et exports | Livré |
| 05 · Recette isolée | Tests Python et parcours Chromium avec exemple intégré | Validé |
| 06 · Recette réelle | Vidéos courte et longue, mesures CPU/CUDA, llama.cpp, LiteLLM et compte ChatGPT selon le [protocole](docs/AUDIT.md#recette-complémentaire) | À valider |
| 07 · Version stable | Corriger les écarts terrain, figer les dépendances validées et publier les notes de version | Après recette |
| 2.1 · Étude | Annulation active, comparaison côte à côte et vérification automatique des citations | Prévu |
