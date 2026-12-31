#!/usr/bin/env python3
"""
filter_tweets.py — Stock KOL Watch Step 3 固化脚本（framework v1.6）

把 mcp__followin__twitter(action="user_tweets") 的 tool-result dump 过滤成
窗口内 digest（markdown），供日报提炼。取代每批重写的内联 Python。换别的 tweet MCP 时只需改 find_tweets()/parse_dt() 对应字段。

用法:
    python3 scripts/filter_tweets.py \
        --cutoff 2026-06-10T02:12:00Z \
        --out /tmp/digest_0610b2.txt \
        /path/to/tool-results/mcp-followin-twitter-1781087*.txt

行为（实战定型）:
  - 递归扫 JSON 找 tweet 对象（有 text + created_at 即算）
  - 每个文件按 author.screen_name 多数票识别主账号（并行调用顺序可能错位）
  - 只保留: 主账号本人 + created_at >= cutoff + 去重（**跨文件共享 seen**，同账号被重试/
    分页成多个 dump 时不重复；无 tweet id 的源退回 作者+时间+正文 指纹，不会静默丢推）
  - 每条输出: UTC + 本地双时间戳 + [RT @x]/[QT @x: 摘要]/[reply]/[⚠️截断] 标记 + 原推 URL + 正文
    （本地时区默认取本机；跨时区跑用 --tz-offset 8 --tz-label SGT 显式指定）
  - [⚠️截断]：推文带 content_truncated=true（2026-10-08 实测：user_tweets 默认 verbosity=standard
    把正文截在 600 字，detail 截在 2000 字）——见标即知不是全文
  - [⚠️被引原文截断]：外层也带 content_truncated=true，但本人正文远没到上限、是被引 / 被转的原文被截
    （2026-10-08 正式端实测 4 例：本人正文 50 / 140 / 706 字，被引原文 2000 字）——本人这条是全的，重拉没用
  - 跳过 data.pin_tweet（置顶推常是几个月前的旧推，混进来会让"窗口未回溯"告警永远不响）
  - stderr 打印 digest 字符数与账号数，并直接给出是否外包（Step 3：≥8 个账号或 ≥25K 字符 → 派 reader）+ 每账号 in-window 计数（直接喂 Step 2 覆盖表）；
    空 dump 单列，提示查账号状态；窗口跨本地 0 点时按本地日期分列条数（拆日报用）
  - 2026-12-20 起 twitter 上游换成 TwtAPI，返回改成扁平 results[]（snake_case 字段）：
    脚本直接读新字段（screen_name / created_at …），并剔掉混进推文列表的账号资料记录。
    12-20 以前的旧格式 dump 不再支持（兼容层 tw_compat.py 已于 2026-12-30 删掉）。
  - [显示截断]：dump 的 meta.warnings 带 local_display_truncated（"showing 20/N fetched"）
    = 上游这一页取到 N 条、只显示 20 条，被省掉的 N−20 条翻页也拿不回 → stderr 按账号汇总，
    覆盖表照实写「省掉 ≤N−20 条」（整页的数，不一定都在窗口内），条数一律是下限；同一页重试多份 dump 按 next_cursor 只计一次

schema 变了 → 改这个脚本，不要回退到内联重写。
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import re

DT_FORMATS = (
    "%a %b %d %H:%M:%S %z %Y",       # X API classic
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S%z",           # ISO 带偏移，如 2026-07-27T08:00:00+08:00
    "%Y-%m-%d %H:%M:%S",
)


def parse_dt(s):
    if not s:
        return None
    for fmt in DT_FORMATS:
        try:
            d = datetime.strptime(s, fmt)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def parse_cutoff(s):
    d = parse_dt(s)
    if d is None:
        sys.exit(f"bad --cutoff: {s!r} (want e.g. 2026-06-10T02:12:00Z)")
    return d


def find_tweets(obj, out, in_tweet=False):
    """递归收集疑似 tweet 的 dict，并标记它是不是嵌在另一条推文里（RT/QT 的被引原文）。
    ⚠️ 必须区分：自引（QT 自己旧推）时嵌套推文的 author 也等于主账号，
    不区分就会把旧推当成本窗口新推，也会让窗口回溯检查失效。"""
    if isinstance(obj, dict):
        if ("text" in obj or "full_text" in obj) and (
            "createdAt" in obj or "created_at" in obj
        ):
            obj["_nested"] = in_tweet
            out.append(obj)
            in_tweet = True
        for k, v in obj.items():
            if k == "pin_tweet":
                continue      # 置顶推不是时间线条目（见文件头）
            find_tweets(v, out, in_tweet)
    elif isinstance(obj, list):
        for v in obj:
            find_tweets(v, out, in_tweet)


def author_of(t):
    a = t.get("author") or {}
    return a.get("screen_name") or a.get("userName") or t.get("screen_name")


def local_day(d, offset_hours):
    """推文的本地日期（YYYY-MM-DD）——跨本地 0 点的批次按它拆进各自日期的日报。"""
    loc = d.astimezone() if offset_hours is None else d + timedelta(hours=offset_hours)
    return loc.strftime("%Y-%m-%d")


def local_ts(d, offset_hours, label):
    """第二时戳。offset_hours=None → 用本机本地时区。"""
    if offset_hours is None:
        loc = d.astimezone()
        return f"{label} {loc.strftime('%m-%d %H:%M')}"
    return f"{label} {(d + timedelta(hours=offset_hours)).strftime('%m-%d %H:%M')}"


def dedupe_key(t, author):
    """去重键。⚠️ 没有 id 时不能全用 None——否则同账号的无 id 推文会被当成重复静默丢光。"""
    tid = t.get("id") or t.get("id_str") or t.get("rest_id") or t.get("tweet_id")
    if tid:
        return f"id:{tid}"
    text = (t.get("text") or t.get("full_text") or "")[:120]
    created = t.get("createdAt") or t.get("created_at") or ""
    return f"fallback:{author}|{created}|{text}"


def nested(t, *keys):
    """取嵌套推文。⚠️ 同一 API 家族里 snake_case 和 camelCase 都出现过——两种都查，
    只查一种会静默丢掉全部 RT/QT 标记（实测 followin 用的是 retweeted_tweet/quoted_tweet）。"""
    for k in keys:
        v = t.get(k)
        if isinstance(v, dict) and v:
            return v
    return None


CAPS = {"concise": 200, "standard": 600, "detail": 2000}   # 推文正文字数上限（N-172）
READER_MIN_ACCOUNTS = 8     # Step 3 外包阈值：账号数 ≥8 或 digest ≥25K 字符（2026-10-09 用户拍板）
READER_MIN_CHARS = 25_000


def mark_of(t, cap=None):
    mark = ""
    rt = nested(t, "retweeted_tweet", "retweetedTweet", "retweeted_status")
    qt = nested(t, "quoted_tweet", "quotedTweet")
    if rt or t.get("type") == "retweet":
        mark = f"[RT @{author_of(rt or {}) or '?'}]"
    elif qt or t.get("is_quote_status"):
        qa = author_of(qt or {}) or "?"
        qtext = ((qt or {}).get("text") or "")[:160].replace("\n", " ")
        self_mark = "自引 " if qa == author_of(t) else ""
        mark = f"[{self_mark}QT @{qa}: {qtext}]"
    if t.get("isReply") or t.get("in_reply_to_status_id") or t.get("inReplyToId"):
        mark = "[reply]" + mark
    if t.get("content_truncated"):
        inner = rt or qt or {}
        own_len = len(t.get("text") or t.get("full_text") or "")
        # 外层的标也会被"被引原文截断"点亮：本人正文明显没到上限 + 被引原文自己带标 → 只是原文被截
        if inner.get("content_truncated") and cap and own_len < cap * 0.95:
            mark += "[⚠️被引原文截断]"
        else:
            mark += "[⚠️截断]"
    return mark


def dump_verbosity(data):
    """dump 顶层 meta.verbosity（正式端 / followdao-test 都回显，2026-10-08 实测）；取不到返回 None。"""
    meta = data.get("meta") if isinstance(data, dict) else None
    return (meta or {}).get("verbosity")


def process_file(path, cutoff, seen):
    """返回 (main_author, rows, earliest_dt)；rows = [(dt, text, mark, url), ...] 时间正序。
    读不了 / 没有任何推文的 dump 返回 (None, [], None)——⚠️ 三个出口必须同形，
    否则一个空 dump（0 条推文的页、或整页都是推荐账号资料）就让整批脚本崩掉。
    seen 由调用方跨文件共享——同一账号被重试/分页成多个 dump 时不重复计。
    本文件的显示截断 (显示, 上游取到) 放在 process_file.last_truncation（没有截断为 None）。"""
    process_file.last_truncation = None
    process_file.last_page_key = None
    process_file.last_users_only = False
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"  !! {path}: {e}", file=sys.stderr)
        return None, [], None
    meta = (data.get("meta") or {}) if isinstance(data, dict) else {}
    for w in meta.get("warnings") or []:
        m = re.search(r"showing (\d+)/(\d+) fetched", str(w.get("message", "") if isinstance(w, dict) else w))
        if m:
            process_file.last_truncation = (int(m.group(1)), int(m.group(2)))
            break
    process_file.last_page_key = (meta.get("filters_applied") or {}).get("next_cursor")
    recs = data.get("results") if isinstance(data, dict) else None
    process_file.last_users_only = bool(recs) and isinstance(recs, list) and not any(isinstance(x, dict) and "text" in x for x in recs)
    verb = dump_verbosity(data)
    cap = CAPS.get(verb)
    tweets = []
    find_tweets(data, tweets)
    counts = Counter(a for a in (author_of(t) for t in tweets) if a)
    if not counts:
        return None, [], None
    main = counts.most_common(1)[0][0]
    rows, own_dts = [], []
    for t in tweets:
        if author_of(t) != main:
            continue
        if t.get("_nested"):
            continue          # 被引原文只作 [QT] 标记里的上下文，不当独立新推重复出一条
        cd = parse_dt(t.get("createdAt") or t.get("created_at"))
        if cd:
            own_dts.append(cd)   # 含窗口外——用来判断这份 dump 有没有回溯到 cutoff
        key = dedupe_key(t, main)
        if key in seen:
            continue
        seen.add(key)
        if not cd or cd < cutoff:
            continue
        text = (t.get("text") or t.get("full_text") or "").strip()
        tid = t.get("id") or t.get("id_str") or t.get("rest_id") or t.get("tweet_id")
        url = t.get("url") or t.get("twitterUrl") or (
            f"https://x.com/{main}/status/{tid}" if tid else "(无 tweet id)")
        rows.append((cd, text, mark_of(t, cap), url))
    rows.sort(key=lambda r: r[0])
    # 本文件里该账号最早一条（含窗口外）——调用方按账号跨文件取最小值判断回溯是否够
    process_file.last_verbosity = verb
    return main, rows, (min(own_dts) if own_dts else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", required=True,
                    help="窗口下界 UTC, e.g. 2026-06-10T02:12:00Z（取自 $VAULT/_last-pull.md）")
    ap.add_argument("--out", required=True, help="digest 输出路径")
    ap.add_argument("--tz-offset", type=float, default=None,
                    help="第二时戳的 UTC 偏移小时数（如 8 / -5）。不给 = 用本机本地时区")
    ap.add_argument("--tz-label", default=None,
                    help="第二时戳标签（如 SGT / EST）。不给 = 本机时区缩写")
    ap.add_argument("files", nargs="+", help="tool-result dump 文件（可 glob 展开）")
    args = ap.parse_args()

    label = args.tz_label or (
        f"UTC{args.tz_offset:+g}" if args.tz_offset is not None else (time.tzname[0] or "LOCAL")
    )

    cutoff = parse_cutoff(args.cutoff)
    chunks = []
    summary = []
    seen = set()          # 跨文件共享：同账号被重试/分页成多个 dump 时不重复
    merged = {}           # 主账号 → 累计条数（同账号多文件合并成一行覆盖表）
    earliest = {}         # 主账号 → 跨全部 dump 的最早一条（判断回溯够不够，翻页后自动消警）
    truncated = {}        # 主账号 → in-window 里带 [⚠️截断] 的条数
    by_day = {}           # 本地日期 → {主账号: 条数}（跨本地 0 点时按它拆日报）
    empty = []            # 读不了 / 没有任何推文的 dump
    not_detail = set()    # dump 回显的 verbosity 不是 detail 的主账号（正文截在 600 字，要重拉）
    dropped = {}          # 主账号 → [(显示, 上游取到), ...]：每页被上游显示截断省掉的条数（翻页拿不回）
    seen_pages = set()    # 已计过丢条数的页（按 next_cursor），同一页重试多份 dump 不重复计
    users_only = []       # 整页只有推荐账号资料、0 条推文的 dump（不是空号，是被挤掉了）
    for f in args.files:
        main_author, rows, first_dt = process_file(f, cutoff, seen)
        trunc = getattr(process_file, "last_truncation", None)
        pkey = getattr(process_file, "last_page_key", None)
        if main_author is None:
            if getattr(process_file, "last_users_only", False):
                users_only.append((Path(f).name, trunc))
            else:
                empty.append(Path(f).name)
            continue
        if trunc and trunc[1] > trunc[0] and not (pkey and pkey in seen_pages):
            dropped.setdefault(main_author, []).append(trunc)
            if pkey:
                seen_pages.add(pkey)
        if getattr(process_file, "last_verbosity", None) not in (None, "detail"):
            not_detail.add(main_author)
        if first_dt and (main_author not in earliest or first_dt < earliest[main_author]):
            earliest[main_author] = first_dt
        merged[main_author] = merged.get(main_author, 0) + len(rows)
        truncated[main_author] = truncated.get(main_author, 0) + sum("[⚠️截断]" in r[2] for r in rows)   # 只计本人正文被截
        chunks.append(f"\n\n########## @{main_author} ({len(rows)} in-window) ##########")
        for cd, text, mark, url in rows:
            day = by_day.setdefault(local_day(cd, args.tz_offset), {})
            day[main_author] = day.get(main_author, 0) + 1
            chunks.append(
                # UTC 必须带日期：本地自然日窗口必然跨两个 UTC 日（如 CST 08-03 00:00 = 08-02 16:00Z），
                # 只写 HH:MMZ 会让"22:09Z 是昨天还是今天"无法判断，违反"数据带源可回头验证"。
                f"\n--- {cd.strftime('%m-%d %H:%MZ')} / {local_ts(cd, args.tz_offset, label)} {mark} {url}\n{text}"
            )
    summary.extend(merged.items())
    summary.extend((f"?({name})", 0) for name in empty)

    digest = "\n".join(chunks) + "\n"
    Path(args.out).write_text(digest, encoding="utf-8")
    print(args.out)
    # Step 3 外包阈值按「字符」算，不是 wc -c 的字节（中文一字 3 字节，会把 13K 字符报成 23K）
    n_acc = len(merged) + len(empty)   # 本批拉取的账号数（含空 / 读不了的 dump——它们也是拉过的账号）
    outsource = n_acc >= READER_MIN_ACCOUNTS or len(digest) >= READER_MIN_CHARS
    print(f"--- digest {len(digest):,} 字符 · {n_acc} 个账号 → "
          + ("派 reader 子代理" if outsource else "主 agent 直读")
          + f"（≥{READER_MIN_ACCOUNTS} 个账号或 ≥{READER_MIN_CHARS:,} 字符就派，SKILL Step 3）---", file=sys.stderr)
    print("--- in-window counts（喂覆盖表）---", file=sys.stderr)
    for name, n in sorted(summary, key=lambda x: -x[1]):
        t = truncated.get(name, 0)
        lost = sum(m - s for s, m in dropped.get(name, []))
        print(f"  {name}: {'≥' if lost else ''}{n}" + (f"（其中 {t} 条 ⚠️截断）" if t else "")
              + (f"（⚠️ 上游显示截断，省掉 ≤{lost} 条未补）" if lost else ""), file=sys.stderr)
    if len(by_day) > 1:
        print("\n📅 本批跨本地 0 点 —— 按推文本地日期拆进各自日期的日报（SKILL「时间窗口」）：", file=sys.stderr)
        for day in sorted(by_day):
            acc = "、".join(f"@{a}×{n}" for a, n in sorted(by_day[day].items(), key=lambda x: -x[1]))
            print(f"  {day}: {sum(by_day[day].values())} 条（{acc}）", file=sys.stderr)
    if empty:
        print("\n⚪ 空 / 读不了的 dump：" + "、".join(empty) +
              "\n  → 按调用顺序对出是哪个账号。0 条推文不等于近况为空：覆盖表别直接标 ⚪，"
              "先用 user_info 查账号状态（results[0] 没有 id = 不存在或封号，N-90）", file=sys.stderr)
    if users_only:
        print("\n🧩 整页只有推荐账号资料、0 条推文的 dump（推文被挤掉了，不是空号，别按 N-90 查封号）：", file=sys.stderr)
        for name, tr in users_only:
            extra = f"，上游本页 {tr[1]} 条只显示 {tr[0]} 条" if tr and tr[1] > tr[0] else ""
            print(f"  {name}{extra} → 按调用顺序对出账号，翻下一页继续拉；覆盖表写下限", file=sys.stderr)
    if not_detail:
        print("\n✂️ 这些账号的 dump 不是 verbosity=\"detail\"（正文截在 600 字）→ 加 detail 重拉："
              + "、".join(f"@{a}" for a in sorted(not_detail)), file=sys.stderr)
    if any(truncated.values()):
        print("\n✂️ 有本人正文被截断的推文（标 [⚠️截断]）：已是 detail 的 = 2000 字上限，关键数字回原推 URL 核对；"
              "[⚠️被引原文截断] 只是被引 / 被转的原文不全，本人正文是全的，不用重拉", file=sys.stderr)
    if dropped:
        print("\n🕳️ 上游显示截断（每页只显示 20 条，其余丢弃，下一页游标也拿不回）——"
              "覆盖表照实写「⚠️ 上游显示截断，省掉 ≤N 条」，条数写下限，不许写「该时段没发」，不用重拉。"
              "N 是整页省掉的数，不一定都在窗口内，也可能含推荐账号资料：",
              file=sys.stderr)
        for name in sorted(dropped):
            pages = "、".join(f"{s}/{m}" for s, m in dropped[name])
            lost = sum(m - s for s, m in dropped[name])
            print(f"  @{name}: {len(dropped[name])} 页（{pages}）共省掉 ≤{lost} 条", file=sys.stderr)
    warns = sorted((n, d) for n, d in earliest.items() if d > cutoff)
    if warns:
        print("\n🚨 窗口未回溯到 cutoff —— 这些账号有推文被静默漏掉，必须翻页补拉"
              f"（cutoff={cutoff.strftime('%Y-%m-%dT%H:%M:%SZ')}）：", file=sys.stderr)
        for name, first_dt in warns:
            print(f"  ⚠️ @{name}: 已拉到的最早一条 {first_dt.strftime('%Y-%m-%dT%H:%M:%SZ')} 仍晚于 cutoff"
                  f" → 用 meta.filters_applied.next_cursor 再拉一页（其余参数不变），连同已有 dump 一起重跑本脚本"
                  f"（翻页返回空数组 = 已到底，这条告警可忽略；N-91：has_next_page 不可信。"
                  f"翻页只把窗口往前推，被显示截断省掉的那些仍补不回）", file=sys.stderr)


if __name__ == "__main__":
    main()
