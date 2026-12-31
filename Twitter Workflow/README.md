# Twitter Workflow

> 📌 **以本目录为准**。它最初从 [`Apatheticco/twitter-ops-template`](https://github.com/Apatheticco/twitter-ops-template) 同步而来，那边停在 2026-10-09，之后的更新（包括推特接口的新写法）都只在这里。

**一套跑在 Claude Code 上的 Twitter 日运营工作流**——把「扫热点 → 选题 → 写稿 → 互动 → 复盘」这条链路拆成 6 个可组合的 Skill，用真实市场数据驱动，每一步都可以人工接管。

面向**加密 / 宏观 / 美股方向的内容账号**。

---

## 它替你干的活

一个人做账号运营，每天的固定开销是：

翻十几个信息源看今天有什么值得说的 → 判断哪几条你真能接上话 → 写成推文 → 去别人帖子下留有价值的评论 → 处理自己评论区 → 周末复盘哪条数据好、为什么。

这套东西把这条链路做成流水线：**数据从 MCP 实时拉，判断按预设规则跑，稿子出到终稿为止——但发布永远由你按下按钮。**

---

## 前置要求

| | |
|---|---|
| **客户端** | Claude Code（其他支持 MCP + Markdown 指令的客户端也可，需自行适配格式）|
| **MCP** | [Followin MCP](https://followin.io/en/mcp) —— 用到其中 5 个工具：`metrics`（行情/宏观/基本面）· `news`（新闻/社媒/研报）· `signal`（KOL 喊单/持仓/内部人）· `twitter`（推特读写）· `subscription`（喊单标的订阅收件箱）|

接入（Claude Code）：

```bash
claude mcp add followin https://mcp.followin.io/v2/mcp --scope user --transport http --header "x-api-key: YOUR_API_KEY_HERE"
```

> 数据源只需要这一个 MCP。行情、新闻、TG 频道、KOL 持仓、推特数据都从这里出。接入详情也可见仓库根 [README](../README.md)。

---

## 安装

在 Followin-Skills 仓库根目录下：

```bash
# ⚠️ 先看看会不会覆盖你已有的 skill
ls ~/.claude/skills/ 2>/dev/null | grep -E "trend-scout|topic-engine|tweet-composer|performance-review|engagement|twitter-ops"

# 没有输出 → 安全，直接拷
cp -rn "Twitter Workflow/skills/"* ~/.claude/skills/

# 有输出 → 说明同名 skill 已存在，按下面「升级」走
```

**升级**：规则文件要换新的，你自己填过、攒过的文件要留着。先备份再拷，然后把这些文件从备份里拷回来：

```bash
(
S=~/.claude/skills; B=~/.claude/skills.bak-$(date +%Y%m%d-%H%M%S)
cp -r "$S" "$B" && cp -r "Twitter Workflow/skills/"* "$S"/ || exit 1
for f in twitter-ops/config.md twitter-ops/references/voice-guide.md twitter-ops/references/operations-plan.md \
         twitter-ops/references/content-calendar.md engagement/references/kol-targets.md \
         performance-review/references/competitor-list.md performance-review/references/audience-profile.md \
         performance-review/references/vault.md performance-review/references/patterns.md; do
  if [ -f "$B/$f" ]; then cp "$B/$f" "$S/$f"; fi
done
# 2026-12-30 以前装的：对标名单在旧的 competitor-watch 里，新位置还没有才搬
old="$B/competitor-watch/references/competitor-list.md"; new=performance-review/references/competitor-list.md
if [ -f "$old" ] && [ ! -f "$B/$new" ]; then cp "$old" "$S/$new"; fi
echo "备份在 $B"
)
```

拷完用 `diff -r` 比一下备份和新版。`config.md` 新增的项补上；`trend-scout/references/source-list.md` 和 `topic-engine/references/angle-templates.md` 里规则和你填的账号混在一起，周复盘时你确认过的规则改动也散在各个 SKILL.md 里，这几处不会自动保留，要自己挑回来。

> ⚠️ **第一次安装那条的 `-n` 不能省。** 本模板的 skill 名是通用词（trend-scout / topic-engine 等），
> 很容易和你已有的撞名。不带 `-n` 的 `cp -r` 会**静默覆盖**，你已经调好的配置就没了。
>
> 配置文件 `config.md` 在 `twitter-ops/` 里，跟着一起装好，填的是装好后的那份：`~/.claude/skills/twitter-ops/config.md`。
> 2026-12-30 以前装过的，旧 `config.md` 在本目录根下，升级时把它拷进 `twitter-ops/`；
> 旧的 `competitor-watch` 已并入 `performance-review`：把填好的 `competitor-list.md` 拷到 `performance-review/references/`，再删掉 `~/.claude/skills/competitor-watch/`，不删会抢触发词。旧的 `ledger` 也一起删。

## 初始化（必做）

装完直接说「跑一轮」，**它会先拦住你**——检测到配置还是模板时，调度器不会往下跑，
而是告诉你缺哪几项、怎么填。所以你不用先背下面这张表，装完直接跑，它会引导。

**最少要填的是 [`twitter-ops/config.md`](./skills/twitter-ops/config.md) 里标 🔴 的三项**（你的账号 + 两个目录路径），
其中两个已给默认值，实际只需填账号一项。填完就能跑「只扫热点」验证 MCP 通不通。

> ⚠️ **一项都不填是跑不动的。** 各 Skill 有自查规则，缺关键配置时会主动拦下并拒绝下传，
> 这是设计如此——宁可不跑，也不出一份基于占位符的垃圾产出。

除 `config.md` 外，还有三份**内容型**配置需要填：

| 文件 | 填什么 | 不填的后果 |
|---|---|---|
| `twitter-ops/references/voice-guide.md` | 你的人设、语气、口头禅、不说什么 | 写出来的推文没有你的味道 |
| `twitter-ops/references/operations-plan.md` | 运营目标、发布频次、内容配比、红线 | 调度器不知道该出多少条、什么能发 |
| `engagement/references/kol-targets.md` | 你想建立关系的账号，分三层 | 互动模块没有目标 |

> 🔴 **`voice-guide.md` 的「❌ 不能做」那节是必填**（你的内容红线）——没填时调度器会拦下不往下跑，与 `twitter-ops` 初始化判定表一致；voice-guide 其余节留空只降质量、不阻塞。

另外两份**可以让 Claude 帮你生成**：

| 文件 | 怎么生成 |
|---|---|
| `performance-review/references/audience-profile.md` | 说「帮我分析账号数据」，或提供 Twitter Analytics 导出的 CSV |
| `performance-review/references/competitor-list.md` | 说「帮我找对标账号」，或自己按文件里的准入标准填 |

> 💡 `performance-review/references/` 下的 `vault.md`、`patterns.md` 是**产物文件**，随着你每周复盘自己长出来，初始为空是正常的。

### 填不出来怎么办

这三份文件里都写了**怎么得到答案**，不是只给你一张空表：

- **voice-guide** —— 有 30 条以上历史推文的话，说「**读一下我最近 50 条推文，帮我填 voice-guide**」，
  它从你的实际用词里归纳。这比自己想准得多：**你的语气不在你以为的样子里，在你已经发过的东西里。**
  没有历史推文的，文件里有六个引导问题（都是具体的，比如「你绝对不会说的话是什么」）。
- **operations-plan** —— 分阶段填。第一次只需要填「红线」和「每日配额」两项，
  定位和配比等跑过一周有实际产出了再回来填。
- **kol-targets** —— 说「帮我分析历史互动对象」，它统计你实际回复最多的账号，
  那些就是天然的 Tier 1 候选。

> 📌 **没有 Twitter list？** `config.md` 里给了一个公开示例 list（`main=2046422494643687464`）可以先拿去跑通，
> 但**它是示例不是默认**——约 17% 内容与市场无关、产权不在你手上，跑通一次后建议换成自己建的 list（理由 config.md 里写了）。

---

## 怎么用

### 跑整条流水线

| 你说 | 效果 |
|---|---|
| **「跑一轮」** | 自动模式——全程按预设规则决策，直接出终稿 |
| **「手动跑一轮」** | 手动模式——每个检查点停下来等你确认 |

两种模式**随时可切**：自动模式跑着的时候你发任何一句话，它就在当前节点停下来变成手动。

```
扫热点 → 选题排序 → ①选题、定角度 → 拉最新价格 → 写稿 → ②审稿 → 终稿
                     ⏸                                ⏸
```

### 单独用某一块

| 你说 | 干什么 |
|---|---|
| 「扫一下热点」 | 只看现在有什么值得说的 |
| 「今天发什么」 | 扫热点 + 选题排序 |
| 「帮我写推文：[主题]」 | 直接出稿 |
| 「把这篇拆成 Thread」 | 长文 → 推特线程 |
| 「突发：[事件]」 | 跳过常规流程，全速出稿 |
| 「今天该跟谁互动」 | 出互动计划 |
| 「看看我评论区」 | 评论分级 + 回复草稿 |
| 「竞对在发什么」 | 对标账号本周动作 |
| 「这周数据怎么样」 | 周复盘 + 优化建议 |

---

## 6 个 Skill

### 调度

| Skill | 作用 |
|---|---|
| **twitter-ops** | 串联所有环节，管模式切换、检查点、流程硬锁。**发布必须人工确认**这条红线在这里 |

### 内容生产

| Skill | 作用 | 触发 |
|---|---|---|
| **trend-scout** | 多路并行拉市场数据，产出结构化简报。**实时数据区和叙事区强制分开**——硬数字归硬数字，观点归观点 | 「扫一下热点」 |
| **topic-engine** | 热点 → 可写的角度，按时效/差异化/可信度打分排序 | 「今天发什么」 |
| **tweet-composer** | 出稿。三种模式：单条 / Thread 原创 / 长文拆 Thread | 「帮我写推文」 |

### 互动

| Skill | 作用 | 触发 |
|---|---|---|
| **engagement** | 两头都管：**Outbound** 找高价值帖去留评论，**Inbound** 给自己评论区分级并出回复 | 「今天该跟谁互动」「看看我评论区」 |

### 复盘

| Skill | 作用 | 触发 |
|---|---|---|
| **performance-review** | 周复盘：数据、诊断、优化建议，顺手把好稿子入素材库；也管对标账号监控——学手法，看自己在坐标系里的位置 | 「这周数据怎么样」「竞对在发什么」 |

---

## 几条设计取舍

**发布这一步永远不自动。** 所有模式最终都停在终稿，等你按发布。这不是能力问题，是刻意的——账号是你的。

**数据和观点强制分区。** trend-scout 的简报里，实时数据区只放能追溯到 API 的硬数字，新闻和 KOL 观点一律进叙事区并标注时间。混在一起最容易出的事故是：拿三小时前新闻里的涨跌幅当现价写进推文。

**写稿前会再拉一次价格。** 从扫热点到出稿之间可能过了十几分钟，行情已经变了。

**互动的两头合在一个 Skill 里。** 主动去别人那儿留评论和守自己评论区，用的是同一套目标筛选逻辑和同一套写法库，拆开只会写两遍。

**破坏性动作绝不建在没定义的标准上。** 砍稿、砍候选这类不可逆动作，只要依赖的阈值/口径在配置里查不到，一律「只标注不执行」——不拿自己编的标准去砍真东西。

---

## 已知限制

- **只覆盖单账号运营。** 多账号矩阵、跨平台分发不在范围内
- **互动与复盘模块需要你先填名单**——没有 KOL 目标和对标账号，这两块跑不出东西
- **数据源单一。** 全部依赖 Followin MCP，它挂了整条链路就停
- **输出是终稿不是发布。** 没有自动发推能力，也不打算加

> **数据源的已知坑**记在仓库根 [`references/followin-mcp-caveats.md`](../references/followin-mcp-caveats.md)（N-47~N-58 是这套 Twitter 工作流端到端实跑时积累的：字段可空性、端点行为差异、命名不一致等——这些只有真调 API 才暴露；后续推特相关的坑见 N-89 / N-178 / N-182 / N-186 / N-189：search 时间窗不严格、转推带原推时间、list 每页只显示 20 条等）。

## License

MIT
