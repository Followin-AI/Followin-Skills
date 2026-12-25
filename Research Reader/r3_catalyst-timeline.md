---
name: Research Catalyst Timeline (r3 — 研报催化剂时间线)
description: 把卖方研报里点名的催化剂抽出来，按标准化时间键排成一条前瞻时间线。回答"接下来该盯什么、什么时候"。研报独有——公开财报日历给不了产品周期、竞品发布会、融资节点这类事件，上游财报日历也只列财报日（且覆盖不全）。输出按精度分桶，粗粒度的照实标粗。不用于：财报日期是哪天（→ Base 02）、经济数据日历（→ Base 06）。
trigger: 催化剂、接下来看什么、有什么事件、前瞻日历、时间线、什么时候有变化、盯什么节点、catalyst、catalyst timeline
not_trigger: 财报日期是哪天（→ Base 02 / 关注池核实）、研报讲了什么（→ Community c3）、跨源印证（→ r1）、口径审计（→ r2）、经济数据日历（→ Base 06）
mcp: mcp__followin__metrics
args: ticker(必填，可多个，每个 1–4 额度), horizon(可选，默认 180d)
---

# /r3-catalyst-timeline $ARGUMENTS

**卖方研报里点名的催化剂，公开日历给不了。**

> **版本**：v1.1 ｜ 最近实跑 2026-10-05 ｜ 历次变更见 [`CHANGELOG.md`](../CHANGELOG.md)
>
> ⚠️ **"20 条"不是全量**：2026-10-05 实测每篇报告的 `detail.catalysts` **只返回前 2 条**（10 篇 × 2 = 20），真实条数在 `detail_sections.catalysts`（实测单篇 3–16 条）。本文所有基准统计都是这个截断样本上的。
>
> 📌 **这支 Skill 补的是一个真实的洞**：上游财报日历（`metrics(query="earnings calendar", asset_type="tradfi", date_from, date_to)`，不传 `country`——带了会让区间前几天整天丢失，还会漏掉 ACN 这类外国注册的美股，N-22 / N-133）能返回美股代码，但它**只有财报日**，而且覆盖不全：不传 country 时混有 `.KS/.T/.L` 外国代码、只留 `^[A-Z]{1,5}$` 也筛不干净（会放过 AACTF 这类 OTC 股），一页只盖住窗口最早的一两天（2026-10-12 复核：两种写法都漏掉了 10-13 的 JPM、GS）——产品量产、竞品发布会、融资付款这类节点它一个都没有。
> 研报催化剂是另一条独立的前瞻腿，且覆盖**产品周期 / 竞品发布会 / 融资节点 / 客户导入**这些日历根本没有的类别。

## 参数

| 参数 | 必填 | 默认 | 说明 |
|------|------|------|------|
| ticker | ✅ | — | 一个或多个美股代码（双重上市的用本地代码，N-143），**每个 1–4 额度**（首页有带催化剂的专题报告就是 1）。多个时每批 ≤4 路并发（SSE 红线 2）|
| horizon | 否 | 180d | 前瞻窗口。超出窗口的进"远期"折叠区，不丢弃 |

## ⚠️ 先说清楚这条时间线是什么

**它是"卖方认为什么重要"，不是客观日程。** 催化剂全部来自研报正文，带着卖方的选择偏好——他们看多某标的，就会把利好节点列得更细。**这不是缺陷，是口径**，但必须写进输出。

**而且它粗。** 能定到某一天的只是一部分，占比逐标的剧烈波动：2026-10-05 按第 2 节规则归一，MU 日级 4/20 ≈ 20%，AVGO 0/20。所以**按精度分桶输出，粗的照实标粗**，不要整体渲染成日历，也别拿任何一次的占比当基准。

## 意图路由

| 用户说的 | 走哪 |
|---------|------|
| 接下来盯什么、有什么催化剂 | ✅ 本 Skill |
| XX 什么时候发财报 | ❌ 走 `metrics(keywords=["<T>"], query="next earnings date", asset_type="tradfi")` 的 `next_earnings_estimate.date` 逐个核实；市场级财报日历可作补漏腿，但恒为 partial，不能当全市场清单（N-114）|
| 研报讲了什么 | ❌ 转 `Community Skill/c3_research-hot` |
| 这个目标价能信吗 | ❌ 转 [`r1_cross-source-readout`](./r1_cross-source-readout.md) |

---

## 执行流水线（每标的 1–4 额度）

### 步骤 1 · 拉报告

```
metrics(keywords=["<TICKER>"], query="research reports", verbosity="detail", asset_type="tradfi")
```

> 🔴 **取数前先认块（N-86，2026-08-12 实测）**：解析层会静默扩展出额外候选 ticker，**每个候选都是一个平级结果块，顺序不保证主匹配在前**（08-12 实测 `ASML.AS` 的 `[0]` 是空块，10-12 又变成 `[0]` 有数据，顺序不固定）。
> ① ⛔ **禁止用 `research_reports[0]` 取数**　② 逐块比对 `query_ticker` == 本次标的，**只认相等的块**　③ ⛔ **禁止用 `meta.total` 判条数**（它数的是块）

同 r1 步骤 1 的规则：query 必带研报意图词（红线 12）／单页最多 10 张卡，没翻到尽头（`has_more:true`）时篇数和条数都是下界（N-38）／见到 `default_fanout_fallback` 先看返回里有没有 `research_reports`：有就照常用、不重试，没有就改 query 再查（N-21）。

> ✅ **与 r1/r2 同源**：本轮已跑过 r1 或 r2 的话，**直接复用返回，0 额度**。
>
> ⚠️ **`verbosity="detail"` 是必须的**——`catalysts` 在 `detail` 块里，标准 verbosity 拿不到。
>
> ⚠️ **返回体约 100K 字符（2026-10-05 实测 MU 101K / AVGO 94K），超出工具输出上限会被写进本地文件。** 一律用脚本只抽 `report_date / institution / report_title / subject_name / detail.catalysts / detail_sections / detail.affected_names` 再进上下文，不要整份读入。

