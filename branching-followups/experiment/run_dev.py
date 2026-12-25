"""Run a new dev experiment against a chat completions endpoint.

Only --prepare-only works without a model. The CLI writes under runs/ and never
modifies the archived experiment. See docs/reproduce.md for the protocol.
"""
import argparse
import hashlib
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from . import pilot
else:
    import pilot

ROOT = Path(__file__).resolve().parents[1]
LIMITS = (1536, 3072, 8192)
EXTRA = {"chat_template_kwargs": {"enable_thinking": False}}


def prepare(folder, stage, tokenizer=None):
    """Rebuild a prompt file and the separate, unsent answer key."""
    stem = "dev" if stage == "screen" else stage
    pilot.make(
        SimpleNamespace(
            stage=stage,
            split="dev",
            systems=None,
            cards=None,
            arms=None,
            baseline=folder / "screen.pred" if stage != "screen" else None,
            writing=folder / "write_final.pred" if stage == "natural" else None,
            tokenizer=None,
            out=str(folder / stem),
        ),
        tok=tokenizer,
    )


def infer(url, model, source, dest, budget):
    pilot.run(
        SimpleNamespace(
            url=url,
            model=model,
            input=source,
            out=dest,
            max_tokens=budget,
            extra=json.dumps(EXTRA),
        )
    )
    pred = pilot.lookup(dest)
    if pred.keys() != pilot.lookup(source).keys():
        raise ValueError(f"Incomplete responses in {dest.name}")
    return pred


def write_proofs(folder, send):
    """Only retry truncated responses; retain all attempts and merge by ID."""
    retries = folder / "retries"
    retries.mkdir(exist_ok=True)
    tasks = pilot.lookup(folder / "write.jsonl")
    pending = list(tasks.values())
    merged = {}
    for budget, name in zip(LIMITS, ("write", "write_retry", "write_extended")):
        if not pending:
            break
        source = folder / "write.jsonl"
        if name != "write":
            source = retries / (name + ".jsonl")
            pilot.save(source, pending)
        rows = send(source, retries / (name + ".pred"), budget)
        if set(rows) != {r["id"] for r in pending}:
            raise ValueError(f"Missing or unexpected IDs at budget {budget}")
        for uid, row in rows.items():
            if row["finish_reason"] not in ("stop", "length"):
                raise ValueError(f"Unexpected proof finish reason for {uid}")
            merged[uid] = row
        pending = [r for r in pending if rows[r["id"]]["finish_reason"] == "length"]
    if pending:
        raise ValueError(f"{len(pending)} proofs still truncated after {LIMITS[-1]} tokens")
    pilot.save(folder / "write_final.pred", (merged[uid] for uid in tasks))


def workflow(folder, tokenizer, send):
    prepare(folder, "screen")
    send(folder / "dev.jsonl", folder / "screen.pred", 16)
    prepare(folder, "direct")
    send(folder / "direct.jsonl", folder / "direct.pred", 16)
    prepare(folder, "write")
    write_proofs(folder, send)
    prepare(folder, "natural", tokenizer)
    send(folder / "natural.jsonl", folder / "natural.pred", 16)
    pairs = [
        (folder / (k + ".key.jsonl"), folder / (v + ".pred"))
        for k, v in (("dev", "screen"), ("direct", "direct"), ("natural", "natural"))
    ]
    with (folder / "final.score.txt").open("w", encoding="utf-8", newline="\n") as out:
        with redirect_stdout(out):
            pilot.score(SimpleNamespace(pair=pairs))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--name", required=True, help="New run name under runs/")
    p.add_argument("--url", help="Full chat completions URL")
    p.add_argument("--model", default="Qwen3.5-9B", help="Served model ID")
    p.add_argument("--tokenizer", type=Path, help="Local tokenizer directory")
    p.add_argument(
        "--prepare-only", action="store_true", help="Only generate the 360 screening prompts"
    )
    p.add_argument("--resume", action="store_true", help="Resume a matching interrupted run")
    a = p.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", a.name):
        p.error("Choose a simple, nonempty run name, e.g. qwen-dev-01.")
    folder = (ROOT / "runs" / a.name).resolve()
    if folder.parent != ROOT / "runs":
        p.error("Run path must be directly under runs/")
    if a.prepare_only:
        folder.mkdir(parents=True, exist_ok=False)
        prepare(folder, "screen")
        return
    if not a.url or not a.tokenizer or not a.tokenizer.is_dir():
        p.error("Pass --url and a local directory with --tokenizer, or choose --prepare-only.")
    signature = {
        "model": a.model,
        "cases_sha256": hashlib.sha256((pilot.ROOT / "cases.jsonl").read_bytes()).hexdigest(),
        "endpoint_and_tokenizer_hash": hashlib.sha256(
            json.dumps([a.url, str(a.tokenizer.resolve())]).encode()
        ).hexdigest(),
        "proof_budgets": list(LIMITS),
        "temperature": 0,
        "max_short_tokens": 16,
        **EXTRA,
    }
    settings = folder / "settings.json"
    if a.resume:
        if not settings.is_file() or json.loads(settings.read_bytes()) != signature:
            p.error("Resume requires the original run settings. Choose a new --name otherwise.")
    elif folder.exists():
        p.error("This run already exists. Choose a fresh --name or pass --resume.")
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(a.tokenizer, local_files_only=True)
    if not a.resume:
        folder.mkdir(parents=True)
        settings.write_text(json.dumps(signature, indent=2) + "\n", encoding="utf-8")

    def send(source, dest, budget):
        return infer(a.url, a.model, source, dest, budget)

    workflow(folder, tokenizer, send)
    print(f"Completed runs/{a.name}. To export tables:")
    print(f"python analysis/score.py --run-dir runs/{a.name} --out runs/{a.name}/score")


if __name__ == "__main__":
    main()
