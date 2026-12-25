"""Compute descriptive statistics for the archived single-model pilot."""
from pathlib import Path
import re
import json

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results" / "qwen35_dev"


def read(f):
    folder = ROOT / "data" if f == "cases.jsonl" else DATA
    recs = [
        json.loads(l)
        for l in (folder / f).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    z = {r["id"]: r for r in recs}
    assert len(z) == len(recs)
    return z


cases = {g: r for g, r in read("cases.jsonl").items() if r["split"] == "dev"}
Q = ["A+", "A-", "B+", "B-"]
C = ["direct", "zero", "mid", "end"]
D = ["C1", "C2", "G1", "G2", "S3", "T1"]
results = {}
proofs = {}
for k, p in [
    ("dev", "screen"),
    ("direct", "direct"),
    ("natural", "natural"),
    ("write", "write_final"),
]:
    key = read(k + ".key.jsonl")
    out = read(p + ".pred")
    prompt = read(k + ".jsonl")
    assert key.keys() == out.keys() == prompt.keys()
    for id, row in key.items():
        g, c, q = row["group"], row["arm"], row["role"]
        assert (
            g in cases and row["split"] == "dev" and out[id]["finish_reason"] == "stop"
        )
        a = out[id]["text"].strip()
        if c == "write":
            proofs[g] = a
            continue
        assert row["gold"] == (
            cases[g]["gold"] if q == "D" else cases[g]["items"][q]["gold"]
        )
        assert a in ["是", "否"]
        assert (g, c, q) not in results
        results[g, c, q] = (a, row["gold"], a == row["gold"])


def ans(g, c, q):
    return results[g, c, q][0]


def ok(g, c, q):
    return results[g, c, q][2]


def n(g, c):
    return sum(ok(g, c, q) for q in Q)


def change(g, c="end", b="zero"):
    return n(g, c) - n(g, b)


def proof_ans(g):
    return re.search(r"结论\s*[：:]\s*([是否])[。.!！]?\s*$", proofs[g]).group(1)


G = sorted(g for g in cases if ok(g, "zero", "D"))
assert (
    set(G) == set(proofs) and len(G) == 36 and len(cases) == 72 and len(results) == 864
)
assert all(sum(cases[g]["items"][q]["gold"] == "是" for q in Q) == 2 for g in G)