**催化剂在**：`subject_reports[].detail.catalysts[]` 与 `mention_reports[].detail.catalysts[]`，两个桶都要扫。

> 🔴 **每篇只返回前 2 条催化剂**（2026-10-05 实测，生产端与 followdao-test 一致；`limit` 调到 1/2/10、query 写成 "research report catalysts" 都解不开，且该字段**没有 `truncated` 标记**）。真实条数看 `detail_sections.catalysts`——实测 MU 首页可见 20 条 / 报告内共 81 条，AVGO 20 / 57。同一响应里 `key_points`(3) / `risks`(2) / `data_points`(3) / `caveats`(1) 也被同样截断。
> 产出必须写"可见 X 条 / 报告内共 Y 条"，**任何"近期没有节点"的结论都要加上"在可见样本内"**。X / Y 一律在 **N-3 报告去重（机构+标题+日期）之后**计——同一份报告双 `event_id` 会把两个数都抬高（2026-10-05 实测 NVDA 去重前 20 / 54、去重后 18 / 49）；系列版本（v2 / v3）不在这里扣，因为各版本露出的条目不同（见步骤 4）。

> ⚠️ **时效闸**：卡片流 subject 与 mention 混排、按 `report_date` 倒序（N-142），首页是最新的卡片，但不一定有 subject——「最新 subject 距今」取本批 `subject_reports` 的最大 `report_date`，本批没有 subject 就写「翻到 <本批最早报告日> 仍无专题报告」（已到尽头写「可见范围内无专题报告」），⛔ 不要写成「没有机构写过这只票」。
> 📄 **翻页口径**：本页有**带催化剂的 subject**（`detail.catalysts` 非空）就停，首页就有的话是 1 额度。本页没有且 `has_more:true` 时，带 `cursor=<next_cursor>`、其余参数不变继续翻，翻到第一张带催化剂的 subject 出现的那页、尽头或**满 4 页**为止，每页 1 额度。
> · **为什么要翻**：被大量提及的票首页常常全是 mention，只看首页「本标的」主时间线会很薄。
> · **为什么要看催化剂**：专题报告可能一条催化剂都不带（2026-12-23 实测 8 篇 subject 有 3 篇是 0 条：高盛 MU、德银 ORCL、摩根大通 AMD）。
> · **满 4 页仍没有就停**，按已翻到的内容出，写明翻到哪一天。离上次财报越久，subject 排得越靠后（AMD 首张 subject：2026-10-15 在第 4 页，12-23 在第 5 页），加一两页解决不了；用户点名要更全时再往下翻。
> 研报库本身也会停更，返回里没有新鲜度提示（N-164①）。
> 最新 subject 距今 **>21 天**时，【领读】第一句写"本时间线基于 <日期> 前的报告"；来源行写明本批报告日期跨度与本批最新报告日（取本批最大 `report_date`，不等于整库最新入库日）。⛔ 不要把一批财报前的报告排出来的"前瞻"当成当下的前瞻。

单条结构（实测）：
```json
{
  "event": "AMD AI 2026 Day may deliver the industry's first major public technical response…",
  "security": "AMD",
  "time": "Thursday",
  "time_std": {"anchor": "2026-07-23", "sort": "2026-07-23", "type": "date"},
  "type": "competitor event"
}
```

### 步骤 2 · 归一时间键（纯客户端，这一步是本 Skill 的全部技术含量）


**`sort` 的形态有 13 种 + `9999` 哨兵**（60 条全量 + 2026-10-05 实测补充，形态按数字位置抽象）：

| 原始 `sort` 形态 | 样本数 | 实例 | 归一成 | 精度 |
|---|---|---|---|---|
| `YYYY-MM-DD` | 22 | `"2026-07-23"` | 同值 | 日 |
| `YYYY-MM` | 11 | `"2026-10"` | 同值 | 月 |
| `YYYY` | 9 | `"2028"` | 同值 | 年 |
| **`YYYY-MM-DDThh:mm:ss±hh:mm`** | **4** | `"2026-07-23T17:00:00-04:00"` | 截到 `YYYY-MM-DD` | **日**（时刻可留作展示）|
| **`YYYY-QN`** | **4** | `"2026-Q3"` | 同值 | **季** |
| `YYYY-HN` | 3 | `"2026-H2"` | 同值 | 半年 |
| **`YYYY-MM-DD+`** | **2** | `"2026-07-27+"` | 剥 `+`，标"起始于" | **日（开区间）** |
| **`YYYY-MM-DD-<语义后缀>`** | **2** | `"2026-07-23-upcoming-earnings-call"` | 截到 `YYYY-MM-DD` | **日** |
| **`YYYY-FQN`** | **2** | `"2026-FQ3"` | 同值 | **财季**（⚠️ 与自然季不同，标注口径）|
| `YYYYHN`（无连字符）| 1 | `"2026H2"` | → `YYYY-HN` | 半年 |
| **`YYYY-MM-DD/YYYY-MM-DD`**（2026-10-05 实测）| 1 | `"2026-08-07/2027-08-07"`（Citi "in the next four quarters"）| 拆成起止 | **区间** |
| **`YYYY-FY`**（2026-10-05 实测）| 1 | `"2027-FY"`（MS "FY27"）| → `YYYY` | **年（标"财年"）** |
| **`YYYY-FYyy-QN`**（2026-10-05 实测）| 1 | `"2026-FY27-Q2"`（HSBC NVDA "2QFY27 and 3QFY27e"）| → `FYyy-QN` | **财季**（anchor 若是 `A to B` 则为财季区间）|
| **`"9999"`** | — | 哨兵 | → **待锚定桶** | ⛔ **不是 9999 年** |

