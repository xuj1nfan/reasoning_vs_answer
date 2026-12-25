"""Offline scoring for the development split, using only Python 3.10+."""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = {
    "C1": "数字牌计数",
    "C2": "席位匹配",
    "G1": "逆向归纳",
    "G2": "配对博弈",
    "S3": "AB 字符串",
    "T1": "有向图最短路",
}
ROLES = ("A+", "A-", "B+", "B-")
ARMS = ("direct", "zero", "mid", "end")
LABELS = ("是", "否")
CONCLUSION = re.compile(r"(?:^|\n)\s*结论\s*[:：]\s*([是否])[。.!！]?\s*$")


def read_rows(path):
    rows = {}
    with path.open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            uid = row.get("id") if isinstance(row, dict) else None
            if not isinstance(uid, str) or not uid or uid in rows:
                raise ValueError(f"{path}:{line_no} ID 缺失、无效或重复 {uid!r}")
            rows[uid] = row
    return rows


def check_ids(name, expected, actual):
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    if missing or extra:
        raise ValueError(f"{name} 未配对，缺少 {missing[:3]}，多出 {extra[:3]}")


def load_cases():
    cases = read_rows(ROOT / "data/cases.jsonl")
    if not cases:
        raise ValueError("开发集为空")
    for group, case in cases.items():
        if case["split"] != "dev" or case["gold"] not in LABELS:
            raise ValueError(f"{group} 非开发集或原题标签无效")
        check_ids(group, ROLES, case["items"])
        for role in ROLES:
            if case["items"][role]["gold"] != ("是" if role.endswith("+") else "否"):
                raise ValueError(f"{group} {role} 正反题标签无效")
    return cases


def load_stage(run, stage, prediction_file, cases, groups, arms, used_ids):
    """Check one-to-one coverage both by request ID and by group/arm/role."""
    files = [run / f"{stage}.key.jsonl", run / f"{stage}.jsonl", run / prediction_file]
    if not groups and not any(path.exists() for path in files):
        return {}
    keys, prompts, predictions = map(read_rows, files)
    check_ids(files[1], keys, prompts)
    check_ids(files[2], keys, predictions)
    if used_ids.intersection(keys):
        raise ValueError(f"{stage} 发现跨阶段重复 ID")
    used_ids.update(keys)
    roles = {"write": ("D",), "direct": ROLES}.get(stage, ("D", *ROLES))
    expected = {(g, t, q) for g in groups for t in arms for q in roles}
    rows = {}
    for uid, key in keys.items():
        g, t, q = key["group"], key["arm"], key["role"]
        slot = (g, t, q)
        if slot not in expected or slot in rows:
            raise ValueError(f"{stage} {uid} 题组、条件或题号重复或越界 {slot}")
        case = cases[g]
        claim = case["D"] if q == "D" else case["items"][q]["text"]
        gold = case["gold"] if q == "D" else case["items"][q]["gold"]
        if (key["split"], key["system"], key["gold"]) != (
            "dev",
            case["domain"],
            None if t == "write" else gold,
        ):
            raise ValueError(f"{stage} {uid} 题型、划分或标签与题库不符")
        prompt = prompts[uid]["prompt"]
        if not prompt.startswith(case["scene"]) or f"\n{claim}\n" not in prompt:
            raise ValueError(f"{stage} {uid} 提示与题库不符")
        pred = predictions[uid]
        if not isinstance(pred.get("text"), str):
            raise ValueError(f"{stage} {uid} 缺少文本")
        text = pred["text"].strip()
        if t == "write":
            match = CONCLUSION.search(text)
            if (
                not match
                or not text[: match.start()].strip()
                or pred.get("finish_reason") == "length"
            ):
                raise ValueError(f"{uid} 论证截断、正文为空或缺少独立结论行")
            text = match.group(1)
        rows[slot] = {
            "id": uid,
            "answer": text,
            "gold": gold,
            "valid": text in LABELS,
            "correct": text == gold,
        }
    check_ids(stage, expected, rows)
    return rows


def load_run(run, cases):
    used_ids = set()
    rows = load_stage(run, "dev", "screen.pred", cases, cases, ("zero",), used_ids)
    groups = sorted(g for g in cases if rows[g, "zero", "D"]["correct"])
    for stage, filename, arms in (
        ("direct", "direct.pred", ("direct",)),
        ("write", "write_final.pred", ("write",)),
        ("natural", "natural.pred", ("mid", "end")),
    ):
        rows.update(load_stage(run, stage, filename, cases, groups, arms, used_ids))
    return rows, groups


def review_items(cases, groups, rows):
    for g in groups:
        for number, role in enumerate(ROLES, start=1):
            item = {
                "domain": cases[g]["domain"],
                "group": g,
                "question": f"Q{number}",
                "role": role,
                "claim": cases[g]["items"][role]["text"],
                "gold": cases[g]["items"][role]["gold"],
            }
            for arm in ARMS:
                answer = rows[g, arm, role]
                item[arm] = answer["answer"]
                item[arm + "_id"] = answer["id"]
                item[arm + "_correct"] = int(answer["correct"])
                item[arm + "_valid"] = int(answer["valid"])
            item["end_q0_correct"] = int(rows[g, "end", "D"]["correct"])
            item["corrected"] = int(item["end_correct"] > item["zero_correct"])
            item["regressed"] = int(item["end_correct"] < item["zero_correct"])
            item["review"] = int(
                item["corrected"] and not item["direct_correct"] and item["end_q0_correct"]
            )
            yield item


