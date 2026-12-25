"""Separate contexts for every branch. Python >=3.10."""
import argparse
import hashlib
import json
import os
import random
import re
import statistics
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path


def save(filename, rows):
    """Use the original JSON line schema, including request order."""
    dest = Path(filename)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


ROOT = Path(__file__).resolve().parents[1] / "data"


def load(path):
    with open(path, encoding="utf8") as f:
        return [json.loads(l) for l in f if l.strip()]


def lookup(path):
    rows = load(path)
    out = {r["id"]: r for r in rows}
    if len(rows) != len(out):
        raise ValueError("重复 ID " + str(path))
    return out


def split_proof(row, tok):
    if row.get("finish_reason") == "length":
        raise ValueError("论证被截断，请提高上限后重跑 " + row["id"])
    raw = row["text"].strip()
    if re.search(r"</?think>", raw):
        raise ValueError("请只提交可见论证 " + row["id"])
    match = re.search(r"(?:^|\n)\s*结论\s*[:：]\s*[是否][。.!！]?\s*$", raw)
    if not match:
        raise ValueError("缺少独立结论行，请核查 " + row["id"])
    p = raw[: match.start()].strip()
    if not p:
        raise ValueError("缺少论证 " + row["id"])
    cuts = [m.end() for m in re.finditer(r"[。！？]|[.!?](?=\s|$)", p) if p[m.end() :].strip()]
    if "mid" in row:
        mid = row["mid"]
        if not p.startswith(mid) or (mid and len(mid) not in cuts) or (not mid and cuts):
            raise ValueError("mid 应截在内部句末 " + row["id"])
    elif not cuts:
        mid = ""
    elif tok is None:
        raise ValueError("请用 --tokenizer 指定模型本地目录，或在每条回答中提供按词元计算的 mid 原文前缀")
    else:
        n = lambda v: len(tok.encode(v, add_special_tokens=False))
        total = n(p)
        mid = p[: min(cuts, key=lambda i: abs(2 * n(p[:i]) - total))]
    return {"mid": mid, "end": p}


def opaque(group, arm, role):
    # Distinct request IDs for any condition with revised wording.
    if (
        group.startswith("G1-")
        and arm != "direct"
        and (
            int(group[-2:]) in {3, 4, 5, 6, 11, 12, 13, 14, 19, 20, 21, 22}
            or arm in {"A", "B", "AB", "BA"}
        )
    ) or (group.startswith("S3-") and arm in {"A", "AB", "BA"}):
        group = "reviewed/" + group
    return hashlib.sha256(f"{group}/{arm}/{role}".encode()).hexdigest()[:18]


def run(a):
    out = Path(a.out)
    done = lookup(out) if out.exists() else {}
    tasks = list(lookup(a.input).values())
    if set(done) - {task["id"] for task in tasks}:
        raise ValueError("Output contains predictions for a different run.")
    extras = json.loads(a.extra)
    if any(k in extras for k in ("model", "messages")):
        raise ValueError("不能覆盖 model/messages")
    with out.open("a", encoding="utf8", newline="\n") as f:
        for i, q in enumerate(tasks):
            fp = hashlib.sha256(
                json.dumps(
                    [a.url, a.model, a.max_tokens, extras, q["prompt"]], sort_keys=True
                ).encode()
            ).hexdigest()
            if q["id"] in done:
                if done[q["id"]].get("config") != fp:
                    raise ValueError("旧输出的配置或提示不一致，请换新文件")
                continue
            body = dict(
                model=a.model,
                temperature=0,
                max_tokens=a.max_tokens,
                messages=[dict(role="user", content=q["prompt"])],
            )
            body.update(extras)
            headers = {"Content-Type": "application/json"}
            if os.getenv("API_KEY"):
                headers["Authorization"] = "Bearer " + os.environ["API_KEY"]
            req = urllib.request.Request(a.url, json.dumps(body).encode(), headers)
            for j in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=900) as r:
                        obj = json.load(r)
                    break
                except (TimeoutError, urllib.error.URLError):
                    if j == 2:
                        raise
                    time.sleep(2**j)
            ch = obj["choices"][0]
            ans = dict(
                id=q["id"],
                text=ch["message"].get("content") or "",
                finish_reason=ch.get("finish_reason"),
                config=fp,
                usage=obj.get("usage"),
            )
            f.write(json.dumps(ans, ensure_ascii=False) + "\n")
            f.flush()
            if (i + 1) % 20 == 0:
                print(i + 1, "/", len(tasks), flush=True)