> ⚠️ **`"9999"` 与四位年份形态完全一样**（`YYYY`），只能按**值**判，不能按形态判。先查 `sort == "9999"` 再做形态匹配。
> 另有 `CY` 前缀变体（`"CY2028"`）需先剥。

**`time_std.type` 实测 22 种取值**，且**同义异写严重**：
`relative`(9) `year`(8) `quarter`(6) `month`(4) `datetime`(4) `date`(3) `event_relative`(3) `null`(2) `range`(2) `relative_period`(2) `rolling_window`(2) `deadline`(2) `recurring`(2) `relative_event`(2) `fiscal_quarter`(2) `half-year`(1) `half_year_range`(1) `relative_year`(1) `date_range`(1) `quarter_range`(1) `half_year`(1) `period`(1)
**2026-10-05 起又见到 12 种**：`relative_window` `quarter_end` `fiscal_year`（MU/AVGO 实跑）· `relative_range` `half` `month_range` `reporting_period`（r4 查 TSM 实跑）· `fiscal_period`（NVDA 首页）· `approximate_date` `deadline_month` `earnings_event` `conditional`（NVDA 30d / MU 第 2 页）· 2026-10-08 r4 查 AVGO 又见 `year_range` `approximate`；10-08 r4 查 NVDA 又见 `calendar_year` `open_ended` `after`，anchor 出现 `2026-12/2027-early`、`2026-Q4/2027` 这类写法；`sort` 为 `9999` 的条目可能没有 `type` 键，也可能带（如 `relative` / `earnings_event` / `conditional`），一律先按 `sort` 值判；2026-12-23 实跑 MU / AMD / ORCL 又见 `early_year` `ongoing` `quarter_onward` `multiple_periods` `relative period`；2026-10-12 caveats 复核又见 `date_window` `year_end` `by_date` `week` `as_of`（N-41 维护全量已见值清单）。取值集合**仍在增长**，见下方自检②。

**⚠️ 五组同义异写必须先合并**：`relative_period` / `relative period`（带空格，2026-12-23 见）｜ `half-year` / `half_year` / `half_year_range` / `half` ｜ `event_relative` / `relative_event` ｜ `quarter` / `quarter_range`（`fiscal_quarter` / `fiscal_period` 单走财季，不并进自然季）｜ `deadline` / `deadline_month`

**`time_std.anchor` 也要读**（2026-10-05 实测）：`anchor` 常比 `sort` 更诚实——`sort="2026-10-01"` 时 anchor 是 `"2026-Q4"`；`sort="2026-10"` 时 anchor 是 `"FY2026-Q4"`；`sort="2026"` 时 anchor 是 `"2026-01-01/2030-12-31"`。**anchor 含 `Q` / `H` / `FY` / `/` / ` to ` 时，按 anchor 定精度，不按 sort。**（2026-10-05 实测 anchor 还会是 `"FY2027-Q2 to FY2027-Q3"`——` to ` 与 `/` 同义，都按区间拆）

**归一规则（按序执行）**：

1. `sort == "9999"` 或 `time_std` 缺失 → **待锚定桶**，单列，不进时间线。
   **例外：财报类**（看 `catalysts[].type` 或 `event`，自由文本，如 "earnings"、"guidance"；不是 `time_std.type`）——这类常能从报告上下文锚定，且可能已经发生（实测 UBS 09-23《MU FQ4:26 (Aug) Preview》的 "this call" 就是 9-30 那次财报；GS 08-18 AVGO 的 "heading into the print" 在 Bernstein 09-03《FQ326 recap》之前就已发生）。处置：标"报告日 <report_date> 之后的首次财报"；报告标题含 `Preview` / `FQn`，或本轮已跑 r1 拿到 `next_earnings_estimate`（**复用，不额外调用**）时，据此判断是否已发生，**已发生的移进【已过期】**。
   **锚定来源按序**：① 本轮 r1 的 `next_earnings_estimate`；② **同批**里同标的、同财季、`catalysts[].type` 为财报类的日级条目（2026-10-05 实测 UBS 09-23 MU Preview 的 "this call" 是 9999，同批 HSBC 给了 `01 Oct`——用它锚定，并把它的日期当作这条的**去重时间键**，两家合并计数）；③ 都没有时标"**可能已发生**（报告日 + ≤45 天）"，留在待锚定桶并注明，不进前瞻时间线。⛔ 只凭标题含 Preview 判不了是否已发生。
   
   1b. ⛔ **相对时间的 sort 是报告日，不是事件日**（2026-10-05 实测）：`type` 属于 `relative*` 族（`relative` / `relative_window` / `relative_period`（含带空格写法）/ `relative_range` / `rolling_window`；`event_relative` / `relative_event` 先走 1c）**且** `sort[:10] == report_date` 时，sort 只是起算点。
   实测：Bernstein 09-24 Sumco "within the next 3 months" → `sort="2026-09-24"`；GS 09-24 "in coming quarters" → `"2026-09-24"`；Bernstein 09-24 "now" → `"2026-09-24"`；r4 实跑巴克莱 "in the coming month" → `"2026-09-28"`、高盛 "next several quarters" → `"2026-08-24"`——**全部等于各自的 `report_date`**。字面执行会渲染成日级，且因为报告日早于今天，**被误塞进【已过期】**。
   处置：能从 `time` 原文换算出区间的（"next 3 months" → 报告日起 +3 个月）进**区间桶**；换算不了的按 `time` 原文展示、精度标"**模糊**"。⛔ **不许进日级，也不许进已过期**。
   **例外：`time` 原文能定到具体某一天的**（只限 "yesterday" / "today" / "tomorrow" 这类词）→ 以 `report_date` 为基准换算成那一天，按日级处理，可以进已过期（N-41："yesterday" 的 `sort` = 报告日 −1，是真实日期）。"now" / "currently" / "recently" 不算。
   即使 sort ≠ 报告日，`relative*` 的 sort 也只当排序参考：能对上 `anchor` 的 `Q`/`H`/年 的按那一级；`time` 原文能换算出区间的（"in the next 2 years" → 报告日起 +2 年）同样进**区间桶**（2026-10-05 实测这类 sort 会填成终点年 `"2028"` 或终点月 `"2027-09"`，anchor 是报告日）；两样都不行的才标"模糊"。

   1c. **事件锚定型相对时间**（`event_relative` / `relative_event`，2026-10-05 实测）：`anchor` 形如 `YYYY-MM-DD <事件名>`（实测 Citi / GS 08-26 NVDA "on the conference call" → anchor `"2026-08-26 conference call"`）时，事件日**就是** anchor 里的日期——按日级处理，**可以进已过期**（那次电话会确实已经开过了）。anchor 不含日期的，才按 1b 处理。
   ⚠️ 1b 的"不进已过期"只防"报告日被误当事件日"；把 1c 这类也拦下来，会让已发生的电话会以"模糊"身份挂在前瞻时间线里。
   1d. **自某日起、没有结束日的**（看 `time` 原文，不看 `type`）：`time` 写 "since X" 或 "X onward(s)"，且 `time` / `event` 都没写结束日、也没说已经做完 → X 是起点，不是事件日。
   实测：摩根大通 12-18 MU 回购 "since 12/9" → `sort="2026-12-09"`、`type="date"`，照日级处理会当成已过期，其实回购还在执行；美银 12-14 NVDA "December 2026 onward" → `type="month"`，到 1 月也会被判成已过期。
   处置：起点不晚于今天 → 精度标"**模糊**"，写"**已在进行**"（同 `ongoing`），不进日级、不判已过期；起点还没到 → 按原精度放，标"**起始于**"。`quarter_onward` 不走这条，按规则 6 的表处理。写了结束日的（"since X through Y"）按区间处理。
   ⛔ 只认 since / onward。"from X" / "starting X" / "beginning X" 多半说的是某件事在 X 开始（花旗 12-02 "from 1Q27" 是首批出货时间），那个起点就是要等的节点，照旧按 X 判；普通的过去日期（"December 10"）也照旧进已过期。
