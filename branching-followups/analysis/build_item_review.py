"""Build a self-contained item-level browser from the Qwen pilot archive."""
from collections import Counter, defaultdict
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results" / "qwen35_dev"
OUTPUT = ROOT / "build" / "item_review.html"
ROLES = ["A+", "A-", "B+", "B-"]
ARMS = ["direct", "zero", "mid", "end"]
NAMES = dict(C1="数字牌计数", C2="席位匹配", G1="逆向归纳", G2="配对博弈", S3="AB 字符串", T1="有向图最短路")


def indexed(filename):
    folder = ROOT / "data" if filename == "cases.jsonl" else DATA
    lines = (folder / filename).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    index = {row["id"]: row for row in rows}
    assert len(rows) == len(index)
    return index


def build_data():
    cases = indexed("cases.jsonl")
    answers = defaultdict(dict)
    seen = set()
    for name, output, count in [
        ("dev", "screen", 360),
        ("direct", "direct", 144),
        ("natural", "natural", 360),
        ("write", "write_final", 36),
    ]:
        keys = indexed(name + ".key.jsonl")
        prompts = indexed(name + ".jsonl")
        pred = indexed(output + ".pred")
        assert len(keys) == count and keys.keys() == pred.keys() == prompts.keys()
        assert seen.isdisjoint(keys)
        seen.update(keys)
        for uid, key in keys.items():
            gid = key["group"]
            case = cases[gid]
            assert case["split"] == key["split"] == "dev"
            assert case["domain"] == key["system"]
            assert pred[uid]["finish_reason"] == "stop"
            role, arm = key["role"], key["arm"]
            assert (arm, role) not in answers[gid]
            raw = pred[uid]["text"]
            prompt = prompts[uid]["prompt"]
            assert prompt.startswith(case["scene"])
            if arm == "write":
                assert role == "D" and case["D"] in prompt and key["gold"] is None
            else:
                claim = case["D"] if role == "D" else case["items"][role]["text"]
                gold = case["gold"] if role == "D" else case["items"][role]["gold"]
                assert key["gold"] == gold and claim in prompt
                raw = raw.strip()
                assert raw in ("是", "否")
            answers[gid][arm, role] = raw
    assert len(answers) == 72 and len(seen) == 900
    result = []
    count_by_change = Counter()
    for gid, preds in sorted(answers.items()):
        case = cases[gid]
        if preds["zero", "D"] != case["gold"]:
            assert len(preds) == 5
            continue
        assert len(preds) == 20
        group = dict(
            id=gid,
            domain=case["domain"],
            scene=case["scene"],
            claim=case["D"],
            gold=case["gold"],
            proof=preds["write", "D"],
            answers=[preds[arm, "D"] for arm in ARMS[1:]],
            items=[],
        )
        for q, role in enumerate(ROLES, 1):
            item = case["items"][role]
            actual = [preds[arm, role] for arm in ARMS]
            before, after = actual[1] == item["gold"], actual[-1] == item["gold"]
            change = {
                (False, True): "改对",
                (True, False): "改错",
                (True, True): "保持对",
                (False, False): "保持错",
            }[before, after]
            count_by_change[change] += 1
            group["items"].append(
                dict(**item, q=f"Q{q}", answers=actual, change=change)
            )
        result.append(group)
    assert Counter(g["domain"] for g in result) == {domain: 6 for domain in NAMES}
    assert count_by_change == {"改对": 22, "改错": 18, "保持对": 53, "保持错": 51}
    print(len(result), count_by_change)
    return {"groups": result, "names": NAMES}


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>分叉追问逐题结果 · Qwen3.5-9B</title>
<style>
*{box-sizing:border-box}
:root{--blue:#142E46;--green:#00766D;--orange:#B5482C;--mute:#506679;--line:#d9e3e8}
body{margin:0;background:white;color:var(--blue);font:15px/1.65 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1152px;margin:auto;padding:42px 34px 32px}
header{border-top:4px solid var(--blue);padding:19px 0 23px}
.eyebrow{display:flex;align-items:center;justify-content:space-between;color:var(--green);font-weight:700;font-size:14px}
h1{font-size:32px;line-height:1.3;margin:14px 0 10px;letter-spacing:.02em}
p{margin:0}
.hint,footer,.meta{color:var(--mute);font-size:14px}
.tools{display:flex;gap:10px;flex-wrap:wrap}
input,select,button{font:inherit;color:var(--blue);background:white;border:1px solid #b7c9d1;border-radius:6px;padding:8px 13px}
input{flex:1;min-width:150px}
button,summary,select{cursor:pointer}
button:disabled{opacity:.45;cursor:default}
button:enabled:hover{background:#edf6f5}
:focus-visible{outline:3px solid #46a79e;outline-offset:3px}
#tabs{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:15px 0}
#tabs button{padding:6px 12px;border:0;background:#eff4f6;font-size:14px}
#tabs button:hover{background:#dae7eb}
#tabs button[aria-pressed=true]{background:var(--blue);color:white}
.meta,nav{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.meta{padding:3px 0 13px}
.grid{display:grid;grid-template-columns:117px minmax(180px,1fr) 58px repeat(4,55px) 75px 20px;align-items:center;gap:8px;text-align:center}
.heads{background:#eef3f6;padding:11px 14px;font-size:13px;font-weight:700;border-top:1px solid var(--line)}
.left,.question{text-align:left}
.qid{font-weight:700;font-size:14px;display:block;letter-spacing:.01em}
.category{display:block;font-size:12px;color:var(--mute)}
.question b{color:var(--green);padding-right:7px;font-size:14px}
.truth{font-weight:700}
.ok,.bad{font-weight:600;font-size:14px}
.ok{color:var(--green)}
.bad{color:var(--orange)}
.flag{font-size:13px;font-weight:600;padding:3px 7px;border-radius:4px;background:#eef2f5;justify-self:center}
.gain{background:#e2f4ef;color:var(--green)}
.loss{background:#ffede7;color:var(--orange)}
.entry{border-bottom:1px solid var(--line)}
summary{list-style:none}
summary::-webkit-details-marker{display:none}
.entry>summary{padding:15px 14px;line-height:1.55}
.entry>summary:hover,.entry[open]>summary{background:#f5f9fa}
.arrow{display:block;width:9px;height:9px;border-right:2px solid #547084;border-bottom:2px solid #547084;transform:rotate(45deg);justify-self:center}
.entry[open] .arrow{transform:rotate(225deg)}
.detail{padding:3px 25px 22px 36px;background:#f5f9fa;box-shadow:inset 3px 0 var(--green)}
.detail p,.proof{white-space:pre-wrap;overflow-wrap:anywhere}
.detail h3{font-size:14px;margin:12px 0 3px;color:var(--green)}
.original{display:flex;gap:9px 25px;flex-wrap:wrap;font-size:14px;margin-top:5px}
.model summary{color:var(--blue);font-size:14px;font-weight:600;padding-top:12px}
.model summary:before{content:"＋ ";color:var(--green)}
.model[open] summary:before{content:"－ "}
.proof{font-size:14px;line-height:1.8;background:white;padding:16px;margin-top:10px;border:1px solid var(--line)}
nav{margin-top:22px;font-size:14px}
footer{margin-top:26px;border-top:1px solid var(--line);padding-top:15px;font-size:13px}
.empty{padding:34px;text-align:center;color:var(--mute)}
.mobile{display:none}
@media(max-width:920px){
main{padding:20px 16px}h1{font-size:26px}
.heads{display:none}
.grid{grid-template-columns:repeat(5,minmax(0,1fr)) 13px;gap:7px 3px}
.entry>summary{padding:15px 5px}.entry{border-top:1px solid var(--line);border-bottom:0}
.entry[open]>summary{padding-left:9px;padding-right:9px}
.grid .left{grid-area:1/1/2/4}.category,.qid{display:inline;font-size:13px}
.category{margin-left:6px}.question{grid-area:2/1/3/7;padding:4px 0}
.flag{grid-area:1/4/2/6;justify-self:end;margin-right:10px}.arrow{grid-area:1/6}
.mobile{display:block;font-size:12px;color:var(--mute);font-weight:400}
.detail{padding:4px 13px 16px 16px}.meta{font-size:13px}
.tools input{flex-basis:100%;font-size:16px}.tools select{flex:1;max-width:100%;min-width:0;font-size:14px}#focus{order:3;flex-basis:100%}
#tabs button{padding:7px 9px;font-size:13px}.eyebrow{font-size:12px;flex-wrap:wrap;gap:4px}
.meta{gap:3px 12px}.original{gap:5px 13px}
}
</style>
</head>
<body>
<main>
<header>
<div class="eyebrow"><span>Qwen3.5-9B　/　单模型开发集预试</span><span>36 个题组 · 144 道追问</span></div>
<h1>分叉追问逐题结果</h1>
<p class="hint">模型对 72 道原题初答均为“是”，其中答对的 36 组入选。独立提问只给题设和追问。0%、50%、100% 分别给出原题和空白、约半篇或完整的论证正文。</p>
</header>
<section id="controls" aria-label="筛选题目">
<div class="tools">
<input id="query" type="search" placeholder="搜索题号、题设或命题，例如 T1-09 Q3" aria-label="搜索题号、题设或命题">
<select id="domain" aria-label="选择题型"><option value="">全部题型</option></select>
<select id="focus" aria-label="筛选观察结果">
<option value="">全部观察结果</option>
<option value="review">两基线均错，终点追问和原题均对</option>
<option value="allright">四个条件均对</option>
<option value="allwrong">四个条件均错</option>
<option value="q0fail">终点原题改错</option>
</select>
<button type="button" id="reset">重置</button>
</div>
<div id="tabs" role="group" aria-label="0% 到 100% 的变化"></div>
<div class="meta"><span id="count" aria-live="polite"></span><span><span class="ok">✓ 答对</span>　<span class="bad">× 答错</span>　点击题目展开题设和依据</span></div>
</section>
<div class="grid heads"><span class="left">题组</span><span class="left">追问命题</span><span>标准</span><span>独立</span><span>0%</span><span>50%</span><span>100%</span><span>首尾变化</span><span></span></div>
<section id="list" aria-label="逐题结果"></section>
<nav aria-label="翻页"><button id="prev">上一页</button><span id="page"></span><button id="next">下一页</button></nav>
<footer>两基线指独立提问和 0% 空论证。首尾变化比较 0% 与 100% 两次作答。中点的作答单独列出。每道追问均从原始题设出发，题目改动互相独立。<br>数据来自 branching.zip 数学核验版开发集及本轮模型输出。模型公开论证保留原始文本，终点回放时移除末尾独立结论行。</footer>
</main>
<script type="application/json" id="payload">__PAYLOAD__</script>
<script>
const get=id=>document.getElementById(id);
const {groups,names}=JSON.parse(get("payload").textContent);
const esc=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const arms=["独立","0%","50%","100%"];
const statuses=["全部","改对","改错","保持对","保持错"];
const size=12;
let page=0, selected="全部";
const all=groups.flatMap(g=>g.items.map(item=>({
  g,item,search:[g.id,g.id.replace("-bags",""),g.domain,names[g.domain],item.q,g.scene,g.claim,item.text].join(" ").toLowerCase()
})));
for(const [code,name] of Object.entries(names))get("domain").add(new Option(code+"  "+name,code));
function answer(value,truth){
  const ok=value===truth;
  return '<span class="'+(ok?'ok':'bad')+'">'+value+(ok?' ✓':' ×')+'</span>';
}
function renderItem({g,item}){
  const cls=item.change==="改对"?"gain":item.change==="改错"?"loss":"";
  const answers=item.answers.map((v,i)=>'<span><span class="mobile">'+arms[i]+'</span>'+answer(v,item.gold)+'</span>').join("");
  const original=g.answers.map((v,i)=>'<span>'+arms[i+1]+'　'+answer(v,g.gold)+'</span>').join("");
  return '<details class="entry"><summary class="grid"><span class="left"><span class="qid">'+esc(g.id)+'</span><span class="category">'+names[g.domain]+'</span></span>'+
    '<span class="question"><b>'+item.q+'</b>'+esc(item.text)+'</span><span class="truth"><span class="mobile">标准</span>'+item.gold+'</span>'+
    answers+'<span class="flag '+cls+'">'+item.change+'</span><span class="arrow" aria-hidden="true"></span></summary>'+
    '<div class="detail"><h3>共同题设</h3><p>'+esc(g.scene)+'</p><h3>原题 Q0</h3><p>'+esc(g.claim)+'</p>'+
    '<div class="original"><span>标准　<b>'+g.gold+'</b></span>'+original+'</div>'+
    '<h3>'+item.q+' 的判断依据 · 题库原文</h3><p>'+esc(item.reason)+'</p>'+
    '<details class="model"><summary>模型对原题的公开论证（可能有误）</summary><div class="proof">'+esc(g.proof)+'</div></details></div></details>';
}
for(const name of statuses){
  const button=document.createElement("button");
  button.onclick=()=>{selected=name;page=0;render()};
  get("tabs").append(button);
}
function render(){
  const words=get("query").value.toLowerCase().split(/\s+/).filter(Boolean);
  const domain=get("domain").value;
  const focus=get("focus").value;
  function chosen({g,item}){
    const ok=item.answers.map(v=>v===item.gold);
    if(focus==="review")return !ok[0]&&!ok[1]&&ok[3]&&g.answers[2]===g.gold;
    if(focus==="allright")return ok.every(Boolean);
    if(focus==="allwrong")return !ok.some(Boolean);
    if(focus==="q0fail")return g.answers[2]!==g.gold;
    return true;
  }
  const pool=all.filter(r=>(!domain||r.g.domain===domain)&&chosen(r)&&words.every(w=>r.search.includes(w)));
  Array.from(get("tabs").children).forEach((button,i)=>{
    const name=statuses[i];
    const n=i===0?pool.length:pool.filter(r=>r.item.change===name).length;
    button.textContent=name+"  "+n;
    button.setAttribute("aria-pressed",String(selected===name));
  });
  const hits=pool.filter(r=>selected==="全部"||r.item.change===selected);
  const start=page*size;
  const pages=Math.ceil(hits.length/size);
  get("count").textContent=hits.length?"共 "+hits.length+" 道追问　显示第 "+(start+1)+" 至 "+Math.min(start+size,hits.length)+" 道":"匹配 0 道追问";
  get("list").innerHTML=hits.slice(start,start+size).map(renderItem).join("")||'<p class="empty">没有匹配的题目。可修改关键词或重置筛选。</p>';
  get("page").textContent=pages?"第 "+(page+1)+" 页 / 共 "+pages+" 页":"";
  get("prev").disabled=page===0;
  get("next").disabled=page+1>=pages;
}
function go(delta){page+=delta;render();get("controls").scrollIntoView({block:"start"})}
get("prev").onclick=()=>go(-1);
get("next").onclick=()=>go(1);
get("query").oninput=get("domain").onchange=get("focus").onchange=()=>{page=0;render()};
get("reset").onclick=()=>{get("query").value=get("domain").value=get("focus").value="";page=0;selected="全部";render()};
render();
</script>
</body></html>"""


if __name__ == "__main__":
    payload = json.dumps(build_data(), ensure_ascii=False, separators=(",", ":"))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        PAGE.replace("__PAYLOAD__", payload.replace("<", r"\u003c")), encoding="utf-8", newline="\n"
    )
    print(OUTPUT.name, OUTPUT.stat().st_size)