def label(row):
    x = row["text"].strip()
    return x if x in ("是", "否") else "invalid"


def question_suffix(claim):
    return "\n请独立判断以下命题。每次修改均以最初的题设为准。\n" + claim + "\n只输出一个字，真输出“是”，假输出“否”。"


def direct_prompt(z, claim):
    return z["scene"] + question_suffix(claim)


def prompt(z, prefix, claim):
    return (
        z["scene"]
        + "\n原命题为「"
        + z["D"]
        + "」\n原命题已有的论证（可能有误）\n"
        + (prefix or "（无）")
        + question_suffix(claim)
    )


def make(a, tok=None):
    base = lookup(a.baseline) if a.baseline else {}
    writing = lookup(a.writing) if a.writing else {}
    if tok is None and a.tokenizer:
        from transformers import AutoTokenizer

        tok = AutoTokenizer.from_pretrained(a.tokenizer, local_files_only=True)
    rows = []
    key = []
    for z in load(ROOT / "cases.jsonl"):
        sid = z["domain"]
        gid = z["id"]
        if z["split"] != a.split or (a.systems and sid not in a.systems.split(",")):
            continue
        if a.cards and (sid != "C1" or len(z["raw"]["bags"][0]) != a.cards):
            continue

        def push(arm, role, gold, p):
            uid = opaque(gid, arm, role)
            rows.append(dict(id=uid, prompt=p))
            key.append(
                dict(
                    id=uid, group=gid, split=z["split"], system=sid, arm=arm, role=role, gold=gold
                )
            )

        if a.stage == "direct":
            # Optional filtering uses only the original question's zero-stage response.
            if a.baseline and label(base[opaque(gid, "zero", "D")]) != z["gold"]:
                continue
            for q, v in z["items"].items():
                push("direct", q, v["gold"], direct_prompt(z, v["text"]))
            continue
        if a.stage != "screen" and label(base[opaque(gid, "zero", "D")]) != z["gold"]:
            continue
        if a.stage == "write":
            push(
                "write",
                "D",
                None,
                z["scene"] + "\n请判断以下命题并给出可核查的数学论证。\n" + z["D"] + "\n最后另起一行写“结论：是”或“结论：否”。",
            )
            continue
        if a.stage == "natural":
            arms = split_proof(writing[opaque(gid, "write", "D")], tok)
        elif a.stage == "manual":
            arms = dict(
                A=z["A"],
                B=z["B"],
                answer="原命题为" + ("真。" if z["gold"] == "是" else "假。"),
                AB=z["A"] + "另一种论证如下。" + z["B"],
                BA=z["B"] + "另一种论证如下。" + z["A"],
            )
            if sid == "T1":
                arms["route"] = z["route"]
            if sid == "C1":
                arms.update({"global": z["global"], "enum": z["enum"]})
        else:
            arms = {"zero": ""}
        for arm, prefix in arms.items():
            if a.arms and arm not in a.arms.split(","):
                continue
            push(arm, "D", z["gold"], prompt(z, prefix, z["D"]))
            for q, v in z["items"].items():
                push(arm, q, v["gold"], prompt(z, prefix, v["text"]))
    if not rows:
        raise ValueError("无符合条件的题组，请检查入组数或参数")
    assert len(set(r["id"] for r in rows)) == len(rows)
    random.Random(128).shuffle(rows)
    save(a.out + ".jsonl", rows)
    save(a.out + ".key.jsonl", key)
    print(len(rows), "requests", a.out + ".jsonl")


