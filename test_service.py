"""Vérifications Windows avec webhook fictif, sans requête réseau."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_commit as app
import notifications as discord
from engine import Result, Stop


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="git-service-")
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.dest = self.directory / "discord.dpapi"
        self.worker = Mock()
        self.worker.execute.return_value = Result("up_to_date")
        self.notify = Mock()
        self.when = 1000000
        self.url = "https://discord.com/api/webhooks/" + "0" * 18 + "/" + "fictif" * 10

    def cycle(self, dry=False):
        return app.run(self.worker, dry=dry, directory=self.directory, notify=self.notify,
                       clock=lambda: self.when)

    def config(self, **overrides):
        config = json.loads((app.ROOT / "config.example.json").read_bytes())
        config.update(repository=str(self.directory / "example"), github="example/project")
        config.update(overrides)
        path = self.directory / "config.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return patch.object(app, "CONFIG", path)

    def test_example_disabled(self):
        with patch.object(app, "Backup") as engine, patch.object(
                app, "CONFIG", app.ROOT / "config.example.json"):
            self.assertEqual(app.main(["--run"]), 2)
            self.assertEqual(app.main(["--dry-run"]), 2)
            engine.assert_not_called()

    def test_explicit_activation(self):
        with self.config(branch="release/demo", exclude=["build"]), patch.object(
                app, "Backup") as engine, patch.object(app, "run", return_value=(0, "dry_run")) as run:
            self.assertEqual(app.main(["--run"]), 2)
            engine.assert_not_called()
            self.assertEqual(app.main(["--dry-run"]), 0)
            engine.assert_called_once_with(str(self.directory / "example"), "example/project",
                                           branch="release/demo", exclude=["build"])
            run.assert_called_once_with(engine.return_value, dry=True, notify=None)

    def test_active_mode_respects_dry_run(self):
        with self.config(mode="active", discord=True), patch.object(app, "Backup") as engine, \
                patch.object(app, "run", return_value=(0, "ok")) as run:
            self.assertEqual(app.main(["--dry-run"]), 0)
            run.assert_called_once_with(engine.return_value, dry=True, notify=discord.send)
            self.assertEqual(app.main(["--run"]), 0)
            run.assert_called_with(engine.return_value, dry=False, notify=discord.send)

    def test_invalid_config(self):
        for overrides in ({"repository": "."}, {"repository": str(app.ROOT)},
                          {"repository": str(app.ROOT.parent)}, {"repository": str(app.ROOT/"demo")},
                          {"branch": ""}, {"discord": "true"}, {"exclude": "*.tmp"},
                          {"exclude": ["../other"]}, {"extra_key": "unknown"}):
            with self.subTest(**overrides), self.config(**overrides), self.assertRaises(ValueError):
                app.load_config(False)

    def test_disabled_notifications(self):
        self.worker.execute.side_effect = Stop("push_failed")
        for _ in range(2):
            app.run(self.worker, dry=False, directory=self.directory)
        event = json.loads((self.directory / "journal.jsonl").read_text().splitlines()[-1])
        self.assertEqual(event["notification"], "none")
        self.assertEqual(event["failures"], 2)

    def test_verrou_interdit_deux_cycles(self):
        with app.exclusive(self.directory) as acquired:
            self.assertTrue(acquired)
            self.assertEqual(self.cycle()[0], 3)
            self.worker.execute.assert_not_called()
        self.assertEqual(self.cycle()[0], 0)

    def test_simulation_sans_alerte_ni_compteur(self):
        self.worker.execute.side_effect = Stop("secret")
        for _ in range(3):
            self.assertEqual(self.cycle(dry=True)[0], 1)
        self.notify.assert_not_called()
        self.assertFalse((self.directory / "status.json").exists())

    def test_alerte_apres_deux_echecs_puis_limite(self):
        self.worker.execute.side_effect = Stop("push_failed")
        self.cycle()
        self.notify.assert_not_called()
        self.cycle()
        self.cycle()
        self.notify.assert_called_once_with("push_failed", 2)
        self.when += 86401
        self.cycle()
        self.assertEqual(self.notify.call_count, 2)
        self.worker.execute.side_effect = None
        self.cycle()
        self.assertEqual(json.loads((self.directory / "status.json").read_bytes())["failures"], 0)

    def test_journal_sans_secret(self):
        self.worker.execute.side_effect = RuntimeError(self.url)
        self.notify.side_effect = OSError(self.url)
        for _ in range(2):
            self.assertEqual(self.cycle()[0], 1)
        for p in self.directory.iterdir():
            self.assertNotIn(self.url.encode(), p.read_bytes())
        self.assertIn("unavailable", (self.directory / "journal.jsonl").read_text())

    def test_domaine_et_chiffrement_windows(self):
        with self.assertRaises(ValueError):
            discord.configure(self.url.replace("discord.com", "discord.com.example.invalid"),
                              self.dest)
        discord.configure(self.url, self.dest)
        self.assertNotIn(self.url.encode(), self.dest.read_bytes())
        self.assertEqual(discord.dpapi(self.dest.read_bytes(), decrypt=True), self.url.encode())

    @patch("notifications.http.client.HTTPSConnection")
    def test_discord_simule_et_redirection_refusee(self, client):
        discord.configure(self.url, self.dest)
        conn = client.return_value
        conn.getresponse.return_value.status = 200
        discord.send("connection", 2, self.dest)
        client.assert_called_once_with("discord.com", timeout=10)
        data = json.loads(conn.request.call_args.kwargs["body"])
        self.assertEqual(data["allowed_mentions"]["parse"], [])
        self.assertNotIn(self.url, data["content"])
        self.assertNotIn(str(self.directory), data["content"])
        conn.getresponse.return_value.status = 302
        with self.assertRaises(OSError):
            discord.send("push_failed", 3, self.dest)
        self.assertEqual(conn.request.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
