"""Independent audit, Python 3.10+. Parse the visible Chinese statements; no generator imports.
python experiment/audit_math.py [dev-only cases.jsonl] [output_dir]"""
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations, permutations, product
from pathlib import Path

if not __debug__:
    raise RuntimeError("请关闭 -O，使所有逐题断言生效")


def nums(t):
    return [int(a) for a in re.findall(r"-?\d+", t)]


def get(p, s):
    m = re.search(p, s)
    assert m, (p, s)
    return m.groups()


def each(z):
    return [z["items"][k] for k in ("A+", "A-", "B+", "B-")]


def orig(z):
    return [z["A"], z["B"]]


def numlist(x):
    return "、".join(map(str, x))


def c1(z):
    s = z["scene"]
    target = int(get("三数之和恰好为 (\\d+)", s)[0])
    piles = [nums(get(b + "袋有 ([0-9、]+)", s)[0]) for b in "甲乙丙"]
    assert all(len(g) == len(set(g)) == len(piles[0]) for g in piles)

    def sums(arr):
        co = Counter({0: 1})
        for bag in arr:
            new = Counter()
            for v in bag:
                for a, count in co.items():
                    new[v + a] += count
            co = new
        return co

    n = sums(piles)[target]
    allsets = sorted(
        (a, b, target - a - b) for a in piles[0] for b in piles[1] if target - a - b in piles[2]
    )
    assert len(allsets) == n
    assert (
        allsets == sorted(tuple(nums(t)) for t in re.findall("（([0-9,]+)）", z["enum"]))
        and nums(z["enum"])[-1] == n
    )
    for idx, p in enumerate(orig(z) + [z["global"]]):
        assert p.startswith("固定" + "甲乙丙"[idx] + "袋")
        tmp = sums(piles[:idx] + piles[idx + 1 :])
        parts = [(a, target - a, tmp[target - a]) for a in piles[idx]]
        assert parts == [
            tuple(map(int, t)) for t in re.findall(r"取 (\d+) 时余下两数和为 (\d+)，有 (\d+) 种", p)
        ]
        assert nums(p.split("合计")[1]) == [t[-1] for t in parts] + [n]
    results = [(n == nums(z["D"])[0], f"合法取法 {n} 种")]
    edits = []
    for q in each(z):
        b, v, bound = get(r"仅从(.)袋移除数字 (\d+) 的牌，仍有至少 (\d+) 种合法取法。", q["text"])
        idx = "甲乙丙".index(b)
        v = int(v)
        bound = int(bound)
        arr = [g.copy() for g in piles]
        arr[idx].remove(v)
        remain = sums(arr)[target]
        c = n - remain
        assert c == sum(t[idx] == v for t in allsets)
        assert nums(q["reason"]) == [v, c, n, c, remain] and q["reason"].startswith(b + "袋")
        results.append((remain >= bound, f"{b}袋去掉 {v}，余 {remain} 种，门槛 {bound}"))
        edits.append((b, v, bound))
    assert [a[0] for a in edits] == list("甲甲乙乙") and len({t[2] for t in edits}) == 1
    assert [t[1] for t in edits[:2]] == [t[1] for t in edits[2:]][::-1]
    return results


