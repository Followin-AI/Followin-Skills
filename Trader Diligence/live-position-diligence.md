---
name: Live Position Diligence (实盘尽调卡)
description: 把 signal.trader_position 的实盘持仓读成"这单值不值得跟"。榜面最扎眼的三个数字——净方向、胜率、盈亏比——恰好最会骗人，本 Skill 的产品就是那六道闸（含一道必须最先跑的「幽灵仓」过滤）。两种模式：**①标的视角**（谁在做这只票 / 钱在挤哪）与**②交易员视角**（这个人在做什么、值不值得跟，跨标的聚合）。不算收益、不做账本、不承诺按人检索。不用于：KOL 喊单 / 嘴上怎么说（→ Community c4）、内部人交易（→ Community c4 / c6）、研报观点（→ Research Reader）。
trigger: 谁在做XX、实盘持仓、跟单靠谱吗、这个交易员能跟吗、XX在做什么、他的仓位、某某值不值得跟、真金白银在买什么、钱在挤哪、实盘尽调、避雷卡、live positions、who is long
not_trigger: KOL喊单/嘴上怎么说（→ signal kol_call，见 Community c4）、内部人交易（→ signal insider_trading，见 Community c4 温度计 / c6 速查）、机构13F（→ institutional 只支持按标的查汇总统计，不支持按基金查持仓）、研报观点（→ Research Reader）、算跟单收益/建账本（→ 已否决，见 CHANGELOG 2026-07-30）
mcp: mcp__followin__signal
args: ticker(可选·模式①) / trader(可选·模式②，服务端不支持按人查，本地过滤)
---

# /live-position-diligence $ARGUMENTS

**这张表最扎眼的三个数字——净方向、胜率、盈亏比——恰好是最会骗人的三个。散户的眼睛正好落在那儿。本 Skill 不复述它们，只把它们钉住。**

> **版本**：v2.0（统计改由内嵌脚本做）｜ 最近实跑 2026-12-30 ｜ 历次变更见 [`CHANGELOG.md`](../CHANGELOG.md)
>
> 🔒 **本文样例中的交易员已脱敏**（`T1`/`T2`…；`T3` 与 `T3′` 是同一人的两个显示名）。数字、评级、`rating_reason` 均为实测原值未改。
> **运行时输出会显示真实昵称**——那是用户自己查询的数据；本文档是公开教材，故不写死可指认的人。
>
> ⚠️ 本文所有 ⚠️ 与阈值都是实测结果或明确标注的拍脑袋值，不是推断。MCP 行为会变。
> 通用红线与 `trader_position` 全部已知坑见 [`references/followin-mcp-caveats.md`](../references/followin-mcp-caveats.md) 的 **N-59 系列**，冲突以该文件为准。
>
> 接口行为自查清单移到 [`references/skill-self-checks.md`](../references/skill-self-checks.md)（给维护者用，日常运行不用跑）。

## 参数

| 参数 | 必填 | 默认 | 说明 |
|------|------|------|------|
| ticker | 否 | — | 模式①：聚焦单标的组；都不给则出全榜 |
| trader | 否 | — | 模式②：聚焦单个交易员。**⚠️ 服务端不支持按人查，只能拉全榜后本地过滤**（见下）|

## 两种模式

| 模式 | 触发 | 回答的问题 | 脚本参数 |
|---|---|---|---|
| **① 标的视角**（默认）| 给 ticker，或都不给 | 这只票**谁在做**／现在钱在挤哪些票 | 无 |
| **② 交易员视角** | 给人名 | **这个人**在做什么、值不值得跟 | `--who <名字>` |

两种都是 1 额度。三条边界必须写进产出：

- **仓位是事件驱动，不是实时**：有人动了才有新事件。卡头写「最后事件：<时间>」，不写「实时」。
- **不能按人名查**（N-59e）：`query` 和 `keywords` 放人名都零过滤，只能拉全榜本地筛。没找到只能说「**当前榜上没有他**」，⛔ 不能说「他没有仓位」。
- **全榜每次只回 5 个标的组**，组的入选随 `asset_type` / `sort_by` 变。所以他的敞口一律写「**榜内可见 $X（下界）**」，不能写成总敞口。模式② 只拉这一张榜，不补拉别的（2026-10-08 拍板）。`profile.summary` 提到榜外仓位时可列为线索，标「摘要提及、未核实、可能偏旧」，不进敞口。

