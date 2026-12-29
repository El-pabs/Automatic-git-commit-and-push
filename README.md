# Automatic Git Commit and Push

[English](#english) · [Français](#français) · [V1](#v1)

**Windows  |  Python 3.12  |  Git for Windows  |  2 h**

V2 commits local changes to a single GitHub branch every two hours. If a push fails, the next cycle retries pending commits.

La V2 enregistre les modifications locales sur une branche GitHub toutes les deux heures. Si un envoi échoue, le cycle suivant reprend les commits en attente.

> **Availability** · V2 runs locally. This repository currently ships the [V1 scripts and setup guide](#v1).
>
> **Disponibilité** · La V2 fonctionne en local. Ce dépôt fournit actuellement les [scripts et le guide de la V1](#v1).

## English

### What changed in V2

| Feature | V1 | V2 |
|---|---|---|
| Schedule | A compiled C launcher runs a batch file and Bash script | Windows Task Scheduler starts Python every two hours and Python exits after one cycle |
| Changes | A tracked change triggers `git add -A` | New files alone can trigger a commit. Edits, renames and deletions are included |
| Remote history | Runs `git pull` before checking changes | Stops if the remote branch is ahead or has diverged. No automatic merge or force push |
| Connection lost | A later push depends on another change | Can commit locally using the last known remote reference and retry even if nothing else changed |
| Diagnostics | Console output | Rotating JSON logs and optional Discord alerts after two consecutive failures |

**Example.** You add a file offline at 09:00. If the last known remote history is compatible, the next cycle can commit it locally. When the connection returns, the following cycle checks the remote, pushes the pending commit and verifies that the remote branch points to the same commit.

### How the Windows installation runs

The V2 installation uses Python’s standard library and Git for Windows. Task Scheduler launches a single cycle every two hours under the signed-in user account. A lock prevents overlapping runs.

1. **Simulate.** `--simulation` reads the last known `origin` reference and reports how many changes and commits are pending. It writes a local log. It does not refresh the remote reference, commit, push or notify Discord.
2. **Check.** The active cycle verifies the repository root, the checked-out branch, both URLs for `origin` and the pending history. Local exclusion rules can skip selected directories and extensions even when Git already tracks them.
3. **Commit and verify.** If the checks pass, the engine stages the eligible paths, checks the staged content and commits the changes. After pushing, it compares the remote commit ID with the local one.
4. **Report.** `journal.jsonl` records each result. A configured Discord webhook receives a short error category and a failure count after two consecutive failed cycles. Repeated alerts for the same incident are limited to one successful notification per 24 hours. A successful cycle resets the counter.

### What gets pushed

An active run can publish **all pending commits**, including manual commits and deletions. Review the repository’s visibility, `.gitignore` and existing commits before enabling it. An already staged change, an in-progress Git operation or an unexpected branch or remote stops the cycle for review.

The engine checks sensitive filenames and common credential patterns in files and pending commits. It blocks files over 95 MiB and batches of more than 250 commits. These checks can miss secrets, especially inside archives. A failed cycle can leave staged changes or a local commit. Inspect `git status` and the log before retrying.

### Verification

The local V2 build passed 20 tests on Windows with Python 3.12.10 and Git 2.44.0. Thirteen Git tests used disposable repositories to cover changes, exclusions, staged work, rejected pushes and recovery. Seven service tests covered locking, dry runs, local webhook protection and alert timing with a simulated Discord client.

[Read in French](#français) · [Install V1](#v1)

---

## Français

### Ce qui change avec la V2

| Fonction | V1 | V2 |
|---|---|---|
| Planification | Un programme en C lance un fichier batch et un script Bash | Le Planificateur de tâches Windows lance Python toutes les deux heures. Le processus s’arrête à la fin du cycle |
| Modifications | Une modification d’un fichier suivi déclenche `git add -A` | Un nouveau fichier suffit à déclencher un commit. Les modifications, renommages et suppressions sont pris en compte |
| Historique distant | Exécute `git pull` avant la détection des changements | S’arrête si la branche distante a de l’avance ou si les historiques divergent. Aucune fusion automatique ni aucun envoi forcé |
| Coupure réseau | Une nouvelle modification doit déclencher le prochain envoi | Peut créer un commit local à partir de la dernière référence distante connue et réessayer même si rien n’a changé depuis |
| Suivi | Affichage dans la console | Journaux JSON avec rotation et alertes Discord facultatives après deux échecs consécutifs |

**Exemple.** Vous ajoutez un fichier hors ligne à 9 h. Si le dernier historique distant connu est compatible, le cycle suivant peut créer un commit local. Une fois la connexion rétablie, le prochain cycle vérifie la branche distante, envoie le commit en attente et confirme que les deux branches pointent vers le même commit.

### Fonctionnement de l’installation Windows

La V2 utilise la bibliothèque standard de Python et Git pour Windows. Le Planificateur de tâches lance un cycle toutes les deux heures sous le compte de l’utilisateur connecté. Un verrou empêche deux cycles de s’exécuter en même temps.

1. **Simuler.** `--simulation` utilise la dernière référence connue d’`origin` et indique le nombre de modifications et de commits en attente. Le programme écrit un journal local sans actualiser la référence distante, créer de commit, envoyer de données ni avertir Discord.
2. **Vérifier.** Le cycle actif contrôle la racine du dépôt, la branche courante, les URL de lecture et d’envoi d’`origin` et les commits en attente. Des règles locales peuvent exclure des dossiers ou des extensions, même pour des fichiers déjà suivis par Git.
3. **Enregistrer et contrôler l’envoi.** Après validation, le moteur indexe les chemins retenus, contrôle leur contenu et crée le commit. Après l’envoi, il compare l’identifiant du commit distant à celui du commit local.
4. **Signaler les incidents.** Le fichier `journal.jsonl` consigne les résultats. Si Discord est configuré, le programme envoie la catégorie de l’erreur et le compteur après deux cycles consécutifs en échec. Pour un même incident, il limite les notifications reçues à une par période de 24 heures. Un cycle réussi remet le compteur à zéro.

### Ce qui est envoyé

Un cycle actif peut publier **tous les commits en attente**, y compris les commits manuels et les suppressions. Vérifiez la visibilité du dépôt, le fichier `.gitignore` et les commits existants avant l’activation. Le moteur s’arrête si des changements sont déjà indexés, si une opération Git est en cours ou si la branche ou le dépôt distant ne correspondent pas à la configuration.

Le moteur contrôle les noms de fichiers sensibles et recherche certains formats d’identifiants dans les fichiers et les commits en attente. Il bloque les fichiers de plus de 95 Mio et les séries de plus de 250 commits. Ces contrôles peuvent manquer des secrets, notamment dans les archives. Un échec peut laisser des changements indexés ou un commit local. Consultez `git status` et le journal avant de relancer le programme.

### Vérification

Les 20 tests de la V2 locale ont réussi sous Windows avec Python 3.12.10 et Git 2.44.0. Les 13 tests Git utilisent des dépôts temporaires pour vérifier la détection des modifications, les exclusions, la préservation des changements indexés et la reprise après un envoi refusé. Les 7 tests du service couvrent notamment le verrouillage, la simulation, la protection locale du webhook et la fréquence des alertes avec un client Discord simulé.

[Lire en anglais](#english) · [Installer la V1](#v1)

---

## V1

[auto_commit_push.sh](auto_commit_push.sh) · [run_script.bat](run_script.bat) · [startup_program.c](startup_program.c)

### Original Windows setup

The first version was inspired by [gitwatch](https://github.com/gitwatch/gitwatch). It uses Cygwin Bash, Git and a C launcher built with MinGW. The launcher waits 7,200 seconds between runs. Running the batch file directly starts one check and pauses for input.

1. Install Cygwin with Bash and Git. Configure your Git identity and GitHub access in that environment. Install MinGW if you need the repeating launcher.
2. Set `WATCHED_DIR` to the repository’s Cygwin path and `BRANCH` to the branch in `auto_commit_push.sh`. Update `CYGWIN_BIN` and `CYGWIN_SCRIPT_WIN` in `run_script.bat`.
3. Check out the intended branch and review `git status` first. The script runs `git pull` and can stage **all** changes with `git add -A`. Try it on a disposable repository.
4. To repeat the check, compile with `gcc startup_program.c -o startup_program.exe`. Run the executable and enter the full path to the batch file when prompted. The batch file pauses after each run, so unattended use requires removing its final `pause` line.

### Installation Windows d’origine

La première version s’inspire de [gitwatch](https://github.com/gitwatch/gitwatch). Elle utilise Bash sous Cygwin, Git et un lanceur en C compilé avec MinGW. Le lanceur prévoit 7 200 secondes entre deux passages. Exécuté seul, le fichier batch lance une vérification puis attend une intervention.

1. Installez Cygwin avec Bash et Git. Configurez votre identité Git et votre accès à GitHub dans cet environnement. Installez MinGW pour compiler le lanceur périodique.
2. Dans `auto_commit_push.sh`, indiquez le chemin Cygwin du dépôt dans `WATCHED_DIR` et la branche dans `BRANCH`. Adaptez `CYGWIN_BIN` et `CYGWIN_SCRIPT_WIN` dans `run_script.bat`.
3. Placez-vous sur la branche voulue et vérifiez `git status`. Le script exécute `git pull` et peut indexer **toutes** les modifications avec `git add -A`. Faites un essai sur un dépôt jetable.
4. Pour répéter la vérification, compilez le lanceur avec `gcc startup_program.c -o startup_program.exe`. Exécutez-le et indiquez le chemin complet du fichier batch à l’invite. Pour une exécution sans intervention, retirez la dernière ligne `pause` du fichier batch.