2. 剥前缀 `CY`；剥尾部 `+`（标"起始于"）；剥尾部语义后缀（`-upcoming-earnings-call` 等，正则 `-[a-z-]{4,}$`）
3. ISO datetime → 截到 `YYYY-MM-DD`，原时刻可留作展示（实测 4 条都是财报电话会的准确开始时间，是**本数据里最精确的一类**）
4. 统一写法：`2026H2` → `2026-H2`；`2027-FY` → `2027`（标财年）；`2026-FY27-Q2` → `FY27-Q2`（财季）；`A/B` 或 `A to B` 区间拆成起止
5. 按 `sort` 形态定基础精度：日 / 月 / 季 / 半年 / 年 / 区间；`anchor` 含 `Q`/`H`/`FY`/`/` 时以 anchor 为准
6. ⛔ **按 `type` 语义向下降级——这一步是本 Skill 最容易出错的地方**：
   `type` 表达的时间颗粒度**粗于** `sort` 的字面粒度时，**以 type 为准**。
   | `type` | 强制精度 | 实测反例（不降级就会出错）|
   |---|---|---|
   | `year` / `relative_year` | 年 | `sort="2028-01-01"` → 渲染成"2028 年 1 月 1 日"，实为"2028 年某时" |
   | `fiscal_year` | 年（标"**财年**"）| 2026-10-05 实测 AVGO "FY27" → `sort="2027-10"` → 渲染成"2027 年 10 月"，实为 FY27 全年 |
   | `quarter` / `quarter_range` | 季 | **INTC 实测**：`sort="2026-09-30" type="quarter"` 与 `sort="2026-10-01" type="quarter"` → 渲染成"9 月 30 日""10 月 1 日"，实为"Q3 末 / Q4 内某时"。季号优先取 `anchor`（如 `"2026-Q4"`），anchor 不含 Q 时按月份换算。⚠️ **财报 / 业绩类**（event 写 "3Q26 results"、"September-quarter earnings" 等）的季级时间是**指标所属期间**，结果要到季末后 1–2 个月才公布：判已过期时按"季末 + 45 天"比，不按季末比（2026-10-08 r4 实测 Advantest、三星 3Q26E、富世达 3Q26 照字面会被误判成已过期）|
   | `fiscal_quarter` | **财季**（⛔ 不换算成自然季）| 2026-10-05 实测 AVGO "FQ426" → `sort="2026-10"`、anchor `"FY2026-Q4"`；写成"2026-Q4"就把财季当成了自然季（与上方形态表"财季≠自然季"的要求冲突）。anchor 也可能是季末日期（NVDA "FQ3" → anchor `"2026-10-31"`、不含 FY），财季号取 `time` 原文 + 公司财年推定。⚠️ **事件类型是财报 / 指引 / 营收兑现时，财季是指标所属期间、不是事件发生时间**（NVDA "Oct-quarter revenue reaches $108B"、JPM "guides F3Q27 revenue" 实为 08-26 电话会上给的指引）——展示成"FYxx-Qn 业绩（于该季财报日揭晓，日期未核）"，不要写成"10 月发生" |
   | `fiscal_period` | **财季**（anchor 为 `A to B` 时为**财季区间**）| 2026-10-05 实测 HSBC NVDA "2QFY27 and 3QFY27e" → `sort="2026-FY27-Q2"`、anchor `"FY2027-Q2 to FY2027-Q3"` |
   | `half-year` / `half_year` / `half_year_range` / `half` | 半年 | `sort="2026-07-01"` → 实为"2026 下半年" |
   | `month` / `month_range` / `reporting_period` | 月 | `sort="2026-10-01"` → 实为"10 月某时" |
   | `deadline` / `deadline_month` | 月（标"**截止**"）| 2026-10-05 实测 UBS "By November 2026" → `sort="2026-11-30"`，另一篇写同一件事给的是 `"2026-11"`；渲染成"11 月 30 日"是假精度，也会让两篇对不上 |
   | `date_range` / `range` / `year_range` | **区间**（取 `anchor` 的 `A/B` 或 `time` 原文）| 2026-10-05 实测 JPM "2026-2030" → `sort="2026"`，字面渲染成"2026 年"且落进窗口内；GS "late 2026" → `sort="2026-10"`，渲染成"10 月" |
   | `calendar_year` | 年 | 2026-10-08 r4 查 NVDA 实测，同 `year` |
   | `open_ended` / `after` | **模糊**（`after` 有 anchor 日期时写"<日期> 之后"，按区间起点处理）| 2026-10-08 r4 查 NVDA 实测；没有终点，不进日级、不判已过期 |
   | `year_end` / `by_date` / `date_window` | 月（标"**截止**"，同 `deadline`）| 2026-10-12 实测："before mid-October" → `sort="2026-10"`；`year_end` / `by_date` 的 sort 是 12-31，是截止点不是事件日 |
   | `week` | **区间**（该周）| 2026-10-12 实测 |
   | `period` | **区间**（同 `date_range`）| 07-29 已见，原表漏收（初步处置，遇到实例再核对）|
   | `recurring` | **模糊**（周期性事件，不进日级、不判已过期）| 07-29 已见，原表漏收（初步处置，遇到实例再核对）|
   | `early_year` | 年（标"**年初**"；与 horizon 比时用 `sort` 的起点，不用年中点）| 2026-12-23 实测伯恩斯坦、高盛 MU "early CY27" → `sort="2027-01"`、anchor `"2027"`；按年中点判会被误推进远期 |
   | `quarter_onward` | 季（标"**起始于**"，不判已过期）| 2026-12-23 实测花旗 "4Q26 onward" → `sort="2026-10-01"`、anchor `"2026-Q4"`；没有终点 |
   | `multiple_periods` | **区间**（起止取 `time` 原文的首尾两段）| 2026-12-23 实测伯恩斯坦 "H2’26 and Q1’27" → `sort` 和 `anchor` 都只给首段起点 `"2026-07-01"`，照抄会渲染成日级并误判已过期 |
   | `ongoing` | **模糊**（标"**已在进行**"，不进日级、不判已过期）| 2026-12-23 实测摩根士丹利 NVDA "ramping now" → `sort` 就是报告日；美银 "Ongoing as of December 2026" → `sort="2026-12"` |
   | `as_of` | 同 `9999` 处理（规则 1）| 2026-10-12 实测：sort 就是报告日，表示「截至报告时」，不是事件 |
   | `relative*` 族 | 区间 / **模糊** | 见规则 1b |
   | `event_relative` / `relative_event` | 日（anchor 带日期时）／ 同 1b | 见规则 1c |
   | `quarter_end` | 日（标"**季末**"，不降级）| 2026-10-05 实测 Bernstein "from the end of 3Q26" → `sort="2026-09-30"`，季末日本身就是事件日 |
   | `approximate_date` / `approximate` | 日（标"**约**"；`sort` 只到月或年时按其精度）| 2026-10-05 实测 UBS "approximate catalyst date" → `sort="2026-10-22"`，报告自己说日期是估的 |
   | `earnings_event` / `conditional` | 同 `9999` 处理（规则 1）| 2026-10-05 实测 JPM "at 4Q26 results" → `sort="9999"`、anchor `"2026-Q4 results"`；Bernstein "in case GW growth in Europe inflects" → `sort="9999"`。`earnings_event` 走规则 1 的财报例外 |
   > ⚠️ 这张表必须全跑，不能只防 `type=year`：`quarter` / `fiscal_year` / `deadline` / `date_range` / `range` / `relative*` 都实测出过假日级。遇到表外的 type 先查自检②。
