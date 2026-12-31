# Skill 接口自查清单（维护者用）

> 日常运行 Skill 不用看这份。隔几周没用、或怀疑接口行为变了，再按对应小节跑一遍；对不上的先改 [`followin-mcp-caveats.md`](./followin-mcp-caveats.md)，再改 Skill。2026-12-30 从各 Skill 开头移来，条目原文未改。

## 实盘尽调台 · live-position-diligence（8 条）

来源：`Trader Diligence/live-position-diligence.md`

**隔一段时间再用，先花两分钟自查这 8 条**：
① **逐组全扫**（不是只看最大那组）：比较每组 `long.count`:`short.count` 的方向与 `net_direction` → **任一组不一致 = N-59j 仍在**。
   ⚠️ 2026-08-03 实测：BTC 组 6:1 且 `net_direction=long`（**一致**），只看它会误判已修；真正复现的是 CXMT 组（3:1 偏多 → 报 `short`）
② 找一组 `long.count == short.count` **且无人双向**的 → `agreement` 报 `unknown` = N-59r 的平局规则仍在（N-59k 已于 2026-10-12 并入 N-59r：`unknown` 的成因是可计票的人打平，双向持仓者只是弃权，不会单独让它退化）
③ 手算某组 `long.notional` 之和 vs `gross_notional_value_usd` → 对不上且差额等于某行 `entry_price` = N-59l 回归（2026-10-12 确认已修并归档，工具描述也写明 "entry_price is never used as notional"；这条只防回归）
④ 全榜找 `event_time` 最旧的一仓，看 `action` 有无 `close`、`is_active` 是否仍为 `true` → 仍 true 且无 close = **N-59m 幽灵仓风险仍在**（本批 33% 的仓位 ≥3 天未动）
⑤ 比对同一次返回里各人的 `summary_refreshed_at` → 出现跨天差异 = N-59p 仍在（**别用 `as_of` 当时间锚**）
⑥ 找一组 `positions_without_notional == positions_returned` 的，看 `net_direction` → 报 `"balanced"` = N-59q 仍在
⑦ 按显示名分组，看有没有**同名但 profile 指纹不同**的两行 → 有 = N-59s 仍在（**别当渲染重复合掉**）
⑧ 同一调用分别带 `limit=3` 与 `limit=50` 拉一次，比较人数最多那组的 `active_trader_count` → 前者变小 = **rollup 仍按截断后的行重算**，`limit=50` 必须保留

📌 **2026-10-08 复测结果**（测试端实跑，**正式端 2026-10-08 复核一致**）：①④⑤⑥ 仍在（BTC 组 4:3 偏多报 `short`、ETH 组 3:1 偏空报 `long`；`actions.close` 10 组全 0；12 人里 11 人 `summary_refreshed_at` 停在前一天；ZEC 组全 null 报 `balanced`）· ③ **触发条件出现但未污染**（ETH 组两条 null 名义都带 `entry_price`，rollup 未加进去）· ②⑦ 本批无双向持仓、无同名，不可测 · ⑧ 仍在

## r0 · coverage-radar（6 条）

来源：`Research Reader/r0_coverage-radar.md`

**隔一段时间再用，先花两分钟自查这 6 条**：
① 同日连发 `7d` 与 `30d` → `date_from` 不同且 `eligible_event_count` 不同 = **窗口仍然生效**。⚠️ **若两次又变成逐字相同，说明 N-37 回归了**，须退回累计口径表述
② 看返回里的 `time_scope`：传窗口应为 `report_date_window`、不传应为 `all_available_reports`。**这个字段是窗口是否生效的直接自证**
③ 榜首标的跑层 2 预检 → 短窗口下 `subject_report_returned_count` **经常为 0**（实测 NVDA 7d 窗口下 subject=0/mention=10）。为 0 是**正常状态**，不是故障
④ 看方向字段叫什么名 → 应为 **`mention_impact`**；若又变回 `direction_counts`/`net_direction`，说明改名被回滚，**读法不变（一律不读）**，但文档表述要跟着回改
⑤ 传一组 `date_from`/`date_to` 与一组等长 `time_range` → 两者 `eligible_event_count` 应可比；若绝对区间被静默忽略（返回等同不传），说明该能力回归了
⑥ 看累计榜 items 里最大的 `latest_report_date` 离今天几天、主榜 `eligible_event_count` 有多少 → **①~⑤ 全过也可能是废榜**（2026-10-05 实测：库停在 09-28，7d 窗只剩 6 篇，①② 照样通过）。判据与处置见层 1.5 样本闸

## research-desk（3 条，原 r1）

来源：`Research Reader/research-desk/SKILL.md`

**隔一段时间再用，先花两分钟自查这 3 条**：
① `metrics(keywords=["NVDA"], query="research reports", verbosity="detail", asset_type="tradfi")` → 看 `meta.pagination` 在不在。**在 = 翻页能力健在（N-81 已修）**；不在 = 出现回退，记回 SSOT。`report_limit` 单页是 10 属正常，不再是缺陷
② 同上调用传 `time_range="7d"` 与 `time_range="30d"`，返回**应不同**且 meta 带 `time_scope`/`date_from`（time_range 腿 2026-08-03 已修，N-38 部分销案）；逐个相同 = 出现回退，记回 SSOT
③ `signal(keywords=["NVDA"], categories=["kol_call","insider_trading","institutional","trader_position"], asset_type="tradfi")` → kol_call 里有没有 `symbol=="NVDA"` 的行；没有 = N-40 仍在。**不传 categories 现在返回空（`no_match`）——2026-10-01 实测，N-4 已失效**
