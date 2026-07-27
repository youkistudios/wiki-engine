from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wiki_engine.kernel import Vault, WikiEngineError
from wiki_engine.video import route_video


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "vault"
        self.vault = Vault(self.root)
        self.vault.initialize()

    def tearDown(self):
        self.tmp.cleanup()

    def clip(self, name="clip.md", body="# Captured\n\nUseful source.\n") -> Path:
        path = self.root / "Inbox" / "Web" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return path

    def test_init_is_idempotent_and_ready(self):
        first = self.vault.doctor()
        second = self.vault.initialize()
        self.assertTrue(first["ok"] and second["ok"])
        self.assertEqual(first["sources"], 0)

    def test_ingest_preserves_bytes_and_deduplicates(self):
        clip = self.clip()
        created = self.vault.ingest(clip, origin_url="https://example.com", title="Example")
        duplicate = self.vault.ingest(clip)
        self.assertTrue(created["created"])
        self.assertTrue(duplicate["duplicate"])
        source = created["source"]
        stored = self.root / source["payload_path"]
        self.assertEqual(stored.read_bytes(), clip.read_bytes())
        self.assertIn("quarantined", (self.root / source["receipt_path"]).read_text())
        self.assertEqual(len(self.vault._registry()["sources"]), 1)

    def test_source_receipt_escapes_untrusted_title(self):
        clip = self.clip()
        source = self.vault.ingest(clip, title='<img src=x onerror=alert(1)> [click](file:///tmp/x)')["source"]
        receipt = (self.root / source["receipt_path"]).read_text()
        self.assertNotIn("<img", receipt)
        self.assertNotIn("file:", receipt)

    def test_ingest_rejects_symlink(self):
        real = self.clip("real.md")
        link = self.root / "Inbox" / "Web" / "link.md"
        link.symlink_to(real)
        with self.assertRaises(WikiEngineError):
            self.vault.ingest(link)

    def test_scan_is_read_only_and_marks_registered_digest(self):
        clip = self.clip()
        before = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        first = self.vault.scan()
        after = sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        self.assertEqual(before, after)
        self.assertFalse(first["candidates"][0]["registered"])
        self.vault.ingest(clip)
        self.assertTrue(self.vault.scan()["candidates"][0]["registered"])

    def test_signal_requires_exact_source_lineage(self):
        source = self.vault.ingest(self.clip())["source"]
        bad = Path(self.tmp.name) / "bad.md"
        bad.write_text("# Summary without lineage\n")
        with self.assertRaises(WikiEngineError):
            self.vault.publish_signal(source["source_id"], bad)
        good = Path(self.tmp.name) / "good.md"
        good.write_text(
            f"---\nsource_id: {source['source_id']}\n"
            f"source_sha256: {source['sha256']}\n---\n# Signal\n\n## Bottom line\nUseful.\n"
        )
        record = self.vault.publish_signal(source["source_id"], good)
        self.assertEqual(record["source_id"], source["source_id"])
        with self.assertRaises(WikiEngineError):
            self.vault.publish_signal(source["source_id"], good)

    def test_signal_supersession_retains_prior_revision(self):
        source = self.vault.ingest(self.clip())["source"]
        one = Path(self.tmp.name) / "one.md"
        two = Path(self.tmp.name) / "two.md"
        lineage = f"---\nsource_id: {source['source_id']}\nsource_sha256: {source['sha256']}\n---\n"
        one.write_text(f"{lineage}# One\n")
        two.write_text(f"{lineage}# Two\n")
        first = self.vault.publish_signal(source["source_id"], one)
        second = self.vault.publish_signal(source["source_id"], two, supersede=True)
        self.assertEqual(second["supersedes"], first["signal_id"])
        revision = self.root / ".wiki-engine" / "revisions" / "signals" / source["source_id"] / f"{first['signal_id']}.md"
        self.assertEqual(revision.read_text(), one.read_text())

    def test_wiki_requires_every_source_hash(self):
        a = self.vault.ingest(self.clip("a.md", "A"))["source"]
        b = self.vault.ingest(self.clip("b.md", "B"))["source"]
        draft = Path(self.tmp.name) / "wiki.md"
        draft.write_text(
            f"---\nsource_ids: {a['source_id']}, {b['source_id']}\n"
            f"source_sha256s: {a['sha256']}\n---\n# Combined\n"
        )
        with self.assertRaises(WikiEngineError):
            self.vault.publish_wiki("Combined", draft, [a["source_id"], b["source_id"]])
        draft.write_text(
            f"---\nsource_ids: {a['source_id']}, {b['source_id']}\n"
            f"source_sha256s: {a['sha256']}, {b['sha256']}\n---\n# Combined\n"
        )
        record = self.vault.publish_wiki("Combined", draft, [a["source_id"], b["source_id"]])
        self.assertEqual(len(record["source_ids"]), 2)

    def test_review_reports_signal_debt_without_mutation(self):
        source = self.vault.ingest(self.clip())["source"]
        before = sorted((str(p), p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file())
        review = self.vault.review()
        after = sorted((str(p), p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file())
        self.assertEqual(before, after)
        self.assertEqual(review["queue"][0]["source_id"], source["source_id"])
        self.assertEqual(review["queue"][0]["action"], "extract-signal")
        self.assertEqual(review["queue"][0]["reading_state"], "unread")
        self.assertTrue(review["read_only"])

    def test_lint_detects_source_tampering(self):
        source = self.vault.ingest(self.clip())["source"]
        self.assertTrue(self.vault.lint()["ok"])
        (self.root / source["payload_path"]).write_text("tampered")
        self.assertFalse(self.vault.lint()["ok"])

    def test_wiki_rejects_single_source_and_active_markdown(self):
        source = self.vault.ingest(self.clip())["source"]
        draft = Path(self.tmp.name) / "single.md"
        draft.write_text(
            f"---\nsource_ids: {source['source_id']}\nsource_sha256s: {source['sha256']}\n---\n# Single\n"
        )
        with self.assertRaises(WikiEngineError):
            self.vault.publish_wiki("Single", draft, [source["source_id"]])
        other = self.vault.ingest(self.clip("other.md", "other"))["source"]
        draft.write_text(
            f"---\nsource_ids: {source['source_id']}, {other['source_id']}\n"
            f"source_sha256s: {source['sha256']}, {other['sha256']}\n---\n"
            "# Unsafe\n<script>alert(1)</script>\n"
        )
        with self.assertRaises(WikiEngineError):
            self.vault.publish_wiki("Unsafe", draft, [source["source_id"], other["source_id"]])

    def test_video_manifest_is_durable_and_required_by_signal(self):
        source = self.vault.ingest(self.clip())["source"]
        mp, tp = self.video_files(
            {"title": "Demo", "description": "Repo https://github.com/acme/demo"},
            "00:00:05\nLook at the screen.\n",
        )
        manifest = self.vault.bind_video(
            source["source_id"], mp, tp, transcript_provider="youtube-captions"
        )
        self.assertEqual(manifest["route_plan"]["route"], "targeted-frames")
        self.assertEqual(manifest["route_plan"]["github_links"][0]["status"], "uninspected")
        updated = self.vault.source(source["source_id"])
        bad = Path(self.tmp.name) / "video-signal.md"
        bad.write_text(
            f"---\nsource_id: {source['source_id']}\nsource_sha256: {source['sha256']}\n---\n# Signal\n"
        )
        with self.assertRaises(WikiEngineError):
            self.vault.publish_signal(source["source_id"], bad)
        good = Path(self.tmp.name) / "video-signal-good.md"
        good.write_text(
            f"---\nsource_id: {source['source_id']}\nsource_sha256: {source['sha256']}\n"
            f"video_manifest_sha256: {updated['video_manifest']['sha256']}\n"
            f"transcript_sha256: {updated['video_manifest']['transcript_sha256']}\n---\n# Signal\n"
        )
        self.assertEqual(self.vault.publish_signal(source["source_id"], good)["source_id"], source["source_id"])

    def test_signal_record_path_tampering_fails_before_supersession(self):
        source = self.vault.ingest(self.clip())["source"]
        draft = Path(self.tmp.name) / "signal.md"
        draft.write_text(
            f"---\nsource_id: {source['source_id']}\nsource_sha256: {source['sha256']}\n---\n# Signal\n"
        )
        record = self.vault.publish_signal(source["source_id"], draft)
        record_path = self.root / ".wiki-engine" / "records" / "signals" / f"{record['signal_id']}.json"
        tampered = json.loads(record_path.read_text())
        tampered["path"] = "../../outside.md"
        record_path.write_text(json.dumps(tampered))
        with self.assertRaises(WikiEngineError):
            self.vault.publish_signal(source["source_id"], draft, supersede=True)
        self.assertFalse(self.vault.lint()["ok"])

    def test_transaction_recovers_after_interruption(self):
        target = self.vault.engine / "interruption-proof.json"
        original = self.vault._recover_locked
        def interrupted():
            raise RuntimeError("kill point")
        with self.assertRaises(RuntimeError):
            with self.vault.write_lock():
                self.vault._recover_locked = interrupted
                self.vault._commit_transaction([(target, b'{"ok":true}\n', False)])
        self.assertTrue((self.root / ".wiki-engine" / "transaction.json").exists())
        self.vault._recover_locked = original
        with self.vault.write_lock():
            pass
        self.assertEqual(target.read_bytes(), b'{"ok":true}\n')
        self.assertFalse((self.root / ".wiki-engine" / "transaction.json").exists())

    def test_registry_path_tampering_fails_closed(self):
        source = self.vault.ingest(self.clip())["source"]
        registry_path = self.root / ".wiki-engine" / "registry.json"
        registry = json.loads(registry_path.read_text())
        forged = dict(registry["sources"].pop(source["source_id"]))
        forged["source_id"] = "../escape"
        registry["sources"]["../escape"] = forged
        registry_path.write_text(json.dumps(registry))
        with self.assertRaises(WikiEngineError):
            self.vault.source("../escape")
        self.assertFalse(self.vault.lint()["ok"])

    def test_acknowledge_inbox_requires_matching_registered_bytes(self):
        clip = self.clip()
        source = self.vault.ingest(clip)["source"]
        result = self.vault.acknowledge_inbox(clip, source["source_id"])
        self.assertTrue(result["acknowledged"])
        self.assertFalse(clip.exists())
        self.assertTrue((self.root / result["archived_copy"]).exists())

    def video_files(self, metadata: dict, transcript: str):
        mp = Path(self.tmp.name) / "meta.json"
        tp = Path(self.tmp.name) / "transcript.vtt"
        mp.write_text(json.dumps(metadata))
        tp.write_text(transcript)
        return mp, tp

    def test_video_router_defaults_to_transcript_only_and_extracts_github(self):
        mp, tp = self.video_files(
            {"title": "Business lessons", "description": "Repo https://github.com/acme/tool"},
            "00:00:02\nThe core lesson is to interview customers.\n",
        )
        plan = route_video(mp, tp)
        self.assertEqual(plan["route"], "transcript-only")
        self.assertEqual(plan["github_links"][0]["status"], "uninspected")

    def test_video_router_requests_targeted_frames(self):
        mp, tp = self.video_files(
            {"title": "A software lesson", "description": ""},
            "00:01:03\nAs you can see on the screen, this dashboard changes.\n",
        )
        plan = route_video(mp, tp)
        self.assertEqual(plan["route"], "targeted-frames")
        self.assertEqual(plan["requested_frame_timestamps"], ["00:01:03"])

    def test_video_router_escalates_design(self):
        mp, tp = self.video_files(
            {"title": "Figma UI design walkthrough", "description": ""},
            "00:00:01\nToday we improve the product.\n",
        )
        self.assertEqual(route_video(mp, tp)["route"], "full-visual-review")


if __name__ == "__main__":
    unittest.main()