---

## 第一步 · 取数（1 额度）

```
signal(categories=["trader_position"], limit=50)                                              # 全榜、模式②
signal(categories=["trader_position"], keywords=["<TICKER>"], asset_type="crypto", limit=50)  # 单标的·加密
signal(categories=["trader_position"], keywords=["<TICKER>"], asset_type="tradfi", limit=50)  # 单标的·股票/HIP-3；拿不准就不传 asset_type
```

- 🔴 **`limit=50` 必带**：默认每组只回 10 条且按评级从高到低排，先被截掉的正是该避雷的 D / P 档；组汇总也按截断后的行重算，没有任何提示。
- ⛔ 不传 `time_range` 剔旧仓：剔了谁看不出来，组汇总也跟着变。
- 单标的查不到返回 `status:"degraded"` + `no_match`，说明此刻榜上没有，不是调用写错。韩股类代码（SKHX / SKHYNIX）单查会被改写成底层代码而查空，拉全榜再筛。
- 客户端不接受数组入参（报 `-32602`）时退回 `query="<TICKER> positions"`。

## 第二步 · 跑脚本

把返回的 JSON 存成文件（客户端已经自动落盘的直接用那个文件；要自己抄的，可以删掉 `summary`、`history_data_note` 这类散文字段，**数字和时间一个都不能改**），下面的脚本存成 `dd.py`，跑：

```bash
python3 dd.py 返回.json              # 模式①
python3 dd.py 返回.json --who 名字   # 模式②
```

**人数、金额、占比、剔除、能力圈、红旗一律照脚本输出写，不要自己重算，也不要引用服务端的 `net_direction` / `long.count` / `agreement`。**