7. 排序：同精度按日期，跨精度**粗的排在该区间末尾**（`2026-07` 排在 `2026-07-31` 位置）；区间按终点排；"模糊"不上时间轴，单列在本桶末尾，按 `time` 原文展示
8. 与 `horizon` 比：超出的进"远期"折叠区；早于今天的进"已过期"区（1d 与降级表里写明"不判已过期"的除外；**不丢弃**——过期催化剂说明报告在等的事已经发生了，值得回看兑现没有）。**所有粗于日级的精度（月 / 季 / 财季 / 半年 / 年 / 区间）一律当区间判**：终点早于今天 → 已过期；起点晚于 horizon 末 → 远期；**部分落在窗口内的，按区间中点判**——中点在窗口内算窗口内，否则进远期（例：horizon 末 2027-04-03 时，`2027` 年中点 2027-07-01 → 远期；`2027-Q2` 中点 05-15 → 远期；`2026-08-07 ~ 2027-08-07` 中点 2027-02-06 → 窗口内）。用中点而不看"有没有重叠"，是因为后者会把整年级的远期押注挤进近期时间线

**自检三计数**（归一后、出图前）：
① **待锚定率**：`待锚定 / 总数`。实测三标的合计 ≈3%，2026-10-05 MU 5% / AVGO 10%。
② **未收录数**：按**条目**计（同一条 sort 形态与 type 都在表外只算 1 条），范围是全部可见催化剂（含关联 / 同框）——形态表匹配不上 `sort`，或降级表与上方 type 清单都没有 `type`。
③ **可疑日级数**：日级里 `type ∉ {date, datetime, quarter_end, approximate_date, approximate}` 的（1c 锚定的 `event_relative` / `relative_event` 除外），或 `type` 属 1b 的 `relative*` 族且 `sort[:10] == report_date` 的（1b 例外里已换算成具体某天的，两种情形都不算可疑）。
   ⚠️ 不要拿"`sort[:10] == report_date`"单独判可疑：2026-10-05 实测 Citi 08-26 NVDA《Jul-Q Results Quick Take》的 `datetime` `"2026-08-26T17:00:00-04:00"` 就是当天电话会的准确时间——财报当天写的快评天然撞上这条。
