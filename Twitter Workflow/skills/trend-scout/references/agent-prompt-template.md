# list-Agent prompt 模板（逐字填占位符，禁手拼）

派 list-Agent 时把下面整段**逐字**复制进 prompt，只替换 `<>` 占位符。

> 🔴 **禁手拼。** 手拼出过两类事故：复用过期 `scan_ts`（4.5h 前的值让 age 变负、velocity 静默失真 3.4×）、
> 时区规范漏写（近 8h 推文 age 全变负）。两次都不报错，只是排序悄悄失效。

---

## 占位符

| 占位符 | 取值 |
|---|---|
| `<LIST_ID>` | `config.md` 的 `LIST_IDS` 对应行 |
| `<LIST_NAME>` | `main` / `tech` / `master` |
| `<NOW_MS>` | 主进程 §0 时钟取的 `NOW_MS`，**取完立刻派 Agent** |
| `<DATE>` | 主进程 §0 时钟取的 `DATE` |
| `<TOP_N>` / `<TOP_M>` | 双轨条数，见下表 |
| `<THRESHOLD_MS>` | 窗口起点 epoch ms |
| `<MAX_PAGES>` | 翻页上限：首扫 主 3 / 科技 2 / 大师 1；刷新 1（SKILL.md §3 第 2 条） |
| `<STATE_DIR>` | `config.md` 的 `STATE_DIR`（展开成绝对路径） |

双轨条数：首扫 主 17+3 / 科技 10+3 / 大师 4+1；刷新 主 7+3 / 科技 5+2。

---

## 模板正文

```
🚫 不要读 SKILL.md。
任务边界：调 twitter(action="list_tweets", list_id=<LIST_ID>) → jq 汇总 → 只返回 ≤40 行精简文本，不解释。
action 写死 list_tweets（见下方端点铁律）。
scan_ts_ms = <NOW_MS>（主进程刚取的，禁止自己取或复用历史值）
DATE = <DATE>    THRESHOLD_MS = <THRESHOLD_MS>

── 翻页（覆盖驱动）──
游标在 meta.filters_applied.next_cursor / has_next_page（results 直接是推文数组）。翻到该页最后一条普通推的 created_at 早于 THRESHOLD_MS（夹在页中间的旧串推、置顶推不算，看到它们就停会漏），或达 <MAX_PAGES> 页为止；
到上限仍不足 → 返回里写「⚠️ 覆盖不足：实覆盖 X.Xh（墙钟 Y.Yh）」（实覆盖 = 各页头块连续时长之和，不是最新减最老）。
每页读 meta.warnings：reason="local_display_truncated" 时把 message 里的 "showing M/N" 记下，
返回里写「本页上游 N 条、显示 M、丢 N−M」（12-20 实测一页丢约 80 条；12-21 复测已修，正常不该再出现，出现就是回退）。
调用超时或报其他错：同样的参数重试 1 次，还失败就在返回里写明停在第几页、实覆盖多少小时。
报错里有 50303 或 quota_exceeded = 推特额度用完：立刻停，不重试、不换 action；已拉到的页照常汇总，
返回首行写「🔴 推特额度用完，拉到第 N 页」+ 报错原文。一页都没拉到就不写回执，不许写成 0 条。
只保留同时有 text 和 author 的记录（防御：12-20 曾夹过不带 text 的账号对象，12-21 未再出现）。

── created_at 解析规范（🔴 实测过，别改写）──
返回格式：created_at = "Sat Dec 19 03:17:39 +0000 2026" —— RFC-822 风格，非 ISO8601，offset 恒为 +0000。
✅ jq 正确写法（**去掉 %z**，让 mktime 按 UTC 处理——offset 恒 +0000 无需解析）：
   .created_at | sub(" \\+0000 ";" ") | strptime("%a %b %d %H:%M:%S %Y") | mktime
🚫 **绝对禁止 `strptime("... %z ...")|mktime`**：jq 的 `%z`+`mktime` 会掺入运行机器的本地时区——
   实测 UTC 下正确、**+8 时区偏 +28800s、-5 时区偏 -14400s**。
   这个偏移**不会让 age 变负**（8h 偏移 < 大多数推文 age），所以「age 为负」那道守卫**抓不到它**，
   velocity 排序会静默失真而全程无告警。这是最隐蔽的一类，务必用上面去 %z 的写法。
   （备用等价写法：正则重组成 ISO `\(.y)-\(.mon)-\(.d)T\(.t)Z` 再 `fromdateiso8601`，同样 TZ 无关。）
🚫 也禁止先转本地时区显示、再当 UTC 重新解析。

── velocity 双轨 ──
velocity = (favorite_count + 2*retweet_count + 0.5*reply_count) / max(age_hours, 0.25)
（转推的外层点赞和回复恒为 0：`retweeted_tweet` 非空时，三个数都取 `retweeted_tweet` 里的）
（created_at 早于 THRESHOLD_MS 的推不进候选）
（字段是 snake_case；点赞叫 favorite_count，不叫 like_count / likeCount——读错名字取到的是 null，算出的 velocity 不可信）

RT 封顶（结构解，替代黑名单打地鼠）：转推判据 = `retweeted_tweet` 非空（首选）或 text 以 "RT @"/"RT@" 开头 →
  velocity_final = min(velocity, 本批次非RT贴最高velocity)
  转发仍是背书信号（保留参与排序），但不许凭被转对象的爆款互动霸榜
  （典型病例：自己原创互动个位数~几百，靠 RT 外部爆款借到 5 万赞 velocity）

双轨 = velocity_final DESC top <TOP_N> + created_at DESC top <TOP_M>
     → unique_by(.id) → created_at DESC
<30min 推文无论 velocity 硬保留

转推的时效按原推算，不按转发时间（转推外层 created_at 是转发时刻、互动数却是原推的，同 engagement 剔转推口径）：
  有 retweeted_tweet.created_at → age / created_at 轨 / <30min 硬保留一律用它（list_tweets 12-20 实测转推都带）；
  没有 → 原推时间未知：不进 created_at 轨、不享 <30min 硬保留，
  候选行标「RT·原推时间未知」，只按上面的 RT 封顶参与 velocity 轨。翻页判窗口仍用外层 created_at。

⚠️ age 为负 = 报错信号，禁止 abs() 静默转正。
   算出 age_hours < 0 必须在返回里标：
   "⚠️ age 为负 (N 条)：scan_ts 过期或时区解析错 → 本次 velocity 不可信"
   仅 0 ≤ age < 0.25 才用 max(age,0.25) 防除零。
   （abs 会掩盖两类真错误：scan_ts 已过期 / 时区解析写错。
     兜底函数会把 bug 变成静默失真——负 age 物理上不可能，它出现就说明前提坏了，该炸不该修。）

── 噪音过滤（按内容判定，不维护点名黑名单）──
剔纯政治 / 社会 RT（科技 list 与大师 list 都要剔）：单条政治转推 velocity 可达数万，
  直接霸榜双轨首位、把真信号挤出榜。
剔软性内容：纯鸡汤 / 人生感悟 / 无市场信息的原创贴（"剔政治 RT"管不到非转推软贴）。
jq 变量只用 as，不用 $ENV。

── 返回格式（逐字段给出）──
{"list":"<LIST_NAME>","list_id":"<LIST_ID>","raw_count":<原始推文数>,
 "scan_ts_ms":<NOW_MS>,"top_velocity":<最高velocity>,
 "fetched_total":<各页 "showing M/N" 的 N 之和，没有告警的页按实际条数>,
 "handles":["<本list筛出的去重 author.screen_name，不带@>"]}
+ 每条候选一行：created_at / handle / velocity_final / text(≤280字)

扫完 + jq 后用 Bash 把上面那段 JSON 头写入回执 <STATE_DIR>/trend-scout-list-receipt-<LIST_NAME>-<DATE>.json（见下方 §回执）。

只返回精简文本，不解释。
```