```python
import json, sys, datetime as D
from collections import defaultdict
# 用法: python3 - 文件.json [更多文件] [--who 名字] [--now 2026-10-08T09:00:00Z] [--limit 50]
a = sys.argv[1:]; opt = {"--who": None, "--now": None, "--limit": "50"}
for k in list(opt):
    if k in a: i = a.index(k); opt[k] = a[i+1]; del a[i:i+2]
T = lambda s: D.datetime.fromisoformat(s.replace("Z", "+00:00"))
now = T(opt["--now"]) if opt["--now"] else D.datetime.now(D.timezone.utc)
usd = lambda v: ("-" if v < 0 else "") + (f"${abs(v)/1e4:,.1f}万" if abs(v) >= 1e4 else f"${abs(v):,.0f}")
days = lambda t: max(0, (now - t).total_seconds() / 86400)
ALIAS = {"^GSPC": "SP500", "GC=F": "XAU", "SI=F": "XAG", "CL=F": "CL", "NG=F": "NG", "SKHX": "000660.KS", "SKHYNIX": "000660.KS"}
def norm(s): s = ALIAS.get(s, s) or ""; return s[4:] if s.startswith("1000") and s[4:].isalpha() else s
seen, G = set(), {}
for f in a:
    d = open(f, encoding="utf-8").read()
    for _ in range(7):   # 客户端落盘时可能包着 [{type,text}] / {"content"|"result":…} 外壳
        if isinstance(d, str):
            try: d = json.loads(d)
            except ValueError: sys.exit(f"读不懂 {f}：不是 JSON，多半是报错文本：{d[:120]}")
        elif isinstance(d, list) and d and isinstance(d[0], dict) and "text" in d[0]: d = d[0]["text"]
        elif isinstance(d, dict) and "results" not in d and ("content" in d or "result" in d): d = d.get("content") or d.get("result")
        else: break
    if not isinstance(d, dict) or "results" not in d: sys.exit(f"读不懂 {f}：没有 results")
    for g in ((d.get("results") or {}).get("trader_position") or {}).get("top_trader") or []:
        q = G.setdefault(g["symbol"], {"roll": g.get("symbol_rollup") or {}, "pos": []})
        for p in g.get("positions") or []:
            pr = p.get("profile") or {}; o = pr.get("overall") or {}; n = o.get("n_trades") or 0
            # 认人：战绩指纹相同才是同一个人；没成交记录的指纹说明不了问题，退回用名字
            who = (n, o.get("net_pnl_usd"), pr.get("summary_refreshed_at")) if n else (p.get("trader"), pr.get("summary_refreshed_at"))
            key = (who, g["symbol"], p.get("direction"), p.get("event_time"), p.get("notional_value_usd"), p.get("leverage"))
            if key in seen: continue
            seen.add(key)
            q["pos"].append({"who": who, "name": p.get("trader") or "?", "sym": g["symbol"], "und": p.get("underlying_symbol") or g["symbol"],
                "dir": p.get("direction"), "act": p.get("action"), "usd": p.get("notional_value_usd"), "lev": p.get("leverage"),
                "t": T(p["event_time"]) if p.get("event_time") else None, "pr": pr})
G = {s: g for s, g in G.items() if g["pos"]}
if not G: sys.exit("没有持仓记录：当前榜上没有，不等于没有仓位")
allp = [p for g in G.values() for p in g["pos"]]
last = max(p["t"] for p in allp if p["t"])
# 闸① 陈旧
weekend = any((now - D.timedelta(days=i)).weekday() >= 5 for i in range(4)); old3 = 0
for g in G.values():
    top = max((p["t"] for p in g["pos"] if p["t"]), default=None)
    for p in g["pos"]:
        if not p["t"]: p["stale"] = "没有事件时间"; continue
        r = []; ag = days(p["t"]); old3 += ag >= 3
        if days(top) >= 3: r.append("整组都旧")
        if (top - p["t"]).total_seconds() >= 2*86400: r.append("比组内最新落后≥2天")
        if ag >= 3 and not weekend: r.append("≥3天未动")
        p["stale"] = "、".join(r); p["hint"] = "≥3天未动但跨周末，没剔" if ag >= 3 and not r else ""
# 闸② 认人
names, tag = defaultdict(set), defaultdict(set)
for p in allp: names[p["who"]].add(p["name"]); tag[p["name"]].add(p["who"])
multi = {n: sorted(w, key=str) for n, w in tag.items() if len(w) > 1}
def label(p):
    n = min(names[p["who"]]); w = multi.get(n); return n + (f"#{w.index(p['who'])+1}" if w and p["who"] in w else "")
for p in allp: p["id"] = label(p)
live = [p for p in allp if not p["stale"]]
print(f"调用时刻 {now:%Y-%m-%d %H:%M}Z 周{'一二三四五六日'[now.weekday()]}｜最后事件 {last:%m-%d %H:%M}Z｜{len(G)} 组 {len(allp)} 仓 {len({p['who'] for p in allp})} 人｜≥3天未动 {old3}/{len(allp)}" + ("（近3天含周末，单凭这一条不剔）" if weekend else ""))
if len(a) and any(len(g["pos"]) >= int(opt["--limit"]) for g in G.values()): print("⚠️ 有组返回条数到了 limit，可能被截断")
for w, ns in names.items():
    if len(ns) > 1: print("已合并显示名：" + " = ".join(sorted(ns)))
for n in multi: print(f"同名不同账户：{n} 拆成 {len(multi[n])} 个")
print("\n[剔除·待核]（只能写「≥N天未观测到变动，可能已平仓」）")
for p in allp:
    if p["stale"]: print(f"  {p['id']} {p['sym']} {p['dir']} {usd(p['usd']) if p['usd'] is not None else '金额缺'} {p['lev']}x · {days(p['t']) if p['t'] else 0:.1f}天 · {p['stale']}")
if all(not p["stale"] for p in allp): print("  无")
if not opt["--who"]:
    print("\n[各组]（剔除后；人数按人算，双向的人两边都不计）")
    for s, g in G.items():
        L = [p for p in g["pos"] if not p["stale"]]; R = g["roll"]
        if not L: print(f"  {s}: 整组待核"); continue
        by = defaultdict(set)
        for p in L: by[p["id"]].add(p["dir"])
        n = lambda d: sum(v == {d} for v in by.values()); both = [k for k, v in by.items() if len(v) > 1]
        v = [p for p in L if p["usd"] is not None]; tot = sum(p["usd"] for p in v); lo = sum(p["usd"] for p in v if p["dir"] == "long")
        t = f"  {s}: {len(by)}人 多{n('long')}:空{n('short')}" + (f" 双向 {'、'.join(both)}" if both else "")
        if not v: t += f"｜平台未提供金额，只报人数和杠杆（{'/'.join(str(p['lev'])+'x' for p in L)}）"
        else:
            b = max(v, key=lambda p: p["usd"]); t += f"｜已标金额 {usd(tot)}，多{lo/tot*100 if tot else 0:.0f}%:空{100-lo/tot*100 if tot else 0:.0f}%" + (f"｜最大单仓 {b['id']} {b['dir']} {usd(b['usd'])} 占{b['usd']/tot*100:.1f}%" if len(v) > 1 and tot else "")
            if len(v) < len(L): t += f"｜另 {len(L)-len(v)} 仓无金额，按金额的方向不可信"
            hd = "平" if n("long") == n("short") else "多" if n("long") > n("short") else "空"; ad = "多" if lo*2 > tot else "空"
            if hd != "平" and hd != ad and len(v) == len(L): t += f"｜⚠️按人数偏{hd}、按金额偏{ad}"
        if len(L) < len(g["pos"]): t += f"｜（服务端没剔旧仓，写的是 {(R.get('long') or {}).get('count')}:{(R.get('short') or {}).get('count')}）"
        print(t)
P = defaultdict(list)
for p in live: P[p["who"]].append(p)
if opt["--who"]:
    ids = {p["who"] for p in allp if opt["--who"].lower() in p["name"].lower()}
    if not ids: sys.exit(f"\n当前榜上没有 {opt['--who']}（不能写成他没有仓位）")
    P = {w: P.get(w, []) for w in ids}
known = lambda L: sum(p["usd"] or 0 for p in L)
grand = known(live)
rank = sorted(P.items(), key=lambda x: -known(x[1]))
print("\n[按人]（榜内可见，敞口是下界）" + (f" 前三人占 {sum(known(L) for _, L in rank[:3])/grand*100:.0f}%" if grand and len(rank) > 3 and not opt["--who"] else ""))
def rec(x):
    n = x.get("n_trades") or 0
    if not n: return "0笔"
    t = f"{n}笔 净{usd(x.get('net_pnl_usd') or 0)}"
    return t + (f" 胜率{x.get('win_rate_pct')}% 盈亏比{'∞' if x.get('pnl_ratio_infinite') else x.get('pnl_ratio')}" if n >= 10 else "（<10笔不给百分比）")
for w, L in rank:
    q = next(p for p in allp if p["who"] == w); pr = q["pr"]; o = pr.get("overall") or {}; m = pr.get("last_30d") or {}; tier = pr.get("tier") or "—"
    miss = sum(p["usd"] is None for p in L); fl = []
    if tier == "D": fl.append("D档·系统性亏损")
    if tier == "C": w = (pr.get("rating_reason") or "").lower(); fl.append("C档" + ("·接近打平" if "breakeven" in w else "·近30天转亏被降档" if "downgraded" in w else ""))
    if tier == "P": fl.append("P档·样本不足或不可验证")
    if tier == "—": fl.append("未评级，不报战绩")
    if tier == "A" and (o.get("n_trades") or 0) < 20: fl.append(f"A档只建立在{o.get('n_trades') or 0}笔上")
    if o.get("pnl_ratio_infinite"): fl.append("零亏损，盈亏比不可验证")
    for k, x in (("累计", o), ("近30天", m)):
        if (x.get("pnl_ratio") or 0) > 100: fl.append(f"{k}盈亏比{x['pnl_ratio']:g}：亏损样本太少，不是强")
    F = {norm(x) for x in pr.get("focus_symbols") or []}; C = {norm(x) for x in pr.get("caution_symbols") or []}; seg = []
    for p in sorted(L, key=lambda p: -(p["usd"] or 0)):
        k = {norm(p["sym"]), norm(p["und"])}; bad = pr.get("status") == "available" and (k & C or p["pr"].get("current_symbol_caution"))
        c = "弱项·名单矛盾" if bad and k & F else "弱项" if bad else "擅长" if k & F else "陌生"
        if bad: fl.append(f"正在做自己的弱项 {p['sym']}")
        if (p["lev"] or 0) >= 10: fl.append(f"{p['sym']} {p['lev']}x" + ("·陌生区+高杠杆" if c == "陌生" else ""))
        seg.append(f"{p['sym']} {p['dir']} {usd(p['usd']) if p['usd'] is not None else '金额缺'} {p['lev']}x {c} {days(p['t']):.1f}天" + (f"（{p['hint']}）" if p["hint"] else ""))
    dd = defaultdict(set)
    for p in L: dd[p["sym"]].add(p["dir"])
    for s, v in dd.items():
        if len(v) > 1:
            z = [p for p in L if p["sym"] == s]
            if all(p["usd"] is not None for p in z): x = sum(p["usd"] * (1 if p["dir"] == "long" else -1) for p in z); fl.append(f"{s} 多空同持，净{'多' if x > 0 else '空'}{usd(abs(x))}")
            else: fl.append(f"{s} 多空同持，净额算不出")
    print(f"  {q['id']}｜{tier}｜{usd(known(L))}" + (f"（下界，另 {miss} 仓无金额）" if miss else "") + ("" if L else "（仓位全部待核）"))
    print(f"    仓位: {'；'.join(seg) or '无'}")
    print("    战绩: 未评级，不报" if tier == "—" else f"    战绩: 累计 {rec(o)}｜近30天 {rec(m)}｜截至 {(pr.get('summary_refreshed_at') or '?')[:10]}｜{pr.get('rating_reason') or ''}")
    if fl: print(f"    红旗: {'；'.join(dict.fromkeys(fl))}")
    if not C: print("    盲区: 他的弱项名单是空的，「做自己弱项」这条永远不会触发")
rf = defaultdict(set)
for p in allp:
    if (not opt["--who"] or p["who"] in P) and p["pr"].get("summary_refreshed_at"): rf[p["pr"]["summary_refreshed_at"][:10]].add(p["id"])
if rf:
    lo = min(rf); print(f"\n[战绩口径] 截至 {lo}" + ("" if len(rf) == 1 else "｜各人不同步：" + "；".join(f"{k} {len(v)}人" + (f"（{'、'.join(sorted(v))}）" if len(v) <= 2 else "") for k, v in sorted(rf.items()))))
```

