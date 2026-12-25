"""Offline checks. Never start a model server or send any network requests."""
import contextlib
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analysis import score
from experiment import audit_math, pilot, run_dev

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/qwen35_dev"
CASES = ROOT / "data/cases.jsonl"


class ArchiveTest(unittest.TestCase):
    def test_math_and_dev_only(self):
        manifest = json.loads((ARCHIVE / "manifest.json").read_bytes())
        self.assertEqual(hashlib.sha256(CASES.read_bytes()).hexdigest(), manifest["cases_sha256"])
        with tempfile.TemporaryDirectory() as temp, contextlib.redirect_stdout(io.StringIO()):
            audit_math.run(str(CASES), temp)
            with (Path(temp) / "verdicts.csv").open(encoding="utf-8-sig", newline="") as stream:
                checked = list(csv.DictReader(stream))
            self.assertEqual(len(checked), 360)
            self.assertTrue(all(row["比对"] == "通过" and row["集合"] == "dev" for row in checked))

    def test_scores_and_exports(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(
                [sys.executable, str(ROOT / "analysis/score.py"), "--out", temp],
                cwd=temp,
                check=True,
                stdout=subprocess.PIPE,
                env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            )
            for name in ("metrics.csv", "items.csv", "summary.json"):
                self.assertEqual(
                    (Path(temp) / name).read_bytes(), (ARCHIVE / name).read_bytes(), name
                )
            report = json.loads((Path(temp) / "summary.json").read_bytes())
            self.assertEqual(report["official_requests"], 900)
            self.assertEqual(report["short_answers"], 864)
            self.assertEqual(report["invalid_short_answers"], 0)
            self.assertEqual(report["review_count"], 6)
            self.assertEqual(
                [report["conditions"][arm]["correct"] for arm in score.ARMS], [66, 71, 74, 75]
            )
            self.assertEqual(
                [report["overall"][i] for i in ("end_corrected", "end_regressed")], [22, 18]
            )

    def test_development_pipeline(self):
        """Rebuild the archive using recorded responses and the recorded midpoint.

        This checks exact prompts, ID maps, retries and scoring, independently of
        local tokenizer availability. It does not re-measure the token midpoint.
        """
        stored = pilot.lookup(ARCHIVE / "natural.jsonl")
        mids = {}
        for g, z in pilot.lookup(CASES).items():
            uid = pilot.opaque(g, "mid", "D")
            if uid not in stored:
                continue
            before, after = pilot.prompt(z, "__PREFIX__", z["D"]).split("__PREFIX__")
            q = stored[uid]["prompt"]
            self.assertTrue(q.startswith(before) and q.endswith(after))
            mids[pilot.opaque(g, "write", "D")] = q[len(before) : -len(after)]
        self.assertEqual(len(mids), 36)
        split = pilot.split_proof

        def archived_split(row, tokenizer):
            return split(dict(row, mid=mids[row["id"]]), None)

        batches = []
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp)

            def send(source, output, budget):
                responses = pilot.lookup(ARCHIVE / output.relative_to(dest))
                # Both original prompts and the subset used for retries must match by ID.
                request = pilot.lookup(source)
                expected = pilot.lookup(ARCHIVE / ("write.jsonl" if budget > 16 else source.name))
                self.assertEqual(request.keys(), responses.keys())
                self.assertTrue(all(q == expected[uid] for uid, q in request.items()))
                self.assertTrue(
                    all(r["usage"]["completion_tokens"] <= budget for r in responses.values())
                )
                batches.append((len(request), budget))
                pilot.save(output, reversed(list(responses.values())))
                return pilot.lookup(output)

            with patch.object(pilot, "split_proof", archived_split), contextlib.redirect_stdout(
                io.StringIO()
            ):
                run_dev.workflow(dest, None, send)
            self.assertEqual(
                batches, [(360, 16), (144, 16), (36, 1536), (11, 3072), (7, 8192), (360, 16)]
            )
            for stage in ["dev", "direct", "write", "natural"]:
                for suffix in [".jsonl", ".key.jsonl"]:
                    f = stage + suffix
                    self.assertEqual(pilot.lookup(dest / f), pilot.lookup(ARCHIVE / f), f)
            self.assertEqual(
                pilot.lookup(dest / "write_final.pred"), pilot.lookup(ARCHIVE / "write_final.pred")
            )
            self.assertEqual(
                (dest / "final.score.txt").read_text("utf-8").splitlines(),
                (ARCHIVE / "final.score.txt").read_text("utf-8").splitlines(),
            )
            self.assertEqual(len(score.load_run(dest, score.load_cases())[1]), 36)

    def test_prompt_split_and_truncation(self):
        class Tokenizer:
            def encode(self, text, add_special_tokens):
                return list(text)

        r = {"id": "example", "text": "甲乙。丙。后半段。\n结论：是", "finish_reason": "stop"}
        self.assertEqual(pilot.split_proof(r, Tokenizer()), {"mid": "甲乙。丙。", "end": "甲乙。丙。后半段。"})
        with self.assertRaises(ValueError):
            pilot.split_proof(dict(r, finish_reason="length"), Tokenizer())
        with self.assertRaises(ValueError):
            pilot.split_proof(dict(r, text="无独立结论"), Tokenizer())

    def test_id_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "duplicate.jsonl"
            pilot.save(path, [{"id": "same"}] * 2)
            with self.assertRaises(ValueError):
                score.read_rows(path)
            with self.assertRaises(ValueError):
                score.check_ids("missing", {"a", "b"}, {"a"})

    def test_mock_client_resume(self):
        response = {"choices": [{"message": {"content": "是"}, "finish_reason": "stop"}]}

        def serve(req, timeout):
            body = json.loads(req.data)
            self.assertEqual(body["messages"], [{"role": "user", "content": "示例"}])
            self.assertEqual(body["temperature"], 0)
            self.assertEqual(body["max_tokens"], 16)
            self.assertFalse(body["chat_template_kwargs"]["enable_thinking"])
            return io.BytesIO(json.dumps(response).encode("utf8"))

        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, API_KEY=""):
            source, dest = Path(temp) / "single.jsonl", Path(temp) / "single.pred"
            pilot.save(source, [{"id": "test", "prompt": "示例"}])
            args = ("http://localhost/mock", "demo", source, dest, 16)
            with patch("urllib.request.urlopen", side_effect=serve) as method:
                self.assertEqual(run_dev.infer(*args)["test"]["text"], "是")
                run_dev.infer(*args)
                self.assertEqual(method.call_count, 1)
                with self.assertRaises(ValueError):
                    run_dev.infer(*args[:-1], 32)


if __name__ == "__main__":
    unittest.main()
