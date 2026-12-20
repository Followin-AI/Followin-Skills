#!/usr/bin/env python3
"""tw_compat — Followin MCP `twitter` 工具新旧返回格式兼容层（2026-12-20 立）。

背景：twitterapi.io 2026-12-19 停服，Followin 正式端 twitter 工具改用 TwtAPI 做上游。
返回从「twitterapi.io 原始结构」变成「扁平精简记录」：

  旧（twitterapi.io 透传）                      新（TwtAPI 精简）
  results[0].data.tweets[] / results[0].tweets   results[]（每条一个推文 / 用户记录）
  author.userName / author.followers             author.screen_name / author.followers_count
  createdAt / likeCount / viewCount(int)         created_at / favorite_count / view_count(str)
  isReply / inReplyToId / conversationId         in_reply_to_status_id / conversation_id
  quoted_tweet / retweeted_tweet（同名）          quoted_tweet / retweeted_tweet（同名）

时间串格式两边相同（"Sun Dec 20 03:29:25 +0000 2026"）。

用法（读 dump 的入口处一行）：
    from tw_compat import iter_tweets, iter_users, legacy_tweet, to_legacy_tweets_payload
    for t in iter_tweets(payload):   # 新旧格式都吐出旧字段名的推文 dict
        ...
    payload = to_legacy_tweets_payload(payload)   # 需要整份旧结构（results[0].data.tweets）时

已知上游问题（2026-12-20 实测，不在本模块里能修）：
- user_tweets 一页上游取 N 条（实测 28~41，不固定）、只显示 20 条，被省掉的下一页游标拿不回；
  且显示的 20 个位置里会混进「用户资料」记录（没有 text），真推文被挤掉。
  本模块把这类记录从推文里剔掉（iter_tweets 只吐有 text 的记录），但被挤掉的推文补不回来。
- 文本按 verbosity 截断：standard=600、detail=2000 字；截断的记录带 content_truncated=true。
"""

import json

__all__ = ["is_compact", "iter_records", "iter_tweets", "iter_users", "legacy_tweet",
           "legacy_user", "to_legacy_tweets_payload", "display_truncation", "next_cursor"]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def is_compact(d):
    """新格式：results 是 list，且元素本身就是推文/用户记录（没有 data / tweets 包装）。"""
    if not isinstance(d, dict):
        return False
    r = d.get("results")
    if not isinstance(r, list) or not r:
        return False
    x = r[0]
    return isinstance(x, dict) and "data" not in x and "tweets" not in x and (
        "text" in x or "screen_name" in x or "user_id" in x or "author" in x or "rank" in x)


def iter_records(d):
    """新格式的原始记录列表；旧格式返回空。"""
    return list(d.get("results") or []) if is_compact(d) else []


def _is_tweet(x):
    return isinstance(x, dict) and "text" in x and "id" in x


def _is_user(x):
    return isinstance(x, dict) and "screen_name" in x and "text" not in x


def legacy_user(u):
    """新格式用户 → twitterapi.io 风格（保留原字段，补旧字段名）。已是旧格式原样返回。"""
    if not isinstance(u, dict) or "userName" in u:
        return u
    o = dict(u)
    o.update({
        "type": "user",
        "userName": u.get("screen_name"),
        "id": str(u.get("id") or ""),
        "name": u.get("name"),
        "isBlueVerified": bool(u.get("is_blue_verified")),
        "isVerified": bool(u.get("verified")),
        "followers": _int(u.get("followers_count")),
        "following": _int(u.get("following_count")),
        "statusesCount": _int(u.get("tweets_count")),
        "description": u.get("description") or "",
        "location": u.get("location") or "",
        "createdAt": u.get("created_at"),
        "url": f"https://x.com/{u.get('screen_name')}" if u.get("screen_name") else None,
    })
    return o


def legacy_tweet(t):
    """新格式推文 → twitterapi.io 风格（递归处理被引/被转）。已是旧格式原样返回。"""
    if not isinstance(t, dict) or "createdAt" in t or "likeCount" in t:
        return t
    a = legacy_user(t.get("author") or {})
    sn = (a or {}).get("userName")
    tid = str(t.get("id") or "")
    irt = t.get("in_reply_to_status_id") or t.get("in_reply_to_status_id_str")
    o = dict(t)
    o.update({
        "type": "tweet",
        "id": tid,
        "url": f"https://x.com/{sn}/status/{tid}" if sn and tid else None,
        "twitterUrl": f"https://twitter.com/{sn}/status/{tid}" if sn and tid else None,
        "text": t.get("text") or "",
        "createdAt": t.get("created_at"),
        "lang": t.get("lang"),
        "likeCount": _int(t.get("favorite_count")),
        "retweetCount": _int(t.get("retweet_count")),
        "replyCount": _int(t.get("reply_count")),
        "quoteCount": _int(t.get("quote_count")),
        "viewCount": _int(t.get("view_count")),
        "bookmarkCount": _int(t.get("bookmark_count")),
        "conversationId": str(t.get("conversation_id") or tid),
        "isReply": bool(irt),
        "inReplyToId": str(irt) if irt else None,
        # 新格式没有被回复者的用户名/用户 id；需要时用 tweets_by_ids 查 inReplyToId
        "inReplyToUsername": t.get("in_reply_to_screen_name"),
        "inReplyToUserId": t.get("in_reply_to_user_id"),
        "author": a,
        "contentTruncated": bool(t.get("content_truncated")),
    })
    for k in ("quoted_tweet", "retweeted_tweet"):
        if isinstance(t.get(k), dict):
            o[k] = legacy_tweet(t[k])
    return o