**① >15%，或 ②、③ 任一 >0 → 先补规则再出图**，不要静默丢进待锚定桶或日级桶。
**运行时（执行者不能改本文件）触发时**：表外条目按 `time` 原文标"模糊"照常出图，在【口径声明】里逐条列出表外的 `type` / `sort` 原值与所在报告，交给维护者补表；⛔ 不要卡住不出图，也不要自创精度。
> ⚠️ 只看①是不够的：2026-10-05 实测 MU / AVGO 的待锚定率都过了，但 MU 8 条"日级"里 4 条、AVGO 3 条"日级"全部是假精度——③ 才拦得住。

### 步骤 3 · 分流：本标的 vs 跨标的

⚠️ **`catalysts[].security` 可以不等于查询 ticker**（N-41）——这是**顺带白拿的收获，不是噪音**。

实测查 NVDA 拿到：竞品 **AMD** 的 AI Day（BofA 报告里）、Nomura 亚洲晨报里 **Naver(035420.KS)** 的融资节点与英伟达出资时点。

⚠️ **但并非所有 `security != ticker` 都是收获**（2026-10-05 实测）：查 MU 拿到的联发科 TPU v8/v9 节点来自 UBS《Asia Semiconductors: Sector Keys》，与 MU 毫无关系；`security` 还可能是 **null**（实测 MU 3 条、AVGO 2 条，如 HSBC 写的美国非农、GS 写的云厂商资本开支），或者是板块名 / 逗号多值（N-67）。

**分四桶输出**：

| 桶 | 内容 | 用途 |
|---|---|---|
| 🎯 本标的 | `security` 属于本标的的任一代码（多地上市、同类股合并，归并法见 r4 步骤 1.5）| 主时间线 |
| 🔗 关联标的 | `security` 不属于本标的，且满足**客观判据**之一：① 该 security 出现在**本标的专题报告**的 `detail.affected_names` 里；② mention 报告**顶层** `mention_context.context_snippet`（本标的在该报告里的那段话）点名了它 | **顺带收获**，标明"来自 X 的报告，讲的是 Y"；同样按第 8 条分**窗口内 / 远期 / 已过期** |
| 🧺 同框 | **兜底桶**：`security` 不属于本标的，且不满足上面关联判据的**全部**条目。其中 `security` 为 null / 板块名，或所在报告 `subject_name` **或 `report_title`** 命中 N-67 汇编词（sector keys / strategy / morning news / tracker / views / portfolio）的，是最典型的一类 | **只计数不展开**，写"另有 N 条同框催化剂与本标的无直接关系"——⛔ 不进关联桶冒充产业链 |
| ❓ 待锚定 | `sort == "9999"` 或缺失（财报类先走规则 1 的例外）| 单列，只给事件描述不给时间 |

> `security` 清洗沿用 N-67：含 `,` → 拆分后逐个分桶；含空格且无 `.` 后缀 → 板块名，进同框。
>
> ⚠️ **判据②不要看 `detail.affected_names`**（2026-10-05 实测）：它只露出前 5 项，查 MU 的 6 篇 mention 报告里只有 1 篇的可见项里有 MU；本标的那段话稳定在报告顶层 `mention_context`。
> ⚠️ **汇编词要连标题一起匹配**（2026-10-05 实测）：UBS《Asia Semiconductors: **Sector Keys** — Sep 2026》的 `subject_name` 是 `"Asia Semiconductors"`、《APAC Tech **Strategy**: Sector Keys … v3》的是 `"APAC technology sector and global AI supply chain"`——只看 `subject_name` 都漏。
> ⚠️ **四桶必须分完**：实测 Bernstein《Japan Semis: Silicon wafers》里 Sumco（`3436.T`）两条——security 是具体代码、报告也不是汇编，旧判据下既不进关联也不进同框，掉在桶外。现在同框是兜底桶，分流顺序：先把 `sort == "9999"` / 缺失的分进 ❓（财报类先走规则 1 例外），其余再按 security 分三桶；分流后核对 `🎯 + 🔗 + 🧺 + ❓ = 可见总数`。

### 步骤 4 · 去重

同一催化剂常被多家机构重复点名（这本身是信念读数）。

- **按（归一到两条中较粗的那一级精度后的时间键, `security`）分组**，组内由 LLM 按 `event` 语义判断是否同一节点；事件描述取最详细的一条
  - ⛔ `catalyst.type` 是自由文本（"pricing" / "earnings" / "guidance"…），**不作为分组键**——2026-10-05 实测"FY27 AI 营收约 1000–1200 亿美元 / 约 10GW"被 Bernstein 09-03、GS 08-18、MS 07-14 三家点名，但三条的时间键（`2027-10` / `2027` / `2027-FY`）和 type 各不相同，按旧键一条都合不上，**最该标的公共押注被漏掉**
  - "较粗的那一级"：`2026-11` 与 `2026-11-30` 都按月比；`2027` 与 `2027-Q2` 按年比后再由语义判断
  - **两条互不包含时**（财季 vs 自然季 / 月，如 NVDA FY27-Q3 = 8–10 月 对 自然季 `2026-Q3` 与月 `2026-10`），升到能同时覆盖两者的**最小一级**（通常是年）再做语义判断（2026-10-05 实测 NVDA "Rubin 放量"被 GS / MS 写成 `2026-Q3`、BofA / Bernstein 写成 FQ3、MS 另一篇写成 `2026-10`）
  - **合并后按各条原精度分别落桶，只共享"被几家点名"计数**——同一节点可能一半已过期、一半在窗口内（上例 `2026-Q3` 已过期、FQ3 在窗口内），⛔ 不要为了合并把整组挪进同一个桶
  - 规则 1 例外锚定过的财报类 9999 条目，用锚定它的那条日级条目的日期当时间键