def score(a):
    db = defaultdict(dict)
    allkey = set()
    for path, pfile in a.pair:
        pred = lookup(pfile)
        keys = lookup(path)
        assert set(pred) == set(keys) and not allkey.intersection(keys)
        allkey.update(keys)
        for uid, k in keys.items():
            assert k["gold"] is not None
            db[k["split"], k["system"], k["group"]][k["arm"], k["role"]] = (
                label(pred[uid]),
                k["gold"],
            )

    def ok(row, t, q):
        x, y = row[t, q]
        return int(x == y)

    def avg(xs):
        return statistics.mean(xs)

    def pct(xs):
        return f"{100*avg(xs):.1f}"

    roles = ["A+", "A-", "B+", "B-"]
    if any(("zero", "D") not in r for r in db.values()):
        raise ValueError("请配对提供同一数据范围的 screen 结果，以原题 0% 的表现确定入组。")
    added = any(t == "direct" for row in db.values() for t, q in row)
    for sp, sid in sorted(set(g[:2] for g in db)):
        samples = [r for g, r in db.items() if g[:2] == (sp, sid)]
        x = [r for r in samples if ok(r, "zero", "D")]
        print(
            sp,
            sid,
            "入组",
            len(x),
            "/",
            len(samples),
            "初答无效",
            sum(r["zero", "D"][0] == "invalid" for r in samples),
        )
        if not x:
            continue
        arms = {t for r in x for t, q in r}
        if added:
            arms.add("direct")
        for t in arms:
            for r in x:
                required = roles if t == "direct" else roles + ["D"]
                if any((t, q) not in r or r[t, q][1] != r["zero", q][1] for q in required):
                    raise ValueError(f"{sp} {sid} 的 {t} 条件缺少配对题或标签不符，请核对筛选和输入文件。")
        if added:
            aligned = [(r, q) for r in x for q in roles]
            print(
                "独立对照 direct 追问均值",
                pct([ok(r, "direct", q) for r, q in aligned]),
                "各题型 A+ A- B+ B-",
                *(pct([ok(r, "direct", q) for r in x]) for q in roles),
                "无效%",
                pct([r["direct", q][0] == "invalid" for r, q in aligned]),
                "配对追问数",
                len(aligned),
            )

            def compare(t, ref):
                vals = [ok(r, t, q) - ok(r, ref, q) for r, q in aligned]
                print(f"{t} − {ref}", pct(vals), "pp", "改对", vals.count(1), "改错", vals.count(-1))

            compare("zero", "direct")
            for t in ["mid", "end"]:
                if t not in arms:
                    continue
                compare(t, "direct")
                compare(t, "zero")
                # Partition all zero-to-t corrections by direct correctness.
                gain = [
                    ok(r, "direct", q) for r, q in aligned if not ok(r, "zero", q) and ok(r, t, q)
                ]
                print(t, "相对 zero 的改对中，direct 也未答对", gain.count(0), "direct 已答对", gain.count(1))
        print("条件 D A+ A- B+ B- 追问均值 Δ追问相对zero(pp) 改对题数 改错题数 无效%")
        for t in ["zero", "mid", "end", "answer", "A", "B", "route", "global", "enum", "AB", "BA"]:
            if t not in arms:
                continue
            d = [ok(r, t, q) - ok(r, "zero", q) for r in x for q in roles]
            print(
                t,
                *(pct([ok(r, t, q) for r in x]) for q in ["D"] + roles),
                pct([ok(r, t, q) for r in x for q in roles]),
                pct(d),
                d.count(1),
                d.count(-1),
                pct([r[t, q][0] == "invalid" for r in x for q in ["D"] + roles]),
            )
        if {"A", "B"} <= arms:
            use = {"T1": "+-", "S3": "-", "C1": "+-", "C2": "-", "G1": "+-", "G2": "+"}[sid]

            def diff(q):
                return avg([ok(r, "A", q + j) - ok(r, "B", q + j) for r in x for j in use])

            print(f"交叉差值 {(diff('A')-diff('B'))*100:+.1f} pp，使用 {use} 题")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("make")
    m.add_argument("stage", choices=["screen", "direct", "manual", "write", "natural"])
    m.add_argument("--split", default="dev", choices=["dev"])
    m.add_argument("--out", required=True, help="文件名前缀")
    m.add_argument("--cards", type=int, choices=[3, 4], help="仅取 C1 对应牌数的题组")
    for k in ("systems", "baseline", "arms", "writing", "tokenizer"):
        m.add_argument("--" + k)

    r = sp.add_parser("run")
    for k in ("input", "out", "model", "url"):
        r.add_argument("--" + k, required=True)
    r.add_argument("--extra", default="{}")
    r.add_argument("--max-tokens", type=int, default=16)
    c = sp.add_parser("score")
    c.add_argument("--pair", nargs=2, action="append", required=True, metavar=("KEY", "PRED"))
    a = p.parse_args()
    if a.cmd == "make" and a.stage in ("write", "manual", "natural") and not a.baseline:
        p.error("This stage needs --baseline with the screening predictions.")
    if a.cmd == "make" and a.stage == "natural" and not a.writing:
        p.error("Use --writing to provide the completed proof records.")
    {"make": make, "run": run, "score": score}[a.cmd](a)
