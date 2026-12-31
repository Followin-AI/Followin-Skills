#!/usr/bin/env python3
"""把 references/shared/*.md（母本）写回各 Skill 里同名的块。
块的样子： <!-- 母本:内部人 --> … <!-- /母本:内部人 -->
改规则只改母本，然后跑  python3 tools/sync-shared.py 。
--check：只比对，不一致就列出来并返回 1（提交前的检查用）。"""
import re, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parent.parent
master = {p.stem: p.read_text(encoding="utf-8").strip() for p in (root / "references/shared").glob("*.md")}
check, bad, used = "--check" in sys.argv, [], {k: 0 for k in master}
files = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard", "--", "*.md"], cwd=root, capture_output=True, text=True).stdout.split("\n")
for f in filter(None, files):
    p = root / f
    if not p.is_file() or f.startswith("references/shared/"): continue
    s = p.read_text(encoding="utf-8")
    if "<!-- 母本:" not in s: continue
    opens, closes = re.findall(r"<!-- 母本:(\S+) -->", s), re.findall(r"<!-- /母本:(\S+) -->", s)
    if opens != closes: bad.append(f"{f}: 块的开头和结尾对不上"); continue
    if set(opens) - set(master): bad.append(f"{f}: 没有这份母本 {set(opens) - set(master)}"); continue
    for k in opens: used[k] += 1
    t = re.sub(r"<!-- 母本:(\S+) -->\n.*?\n?<!-- /母本:\1 -->", lambda m: f"<!-- 母本:{m[1]} -->\n{master[m[1]]}\n<!-- /母本:{m[1]} -->", s, flags=re.S)
    if t == s: continue
    if check: bad.append(f"{f}: 和母本不一致")
    else: p.write_text(t, encoding="utf-8"); print("已更新", f)
bad += [f"references/shared/{k}.md: 没有任何 Skill 在用" for k, n in used.items() if not n]
if bad: print("\n".join("❌ " + b for b in bad) + "\n改规则只改 references/shared/，再跑 python3 tools/sync-shared.py"); sys.exit(1)
print("母本一致：" + "、".join(f"{k}×{n}" for k, n in used.items()))