## 第三步 · 读懂它剔了什么、标了什么

| 闸 | 脚本做了什么 | 为什么、怎么写 |
|---|---|---|
| ① 剔旧仓 | 三条命中任一就剔：≥3 天未动；比组内最新落后 ≥2 天；整组最新一条都 ≥3 天前。近 3 天含周末时，单凭第一条不剔 | 平仓不会回流到榜上，`is_active` 永远是 true（N-59m）：实测全榜最大的 $451 万早已清仓。⛔ 只能写「**≥N 天未观测到变动，可能已平仓**」，不能说他持有、也不能说他已平。3 天 / 2 天是拍的，未回测 |
| ② 认人 | 笔数 + 净利 + 刷新时间都相同 → 同一人（名字不同也合并）；不同 → 两个人（名字相同也拆开） | 不合并，"谁的钱最大"会排错；拆开的要写「**同名两个账户**」，否则读者以为是重复（N-59n / N-59s） |
| ③ 方向 | 按人数数多空，双向的人两边都不计；另给按金额的比例和最大单仓 | 实测 7 人做多、1 人做空，服务端报的净方向是空，因为那 1 仓约等于其余之和（N-59j）。**两个口径都写**，相反时点名是谁压的。单仓占比在这张小榜上普遍 >40%，**命中不算发现**，值得写的是那个人还有没有别的红旗 |
| ④ 战绩 | 红旗：D / C / P / 未评级、A 档 <20 笔、零亏损、盈亏比 >100、做自己的弱项、杠杆 ≥10x | 盈亏比越离谱说明亏损样本越少，不是越强。<10 笔不给百分比。评级会因一笔交易跳档，当次读数而已。`rating_reason` 是系统写的白话解释，跟着数字一起放。`profile_confidence` 可以带一句「系统可信度 x/5」，不计分 |
| ④ 能力圈 | 弱项（在 `caution`）→ 擅长（在 `focus`）→ 都不在是陌生；同时在两个名单里标「名单矛盾」 | ⛔ 陌生只能写「**系统对他在这个标的上没有判断**」，不能写「他不擅长」。该顶出来的是「陌生 + 高杠杆」 |
| ⑤ 时间 | 按各人 `summary_refreshed_at` 给出战绩截至日，日期不同就列出来 | ⛔ 不用 `as_of`：它对所有人都写拉取日，会把两天前的战绩标成今天（N-59p）。不写「当前」。`summary` 散文里的数字比结构化字段旧，只当定性描述 |
| ⑥ 金额缺失 | 金额缺的仓不进合计，标「下界」；整组都缺时只报人数和杠杆 | 服务端会把「没数据」渲染成 `balanced`（N-59q）。⛔ 不能写「多空平衡」「无敞口」，也不能按 $0 把这个人沉到榜尾 |

