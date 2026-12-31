# 对标扫描：名单、落盘格式、爆款拆解

采集规则（翻页、剔转推、存活检查、额度用完、高频号兜底、最小样本）在 `../SKILL.md` Step 0，自家和对标用同一套，本文件不重复。

## 1. 两种角色

外部账号不是敌人，只有两种用法：

| 角色 | 当什么用 | 时间 | 学什么 | 互动 |
|---|---|---|---|---|
| 🎯 **BENCHMARK 对标** | 老师 | 80% | 语气 / 开头 / Pattern / 选题结构 | 个人号可互动（走 engagement 的 Outbound）|
| 📏 **BASELINE 基线** | 坐标 | 20% | 只看中位 / 爆款 / 周环比，不学语气 | **不互动**：多是机构号，评论区被搬运号刷屏，作者不接回复 |

名单在 `competitor-list.md`（⚠️ 需初始化）。建议 **BENCHMARK 5–6 个 + BASELINE 4–5 个**，超过 12 个扫不动也读不完。选题查重只用其中一部分，填进 `config.md`：`BENCHMARK_KOLS` 3–5 个，`BASELINE_KOLS` 2 个更挑的。

选 BENCHMARK：粉丝量在你的 **1.3x–10x**、定位有交集、**并且你真的从他身上抄到过东西**。每月按「最近 30 天有没有实际借鉴」审一次，零借鉴的移出。不许凭记忆现编账号；用户说「帮我找对标账号」时，从自家近 30 天回复过的人里挑候选（取法见 `metrics-guide.md` §2），逐个 `user_info` 核粉丝量，列出来让用户选。

## 2. 落盘

扫完写 `$STATE_DIR/competitor-watch-$WEEK.json`（`$WEEK` = `date +%G-W%V` 现取；沿用旧文件名，以前的历史文件照样能读）。**自家账号也写进去**（`role: "SELF"`）。

```json
{
  "week": "YYYY-Www",
  "scanned_at": "ISO8601",
  "this_period": ["起 ISO8601", "止 ISO8601"],
  "prev_period": ["起 ISO8601", "止 ISO8601"],
  "accounts": {
    "账号": {
      "role": "SELF | BENCHMARK | BASELINE",
      "followers": 0,
      "this_week": {"count": 0, "median": 0, "max": 0, "over_10k": 0, "retweets_dropped": 0, "dropped": 0},
      "prev_week": {"count": 0, "median": 0, "max": 0, "over_10k": 0, "retweets_dropped": 0, "dropped": 0},
      "wow_median_pct": 0, "wow_count_pct": 0,
      "topics": ["本周话题，3-5 个"],
      "top3": [{"id": "...", "text": "...", "quoted_text": "引用了别人的推时填，没有留空", "views": 0, "likes": 0, "retweets": 0, "replies": 0, "created_at": "ISO8601", "has_media": true, "pattern": "模式名"}],
      "posts": [["id", "本周每条原推的短标题，≤20 字（引用推写被引内容）", 0]]
    }
  },
  "industry_verdict": "普跌 | 普涨 | 分化 | 样本不足",
  "best_learnable": [{"account": "X", "tweet": "...", "views": 0, "lesson": "一句可执行的启发"}]
}
```

- `posts` = 本周全部原推，每条 `[id, 短标题, 浏览]`，对比话题全靠它。写「差异化优势」前，先拿这个话题到其他账号的 `posts` 里搜一遍，别人也发过就不算。
- 窗口定义见 SKILL.md Step 0（截止点 = 采集前 48 小时）。`topics` 和 `top3` 都取本周；账号名不带 @。`topics` 写到「谁 + 什么事」的粒度。
- `dropped` = 各页 `local_display_truncated` 的 N−M 之和，正常为 0；大于 0 时该账号条数是下限，周环比标「样本不全」。
- 本周或上周原推 **<5 条** → 两个 `wow_*` 记 `"n/a"` 并写 `"wow_note": "样本不足（本周 N 条 / 上周 M 条）"`，不计入行业判定。

**能不能复用已有的文件**：文件名周号是本周、`scanned_at` 距现在不到 24 小时，且有 `this_period`、`SELF`、`posts` 和 `top3` 的互动数，才整份复用（两个窗口一起用，不许只取一半）；否则整份重扫覆盖。旧版 `competitor-watch` 写的文件没有 `SELF` 或 `this_period`，一律重扫。两个窗口永远来自同一次采集。

落盘前自查，任一不过就返工：① 周号由 shell 现取 ② `scanned_at` 是本次真实时间 ③ 每个账号两个窗口的 `retweets_dropped` 都是实数 ④ 占位符账号记「未配置」，不是「停更」 ⑤ 死号和没拉到的已写明，没有编造的数 ⑥ 「发文量 Δ%」和「中位 Δ%」都有 ⑦ 样本不足的已记 n/a。

## 3. 爆款拆解（每周至少 2 条）

```
### 🔥 @账号 — [推文摘要]
数据：❤️ X | 🔄 X | 💬 X | 👁 X
为什么爆：① 话题 ② 角度 ③ 时机 ④ 格式（排版 / 线程 / 图文）
可借鉴：角度 A（你会怎么写）／角度 B（反向或补充）
边界：借鉴结构和角度，内容必须原创
```

## 4. 只问「竞对在发什么」时的输出

```
## 竞对周报 — 日期范围（取文件里的 `this_period`）
### 本周值得借鉴的爆款（2–3 条 + 借鉴思路）   ← 重点
### 话题覆盖对比（你 / 各账号；要写「全员空白区」得先有一份当周热点清单可比，如 trend-scout 候选池，没有就不写）
### 你的差异化优势（2 条）／ 改进机会（他们做得好而你没做的）
### 数据对照表（发文量 Δ% + 中位 Δ%，自家一行加粗）   ← 只占一张表
```

## 5. 给谁用

- **选题**：读 `best_learnable` 借鉴方向；撞车查重由 topic-engine 自己拉近 24 小时推文，不读本文件。
- **engagement**：只有 BENCHMARK 里的个人号能进互动名单，BASELINE 永远不进。互动时发现的好账号，评估后加进名单。
