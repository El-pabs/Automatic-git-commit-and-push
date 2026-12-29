"""Tests hermétiques. Aucune destination réseau ni configuration Git utilisateur."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import Backup, GIT, Stop


class GitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="git-tests-")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "Projet démo"
        self.repo.mkdir()
        self.remote = self.base / "origine.git"
        self.worker = Backup(self.repo, self.remote.as_posix(), branch="main",
                             exclude=("cache-*", "*.tmp", "build"), local_test=True)
        self.git("init", "--bare", "-b", "main", str(self.remote))
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Exemple")
        self.git("config", "user.email", "exemple@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.git("remote", "add", "origin", self.remote.as_posix())
        self.write(".gitignore", "*.ignore\n")
        self.write("notes.txt", "a")
        self.git("add", ".")
        self.git("commit", "-m", "Initial")
        self.git("push", "-u", "origin", "main")
        self.first = self.tip()

    def git(self, *args):
        return subprocess.check_output([GIT, *args], cwd=self.repo, env=self.worker.env,
                                       stderr=subprocess.DEVNULL,
                                       creationflags=subprocess.CREATE_NO_WINDOW).strip()

    def write(self, name, text="sample"):
        (self.repo / name).write_bytes(text.encode())

    def tip(self):
        return self.git("--git-dir=" + str(self.remote), "rev-parse", "refs/heads/main")

    def live(self):
        return self.worker.execute(dry=False)

    def test_creation_seule_et_simulation(self):
        self.write("Nouveau [sample] été.txt")
        self.write("brouillon.ignore")
        result = self.worker.execute()
        self.assertEqual((result.code, result.changes), ("dry_run", 1))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.first)
        self.assertFalse(self.git("diff", "--cached", "--name-only"))
        self.assertEqual(self.live().code, "pushed")
        self.assertNotEqual(self.first, self.tip())
        self.assertEqual(self.tip(), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("ls-files", "-z", "brouillon.ignore"), b"")
        self.assertEqual(self.live().code, "up_to_date")

    def test_renommage_modification_suppression(self):
        (self.repo / "notes.txt").rename(self.repo / "renomme.txt")
        self.write("renomme.txt", "abc")
        self.assertEqual(self.live().changes, 2)
        self.write("renomme.txt", "changed")
        self.assertEqual(self.live().changes, 1)
        (self.repo / "renomme.txt").unlink()
        self.assertEqual(self.live().changes, 1)
        self.assertEqual(self.tip(), self.git("rev-parse", "HEAD"))

    def test_coupure_et_reprise_sans_modification(self):
        self.write("hors ligne.txt")
        with patch.object(self.worker, "remote", side_effect=Stop("connection")):
            with self.assertRaisesRegex(Stop, "connection"):
                self.live()
        self.assertNotEqual(self.git("rev-parse", "HEAD"), self.first)
        self.assertEqual(self.tip(), self.first)
        self.assertEqual(self.worker.execute().pending, 1)
        result = self.live()
        self.assertEqual((result.code, result.changes, result.pending), ("pushed", 0, 1))

    def test_refus_serveur_et_reprise(self):
        self.write("b.txt")
        self.git("--git-dir=" + str(self.remote), "config", "receive.denyCurrentBranch", "refuse")
        # Un verrou sur la référence du dépôt fictif provoque un vrai rejet du push.
        lock = self.remote / "refs/heads/main.lock"
        lock.touch()
        with self.assertRaisesRegex(Stop, "push_failed"):
            self.live()
        lock.unlink()
        self.assertEqual(self.tip(), self.first)
        self.assertEqual(self.live().code, "pushed")

    def test_distance_en_avance(self):
        self.write("distant.txt")
        self.git("add", ".")
        self.git("commit", "-m", "Avance distante")
        self.git("push", "origin", "main")
        self.git("switch", "-c", "autre", self.first.decode())
        self.git("branch", "-f", "main", self.first.decode())
        self.git("switch", "main")
        self.write("local.txt")
        with self.assertRaisesRegex(Stop, "diverged"):
            self.live()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.first)
        self.assertTrue((self.repo / "local.txt").exists())

    def test_secret_dans_commit_intermediaire(self):
        self.write("notes.txt", "password=" + "X" * 22)
        self.git("add", ".")
        self.git("commit", "-m", "Ancien contenu")
        self.write("notes.txt", "rien")
        self.git("add", ".")
        self.git("commit", "-m", "Nettoyage")
        with self.assertRaisesRegex(Stop, "secret"):
            self.live()
        self.assertEqual(self.tip(), self.first)

    def test_fichiers_sensibles(self):
        self.write(".env")
        with self.assertRaisesRegex(Stop, "sensitive"):
            self.live()
        (self.repo / ".env").unlink()
        self.write("notes.txt", "api_key = " + "X" * 24)
        with self.assertRaisesRegex(Stop, "secret"):
            self.live()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.first)
        self.assertEqual(self.tip(), self.first)

    def test_index_et_conflit(self):
        self.write("notes.txt", "préparé à la main")
        self.git("add", "notes.txt")
        saved = self.git("diff", "--cached")
        with self.assertRaisesRegex(Stop, "index_busy"):
            self.live()
        self.assertEqual(saved, self.git("diff", "--cached"))
        self.write(".git/MERGE_HEAD", self.first.decode())
        with self.assertRaisesRegex(Stop, "operation"):
            self.live()

    def test_branche_et_destination(self):
        self.git("switch", "-c", "brouillon")
        with self.assertRaisesRegex(Stop, "branch"):
            self.live()
        self.git("switch", "main")
        self.git("remote", "set-url", "--push", "origin", (self.base / "autre.git").as_posix())
        with self.assertRaisesRegex(Stop, "destination"):
            self.live()

    def test_suivi_mais_ignore(self):
        self.write(".gitignore", "notes.txt\n")
        with self.assertRaisesRegex(Stop, "tracked_ignored"):
            self.live()

    def test_exclusions_meme_si_deja_suivies(self):
        exclus = ("Cache-2026/a.pdf", "nested/cache-old/x.tex", "example.TmP", "nested/test.tmp",
                  "nested/Build/front.js", "nested/Build/build/back.js")
        for name in exclus:
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            self.write(name, "ancienne version")
        self.git("add", ".")
        self.git("commit", "-m", "Données déjà suivies")
        self.git("push", "origin", "main")
        for name in exclus:
            self.write(name, "hors sauvegarde")
        self.write("Cache-2026/nouveau.py")
        self.write("nested/Build/nouveau.txt")
        self.write("new.TMP")
        self.write("example.pdf", "fichier ordinaire")
        self.write("example.txt", "autre format")
        self.assertEqual(self.worker.execute().changes, 2)
        self.assertEqual(self.live().changes, 2)
        self.assertEqual(self.live().code, "up_to_date")
        for name in exclus:
            self.assertEqual(self.git("show", "HEAD:" + name), b"ancienne version")
            self.assertEqual((self.repo / name).read_bytes(), b"hors sauvegarde")
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD").splitlines(),
                         [b"example.pdf", b"example.txt"])

    def test_blocage_commit_manuel_exclu(self):
        self.write("example.TMP")
        self.git("add", ".")
        self.git("commit", "-m", "Préparé hors application")
        with self.assertRaisesRegex(Stop, "excluded_commit"):
            self.live()
        self.assertEqual(self.tip(), self.first)
        self.assertNotEqual(self.git("rev-parse", "HEAD"), self.first)

    def test_reglages_https_limites_au_processus(self):
        for setting, expected in (("http.sslVerify", b"true"), ("http.sslBackend", b"schannel"),
                                  ("http.version", b"HTTP/1.1"),
                                  ("lfs.allowincompletepush", b"false")):
            self.assertEqual(self.worker.git("config", "--get", setting).strip(), expected)
        self.assertNotIn(b"sslbackend", self.git("config", "--local", "--list").lower())

    def test_custom_branch_and_path_exclusion(self):
        branch = "release/demo"
        self.git("switch", "-c", branch)
        self.git("push", "-u", "origin", branch)
        self.worker = Backup(self.repo, self.remote.as_posix(), branch=branch,
                             exclude=["assets/generated"], local_test=True)
        for folder in ("assets/generated", "other/generated"):
            (self.repo / folder).mkdir(parents=True)
            self.write(folder + "/image.svg")
        self.assertEqual(self.live().changes, 1)
        self.assertEqual(self.git("diff", "--name-only", "HEAD^", "HEAD"),
                         b"other/generated/image.svg")
        self.assertEqual(self.tip(), self.first)
        self.assertEqual(self.git("rev-parse", "HEAD"),
                         self.git("--git-dir=" + str(self.remote), "rev-parse", "refs/heads/" + branch))

    def test_github_destination_dry_run(self):
        # Keep file-only transport and isolated Git config even for GitHub URL checks.
        self.worker.local = False
        self.worker.expected = "example/project"
        for url in ("https://github.com/example/project.git", "git@github.com:example/project",
                    "ssh://git@github.com/example/project.git"):
            with self.subTest(url=url):
                self.git("remote", "set-url", "origin", url)
                self.assertEqual(self.worker.execute().code, "dry_run")
        self.git("remote", "set-url", "--push", "origin", "https://github.com/example/other.git")
        with self.assertRaisesRegex(Stop, "destination"):
            self.worker.execute()
        self.assertEqual(self.tip(), self.first)

    def test_invalid_branch_never_stages(self):
        worker = Backup(self.repo, self.remote.as_posix(), branch="main:other", local_test=True)
        self.write("sample.txt")
        with self.assertRaisesRegex(Stop, "branch"):
            worker.execute(dry=False)
        self.assertEqual(self.tip(), self.first)
        self.assertFalse(self.git("diff", "--cached", "--name-only"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