标的本身没有公开价格（未上市、合成指数，如 CXMT、XYZ100）是另一回事：只在额外调 `metrics` 取价时才看得出（请求了但返回里没有那一行），写「该标的无公开价格源」。

<details><summary>没法跑脚本时</summary>

按上表顺序手做，①② 必须最先做，否则后面全算在幽灵仓和马甲上。明细里注明「手工统计」。
</details>

---

## 输出：尽调卡

🔑 **组织轴是「人」，不是「标的」。** 按标的排会让同一个人重复出现 2–3 次（实测T1出现 3 次、T5 2 次）；按人聚合不仅去重，还**多带出两个原始数据看不到的信息**：跨标的总敞口、以及集中度（实测前三人占全榜名义 **90%**）。

```
💰 实盘尽调卡 · <日期>
战绩截至 <各人 summary_refreshed_at 的最小值>（日快照，各人不同步）｜ 仓位事件驱动，最后事件 <最新 event_time>
⚠️ 剔除·待核 N 条（<谁> $X）：≥N 天未观测到变动，可能已平仓

【一句话】
<1–2 句。过滤之后真正的格局是什么。必须是判断，不是统计。>

━━━ 🔴 三件该知道的事 ━━━
<最多三条，每条 2–3 行。选取标准 = 会改变判断的，不是数据里最大的。
 每条须含：结论 + 支撑数字 + 系统 rating_reason 原文（若有）>

━━━ 谁的钱最大（已过滤，按人跨标的聚合）━━━
| 交易员 | tier | 已标名义 | 分布 | 战绩（截至各人 refresh）| 新鲜度 | 红旗 |
<只列「有红旗」或「主导其组」的；n<10 不给百分比>

🔴 **「已标名义」列必须区分「真的小」与「平台没给」**（N-59q 在按人聚合层的二次放大）：
· 该人**任一仓** `notional_value_usd` 为 null → 金额后必须写 **（下界，另 N 仓无名义）**
· **全部仓位皆 null → 写 `$0（下界）`，且不得按此值排序沉底**——须单独提到杠杆
> 实测 2026-08-03：JS 聚合显示 **$0**，实际持 ETH **25x** + CXMT 10x 两仓；T13 显示 **$0**，实际持 XYZ100 **20x**。
> 裸按金额排序会把这两个人静默排到榜尾，而他们恰是全榜杠杆最高的一档。

🚫 剔除·待核（不计入排名）：<照脚本清单，含剔除依据>
⚠️ <若有>已合并显示名：A = B（profile 指纹一致）

━━━ 各组一览 ━━━
| 组 | 人数 | 集中度 | 读数 |
<一行一组。「读数」只写异常：方向相反 / 双向持仓 / 一致实为一人 / 无价格源>

✅ 无红旗：<一行带过，不展开>

━━━ 口径 ━━━
· 战绩为 <date> 日快照；仓位**事件驱动**（非实时刷新），且**平仓事件不回流**
· 剔旧仓三条任一：≥3 天未动 / 比组内最新落后 ≥2 天 / 整组都 ≥3 天前（阈值未回测）
· 净方向按人数/按名义可能相反，本卡两个口径都给
· 不算收益、不做跟单账本｜<若有>无价格源标的｜<若有>N 仓未标名义（点名是谁）
· <若近 3 天含周末>≥3 天未动 X/Y 仓；单凭这一条不剔，已按"整组都旧 / 比组内落后"判
· 榜单为 5 组窗口（<列出组名>），limit=50<若某组 positions_returned==50：该组可能被截断>
```

