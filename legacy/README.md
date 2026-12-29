# Automatic Git Commit and Push · V1

[Current version / Version actuelle](../README.md)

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
