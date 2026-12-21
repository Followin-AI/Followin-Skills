# 指标定义与测法

SKILL.md 给的是**阈值和判定**，这里是**口径和怎么算出来的**。口径不统一，跨周对比就是假的。

---

## 核心指标

| 指标 | 公式 | 说明 |
|---|---|---|
| ER 互动率 | `(likes + rt + replies) / views` | **书签不进 ER**；口径必须写进报告，跨周对比前核对一致 |
| BM/L 书签点赞比 | `bookmarks / likes` | 目标 >0.15。衡量"值得收藏"的程度，是长效流量的先行指标 |
| 回复点赞比 | `replies / likes` | 健康区 <0.3；>1.0 触发 spam 预警；单条 >5 判疑似 spam 靶标 |
| 健康度 | `中位 views / 平均 views` | <0.70 触发腰部诊断；再算"去掉 Top2"后的值做二分 |
| 周净增粉 | 本周快照 − 上周快照 | 必须来自落盘的快照文件，不能凭报告里的数字相减 |
| 作者回复率 | 作者回复过**他人**评论的原推数 / 全部原推数 | 严口径，剔除自评促推 |
| 视频占比 | 原推中 `extendedEntities.media[].type` 含 `video` 的条数 / 全部原推数 | 目标 ≥10%。`animated_gif` / `photo` 不算视频；没有 `extendedEntities` = 无媒体。整批返回都不带该字段时记 n/a（不当 0%） |

ER 没有普适的"优秀线"。不同领域、不同粉丝量级差一个数量级，**唯一有意义的基准是你自己近 4 周的实测值**。

---

## 测法

### 1. 拉自己的推文（所有指标的基础）

```
twitter(action="user_info", user_name="你的账号")          → results[0].id 就是你的 user_id（存进 config 缓存，id 不变）
twitter(action="user_tweets", user_id="<id>", include_replies=true)
→ 取 meta.filters_applied.next_cursor 续调，直到最老一条 created_at 早于窗口起点
→ 只留同时有 text 和 author、且 author.id == 你的 id 的记录
```

> 🔴 **2026-12-20 换上游后的变化**（Followin MCP N-196；②③ 属 N-197，12-21 复测已修、已归档）：
> ① `user_tweets` 12-20 起只收 `user_id`；12-21 晚起传 `user_name` 也行（服务端换算），已有 id 照传 id；
> ② 12-20 `include_replies=true` 的一页里混过**别人的根推**和「推荐关注」账号对象；12-21 复测不再出现，但按 `author.id` 过滤照留（防御，成本为零）；
> ③ 12-20 上游一页 41 条只显示 20 条；12-21 复测不再截断、页间连续。仍每页查 `local_display_truncated`：出现才在报告写「本周丢 X 条」、条数类指标按下限。
> 字段是 snake_case：`created_at` / `favorite_count`（点赞）/ `retweet_count` / `reply_count` / `bookmark_count` / `view_count`（字符串，先转数字）。

分完页后拆**三堆**，后面所有口径都基于这个拆分：

| 堆 | 判据 | 用途 |
|---|---|---|
| **转推** | **`retweeted_tweet` 非空**（首选结构判据）／ 无该字段则 `text` 以 `RT @`·`RT@` 开头 | **整堆丢弃**，不进任何口径 |
| **自己的 reply** | **`in_reply_to_status_id` 非空** | 互动方向、作者回复率 |
| **原推** | 其余（`in_reply_to_status_id` 为空且非转推）| 中位 / max / ER / Top 3 / 入库 |

> 🔴 **判 reply 用 `in_reply_to_status_id` 非空**。12-20 换上游后 `isReply`、`inReplyToUserId`、`inReplyToUsername` 都不返回了，照旧代码读会全部读成空 → 所有 reply 掉进原推堆，原推数虚高、§2/§3 全部归零。

> 🔴 **`include_replies=false` 不过滤转推——两个维度必须分别判。**
> 实测 `@elonmusk` 首页 20 条里 14 条是 `RT @`，其中一条 `RT @grok` 的 11.1M views 会直接成为 max。
> **少这一步的后果是复合的**：中位/max 建在别人的推文上 → 拆解出的"你的 Pattern"其实是别人的 →
> 转推被当 S 级写进 `vault.md` 成为你的"可复用爆款句式" → 再喂给写作环节。**错误从此长期污染下游。**
>
> 拆完必须在报告里写一行「窗口内 N 条，剔转推 X 条，进入口径 N−X 条」——**数不出来就是没剔。**

### 2. 互动方向（对外 : 对内）

对 reply 堆判「指向自己 vs 指向别人」：