### 模式② · 交易员卡（同一次调用，本地过滤）

```
👤 <交易员> · 实盘尽调卡 · <日期>
战绩截至 <各人 summary_refreshed_at 的最小值>（日快照，各人不同步）｜ 仓位事件驱动，最后事件 <最新 event_time>
<若归一过>已合并显示名：A = B（profile 指纹一致）

【一句话】
<≤2 行。先原样引用他身上最唬人的那个数字，再当场拆掉它。见下方写法铁律。>

【战绩】截至 summary_refreshed_at=<该员时间戳>
累计 ｜ <n> 笔 · 胜率 <y>% · 盈亏比 <z> · 净 <±$>
近30天 ｜ <n> 笔（n<10 不给百分比）· 净 <±$>
<可选>系统可信度 <score>/5（只展示，不计分）

【持仓】榜内可见已标名义 $X（**下界**；<若有 null><谁> 未标名义）｜<n> 仓 / <m> 标的（仅限本次拉到的那张榜）

| 标的 | 方向 | 名义 | 杠杆 | 能力圈 |
<能力圈 = ✅擅长 / 🔴弱项 / ⚠️陌生（上游无字段，客户端判）/ 🔴弱项·名单矛盾（同时在 focus 与 caution）>

→ <若有双向>同标的对冲，净<方向> $X（也是该组 `agreement` 返 unknown 的成因）
→ <若陌生区与最高杠杆重合>⚠️ 唯一的陌生区仓位，恰是最高杠杆那一仓

【榜外线索】<若 summary 提到榜上没有的仓位>
<标的 方向 杠杆/金额（照抄散文）>——摘要提及、未核实、可能偏旧；不计入上面的敞口

【🔴 红旗 N 项】
· <每条一句话说清「表面是什么 / 实际是什么」，不复述判据>

⚠️ <若 caution_symbols 为空或 null>盲区：他 `caution_symbols` 为空，
   「正在做自己弱项」这道检查对他**永远不会触发**。无信息，不是无风险。

【口径】
陈旧/归一/计价 三闸<结果>（最旧仓 X 天）｜服务端不支持按人查，本卡由全榜本地过滤
持仓只覆盖本次这张榜（5 组），榜外仓位看不到，敞口为下界
战绩为日快照，非当前｜不算收益、不做账本
```