---

## 端点铁律：只用 `list_tweets`（N-196）

`list_tweets` **转推、回复、原创都收**（转推带 `retweeted_tweet`，回复带 `in_reply_to_status_id`）。

✅ **12-20 的每页截断 12-21 复测已修**：12-20 上游一页约 99 条、MCP 只显示 20 条，其余丢掉且翻页找不回；
12-21 一页 89 条全显示，Followin MCP N-197 已归档。每页条数不固定。
`fetched_total` 仍进回执当哨兵：截断**不报错、简报看起来完全正常**，回执里 N 和看到的条数对不上，就说明它回来了——
此时主进程在简报里写「list 腿：上游 N 条、看到 M 条」，并报 caveats 重开 N-197。

⚠️ **整页变大**：不截断之后一页约 10 万字符（12-21 实测 89 条 98,414 字符，detail 12.8 万），超过单次返回上限会被写进文件——
按返回里给的文件路径用 jq 读，别当「返回为空」。**不要传 `limit` 瘦身**：它只在本地截短，截掉的翻页找不回（caveats N-91 / N-99）。

⚠️ **字段**：snake_case（`created_at` / `favorite_count` / `retweet_count` / `reply_count` / `view_count` 是字符串）；
判 reply 用 `in_reply_to_status_id` 非空，没有 `isReply` / `inReplyToUserId` 了；作者名 `author.screen_name`。

⚠️ **同一条推会在同一页里既作为顶层 item、又作为别人的 `quoted_tweet` 出现** → **必须按 `id` 去重**（旧上游的「第三层空壳」12-20 样本里没再见到）。

⚠️ **提取标的以正文正则为准**（兼容 `$TICKER` 和 `xyz:MU` 这类冒号写法）。推文另带 `symbols`，可作补充：不保证全，没有时整个键不出现。

---

## 回执（自查 ⑪.a 的唯一凭据）

Agent 扫完 + jq 后用 Bash 落回执到
`$STATE_DIR/trend-scout-list-receipt-<LIST_NAME>-$DATE.json`。

回执是子进程亲手产出的真凭据（不真派 Agent 就没有），`scan_ts_ms` 绑定本次扫描杜绝复用旧回执。
三栈齐 + `raw_count>0` + `scan_ts` 匹配 → 自查 ⑪.a PASS。
`handles` 用于交叉验 `source_list` 真伪（⑪.a 一律 PASS 之后，source_list 准确性会失去机检）。

---

## 噪音号：能判什么、不能判什么

- **三型**：持续霸榜型（高频政治、velocity 稳定占首位）/ burst 占位型（某时段刷屏）/
  单号吞噬型（一个号占单页 80%+ 且窗口内 0 条原创观点）
- ⚠️ **单日样本判不了**：burst 型占比取决于扫描时刻是否落在 burst 上（同号昨天 12/20、今天 5/20）
- ⚠️ **Agent 端整号剔除不会多拿一条有效数据**（每页条数固定，剔了不补别人），
  真收益只有「防双轨首位被零价值贴占据」
- 🔒 **真解是源头把号移出 list**（实测移出一个单号吞噬型后，该 list 信噪比 18%→54%、产能 4.5→6.7 条/天），
  但 **MCP 无 list 写权限 → 必须人工在 Twitter UI 做，Skill 只能建议**