def _legacy_containers(d):
    """旧格式里可能放推文列表的位置（user_tweets: results[0].data.tweets；search 等: results[0].tweets）。"""
    out = []
    r = d.get("results") if isinstance(d, dict) else None
    heads = r if isinstance(r, list) else ([r] if isinstance(r, dict) else [])
    for h in heads:
        if not isinstance(h, dict):
            continue
        for c in (h.get("data") if isinstance(h.get("data"), dict) else None, h):
            if isinstance(c, dict):
                for key in ("tweets", "replies", "thread", "users", "followers", "followings"):
                    if isinstance(c.get(key), list):
                        out.append((key, c[key]))
    return out


def iter_tweets(d):
    """新旧格式通吃：吐出旧字段名的推文 dict。新格式里的用户资料、趋势等非推文记录剔掉。"""
    if is_compact(d):
        return [legacy_tweet(x) for x in d["results"] if _is_tweet(x)]
    out = []
    for key, lst in _legacy_containers(d):
        if key in ("tweets", "replies", "thread"):
            out.extend(x for x in lst if isinstance(x, dict))
    return out


def iter_users(d):
    """新旧格式通吃：吐出旧字段名的用户 dict（followers / followings / 搜人 / user_info 等）。"""
    if is_compact(d):
        return [legacy_user(x) for x in d["results"] if _is_user(x)]
    out = []
    for key, lst in _legacy_containers(d):
        if key in ("users", "followers", "followings"):
            out.extend(x for x in lst if isinstance(x, dict))
    r = d.get("results") if isinstance(d, dict) else None
    if isinstance(r, list):  # 旧 user_info: results[0].data 是用户资料
        for h in r:
            if isinstance(h, dict) and isinstance(h.get("data"), dict) and "userName" in h["data"]:
                out.append(h["data"])
    return out


def to_legacy_tweets_payload(d):
    """新格式 → 旧 user_tweets 结构 {results:[{code:0,data:{tweets:[...]}}], meta}；旧格式原样返回。
    给只认 results[0].data.tweets 的老脚本用。meta（含 warnings / next_cursor）原样保留。"""
    if not is_compact(d):
        return d
    return {"results": [{"code": 0, "data": {"pin_tweet": None, "tweets": iter_tweets(d)}}],
            "meta": d.get("meta"), "_tw_compat": "twtapi-compact→legacy"}


def next_cursor(d):
    """新旧格式的下一页游标（新：meta.filters_applied.next_cursor）。"""
    m = (d.get("meta") or {}) if isinstance(d, dict) else {}
    fa = m.get("filters_applied") or {}
    if fa.get("next_cursor"):
        return fa["next_cursor"]
    r = d.get("results") if isinstance(d, dict) else None
    if isinstance(r, list) and r and isinstance(r[0], dict):
        h = r[0]
        data = h.get("data") if isinstance(h.get("data"), dict) else {}
        return h.get("next_cursor") or data.get("next_cursor")
    return None


def display_truncation(d):
    """meta.warnings 里的「showing X/N fetched」⇒ (X, N)；没有截断返回 None。"""
    import re
    for w in ((d.get("meta") or {}).get("warnings") or []) if isinstance(d, dict) else []:
        # Followin 有的工具把 warning 写成纯字符串（如 "no_research_reports"），别假设一定是 dict
        msg = w.get("message", "") if isinstance(w, dict) else w
        m = re.search(r"showing (\d+)/(\d+) fetched", str(msg))
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        d = json.load(open(p))
        tw, us = iter_tweets(d), iter_users(d)
        print(p, "compact" if is_compact(d) else "legacy", f"tweets={len(tw)} users={len(us)}",
              "trunc=%s" % (display_truncation(d),), "cursor=%s" % bool(next_cursor(d)))
        if tw:
            t = tw[0]
            print("  ", t["author"]["userName"], t["createdAt"], t["isReply"], t["likeCount"], t["url"])