> ### ✍️ 【一句话】写法铁律
>
> **先原样引用用户最可能被吸引的那个数字，再当场拆掉它。** 不要从系统措辞、评级理由或元数据切入——用户的眼睛本来就落在那几个大数上，从别处起手是绕远路。
>
> | ❌ 从元数据切入 | ✅ 从他看到的数字切入 |
> |---|---|
> | "系统给他 tier A，理由写着「近 30 天仍在盈利」——那是 2 笔交易…" | "**他的「98% 胜率、盈亏比 5510」几乎全来自 30 天以前**——近 30 天只有 2 笔、1 胜 1 负、净赚 6,296 美元。而眼下他压着 380 万以上敞口，四仓全 ≥10x。" |
>
> **三条细则**：
> ① **≤2 行**。超了就是在铺垫，不是在下判断。
> ② **不用形容词**（"辉煌""惊人""恐怖"）——数字自己会说话，加形容词反而稀释。
> ③ **用「而」把过去与现在对撞**：前半句是他的历史战绩，后半句是他此刻的敞口。这个转折本身就是判断。

> ⛔ **模式② 最容易犯的错**：把「陌生区」写成「他不擅长」。上游只给了两个名单，**第三种状态是无信息，不是负面信息**。

> ✂️ **四段可省**（视数据而定，不硬凑）：`已合并显示名`（无别名时省）· `双向对冲`（无对冲时省）· `盲区`（`caution_symbols` 非空时省）· `榜外线索`（summary 未提到榜外仓位时省）。**但【口径】里的三闸结果一行不能省**——用户得知道你查过。

