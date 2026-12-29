# Automatic Git Commit and Push

[English](#english) · [Français](#français) · [Configuration](config.example.json) · [V1](legacy/README.md)

**V2** &nbsp; / &nbsp; Windows &nbsp; / &nbsp; Python 3.12 &nbsp; / &nbsp; Git for Windows

Run one checked commit and push cycle on a GitHub branch. Schedule it with Windows Task Scheduler or run it on demand.

Automatisez les commits et les envois vers une branche GitHub. Lancez un cycle à la demande ou programmez-le avec le Planificateur de tâches Windows.

## English

### Quick start

Use a **trusted, existing Git repository** with a first commit, a checked-out branch and a matching branch already on GitHub. Configure your Git identity and make sure you can push to `origin` without an interactive prompt. Keep Git LFS installed if the repository uses it.

1. Install Python 3.12 and Git for Windows. Check that `python --version` and `git --version` work in PowerShell. No Python packages are required.
2. Download this project using **Code → Download ZIP** or clone it. Extract it **outside the repository you want to monitor**. Open PowerShell in the folder containing [auto_commit.py](auto_commit.py).
3. Create your local settings once.

```powershell
Copy-Item -LiteralPath .\config.example.json -Destination .\config.json
notepad .\config.json
```

Edit the first three values in [the example](config.example.json). Use forward slashes in Windows paths. Keep `mode` set to `dry_run` initially.

| Setting | Meaning |
|---|---|
| `repository` | Absolute path to a working directory containing its own `.git` folder, e.g. `C:/Projects/example` |
| `github` | Exact `owner/repository` for both fetch and push URLs of `origin`. Use GitHub HTTPS or SSH without embedded credentials |
| `branch` | Current local and remote branch name, e.g. `main` or `release/demo` |
| `mode` | `dry_run` blocks live runs. `active` allows them when you pass `--run` |
| `exclude` | Case-insensitive patterns, e.g. `["*.tmp", "build", "assets/generated"]`. A name matches at any depth. A pattern with `/` matches a relative path. Matching a directory skips its contents |
| `discord` | Set to `true` only after configuring the optional webhook |

### Preview, then publish

```powershell
python -I -B auto_commit.py --dry-run
Get-Content .\state\journal.jsonl -Tail 1
```

A successful preview prints `dry_run`. The journal shows `changes` and `commits`. The preview uses the cached `origin/<branch>` reference and leaves the index, commits and Discord untouched. If `local_ref` appears, check the branch and fetch the reference manually in the target repository.

### What gets pushed

An active run can publish **all pending commits**, including manual commits and deletions. Review the repository’s visibility, `.gitignore` and existing commits before enabling it. An already staged change, an in-progress Git operation or an unexpected branch or remote stops the cycle for review.

The engine checks sensitive filenames and common credential patterns in files and pending commits. It blocks files over 95 MiB and batches of more than 250 commits. These checks can miss secrets, especially inside archives. A failed cycle can leave staged changes or a local commit. Inspect `git status` and the log before retrying.

Exclusions also apply to tracked paths. A pending manual commit containing an excluded path blocks the whole push. Files already published remain in Git history.

After reviewing the preview, set `"mode": "active"` and run one supervised cycle.

```powershell
python -I -B auto_commit.py --run
```

Look for `pushed` or `up_to_date`. Confirm the branch on GitHub before scheduling. Choose `dry_run` again to block live runs.

### Scheduling and alerts

- **Every two hours.** In Task Scheduler, create a daily task under the same signed-in Windows account. Set it to repeat every two hours for one day. Select **Do not start a new instance**. Use `(Get-Command pythonw.exe).Source` in PowerShell to find the program path. Replace the example path in the arguments with the absolute path to the script.
- **Arguments** — `-I -B "C:\Tools\AutoCommit\auto_commit.py" --run`
- **Discord, optional.** Run `python -I -B notifications.py` under that account, enter the webhook in the masked dialog and enable `discord` in your settings. Windows DPAPI protects the saved webhook for the current account. The dialog sends no test message. Alerts include an error category and count after two consecutive cycle failures. After delivery, reminders are limited to once every 24 hours until success.
- **Logs.** Check `state/journal.jsonl` for rotating logs and `state/status.json` for the latest active result. A task that never starts cannot send an alert. Keep `state/` and `config.json` private.

### What changed in V2

| | V1 | V2 |
|---|---|---|
| Schedule | A compiled C launcher runs a batch file and Bash script | Task Scheduler starts Python at the chosen interval. Python exits after each cycle |
| Changes | A tracked change triggers `git add -A` | New files alone can trigger a commit. Edits, renames and deletions are included |
| Remote history | Runs `git pull` before checking changes | Stops if the remote branch is ahead or has diverged. No automatic merge or force push |
| Connection lost | A later push depends on another change | Can commit locally using the last known remote reference and retry even if nothing else changed |
| Diagnostics | Console output | Rotating JSON logs and optional Discord alerts after two consecutive failures |

**Example.** You add a file offline at 09:00. If the last known remote history is compatible, the next cycle can commit it locally. When the connection returns, the following cycle checks the remote, pushes the pending commit and verifies that the remote branch points to the same commit.

### Tests

Run `python -I -B test_engine.py` and `python -I -B test_service.py` on Windows. The tests use temporary Git repositories, file-only Git transport and a mock Discord client. They do not require your settings or GitHub credentials.

[Exit codes](#exit-codes--codes-de-sortie) · [V1 setup and credits](legacy/README.md) · [Français](#français)

---

## Français

### Installation

Choisissez un **dépôt Git existant et de confiance**, avec un premier commit et une branche déjà présente sur GitHub. Placez-vous sur cette branche. Configurez votre identité Git et vérifiez que vous pouvez envoyer des commits vers `origin` sans saisie interactive. Si le dépôt utilise Git LFS, conservez-le installé.

1. Installez Python 3.12 et Git pour Windows. Vérifiez que `python --version` et `git --version` fonctionnent dans PowerShell. Aucune bibliothèque Python supplémentaire n’est requise.
2. Téléchargez le projet avec **Code → Download ZIP** ou clonez-le. Installez-le **en dehors du dépôt à surveiller**. Ouvrez PowerShell dans le dossier contenant [auto_commit.py](auto_commit.py).
3. Créez votre configuration locale une seule fois.

```powershell
Copy-Item -LiteralPath .\config.example.json -Destination .\config.json
notepad .\config.json
```

Modifiez les trois premières valeurs du [fichier d’exemple](config.example.json). Utilisez des barres obliques `/` dans les chemins Windows. Pour le premier essai, laissez `mode` sur `dry_run`.

| Paramètre | Utilisation |
|---|---|
| `repository` | Chemin absolu du dépôt contenant son propre dossier `.git`, par exemple `C:/Projects/example` |
| `github` | Valeur exacte `propriétaire/dépôt` pour les URL de lecture et d’envoi d’`origin`. Utilisez HTTPS ou SSH vers GitHub sans identifiants intégrés |
| `branch` | Nom commun à la branche locale courante et à la branche distante, par exemple `main` ou `release/demo` |
| `mode` | `dry_run` bloque les envois. `active` les autorise avec l’option `--run` |
| `exclude` | Motifs insensibles à la casse, par exemple `["*.tmp", "build", "assets/generated"]`. Un nom s’applique à tous les niveaux. Un motif contenant `/` vise un chemin relatif. Exclure un dossier exclut son contenu |
| `discord` | Passez à `true` uniquement après avoir configuré le webhook facultatif |

### Simulation et premier envoi

```powershell
python -I -B auto_commit.py --dry-run
Get-Content .\state\journal.jsonl -Tail 1
```

La commande affiche `dry_run` en cas de réussite. Le journal indique le nombre de modifications (`changes`) et de commits en attente (`commits`). La simulation utilise la référence locale `origin/<branche>` sans modifier l’index, créer de commit ni envoyer de notification. Si `local_ref` apparaît, vérifiez la branche et récupérez manuellement la référence distante dans le dépôt cible.

### Ce qui est envoyé

Un cycle actif peut publier **tous les commits en attente**, y compris les commits manuels et les suppressions. Vérifiez la visibilité du dépôt, le fichier `.gitignore` et les commits existants avant l’activation. Le moteur s’arrête si des changements sont déjà indexés, si Git exécute déjà une opération ou si la branche ou le dépôt distant ne correspondent pas à la configuration.

Le moteur contrôle les noms de fichiers sensibles et recherche certains formats d’identifiants dans les fichiers et les commits en attente. Il bloque les fichiers de plus de 95 Mio et les séries de plus de 250 commits. Ces contrôles peuvent manquer des secrets, notamment dans les archives. Un échec peut laisser des changements indexés ou un commit local. Consultez `git status` et le journal avant de relancer le programme.

Les exclusions s’appliquent aussi aux chemins déjà suivis. Si un commit manuel en attente contient un chemin exclu, le programme bloque tout l’envoi. Les fichiers déjà publiés restent dans l’historique Git.

Une fois la simulation vérifiée, passez à `"mode": "active"` et lancez un premier cycle sous votre supervision.

```powershell
python -I -B auto_commit.py --run
```

Les résultats attendus sont `pushed` (envoi confirmé) ou `up_to_date` (branche à jour). Vérifiez la branche sur GitHub avant de planifier les cycles. Repassez en mode `dry_run` pour bloquer les envois.

### Planification et alertes

- **Toutes les deux heures.** Dans le Planificateur de tâches, créez une tâche quotidienne sous le même compte Windows connecté. Répétez-la toutes les deux heures pendant un jour. Choisissez **Ne pas démarrer une nouvelle instance**. Pour trouver le chemin du programme, exécutez `(Get-Command pythonw.exe).Source` dans PowerShell. Remplacez le chemin d’exemple dans les arguments par le chemin absolu du script.
- **Arguments** — `-I -B "C:\Tools\AutoCommit\auto_commit.py" --run`
- **Discord, facultatif.** Lancez `python -I -B notifications.py` sous ce compte, collez le webhook dans le champ masqué puis activez `discord` dans la configuration. Windows protège le webhook enregistré avec DPAPI pour le compte courant. Le formulaire n’envoie aucun message de test. Après deux échecs consécutifs, l’alerte indique la catégorie d’erreur et le compteur. Une fois l’alerte reçue, les rappels sont limités à un par période de 24 heures jusqu’au prochain succès.
- **Journaux.** Consultez `state/journal.jsonl` pour l’historique avec rotation et `state/status.json` pour le dernier résultat en mode actif. Une tâche qui ne démarre pas ne peut pas envoyer d’alerte. Gardez `state/` et `config.json` privés.

### Ce qui change avec la V2

| | V1 | V2 |
|---|---|---|
| Planification | Un programme en C lance un fichier batch et un script Bash | Le Planificateur de tâches lance Python à la fréquence choisie. Le processus s’arrête à la fin du cycle |
| Modifications | Une modification d’un fichier suivi déclenche `git add -A` | Un nouveau fichier suffit à déclencher un commit. Les modifications, renommages et suppressions sont pris en compte |
| Historique distant | Exécute `git pull` avant la détection des changements | S’arrête si la branche distante a de l’avance ou si les historiques divergent. Aucune fusion automatique ni aucun envoi forcé |
| Coupure réseau | Une nouvelle modification doit déclencher le prochain envoi | Peut créer un commit local à partir de la dernière référence distante connue et réessayer même si rien n’a changé depuis |
| Suivi | Affichage dans la console | Journaux JSON avec rotation et alertes Discord facultatives après deux échecs consécutifs |

**Exemple.** Vous ajoutez un fichier hors ligne à 9 h. Si le dernier historique distant connu est compatible, le cycle suivant peut créer un commit local. Une fois la connexion rétablie, le prochain cycle vérifie la branche distante, envoie le commit en attente et confirme que les deux branches pointent vers le même commit.

### Tests locaux

Sous Windows, lancez `python -I -B test_engine.py` et `python -I -B test_service.py`. Les tests utilisent des dépôts temporaires, un transport Git limité aux fichiers locaux et un client Discord simulé. Ils ne nécessitent ni configuration personnelle ni identifiants GitHub.

[Installation de la V1 et crédits](legacy/README.md) · [English](#english)

## Exit codes / Codes de sortie

| Code | English | Français |
|---|---|---|
| 0 | Success or help displayed | Succès ou affichage de l’aide |
| 1 | Cycle failed, check the journal | Échec du cycle, consulter le journal |
| 2 | Configuration, mode or Git installation needs review | Vérifier la configuration, le mode ou l’installation de Git |
| 3 | Another cycle holds the lock | Un cycle détient déjà le verrou |
| 4 | Startup or local state error | Erreur de démarrage ou d’état local |