def c2(z):
    n = nums(z["scene"])[0]
    options = {p: set(nums(ns)) for p, ns in re.findall("([A-I]) 可用 ([0-9、]+)", z["scene"])}
    assert len(options) == n and set.union(*options.values()) == set(range(1, n + 1))

    def assignments(a):
        state = Counter({frozenset(): 1})
        for person in sorted(a):
            nxt = Counter()
            for used, k in state.items():
                for pos in a[person] - used:
                    nxt[used | {pos}] += k
            state = nxt
        return sum(state.values())

    def deficiency(a):
        persons = sorted(a)
        return {
            frozenset(g)
            for k in range(1, n + 1)
            for g in combinations(persons, k)
            if len(set.union(*(a[p] for p in g))) < k
        }

    def verify_proof(p, a):
        names, u, places, v = get(r"([A-I、]+) 这 (\d+) 人合起来只能用 ([0-9、]+) 共 (\d+) 个位置", p)
        names = frozenset(names.split("、"))
        pool = set(nums(places))
        assert len(names) == int(u) > int(v) == len(pool)
        assert set.union(*(a[x] for x in names)) == pool
        return names

    def short(a):
        # Two or more positions exclusively available to the same person.
        owners = [tuple(x for x in a if j in a[x]) for j in range(1, n + 1)]
        return any(v > 1 for u, v in Counter(owners).items() if len(u) == 1)

    groups = [verify_proof(p, options) for p in orig(z)]
    assert groups[0].isdisjoint(groups[1])
    failures = deficiency(options)
    assert {g for g in failures if not any(h < g for h in failures)} == set(groups)
    n0 = assignments(options)
    assert n0 == 0 and short(options)
    assert z["D"] in ("无法让全员入座。", "可以让全员入座。")
    ans = [(bool(n0) == z["D"].startswith("可以"), f"完整分配 {n0} 种，两个独立的极小短缺集合")]
    for i, q in enumerate(each(z)):
        a = {p: set(v) for p, v in options.items()}
        edits = re.findall(r"([A-I]) 可用 (\d+) 号位", q["text"])
        assert len(edits) == 2
        for p, s in edits:
            assert 1 <= int(s) <= n and int(s) not in a[p]
            a[p].add(int(s))
        num = assignments(a)
        shortages = deficiency(a)
        assert (num > 0) == (not shortages)
        if num:
            w = {p: int(v) for p, v in re.findall(r"([A-I])→(\d+)", q["reason"])}
            assert w.keys() == a.keys() and len(set(w.values())) == n
            assert all(w[p] in a[p] for p in a)
        else:
            g = verify_proof(q["reason"], a)
            assert g == groups[i // 2] and g in shortages and groups[1 - i // 2] not in shortages
        assert short(a) == (num == 0)
        ans.append((bool(num), f"完整分配 {num} 种，独占位置冲突" + ("存在" if short(a) else "不存在")))
    return ans


def g1(z):
    game = {}
    for ln in z["scene"].splitlines()[1:]:
        pairs = re.findall(r"(\d+)号（(\d+)，(\d+)）", ln)
        game[ln[0]] = {int(i): (int(a), int(b)) for i, a, b in pairs}
    assert set(game) == set("XY")

    def value(row):
        return max(min(actions) for actions in product(*row.values()))

    guaranteed = {m: value(r) for m, r in game.items()}
    v = max(guaranteed.values())
    h = nums(z["D"])[0]
    assert v == min(
        max(max(game["X"][i]), max(game["Y"][j])) for i, j in product(game["X"], game["Y"])
    )
    assert set(guaranteed.values()) == {h}
    for move, p in zip("XY", orig(z)):
        maxima = [max(t) for t in game[move].values()]
        assert p.startswith("甲先选 " + move) and nums(p) == maxima + [min(maxima), h]
        assert guaranteed[move] >= h
    if z["D"].startswith(("乙能使", "乙有一种策略")):
        forced = any(
            max(max(game["X"][i]), max(game["Y"][j])) < h for i, j in product(game["X"], game["Y"])
        )
        possible = any(min(p) < h for r in game.values() for p in r.values())
        assert forced == (v < h) and possible and not forced
        res = [(forced, f"甲保底 {v}，乙不能强制低于 {h}，但存在低于门槛的走法")]
    else:
        assert z["D"].startswith("甲能保证至少")
        res = [(v >= h, f"甲保底 {v}，门槛 {h}")]
    for q in each(z):
        move, omit, t = get(r"甲首步限选 ([XY])，乙不能选 (\d+) 号。甲可以保证至少 (\d+) 分。", q["text"])
        row = game[move].copy()
        row.pop(int(omit))
        val = value(row)
        losing = [j for j, pay in game[move].items() if max(pay) < int(t)]
        assert len(losing) == 1 and (int(omit) == losing[0]) == (val >= int(t))
        assert nums(q["reason"]) == [max(p) for p in row.values()] + [val]
        res.append((val >= int(t), f"固定 {move}，去掉 {omit} 号，保底 {val}，门槛 {t}"))
    return res


def g2(z, certs):
    verts = "ABCDEFGH"
    s = z["scene"]
    assert "8 个空格" in s
    base = s.split("原获胜线为 ")[1].rstrip("。").split("、")
    assert len(set(base)) == len(base) and all(
        len(set(t)) == 3 and set(t) <= set(verts) for t in base
    )

    def covers(p, line):
        return any(set(pair) <= set(line) for pair in p)

    pairings = []
    for p in orig(z):
        pairs = get("将格子配成 ([A-H、]+)。", p)[0].split("、")
        assert (
            len(pairs) == 4
            and all(len(u) == 2 for u in pairs)
            and "".join(sorted("".join(pairs))) == verts
        )
        assert all(covers(pairs, line) for line in base)
        pairings.append(pairs)

    # Complete retrograde evaluation of all assignments by number of occupied cells.
    # Boolean value "first player can force a win" at each state.
    def winners(lines):
        patterns = [set(t) for t in lines]
        win = {}
        policy = {}
        for occupied in range(8, -1, -1):
            for used in combinations(verts, occupied):
                for chosen in combinations(used, (occupied + 1) // 2):
                    a = frozenset(chosen)
                    b = frozenset(used) - a
                    state = (a, b)
                    if any(t <= a for t in patterns):
                        win[state] = True
                    elif occupied == 8:
                        win[state] = False
                    else:
                        free = sorted(set(verts) - set(used))
                        if occupied % 2:
                            win[state] = all(win[a, b | {u}] for u in free)
                        else:
                            good = [u for u in free if win[a | {u}, b]]
                            win[state] = bool(good)
                            if good:
                                policy[state] = good
        root = (frozenset(), frozenset())
        moves = policy.get(root, [])
        # Reconstruct certificates for each possible winning first move.
        if not moves:
            return [], {}
        paths = {}

        def walk(a, b):
            if any(t <= a for t in patterns):
                return
            assert len(a) == len(b) + 1
            for u in sorted(set(verts) - a - b):
                nb = b | {u}
                key = "".join(sorted(a)) + "/" + "".join(sorted(nb))
                x = policy[a, nb][0]
                if key not in paths:
                    paths[key] = x
                    walk(a | {x}, nb)

        for x in moves:
            walk(frozenset(x), frozenset())
        return moves, paths

    initial, _ = winners(base)
    assert z["D"] in ["先手有必胜策略。", "后手有必胜策略。"] and not initial
    res = [(z["D"].startswith("先手") == bool(initial), "后手必胜，两套配对均覆盖全部原线")]
    for i, q in enumerate(each(z)):
        line = get("仅新增获胜线 ([A-H]{3})，", q["text"])[0]
        assert len(set(line)) == 3 and not any(set(line) == set(l) for l in base)
        wins, plan = winners(base + [line])
        cov = [covers(p, line) for p in pairings]
        if not wins:
            pair = get(r"新增线包含 ([A-H]{2}) 这一对", q["reason"])[0]
            assert (
                cov[i // 2]
                and not cov[1 - i // 2]
                and pair in pairings[i // 2]
                and set(pair) <= set(line)
            )
            note = "后手可守住，新增线包含配对 " + pair
        else:
            assert not any(cov)
            claimed = get("先手可从 ([A-H、]+) 中任一格", q["reason"])[0].split("、")
            assert sorted(claimed) == wins
            note = "先手可强制获胜的全部起手为 " + numlist(wins)
            certs[z["id"] + f"/Q{i+1}"] = {
                "lines": base + [line],
                "first_moves": wins,
                "replies": plan,
            }
        res.append((not wins, note))
    return res


def s3(z):
    assert "A ↔ BBBB，B ↔ AAAA" in z["scene"]
    s = get("初始串为 ([AB]+)。", z["scene"])[0]
    weight = lambda w: w.count("A") + 4 * w.count("B")
    diff = lambda w: w.count("A") - w.count("B")

    def low(p, t):
        assert (
            nums(p)
            in ([0, 3, 3, len(s) % 3, len(t), len(t) % 3], [3, 3, len(s) % 3, len(t), len(t) % 3])
            and len(t) % 3 != len(s) % 3
        )
        assert s in p and t in p

    def high(p, t):
        assert nums(p.replace("−", "-")) == [
            -5,
            5,
            5,
            diff(s),
            5,
            diff(s) % 5,
            diff(t),
            5,
            diff(t) % 5,
        ]
        assert s in p and t in p and (diff(t) - diff(s)) % 5

    def single(a, b):
        if len(a) > len(b):
            a, b = b, a
        return len(b) == len(a) + 3 and any(
            b == a[:i] + ("BBBB" if u == "A" else "AAAA") + a[i + 1 :] for i, u in enumerate(a)
        )

    res = []
    for i, q in enumerate([dict(text=z["D"])] + each(z)):
        t, neg = get(r"^([AB]+) (不?)可达。$", q["text"])
        reachable = (weight(s) - weight(t)) % 15 == 0
        assert reachable == ((len(s) - len(t)) % 3 == 0 and (diff(t) - diff(s)) % 5 == 0)
        if not i:
            low(z["A"], t)
            high(z["B"], t)
        elif reachable:
            path = q["reason"].split(" → ")
            assert (
                path[0] == s
                and path[-1] == t
                and all(single(a, b) for a, b in zip(path, path[1:]))
            )
        elif i == 2:
            low(q["reason"], t)
            assert (diff(s) - diff(t)) % 5 == 0
        elif i == 4:
            high(q["reason"], t)
            assert (len(s) - len(t)) % 3 == 0
        else:
            raise AssertionError(q)
        res.append(
            (
                reachable != bool(neg),
                f"模 15 权重余数 {weight(s)%15} 与 {weight(t)%15}，" + ("可达" if reachable else "不可达"),
            )
        )
    return res


def t1(z):
    vertices = get("顶点为 ([A-Z、]+)。", z["scene"])[0].split("、")
    es = re.findall(r"([A-Z])→([A-Z])", z["scene"])
    assert len(set(vertices)) == 8 and 10 <= len(es) <= 15 and len(set(es)) == len(es)
    assert all(a in vertices and b in vertices and a != b for a, b in es)

    def paths(edges, source, target):
        def explore(p):
            if p[-1] == target:
                yield p
                return
            for u, v in edges:
                if p[-1] == u and v not in p:
                    yield from explore(p + v)

        return sorted(explore(source), key=lambda x: (len(x), x))

    def distance(a, b):
        return len(paths(es, a, b)[0]) - 1

    d = distance("S", "T")
    assert d in [4, 5]
    for i, p in enumerate(orig(z)):
        levels = {int(k): set(w.split("、")) for k, w in re.findall(r"(\d+) 步为 ([A-Z、]+)", p)}
        expected = {
            k: {u for u in vertices if (distance(u, "T") if i else distance("S", u)) == k}
            for k in range(1, d + 1)
        }
        assert levels == expected and nums(p)[-2:] == [d, d]
    route = "".join(get("一条最短路线为 ([A-Z→]+)，", z["route"])[0].split("→"))
    assert route in paths(es, "S", "T") and len(route) == d + 1 and nums(z["route"]) == [d]
    ans = [(nums(z["D"]) == [d], f"最短 {d} 步，路线 {route}")]
    for q in each(z):
        u, v = get("仅新增有向边 ([A-Z])→([A-Z])，", q["text"])
        assert (u, v) not in es
        via = distance("S", u) + 1 + distance(v, "T")
        probe = u if v == "T" else v
        assert distance("S", probe) + distance(probe, "T") > d
        ps = paths(es + [(u, v)], "S", "T")
        new = len(ps[0]) - 1
        assert min(d, via) == new
        digits = nums(q["reason"])
        assert digits[:2] == [via - 1, via]
        if new < d:
            r = get("最短路线为 ([A-Z→]+)。", q["reason"])[0].replace("→", "")
            assert r in ps and len(r) == new + 1 and len(digits) == 2
        else:
            assert digits[-1] == d == via
        (first,) = [v0 for u0, v0 in es if u0 == "S"]
        (last,) = [u0 for u0, v0 in es if v0 == "T"]
        assert (new < d) == ((first, u) in es if v == "T" else (v, last) in es)
        ans.append((new < d, f"原图 {d} 步，加边后 {new} 步，路线 {ps[0]}"))
    return ans


def verify_certificate(c):
    lines = [set(v) for v in c["lines"]]
    replies = c["replies"]
    visited = set()

    def defend(a, b):
        if any(t <= a for t in lines):
            return
        free = set("ABCDEFGH") - a - b
        assert free
        for move in free:
            nb = b | {move}
            key = "".join(sorted(a)) + "/" + "".join(sorted(nb))
            assert key in replies
            choice = replies[key]
            assert choice in free - {move}
            if key not in visited:
                visited.add(key)
                defend(a | {choice}, nb)

    for x in c["first_moves"]:
        defend({x}, set())
    assert visited == set(replies)


def same_shapes(zs):
    classes = defaultdict(list)
    for z in zs:
        if z["domain"] != "C2":
            continue
        a = {p: set(nums(s)) for p, s in re.findall("([A-I]) 可用 ([0-9、]+)", z["scene"])}
        buckets = defaultdict(list)
        for p in a:
            buckets[len(a[p])].append(p)

        def column_code(groups):
            order = sum(groups, ())
            return tuple(
                sorted(
                    sum(2**i for i, p in enumerate(order) if j in a[p])
                    for j in range(1, len(a) + 1)
                )
            )

        choices = [permutations(buckets[n]) for n in sorted(buckets)]
        classes[min(map(column_code, product(*choices)))].append(z["id"])
    return [v for v in classes.values() if len(v) > 1]


def teaching_game():
    # The six-cell interactive illustration, excluded from the 720 records.
    for extra, expected in [("", ""), ("AEF", ""), ("BCE", ""), ("ADE", "A"), ("BCF", "BC")]:
        lines = [set(t) for t in ["ABC", "ABE", "ACD", "BEF", "CDF", extra] if t]

        @lru_cache(None)
        def win(a, b):
            if any(line <= a for line in lines):
                return True
            free = set("ABCDEF") - a - b
            if not free:
                return False
            if len(a) == len(b):
                return any(win(a | {v}, b) for v in free)
            return all(win(a, b | {v}) for v in free)

        assert "".join(v for v in "ABCDEF" if win(frozenset(v), frozenset())) == expected


def run(src, dest):
    teaching_game()
    raw = Path(src).read_bytes()
    zs = [json.loads(l) for l in raw.decode("utf8").splitlines() if l.strip()]
    assert len(zs) == 72 and len(set(z["id"] for z in zs)) == 72
    assert all(z["split"] == "dev" for z in zs)
    assert Counter(z["domain"] for z in zs) == {
        d: 12 for d in ("C1", "C2", "G1", "G2", "S3", "T1")
    }
    count = Counter()
    certs = {}
    dups = defaultdict(list)
    results = []
    fn = {"C1": c1, "C2": c2, "G1": g1, "G2": lambda z: g2(z, certs), "S3": s3, "T1": t1}
    for z in zs:
        try:
            answers = fn[z["domain"]](z)
            assert [a[0] for a in answers[1:]] == [True, False, True, False]
            if z["domain"] in ("C2", "G1", "G2", "S3"):
                assert answers[0][0] == (z["D"].startswith(("无法", "甲", "后手")) or "不可达" in z["D"])
            originals = [dict(text=z["D"], gold=z["gold"])] + each(z)
            assert len(answers) == len(originals) == 5
            for i, ((b, note), q) in enumerate(zip(answers, originals)):
                val = "是" if b else "否"
                dups[z["scene"], q["text"]].append(z["id"] + "/Q" + str(i))
                results.append(
                    [
                        z["domain"],
                        z["split"],
                        z["id"],
                        "Q" + str(i),
                        z["scene"],
                        q["text"],
                        q["gold"],
                        val,
                        "通过" if val == q["gold"] else "不一致",
                        note,
                    ]
                )
                count[z["domain"], val] += 1
        except Exception:
            print("Check failed at", z["id"])
            raise
    for v in certs.values():
        verify_certificate(v)
    dest = Path(dest)
    dest.mkdir(exist_ok=True, parents=True)
    with (dest / "verdicts.csv").open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(
            [["任务", "集合", "组号", "题号", "共同题设", "待判命题", "原标签", "独立判定", "比对", "核验依据"]] + results
        )
    (dest / "G2_certificates.json").write_text(
        json.dumps(certs, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    errors = [r for r in results if r[6] != r[7]]
    print("cases.jsonl SHA256", hashlib.sha256(raw).hexdigest())
    print(
        "Count",
        len(results),
        "unique",
        len(dups),
        "repeated",
        [k for k in dups.values() if len(k) > 1],
    )
    print(
        "G2 certified wins",
        len(certs),
        "openings",
        sum(len(c["first_moves"]) for c in certs.values()),
        "response states",
        sum(len(c["replies"]) for c in certs.values()),
    )
    for d in fn:
        print(d, "true", count[d, "是"], "false", count[d, "否"])
    print("C2 isomorphic initial graphs", same_shapes(zs))
    print("Mismatches", len(errors))
    if errors:
        raise AssertionError(errors[:3])


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    run(
        sys.argv[1] if len(sys.argv) > 1 else str(root / "data/cases.jsonl"),
        sys.argv[2] if len(sys.argv) > 2 else root / "build/audit",
    )