- **自身 user_id** 就是 §1 `user_info` 拿到的 id（每条推的 `author.id` 也是它）。
- `user_tweets` 不带被回复人是谁：把 reply 堆的 id 每 20 个一批丢给 `twitter(action="tweets_by_ids", tweet_ids="id1,…")`，读返回里的 **`in_reply_to_screen_name`**（只有这个 action 带）。每批 1 次额度。
- **对内 / 对外看线程根推是谁的**：`conversation_id` 就是根推 id。根推在你本窗口的推文里 → 对内；不在 → 把这些 `conversation_id` 每 20 个一批丢给 `tweets_by_ids`，根推 `author.id` 是你 → 对内，否则对外。
- **对内再分两类**：`in_reply_to_screen_name` 是别人 = **A 类**（在自己推下回别人的评论，算有效互动）；是你自己 = **B 类**（自评促推、自己串推，不算）。只看 `in_reply_to_screen_name` 不看根推会把 A 类错分进对外。
- **对外**：根推作者不是你。

产出 `对外:对内`，>5:1 报 🟡。**对外互动对象取 `in_reply_to_screen_name`**（回的是楼中楼时它是楼里那个人，不一定是根推作者，两者都可以记）；`tweets_by_ids` 没回来的那几条用 text 开头的 `@handle` 兜底，否则会误报"0 次互动"。

### 3. 作者回复率（严口径）

用 `conversation_id` 把自己的 reply 归属回原推，**剔除"指向自己"的条目**（判据同 §2：`in_reply_to_screen_name` 是自己），再数"至少有一条对他人回复"的原推占比。宽口径（不剔自评促推）能虚高一倍以上。
> ⚠️ `conversation_id` 值齐全可用，但它指向**线程根推**，而根推**常不在本窗口的拉取里**（实测 dotey：22 个对外 reply 里只有 9 个的根在窗口内）。要算稳定分母得**单独回捞窗口外的根推**，否则"至少回复过一次的原推占比"分母不全、结果偏高。

### 4. 粉丝快照

```
twitter(action="user_info", user_name="你的账号")
→ 读 results[0].followers_count（旧字段名 followers 已不存在）
→ 立刻把 {date, followers} 追加进 $STATE_DIR/followers-weekly.json → 回读确认写进去了
```

路径钉死成 `$STATE_DIR/followers-weekly.json`（`STATE_DIR` 取自 `config.md`）。
写「如 ⋯」这类示例路径会让每次运行落到不同地方，而自检 ⑫ 要按这个文件核数。

报告里的周净增必须等于该文件最后两条之差。断档几周而无人察觉是常见事故，所以要**当场回读**。

> 🔴 **算差之前先核对这两条快照的间隔天数。** 「最后两条之差」只校验算术，不校验区间：
> 一周跑两次 → 最后两条相隔 3 天，算出来的"周净增"实际是 3 天净增；
> 隔两周才跑 → 是 14 天净增。**数字看起来完全正常，没有任何地方会报错。**
> 判定：间隔落在 **6–9 天**才可直接叫"周净增"；超出这个区间**必须改写成「N 天净增 X」
> 并在报告里显式标注实际天数**，不许套用周目标去比。

### 5. spam 证据链

API 拿不到折叠区，精确 spam 比例测不出来。可用的间接证据：

1. ~~`tweet_replies_v2` 翻到底仍少于 `reply_count` → 折叠~~：先别用。12-20 的每页截断 12-21 已修（N-197 已归档），但返回里混着根推和别的对话的广告（N-57），「翻到底、筛完仍少 = 折叠」没复测过。
2. `twitter(action="search", query="to:你的账号")` 全周索引数远小于 replies 总和——12-20 起 `search` 时常报 502（N-89），失败就跳过这条，不当「0 条」。
3. 抽样看漏出评论者的昵称 / `author.followers_count` / `author.created_at`（注册日期）→ 批量注册引流号特征。**这是现在最稳的一条。**

**"取不到评论体"不构成证据。** 要精确数只能人工浏览器登录态展开。

### 6. 对标账号数据

同样的 `user_tweets` + 分页，只取窗口内**非 reply（`in_reply_to_status_id` 为空）且非转推**（转推判据见 §1：首选 `retweeted_tweet` 非空，回退 `text` 前缀）的原创推，
算日均发推数 / 中位 views / max views。**对标账号这一步比自家更要紧**——搬运型账号的首页可能大半是转推，
不剔就等于拿别人的数据当同行基线。**走 Agent 子进程 + jq 汇总**，原始 payload 别进主上下文。高频号（单日 ≥10 推）翻页够不到窗口起点：先多翻几页，再试 `search` + `from:账号`（返回后按 `created_at` 裁窗口；12-20 起时常报 502，N-89，失败重试一次），仍不够就标「只覆盖到 X 日」；周发帖量用 `user_info` 的 `tweets_count` 两次快照之差估（含回复和转推，注明口径）。

---

## 内容分类标准（示例，按你的账号改）

| 分类 | 判断标准 |
|---|---|
| 锐评 | 单推，强观点，无数据表 |
| 数据分析 | 含具体数字/图表 |
| Thread | 3 条以上连续推文 |
| 快讯反应 | 事件发生 <4h 内发出 |
| 引用点评 | 引用他人推文 + 自己的判断 |
| 嘲讽/段子 | 幽默或讽刺为主 |

分类要**互斥且稳定**——分类口径一变，跨周的类型效果对比就全废了。