- **保留"被几家点名"计数，按机构去重，不按篇数**——3 家独立点名同一节点，比 1 家点名有信息量；同一家写了两篇只算 1 家
- ⚠️ 先做 N-3 报告去重（机构+标题+日期），否则同一份报告双 `event_id` 会让催化剂被数两遍
- ⚠️ 再做**系列版本去重**（2026-10-05 实测）：同机构、标题只差版本号（`v2` / `v3` / `Update`）的系列报告视为同一份——**报告计数取最新一篇，催化剂取各版本可见条目的并集再按上面的键去重**，点名计数仍算 1 家。实测 UBS《APAC Tech Strategy: Sector Keys September 2026 v2》(09-22) 与 `v3`(09-23) 的 SK 海力士回购节点重复出现，N-3（标题不同）和 N-62（日期不同）都去不掉；但 v2 可见的 TSMC CoWoS 满载节点在 v3 的前 2 条里看不到——只留最新一篇会把它丢掉

---

## 输出：催化剂时间线

```
🗓 <TICKER> 研报催化剂时间线 · <日期> · 前瞻 <horizon>
来源：可见 N 篇研报（N-3 去重后；单页 10 篇，<已到尽头 ／ 仅取首页 ／ 翻到第 P 页 ／ 复用 r1 或 r2 返回、只覆盖到 <日期>>；报告日 <最早>~<最新>）｜可见 M 条催化剂（各报告 `detail_sections.catalysts` 合计 Y 条，每篇只露出前 2 条；M / Y 均按 N-3 去重后计）
<翻满 4 页仍没有带催化剂的 subject 时加一行：⚠️ 已翻 4 页（到 <本批最早报告日>），仍没有<专题报告 ／ 带催化剂的专题报告>，更早的没有查>
<最新 subject 距今 >21 天时加一行：⚠️ 本时间线基于 <日期> 前的报告（距今 N 天）；本批最新报告日 <D>>

【🔎 领读】（先写这段，不是最后补）
<2–4 句判断，不是统计。至少答出：近期到底有没有真的检验点？故事压在近处还是全在远期？
 哪一个节点最该盯、为什么？"近期没有"一类结论须加"在可见样本内"。>

⚠️ 这是「卖方认为什么重要」，不是客观日程；本次 <日 N / 月 N / 季 N / 财季 N / 半年 N / 年 N / 区间 N / 模糊 N / 待锚定 N>。

【🎯 本标的】
├ 日级
│  · 2026-07-23 17:00 ET｜财报电话会｜管理层对资本开支指引的说法〔HSBC〕
│  · 2026-07-23｜竞品事件｜AMD AI 2026 Day 可能首次公开回应…〔BofA〕
├ 季级                              ← ⚠️ 别把 sort="2026-09-30" 渲染成 9 月 30 日
│  · 2026-Q3 ｜财报与指引｜Q3 营收/毛利/EPS 指引兑现情况〔GS〕
│  · 2026-Q4 ｜产能爬坡｜DCAI 产能上线缓解供给紧张〔Bernstein〕
├ 月级
│  · 2026-10 ｜代工里程碑｜Intel 发布 14A PDK 0.9〔Citi、GS ×2 家点名〕
├ 财季级                            ← 财季不换算成自然季
│  · FY26-Q4 业绩（于该季财报日揭晓，日期未核）｜执行｜营收与 AI 营收指引兑现〔Bernstein〕
│  · FY27-Q3 业绩（于该季财报日揭晓，日期未核）｜财报｜营收对约 1080 亿美元指引〔MS、BofA、JPM ×3 家〕  ← 财报类财季是指标期间，不是事件日
├ 半年级
│  · 2026-H2 ｜产品发布｜Vera 独立 CPU 机架部署〔MS〕
├ 年级
│  · 2027    ｜产品路线｜Coral Rapids 收窄服务器 CPU 性能差距〔MS〕
├ 区间                              ← 写起止，不写成单个日期
│  · 2026-09-24 起约 3 个月｜战术窗口｜…〔Bernstein，time="within the next 3 months"〕
└ 模糊（不上时间轴，照抄 time 原文）
   · "in coming quarters"｜盈利兑现｜…〔GS〕
   · "since 12/9"（已在进行）｜资本回报｜…〔JPM〕

【⏩ 远期】（超出 horizon，折叠）
· 2028    ｜…〔…〕

【🔗 关联标的】（顺带收获，须满足步骤 3 的客观判据；精度标法同本标的，按第 8 条分三段）
├ 窗口内
│  · 2026-10｜035420.KS Naver｜融资｜英伟达出资节点〔Nomura 亚洲晨报，主题非本标的〕
├ 远期
│  · 2027-Q3｜NVDA｜VR300 改用每 GPU 512GB HBM4E〔UBS，MU 专题报告〕
└ 已过期
   · …〔…〕｜兑现：未核

【🧺 同框】另有 N 条同框催化剂与本标的无直接关系（只计数不展开）

【❓ 待锚定】（有事件无时间）
· 行业 KPI 采纳｜产业界若接受某项 agentic CPU 指标可能收敛竞争叙事〔BofA，sort=9999〕

【⏮ 已过期】（报告当时在等的事，回看兑现没有）
· 2025-H2｜产品爬坡｜Blackwell Ultra ramp〔BofA〕｜兑现：未核

【🧩 分布读法】（**不可省——这是把日历变成判断的一步**）
时间线的**疏密和远近本身就是读数**，跟具体有哪几条同样重要：

· **近期密度**：未来 90 天内有几个可检验节点？
  近乎为零 → **在可见样本内**，这标的短期没有研报意义上的时间催化，价格更可能被板块和宏观推着走，
  而不是被自身事件驱动。⚠️ 每篇只露出前 2 条催化剂（实测被截掉约 65–75%），所以这是一条**线索，不是定论**——
  写的时候带上"可见 X / 共 Y 条"。

· **重心在哪**：催化剂集中在近处还是全堆在 12 个月后？
  全在远期 = **故事讲的是长期，兑现检验点也在长期**——意味着这段时间里
  没有任何东西能证伪或证实那个故事。

· **谁被反复点名**：多家独立点到同一个节点 → 那是这批研报的**公共押注**，
  也是最值得盯的一个（错了大家一起错，对了没有信息优势——但它至少是共识焦点所在）。

· **已过期桶的兑现率**：报告当时在等的事，后来发生了吗？
  这是唯一能回头验证"这批机构的预判准不准"的窗口，别只往前看。
  ⚠️ **本 Skill 不核兑现**（本 Skill 只拉研报，拿不到兑现数据）：逐条标"兑现：未核"；需要核实时接 r1（已拿 fundamentals）
  或 Base 02 财报 Skill，**不在本 Skill 里额外调用**。

【口径声明】
· 催化剂来自研报正文，带卖方选择偏好——看多的标的利好节点会列得更细
· 单页 10 篇（<已到尽头 ／ 仅取首页 ／ 翻到第 P 页 ／ 复用 r1 或 r2 返回、只覆盖到 <日期>>），且每篇只露出前 2 条催化剂（可见 M / 共 Y 条），本时间线不代表全部覆盖
· 时间精度：日 N 条 / 月 N 条 / 季 N 条 / 财季 N 条 / 半年 N 条 / 年 N 条 / 区间 N 条 / 模糊 N 条 / 待锚定 N 条
· 点名家数按机构去重；同框 N 条未展开
· <自检② >0 时加：>表外条目 N 条已按 time 原文标模糊：<type / sort 原值 · 所在报告>，待维护者补表
```