### ✂️ 去噪三原则

| 原则 | 具体 |
|---|---|
| **红旗 × 仓位 才是重要性** | 有红旗但仓位微小的**不占版面**（实测 T7 $6,255 命中"零亏损不可验证"，但不值得列）|
| **只报会改变判断的** | 无红旗且不主导的仓位 → 合并成一行"无红旗：…"，不展开明细 |
| **同一信息只出现一次** | 取消独立的「红旗汇总」段（与内联重复），红旗收进表格一列 |

> 实测对照：同一批数据按标的组织 ≈ 90 行、逐仓列 21 条；按人聚合 + 三原则去噪后 ≈ 45 行、列 6 条，**且多出"前三人占 90%"与"显示名重复"两个原始数据看不到的发现**。

**⛔ 硬要求**：

1. **六道闸必须落在纸面上，且闸①②必须最先跑。** 用户能从这张卡拿到的唯一独家价值，就是知道那三个数字不能怎么读。**口径声明省一条，这支就退化成一个会误导人的裸榜。**
2. **解读优先于陈列。** 判别：**把数字换成别的数，这句话还成立吗？**

| ❌ 复述 | ✅ 解读 |
|---|---|
| "BTC 组净方向偏空" | "**8 个人里 7 个做多,但净方向报的是空**——因为空的那位一个人的仓位约等于另外七个人加起来。而 BTC 正好在他自己的历史弱项名单里" |
| "T1盈亏比 5510" | "**盈亏比 5510 不是强,是他几乎没输过**——55 笔里那唯一一笔亏损小到让分母接近 0。十天前这个数字还是 ∞、评级还是 provisional" |
| "T6胜率 100%" | "**2 笔交易,系统自己标的是 unrated**——846 万的净利来自两笔,这不构成可跟的记录" |

3. **红旗主动顶出**，不能埋在明细里等人自己找。
3b. **通过的闸也要写进产出**（一行即可）。用户无法从沉默里分辨"查了没问题"与"根本没查"——实测T1卡里"陈旧/归一/计价三闸均通过"就是有效信息，不是废话。
4. **不给买卖建议、不给仓位配比、不承诺收益。** 输出是"这单值不值得进一步研究"。
5. **不做跟单账本**——已于 2026-07-30 论证否决（数据形态不支持回测：无逐笔历史、`entry_price` 覆盖率 6%（N-59b）、日频轮询观察覆盖率仅 9–28%）。详见 CHANGELOG 同日条目。

## 额度哨兵

单次 1 额度；另外取价再 +1。跑完读 `meta.quota`。

## 已知边界

| 边界 | 处置 |
|---|---|
| 没有未实现盈亏、没有逐笔历史（N-59b）| 不算收益，只做尽调 |
| 全榜日内会变（N-59d）| "榜上没有" ≠ "已平仓" |
| 每组返回条数等于 limit | 可能被截断，脚本会提示，写进【口径】|
| 上游其余已知问题 | 见 caveats N-59 系列 |