def percent(n, d):
    return 100 * n / d if d else None


def domain_metrics(cases, groups, rows, items):
    domains = sorted({case["domain"] for case in cases.values()})
    for domain in [*domains, "ALL"]:
        selected = {g for g in cases if domain == "ALL" or cases[g]["domain"] == domain}
        cohort = selected.intersection(groups)
        subset = [item for item in items if item["group"] in cohort]
        rates = {
            arm + "_accuracy": percent(sum(item[arm + "_correct"] for item in subset), len(subset))
            for arm in ARMS
        }
        yield {
            "domain": domain,
            "name": "总体" if domain == "ALL" else DOMAINS[domain],
            "screened_groups": len(selected),
            "enrolled_groups": len(cohort),
            "initial_q0_accuracy": percent(len(cohort), len(selected)),
            "paired_followups": len(subset),
            **rates,
            "end_minus_zero_pp": rates["end_accuracy"] - rates["zero_accuracy"]
            if subset
            else None,
            "end_q0_accuracy": percent(
                sum(rows[g, "end", "D"]["correct"] for g in cohort), len(cohort)
            ),
            "end_corrected": sum(item["corrected"] for item in subset),
            "end_regressed": sum(item["regressed"] for item in subset),
        }


def summarize(cases, groups, rows, items, overall):
    screen = [row for (_, arm, _), row in rows.items() if arm == "zero"]
    short = [row for (_, arm, _), row in rows.items() if arm != "write"]
    stats = {
        "overall": overall,
        "official_requests": len(rows),
        "short_answers": len(short),
        "invalid_short_answers": sum(not r["valid"] for r in short),
        "screen_yes": sum(r["answer"] == "是" for r in screen),
        "screen_q0_yes": sum(rows[g, "zero", "D"]["answer"] == "是" for g in cases),
        "enrolled_q0_gold": dict(Counter(cases[g]["gold"] for g in groups)),
        "proof_conclusion_correct": sum(rows[g, "write", "D"]["correct"] for g in groups),
        "both_baselines_wrong_end_correct": sum(
            x["corrected"] and not x["direct_correct"] for x in items
        ),
        "review_count": sum(x["review"] for x in items),
        "conditions": {},
    }
    for arm in ARMS:
        followups = [rows[g, arm, q] for g in groups for q in ROLES]
        scores = [sum(rows[g, arm, q]["correct"] for q in ROLES) for g in groups]
        changes = [
            score - sum(rows[g, "zero", q]["correct"] for q in ROLES)
            for g, score in zip(groups, scores)
        ]
        stats["conditions"][arm] = {
            "followups": len(followups),
            "correct": sum(r["correct"] for r in followups),
            "yes": sum(r["answer"] == "是" for r in followups),
            "invalid": sum(not r["valid"] for r in followups),
            "correct_by_gold": {
                s: sum(r["correct"] and r["gold"] == s for r in followups) for s in LABELS
            },
            "q0_correct": None
            if arm == "direct"
            else sum(rows[g, arm, "D"]["correct"] for g in groups),
            "groups_improved": sum(x > 0 for x in changes),
            "groups_unchanged": changes.count(0),
            "groups_regressed": sum(x < 0 for x in changes),
            "groups_all_correct": scores.count(len(ROLES)),
            "pairs": len(groups) * 2,
            "pairs_both_correct": sum(
                all(rows[g, arm, axis + sign]["correct"] for sign in "+-")
                for g in groups
                for axis in "AB"
            ),
        }
    return stats


def write_csv(path, records, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def main():
    parser = argparse.ArgumentParser(description="按 ID 配对开发集。无效短答计错，缺失或重复记录终止评分。")
    parser.add_argument("--run-dir", type=Path, default=ROOT / "results/qwen35_dev")
    parser.add_argument("--out", type=Path, default=ROOT / "build/score")
    args = parser.parse_args()
    try:
        cases = load_cases()
        rows, groups = load_run(args.run_dir, cases)
        items = list(review_items(cases, groups, rows))
        metrics = list(domain_metrics(cases, groups, rows, items))
        summary = summarize(cases, groups, rows, items, metrics[-1])
        fields = ["domain", "group", "question", "role", "claim", "gold"]
        for arm in ARMS:
            fields.extend([arm, arm + "_id", arm + "_correct", arm + "_valid"])
        fields.extend(["end_q0_correct", "corrected", "regressed", "review"])
        args.out.mkdir(parents=True, exist_ok=True)
        write_csv(args.out / "metrics.csv", metrics, list(metrics[0]))
        write_csv(args.out / "items.csv", items, fields)
        (args.out / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(
        f"入组 {len(groups)}/{len(cases)}，配对追问 {len(items)}，无效短答 {summary['invalid_short_answers']}，输出 {args.out}"
    )


if __name__ == "__main__":
    main()