**⛔ 硬要求**：

**1. 解读优先于陈列。** 时间桶是证据，【领读】和【分布读法】才是产品。

| ❌ 复述 | ✅ 解读 |
|---|---|
| "共 20 条催化剂，日级 5 条月级 4 条" | "**未来 90 天只有一个真节点（10 月的 14A PDK），其余全在季级以上**——近期这只票不由自身事件驱动" |
| "2027 有两条：EMIB-T 放量、Coral Rapids" | "**两条最硬的产品论据都在 2027**。也就是说未来 12 个月里，没有任何东西能证伪'转型成功'这个故事" |
| "14A PDK 0.9 被 Citi 和 GS 点名" | "**两家独立点到同一个节点**——这是这批研报的公共押注，它兑现与否决定了多头逻辑还剩几成" |

**2. 不许把粗粒度渲染成精确日期。** `2028` 就写 2028，不写 2028-01-01——哪怕 `sort` 字段是那么给的。相对时间同理："within the next 3 months" 写区间，不写报告日。

**3. 不许丢弃待锚定与已过期两桶。** 前者是有信息无时间，后者能回看兑现率——都比静默删掉有用。

**4. 点名家数要标。** 1 家点名和 4 家独立点名是两回事。

## 已知边界

| 边界 | 性质 | 处置 |
|---|---|---|
| 日级占比**逐标的剧烈波动**（2026-10-05 MU ≈20%、AVGO 0%），且全部是每篇前 2 条的截断样本 | 数据特性（N-41）| 按精度分桶，粗的标粗；**不承诺"日历"**。别拿单标的占比当基准 |
| **每篇只返回前 2 条催化剂**，真实条数在 `detail_sections.catalysts`，无 `truncated` 标记 | 上游截断（2026-10-05 实测，生产与 dev 一致，`limit`/query 措辞都解不开）| 产出写"可见 X / 共 Y 条"；"近期没有节点"只能当线索 |
| `sort` **13 种形态**、含 `9999` 哨兵 | 上游未归一（N-41）| 步骤 2 的完整归一表；**自检三计数**任一触发就先补规则再出图（执行者不能改文件时按步骤 2 的运行时兜底照常出图）|
| `type` **已见 49 种取值**（清单以 N-41 为准）且仍在增长、五组同义异写 | 上游未收敛 | 先合并同义写法，再用于**精度降级**（规则 6）；表外 type 进自检② |
| **`relative*` 族的 sort 是报告日** | 规格陷阱（2026-10-05 实测）| 规则 1b：进区间或"模糊"，⛔ 不进日级、不进已过期（"yesterday" 这类能定到某一天的除外）；`event_relative` 的 anchor 带日期时走规则 1c（按日级、可进已过期）|
| **精度降级是最大的出错源** | 规格陷阱 | 初版只防 `type=year`，实跑被 `quarter` 打穿（INTC 4 条季度催化剂被误升成日级）；2026-10-05 又被 `fiscal_year` / `deadline` / `date_range` / `range` 打穿。规则 6 的整张表必须全跑，且 `anchor` 优先于 `sort` |
| 单页只有 10 篇，且**不一定给满** | 上游单页硬顶（N-38）| **首页有带催化剂的 subject 就只取首页（1 额度），没有就翻到出现为止、最多 4 页**（步骤 1 翻页口径）；覆盖标下界；用户点名要更全时再继续翻，每页另计 1 额度（N-81）。实测 F 首页只返回 3 篇 |
| `subject_reports=0` 时仍有催化剂 | 数据特性 | mention 报告的 `detail.catalysts` 照样可用（实测 F 全靠 mention 出催化剂），但须标明"来自行业报告非专题研究" |
| 催化剂带卖方选择偏好 | 口径特性，非 bug | 强制写进口径声明 |
| 多标的批量成本线性 | 每标的 1–4 额度，每页约 100K 字符（2026-10-05 实测 MU 101K / AVGO 94K，超出工具输出上限会落盘）| 一律用脚本只抽 `report_date / institution / report_title / subject_name / detail.catalysts / detail_sections / detail.affected_names` 再进上下文；池子大时先用 r0 挑标的，别无差别全扫 |
| mention 报告的催化剂常与本标的无关、`security` 可为 null | 数据特性（2026-10-05 实测，N-67 同源）| 步骤 3 的🧺同框桶：只计数不展开 |
