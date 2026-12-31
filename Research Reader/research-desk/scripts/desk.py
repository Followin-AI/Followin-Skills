#!/usr/bin/env python3
"""研报台取数后的机械活：认块、机构归一、去重、分层、目标价统计、催化剂日期、产业链清洗、内部人计数。
只整理不下结论。只用标准库，不联网。

  python3 desk.py cards --ticker NVDA 第1页.txt 第2页.txt [--view readout|audit|timeline|chain|all]
          [--earnings 上次财报日] [--next-earnings 下次财报预估日] [--price 现价] [--consensus 中位,最低,最高] [--horizon 180] [--today YYYY-MM-DD]
  python3 desk.py signal 信号返回.txt [--today YYYY-MM-DD]
"""
import argparse, calendar, collections, json, re, statistics, sys
from datetime import date, timedelta

# ---------- 读取 ----------
def load(path):
    j = open(path, encoding='utf-8').read()
    for _ in range(6):                                     # 兼容 [{type:text,text:"…"}] 与 {"result":…} 外壳
        if isinstance(j, str):
            try: j = json.loads(j)
            except ValueError: sys.exit(f'读不懂 {path}：不是 JSON，多半是报错文本：{j[:120]}')
        elif isinstance(j, list) and j and isinstance(j[0], dict) and 'text' in j[0]: j = j[0]['text']
        elif isinstance(j, dict) and 'results' not in j and 'content' in j: j = j['content']
        elif isinstance(j, dict) and 'results' not in j and 'result' in j: j = j['result']
        else: break
    if not isinstance(j, dict) or 'results' not in j: sys.exit(f'读不懂 {path}：没有 results')
    return j
def D(s):
    try: return date.fromisoformat((s or '')[:10])
    except ValueError: return None
def cut(s, n):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    return s if len(s) <= n else s[:n] + '…'
def num(v): return f'{v:,.2f}'.rstrip('0').rstrip('.') if isinstance(v, (int, float)) else str(v)

# ---------- 机构、标题 ----------
INST = [(r'^morgan stanley', 'Morgan Stanley'), (r'^(j\.?\s?p\.?\s?morgan|jpmorgan)', 'J.P. Morgan'),
        (r'^(bofa|b of a|bank of america|merrill)', 'BofA'), (r'^citi(group|bank| |$)', 'Citi'), (r'^goldman', 'Goldman Sachs'),
        (r'^ubs', 'UBS'), (r'^(sanford c\.? )?bernstein', 'Bernstein'), (r'^barclays', 'Barclays'), (r'^deutsche', 'Deutsche Bank'),
        (r'^nomura', 'Nomura'), (r'^hsbc', 'HSBC'), (r'^jefferies', 'Jefferies'), (r'^wells fargo', 'Wells Fargo'), (r'^macquarie', 'Macquarie')]
def inst(s):
    t = (s or '').strip()
    for rx, name in INST:
        if re.search(rx, t.lower()): return name
    return re.sub(r'[,\s]+(& co\.?|llc|l\.l\.c\.|inc\.?|ltd\.?|plc|securities|research|equity research|global research)+$', '', t, flags=re.I) or '机构未标'
def series(title):
    t = re.sub(r'\bv\d+\b|\bupdate\b|\(?\b20\d\d\b\)?', '', (title or '').lower())
    return re.sub(r'[^a-z0-9\u4e00-\u9fff]+', ' ', t).strip()
QUICK = re.compile(r'first take|quick take|quick look|first look', re.I)
ERRATUM = re.compile(r'erratum|correction', re.I)
def tp(c, k='new'):
    v = (c.get('matched_asset_target_price') or {}).get(k)
    return v if isinstance(v, (int, float)) and v > 0 else None
# 目标价带着自己的币种，快照是本代码的报价币种；两边不同就不比
HOME = {s: k for k, ss in {'EUR': 'AS PA DE F MI MC BR HE LS VI IR', 'GBp': 'L', 'CHF': 'SW', 'SEK': 'ST', 'DKK': 'CO', 'NOK': 'OL', 'TWD': 'TW TWO', 'JPY': 'T',
        'HKD': 'HK', 'KRW': 'KS KQ', 'CNY': 'SS SZ', 'CAD': 'TO V', 'AUD': 'AX', 'INR': 'NS BO', 'SGD': 'SI'}.items() for s in ss.split()}
ALIAS = {'NT$': 'TWD', 'HK$': 'HKD', 'US$': 'USD', 'RMB': 'CNY', 'CNH': 'CNY', 'GBX': 'GBp', '€': 'EUR', '£': 'GBP', '₩': 'KRW'}
def home(t):
    """代码的报价币种：没有后缀、或 BRK.B 这种股份类别是美元；认不出的后缀返回 None"""
    x = t.rsplit('.', 1)[1] if '.' in t else ''
    return HOME.get(x) or ('USD' if x in ('', 'A', 'B', 'C') else None)
def ccy(c):
    """目标价的币种：先信 currency 字段，没有再从原文认，都没有返回 None"""
    t = c.get('matched_asset_target_price') or {}; k = str(t.get('currency') or '').strip()
    if not k:
        m = re.search('|'.join(map(re.escape, [*ALIAS, *sorted({*HOME.values(), 'USD', 'GBP'})])), str(t.get('text') or '')); k = m[0] if m else ''
    return ALIAS.get(k, k) or None
def unit(k): return '' if k == 'USD' else f' {k}' if k else '（币种未标）'
def money(c): return num(tp(c)) + unit(ccy(c))
def richness(c): return sum(v for v in (c.get('detail_sections') or {}).values() if isinstance(v, int))

def collect(paths, ticker):
    """认块（逐块比 query_ticker）＋按 event_id 与「机构+标题+日期」去重"""
    cards, seen, blocks, pages, dup, snap = [], set(), [], [], 0, None
    for p in paths:
        j = load(p); res = j['results']; meta = j.get('meta') or {}
        for s in ((res.get('market') or {}).get('snapshot') or []):
            if s.get('symbol') == ticker: snap = snap or s
        bs = (res.get('fundamentals') or {}).get('research_reports')
        if bs is None: sys.exit(f'{p} 里没有 research_reports：问法里要带 "research reports"')
        n, last = 0, None
        for b in bs:
            q = b.get('query_ticker') or b.get('ticker')
            blocks.append(q)
            if q != ticker: continue
            for c in (b.get('subject_reports') or []) + (b.get('mention_reports') or []):
                n += 1; last = min(filter(None, [last, c.get('report_date')]), default=None)
                c['_i'] = inst(c.get('institution'))
                k = (c['_i'], (c.get('report_title') or '').strip().lower(), c.get('report_date'))
                if c.get('event_id') in seen or k in seen: dup += 1; continue
                seen.update([c.get('event_id'), k]); cards.append(c)
        pg = (meta.get('pagination') or {}).get('fundamentals.research_reports') or {}
        if any((b.get('query_ticker') or b.get('ticker')) == ticker for b in bs): pages.append((n, last, bool(pg.get('has_more')), pg.get('next_cursor')))
    cards.sort(key=lambda c: c.get('report_date') or '', reverse=True)
    return cards, blocks, pages, dup, snap

def merge_same_day(subs):
    """同机构同日：勘误版优先；目标价相同（或一方没有）→ 留信息多的；目标价不同 → 留 old==另一篇 new 的后发版，分不出就两价并列、算 1 家"""
    out, notes = [], []
    g = collections.OrderedDict()
    for c in subs: g.setdefault((c['_i'], c.get('report_date')), []).append(c)
    for (i, d), cs in g.items():
        if len(cs) == 1: out.append(cs[0]); continue
        priced = [c for c in cs if tp(c)]
        if not priced or len({ccy(c) for c in priced} - {None}) > 1:       # 同日两版币种不同：不是改价，各留各的
            out.extend(cs); continue
        err = [c for c in priced if ERRATUM.search(c.get('report_title') or '')]
        vals = {tp(c) for c in priced}
        if err: keep = err[0]
        elif len(vals) == 1: keep = sorted(priced, key=lambda c: (bool(QUICK.search(c.get('report_title') or '')), -richness(c)))[0]
        else:
            later = [c for c in priced if tp(c, 'old') in vals - {tp(c)}]
            keep = later[0] if len(later) == 1 else priced[0]
            if len(later) != 1: keep['_both'] = sorted(vals)
        out.append(keep)
        for c in cs:
            if c is keep: continue
            if tp(c): notes.append(f'{i} {d}《{cut(c.get("report_title"),60)}》TP {money(c)} → 并入同日《{cut(keep.get("report_title"),60)}》')
            else: out.append(c)
    return out, notes

def action(s):
    t = (s or '').strip().lower()
    for k, v in (('reiterat', '维持'), ('maintain', '维持'), ('upgrad', '上调'), ('downgrad', '下调'), ('initiat', '首次覆盖'), ('assum', '首次覆盖')):
        if t.startswith(k): return v
    return '未写' if not t else '其他'

# ---------- 催化剂日期：只分四类 ----------
MON = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
def eom(y, m): return date(y, m, calendar.monthrange(y, m)[1])
def yy(s): s = int(s); return s if s > 100 else 2000 + s
def Q(y, q): return date(y, 3 * q - 2, 1), eom(y, 3 * q)
def H(y, h): return date(y, 6 * h - 5, 1), eom(y, 6 * h)
def span(s):
    """一个规整的时间串 → (起, 止, 精度)；认不出返回 None"""
    s = re.sub(r'^CY', '', (s or '').strip()).rstrip('+')
    m = re.match(r'^(\d{4}-\d\d-\d\d)', s)
    if m and D(m[1]): return D(m[1]), D(m[1]), '日'
    m = re.match(r'^(\d{4})-?Q([1-4])$', s)
    if m: return (*Q(int(m[1]), int(m[2])), '季')
    m = re.match(r'^(\d{4})-?H([12])$', s)
    if m: return (*H(int(m[1]), int(m[2])), '半年')
    m = re.match(r'^(\d{4})-(0[1-9]|1[0-2])$', s)
    if m: y, k = int(m[1]), int(m[2]); return date(y, k, 1), eom(y, k), '月'
    m = re.match(r'^(\d{4})(-FY|-early|-late|-mid)?$', s, re.I)
    if m: y = int(m[1]); return date(y, 1, 1), date(y, 12, 31), '年'
def in_text(t):
    """time 原文里写明的所有期间（只认带年份的；财季 FQ / FY 不认）"""
    t = (t or '').replace('’', "'"); out = []
    t = re.sub(r"\bF\s?[1-4]?Q[1-4]?'?\d{2,4}|\b[1-4]QFY\d{2,4}\w?|\bFY\s?'?\d{2,4}\w?", ' ', t)
    def add(rx, f):
        nonlocal t
        for m in re.finditer(rx, t, re.I):
            try: out.append(f(m))
            except ValueError: pass
        t = re.sub(rx, ' ', t, flags=re.I)
    mon = r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?'
    add(r'(\d{4})-(\d\d)-(\d\d)', lambda m: (date(int(m[1]), int(m[2]), int(m[3])),) * 2)
    add(r"\b(20\d\d)E?\s?[-–—/]\s?'?(?:20)?(\d\d)E?\b", lambda m: (date(int(m[1]), 1, 1), date(2000 + int(m[2]), 12, 31)))
    add(mon + r'\s+(\d{1,2}),?\s+(\d{4})', lambda m: (date(int(m[3]), MON[m[1][:3].lower()], int(m[2])),) * 2)
    add(mon + r"[\s-]+'?(\d{4})", lambda m: (date(int(m[2]), MON[m[1][:3].lower()], 1), eom(int(m[2]), MON[m[1][:3].lower()])))
    add(r"\bC?([1-4])Q\s?'?(\d{4}|\d{2})", lambda m: Q(yy(m[2]), int(m[1])))
    add(r"\bQ([1-4])[\s-]*'?(\d{4}|\d{2})\b", lambda m: Q(yy(m[2]), int(m[1])))
    add(r"\b([12])H\s?'?(\d{4}|\d{2})", lambda m: H(yy(m[2]), int(m[1])))
    add(r"\bH([12])[\s-]*'?(\d{4}|\d{2})\b", lambda m: H(yy(m[2]), int(m[1])))
    add(r"(?:\bCY\s?'?|')(\d{2})(?!\d)", lambda m: (date(yy(m[1]), 1, 1), date(yy(m[1]), 12, 31)))
    add(r'(?<!\d)(20\d\d)(?!\d)', lambda m: (date(int(m[1]), 1, 1), date(int(m[1]), 12, 31)))
    return out
UNIT = {}
for _u, _ts in {'日': 'date datetime quarter_end approximate approximate_date event_relative relative_event',
                '月': 'month month_range reporting_period deadline deadline_month date_window year_end by_date',
                '季': 'quarter quarter_range', '半年': 'half half_year half_year_range',
                '年': 'year relative_year calendar_year fiscal_year early_year',
                '区间': 'range date_range year_range period multiple_periods week quarter_range',
                '财季': 'fiscal_quarter fiscal_period'}.items():
    for _t in _ts.split(): UNIT[_t] = _u
OPEN = {'ongoing', 'quarter_onward', 'open_ended', 'after', 'recurring'}
OPEN_RX = re.compile(r"\bsince\b|\bonwards?\b|\bsubsequent\b|\bthereafter\b|\band beyond\b|\bongoing\b", re.I)
EARN_RX = re.compile(r'earning|guidance|results|quarterly|\bprint\b|财报|业绩', re.I)
NUM = dict(couple=2, **dict(zip('one two three four five six seven eight nine ten twelve'.split(), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12])))
ORDER = ['日', '月', '季', '财季', '半年', '年', '区间']
def widen(d, u):
    if u == '月': return date(d.year, d.month, 1), eom(d.year, d.month)
    if u == '季': return Q(d.year, (d.month - 1) // 3 + 1)
    if u == '半年': return H(d.year, (d.month - 1) // 6 + 1)
    return date(d.year, 1, 1), date(d.year, 12, 31)

def when(cat, rep, today, horizon=180, last_earn=None, is_self=True, next_earn=None):
    """返回 (状态, 起, 止, 精度, 备注)。状态：已过期 / 窗口内 / 远期 / 不判。
    四类：①有结束日 → 看结束日；②自某日起、没有结束 → 永不判已过期；③没有可用日期 → 照抄原文；④终点说不清 → 不判，交给人看。"""
    ts = cat.get('time_std') or {}
    ty = re.sub(r'[\s-]+', '_', (ts.get('type') or '').strip().lower())
    sort, anchor, txt = (ts.get('sort') or '').strip(), (ts.get('anchor') or '').strip(), cat.get('time') or ''
    rd = D(rep); end_h = today + timedelta(horizon)
    earn = bool(EARN_RX.search(cat.get('type') or '') or re.search(r'\bresults\b|quarter(ly)?\W+(financial )?(earnings|results)', cat.get('event') or '', re.I))
    def out(a, b, p, note='', start_only=False, qend=None):
        if qend and is_self and next_earn and qend < next_earn <= qend + timedelta(60): b = next_earn; note = f'财报预估 {next_earn} 公布'
        if b < today: st = '已过期'
        elif a > end_h: st = '远期'
        elif b <= end_h or start_only: st = '窗口内'
        else: st = '窗口内' if a + (b - a) / 2 <= end_h else '远期'
        return st, a, b, p, note
    x = span(anchor) or span(sort)
    # ② 自某日起
    if ty in OPEN or (OPEN_RX.search(txt) and not re.search(r'\bthrough\b|\buntil\b', txt, re.I)):
        if ty not in ('ongoing', 'recurring') and x and x[0] > today: return out(x[0], x[1], x[2], '起始于', True)
        return '不判', None, None, '模糊', '周期性' if ty == 'recurring' else '已在进行'
    # ③ 没有可用日期
    if not sort or sort == '9999' or ty in ('as_of', 'conditional', 'earnings_event'):
        if earn and is_self and last_earn and rd and rd <= last_earn <= today:
            return '已过期', last_earn, last_earn, '日', '按上次财报日锚定'
        return '不判', None, None, '待锚定', '财报类，可能已发生' if earn else ''
    if ty.startswith('relative') and ty not in ('relative_event', 'relative_year') or ty == 'rolling_window':
        w = re.match(r'\s*(yesterday|today|tomorrow)\b', txt, re.I)
        if w and rd: d = rd + timedelta({'yesterday': -1, 'today': 0, 'tomorrow': 1}[w[1].lower()]); return out(d, d, '日')
        m = re.match(r'\s*next (week|month)\b', txt, re.I)
        if m and rd: return out(rd + timedelta(1), rd + timedelta(13) if m[1].lower() == 'week' else eom(rd.year + rd.month // 12, rd.month % 12 + 1), '区间', '自报告日起')
        m = re.search(r'next\s+(?:a\s+)?(\d+|' + '|'.join(NUM) + r')\s+(?:of\s+)?(day|week|month|quarter|year)', txt, re.I)
        if m and rd:
            n = int(m[1]) if m[1].isdigit() else NUM[m[1].lower()]
            return out(rd, rd + timedelta(int(n * {'day': 1, 'week': 7, 'month': 30.5, 'quarter': 91.5, 'year': 365}[m[2].lower()])), '区间', '自报告日起')
        if re.search(r'\d{4}-?[QH]\d', anchor) and x: return out(*x)
        return '不判', None, None, '模糊', ''
    if ty in ('event_relative', 'relative_event'):
        d = D(anchor)
        return out(d, d, '日') if d else ('不判', None, None, '模糊', '')
    u = UNIT.get(ty)
    # 财季：sort 是季末月；结果约 45 天后公布
    if u == '财季' or re.search(r'FQ\d|FY\d*-?Q\d', f'{anchor} {sort}'):
        y = span(sort)
        if not y: return '不判', None, None, '财季', '财季，日期未核'
        return out(y[0], y[1] + timedelta(45), '财季', '该季财报日揭晓，日期未核', qend=y[1] if earn else None)
    if u is None: return '不判', None, None, '模糊', f'没见过的类型 {ts.get("type")}/{sort}'
    parts = [p for p in (span(q) for q in re.split(r'\s*/\s*|\s+to\s+|(?<=^\d{4})-(?=\d{4}$)', anchor)) if p]
    if len(parts) < 2: parts = [p for p in (span(q) for q in re.split(r'\s*/\s*', sort)) if p]
    words = in_text(txt)
    if u == '区间' or len(parts) >= 2:
        if len(parts) >= 2: return out(min(p[0] for p in parts), max(p[1] for p in parts), '区间')
        if words:
            a, b = min(w[0] for w in words), max(w[1] for w in words)
            if x and (a < x[0] <= b or x[0] < a <= today + timedelta(3650) and (a - x[0]).days <= 366 and x[0].year >= a.year): a = x[0]     # 「January and March 2027」原文只有后一个月带年份
            return out(a, b, '区间', '', bool(re.search(r'\bearly\b', txt, re.I)))
        if not x: return '不判', None, None, '模糊', ''
        if x[0] > today: return out(x[0], x[1], '区间', '终点以原文为准', True)
        return '不判', x[0], None, '区间', '终点说不清，看原文'
    # ① 有结束日
    src = span(anchor) if re.match(r'^\d{4}-?[QH]\d', anchor) else None
    src = src or span(sort) or span(anchor)
    if not src: return '不判', None, None, '模糊', f'认不出的写法 {sort}'
    a, b, p = src; raw = b; qe = None
    if u == '月' and words and re.search(r'\band\b|\bto\b|[-–/]', txt) and max(w[1] for w in words) > b: return out(a, max(w[1] for w in words), '区间')
    if u != '日':
        w = widen(b if u != '年' else a, u)
        if w[1] - w[0] > b - a: a, b, p = w[0], w[1], u
    note = {'quarter_end': '季末', 'approximate': '约', 'approximate_date': '约', 'deadline': '截止', 'deadline_month': '截止', 'by_date': '截止',
            'year_end': '截止', 'date_window': '截止', 'fiscal_year': '财年，起止以公司为准', 'early_year': '年初'}.get(ty, '')
    if earn and (p == '季' or p == '月' and re.search(r'-?Q\b|quarter', f"{txt} {cat.get('event')}", re.I)):
        qe = raw; b += timedelta(45); note = note or '业绩要到期末后约 45 天才公布'
    elif p == '月' and re.search(r'monthly\s+(net\s+)?(revenue|sales)|month(ly)?\W.{0,20}revenue|revenue.{0,20}\bmonth', f"{cat.get('type')} {cat.get('event')}", re.I):
        b += timedelta(10); note = note or '月营收，次月上旬公布'
    return out(a, b, p, note, ty == 'early_year', qend=qe)
def show(st, a, b, p, note, txt):
    if a is None: s = f'"{cut(txt, 50) or "未写时间"}"'
    elif p == '日': s = str(a)
    elif p == '月': s = f'{a:%Y-%m}'
    elif p == '季': s = f'{a.year}-Q{(a.month + 2) // 3}'
    elif p == '半年': s = f'{a.year}-H{1 if a.month < 7 else 2}'
    elif p == '年': s = str(a.year)
    elif p == '财季': s = f'"{cut(txt, 30)}"（季末约 {a:%Y-%m}）'
    else: s = f'{a}~{b or "?"}（"{cut(txt, 40)}"）'
    return s + (f'〔{note}〕' if note else '')

# ---------- 产业链 ----------
NOISE = re.compile(r'morning news|\bportfolio|\bquant|\bweekly|\bdaily|\bviews\b|roundup|cross.sector|\bmonitor\b|fund positioning|conviction|selloff|sell-off|newsletter|equity strategy|tech strategy|credit strategy|markets strategy|end of week|market intelligence|\bdiary\b|the 720|\bnavigator\b', re.I)
PARTIAL = re.compile(r'sector keys|tearsheet|semibytes|notes from|\btracker\b|preview|sector positioning|semiconductors weekly|shopping list|earnings review', re.I)
HARD = re.compile(r'\bthe 720\b|morning news|\bdiary\b|roundup|fund positioning|equity year ahead|asia economics|macro outlook|\bEM asia\b', re.I)          # 晨报、宏观展望：标题里带 preview 也不算行业报告
def gate(c):
    t = f"{c.get('report_title')} | {c.get('subject_name')}"
    if HARD.search(t): return '🚫'
    if PARTIAL.search(t): return '⚠️'
    return '🚫' if NOISE.search(t) else '✅'
def sec(s, names):
    if not s: return ['未指明']
    out = []
    for x in re.split(r'\s*,\s*', s):
        m = re.match(r'^(\d{1,4})\.HK$', x)
        if m: x = m[1].zfill(4) + '.HK'
        if x == 'GOOG': x = 'GOOGL'
        if not re.match(r'^[A-Z0-9]{1,7}([.\-][A-Z]{1,3})?$', x): x = names.get(x.lower(), f'「{x}」')
        out.append(x)
    return out
def firm(s): return re.sub(r'[^a-z0-9]', '', re.sub(r'\b(inc|corp|corporation|co|ltd|limited|plc|holdings?|company|adr|nv|n\.v\.|sa|ag|class [ab])\b\.?', '', (s or '').lower()))

# ---------- 输出 ----------
def cards_cmd(a):
    today = D(a.today) or date.today(); T = a.ticker; earn = D(a.earnings)
    cards, blocks, pages, dup, snap = collect(a.files, T)
    P = print
    if T not in blocks: sys.exit(f'返回里没有 {T} 的块，只有 {blocks}')
    subs = [c for c in cards if c.get('match_type') == 'subject']; mens = [c for c in cards if c.get('match_type') != 'subject']
    dates = lambda cs: f"{min(c['report_date'] for c in cs)}~{max(c['report_date'] for c in cs)}" if cs else '无'
    if earn: start = min(max(earn, today - timedelta(45)), today - timedelta(21)); why = f'财报日 {earn}，最短 21 天最长 45 天'
    else: start = today - timedelta(30); why = '没给财报日，按 30 天'
    oldest = min((c['report_date'] for c in cards), default='无')
    more = pages[-1][2]
    P(f'# {T} ｜ 今天 {today} ｜ {len(pages)} 页 {sum(p[0] for p in pages)} 张，去重 {dup} 张 → 专题 {len(subs)}（{dates(subs)}）／提及 {len(mens)}（{dates(mens)}）')
    P(f'翻页：最旧 {oldest}，{"还有下一页" if more else "已到尽头"}；印证窗口起点 {start}（{why}）→ {"窗口已翻满" if not more or (D(oldest) and D(oldest) < start) else "窗口没翻满，家数是下界"}')
    if more: P(f'下一页 cursor={pages[-1][3]}')
    if any(b != T for b in blocks): P(f'另有别的代码的块，已忽略：{sorted(set(b for b in blocks if b != T))}')
    if snap: P(f"快照：{snap.get('price')}{unit(home(T))}，昨收 {snap.get('previousClose')}，52 周 {snap.get('yearLow')}~{snap.get('yearHigh')}，{snap.get('as_of')}")
    if subs:
        gap = (today - D(max(c['report_date'] for c in subs))).days
        if gap > 21: P(f'⚠️ 最新专题距今 {gap} 天')
    V = a.view
    # 自身代码
    SELF = {T}
    for c in cards:
        mc = c.get('mention_context') or {}
        if mc.get('mention_ticker'): SELF.add(mc['mention_ticker'])
        for it in ((c.get('detail') or {}).get('affected_names') or {}).get('items') or []:
            al = it.get('_name_alias_ambiguous') or []
            if SELF & set(al): SELF |= set(al)
    if V in ('readout', 'all'): readout(a, today, earn, start, subs, mens, snap)
    if V in ('audit', 'all'): audit(subs, mens)
    if V in ('timeline', 'all'): timeline(a, today, earn, cards, subs, SELF)
    if V in ('chain', 'all'): chain(today, *[[c for c in cs if D(c['report_date']) >= today - timedelta(30)] for cs in (cards, mens)], SELF)

def readout(a, today, earn, start, subs, mens, snap):
    P = print; P('\n## 印证（只用专题报告）')
    kept, notes = merge_same_day(subs)
    win = [c for c in kept if D(c['report_date']) >= start]; old = [c for c in kept if D(c['report_date']) < start]
    pre = lambda c: bool(earn and (D(c['report_date']) < earn or re.search(r'preview|前瞻', c.get('report_title') or '', re.I) and D(c['report_date']) <= earn))
    use = [c for c in win if not (pre(c) and D(c['report_date']) == earn)]
    latest = {}
    for c in use:
        if tp(c) and c['_i'] not in latest: latest[c['_i']] = c
    here = (snap or {}).get('price'); price = a.price or here; hc = home(a.ticker)
    cons = [float(x) for x in a.consensus.split(',')] if a.consensus else None
    if hc != 'USD' and (a.price or cons):                                 # 接口不给非美股代码的全街目标价，手上有的只会是美股 / ADR 那边的美元数
        P(f'⚠️ {a.ticker} 不是美元报价，传入的现价 / 全街目标价按美元数处理，不用；现价只认返回自带的快照'); price, cons = here, None
    elif a.price and here and not .5 <= a.price / here <= 2:
        P(f'⚠️ 传入的现价 {a.price:g} 和本代码快照 {here:g} 对不上，多半是另一个上市地的币种：现价改用快照，全街目标价不比'); price, cons = here, None
    miss = [i for i, c in latest.items() if not ccy(c)]
    if miss: P(f'⚠️ 目标价没标币种，按 {hc or "不明"} 算：{"、".join(miss)}')
    groups = collections.OrderedDict()
    for i, c in latest.items(): groups.setdefault(ccy(c) or hc, []).extend((i, v) for v in (c.get('_both') or [tp(c)]))
    if len(groups) > 1: P(f'⚠️ 目标价币种不一（{"、".join(k or "不明" for k in groups)}），分开列，不混着比')
    for k, vals in groups.items():
        n = len({i for i, _ in vals}); xs = [v for _, v in vals]; same = bool(k) and k == hc; p = price if same else None
        if n >= 2:
            r = max(xs) / min(xs)
            P(f'有目标价 {n} 家：{num(min(xs))}–{num(max(xs))}{unit(k)}，中位 {num(statistics.median(xs))}，最高/最低 {r:.2f} 倍{" 🚨 超过 1.8 倍" if r > 1.8 else ""}' + (f'；较现价 {p} {min(xs)/p-1:+.1%}~{max(xs)/p-1:+.1%}' if p else ''))
        else: P(f'单家候选：{vals[0][0]} {num(vals[0][1])}{unit(k)}（离散比不适用）' + (f'，较现价 {vals[0][1]/p-1:+.1%}' if p else ''))
        if not same: P(f'  目标价是 {k or "不明币种"}，{a.ticker} 按 {hc or "不明币种"} 报价：不算涨幅，也不和全街目标价比')
        elif cons:
            med, lo, hi = cons
            lone = [i for i, v in vals if v > med * 1.3 and v >= hi * .95]
            for i, v in vals: P(f'  {i} {num(v)}：较全街中位 {med:g} {v/med-1:+.1%}' + ('，⚠️ 孤儿' if i in lone else '') + ('，落在全街区间外，大概率已过时' if v < lo or v > hi else ''))
            if len(lone) >= 2: P('  ≥2 家同时触发孤儿 → 判全街中位滞后，不是研报激进')
    if not groups: P('窗口内没有带目标价的专题报告' + ('；全部翻到的也没有专题 → 出简版卡' if not subs else ''))
    acts = {}
    for c in use:
        if c['_i'] not in acts and (c.get('stance_normalized') or c.get('rating_action')): acts[c['_i']] = action(c.get('rating_action'))
    P(f'评级动作（每家取最新一篇）：{dict(collections.Counter(acts.values())) or "无"}')
    def line(c):
        t = c.get('matched_asset_target_price') or {}; rv = c.get('revision_summary') or {}
        own = next((r for r in rv.get('by_name') or [] if r.get('ticker') == t.get('security')), {})
        o = t.get('old') or own.get('old_target_price')
        prev = next((x for x in kept if x['_i'] == c['_i'] and x['report_date'] < c['report_date'] and tp(x)), None) if tp(c) and not o else None
        chg = f'{num(o)}→{money(c)} ({tp(c)/o-1:+.1%})' if tp(c) and o else (money(c) if tp(c) else '无目标价')
        if prev: chg += f'（跨篇推算：该行 {prev["report_date"]} 是 {money(prev)}）'
        if c.get('_both'): chg = ' / '.join(num(v) for v in c['_both']) + unit(ccy(c)) + '（同日两版，算 1 家）'
        lc = [f"{x.get('action')}:{x.get('list')}" for x in rv.get('list_changes') or []]
        return f"- {c['_i']} {c['report_date']}《{cut(c.get('report_title'), 90)}》TP {chg}｜{c.get('stance_normalized') or '无评级'}｜{cut(c.get('rating_action'), 80) or '动作未写'}{'｜名单 ' + '; '.join(lc) if lc else ''}{'｜⚠️ 财报前研究' if pre(c) else ''}"
    for c in win:
        P(line(c)); P(f"    观点：{cut(c.get('thesis'), 420)}")
        P(f"    对共识：{cut(c.get('consensus_diff'), 420) or '该字段未返回'}")
        e = (c.get('detail') or {}).get('estimates') or {}
        if e.get('eps') or e.get('adjustments'): P(f"    该行 EPS：{cut(e.get('eps'), 200)}｜调整：{cut(e.get('adjustments'), 260)}")
    for s in notes: P('  合并：' + s)
    seen = {c['_i'] for c in win}
    for c in old:
        if c['_i'] in seen: continue
        seen.add(c['_i']); P('窗口外背景 ' + line(c))
    P(f'窗口外滤掉 {len(old)} 篇专题')
    if not win:
        mw = [c for c in mens if D(c['report_date']) >= start]
        P(f"行业报告点名：窗口内 {len(mw)} 篇，方向 {dict(collections.Counter((c.get('mention_context') or {}).get('mention_direction') for c in mw))}")

PROC = re.compile(r'filename|output language|page-by-page digest|\bsupplied\b|rating_history|excluded from', re.I)
def audit(subs, mens):
    P = print; P('\n## 口径（读原文判断，下面只是材料）')
    def cov(c):
        d = c.get('detail') or {}; s = c.get('detail_sections') or {}
        return ' '.join(f"{k} {len(d.get(k) or [])}/{s.get(k, '?')}" for k in ('caveats', 'key_points', 'data_points', 'risks'))
    for c in subs:
        d = c.get('detail') or {}; e = d.get('estimates') or {}; k = c.get('key_caveat')
        P(f"- {c['_i']} {c['report_date']}《{cut(c.get('report_title'), 90)}》TP {money(c) if tp(c) else '无'}（该行旧价 {num(tp(c, 'old')) if tp(c, 'old') else '无'}）")
        P(f"    caveat：{cut(k, 600) if k else '未返回'}{' 〔疑似抽取备注，不计分〕' if k and PROC.search(k) else ''}")
        P(f"    novelty：{cut(c.get('novelty'), 300)}")
        P(f"    对共识：{cut(c.get('consensus_diff'), 300) or '未返回'}｜估值与调整：{cut(e.get('adjustments'), 300) or '未返回'}")
        sc = d.get('scenarios')
        if sc: P(f"    情景：{cut(json.dumps(sc, ensure_ascii=False), 420)}")
        P('    要点：' + ' ｜ '.join(cut((x.get('point') or '') + ' ' + (x.get('supporting_data') or ''), 230) for x in d.get('key_points') or []))
        P('    数据：' + ' ｜ '.join(cut(f"{x.get('metric')}={x.get('value')}（{x.get('vs_expectation') or '-'}）", 200) for x in d.get('data_points') or []))
        cf = c.get('coverage_flag') or {}
        P(f"    可见 {cov(c)}｜完整度 {cf.get('completeness')}｜抽取缺口：{cut(cf.get('missing'), 200)}")
    P(f'提及报告审最新 {min(10, len(mens))} 张 / 共 {len(mens)} 张（caveat 多半说的是报告自己的主角，先认清是谁）：')
    for c in mens[:10]:
        m = c.get('mention_context') or {}
        P(f"- {c['_i']} {c['report_date']}《{cut(c.get('report_title'), 70)}》主角 {cut(c.get('subject_name'), 50)}｜本标的那句（{m.get('mention_direction')}）：{cut(m.get('context_snippet') or m.get('rationale'), 260)}｜caveat：{cut(c.get('key_caveat'), 260) or '未返回'}")

def cats(cards):
    seen = set()
    for c in cards:
        names = {(x.get('name') or '').lower(): x.get('ticker') for x in ((c.get('detail') or {}).get('affected_names') or {}).get('items') or [] if x.get('ticker')}
        names.update({(x.get('name') or '').lower(): x.get('ticker') for x in (c.get('revision_summary') or {}).get('by_name') or [] if x.get('ticker')})
        for k in (c.get('detail') or {}).get('catalysts') or []:
            key = (c['_i'], series(c.get('report_title')), (k.get('event') or '')[:80])
            if key in seen: continue
            seen.add(key); yield c, k, sec(k.get('security'), names)

def timeline(a, today, earn, cards, subs, SELF):
    P = print; P('\n## 催化剂')
    total = sum((c.get('detail_sections') or {}).get('catalysts') or 0 for c in cards)
    rel = {x.get('ticker') for c in subs for x in ((c.get('detail') or {}).get('affected_names') or {}).get('items') or []}
    rows, box = [], 0
    for c, k, ss in cats(cards):
        me = bool(set(ss) & SELF)
        st = when(k, c.get('report_date'), today, a.horizon, earn, me, D(a.next_earnings))
        snip = (c.get('mention_context') or {}).get('context_snippet') or ''
        names = {x.get('ticker'): x.get('name') for x in ((c.get('detail') or {}).get('affected_names') or {}).get('items') or []}
        def cited(s):
            n = re.split(r'[\s,]', names.get(s) or '')[0]
            return bool(re.search(rf'\b{re.escape(s)}\b', snip) or len(n) > 3 and n.lower() in snip.lower())
        kind = '本标的' if me else '关联' if any(s in rel or cited(s) for s in ss if s != '未指明') and gate(c) != '🚫' else '同框'
        if st[3] == '待锚定': kind = '待锚定·' + kind
        if kind.endswith('同框'): box += 1; continue
        rows.append((kind, st, k, c, ss))
    P(f'可见 {len(rows) + box} 条 / 报告内共 {total} 条（每篇只露出前 2 条）；前瞻 {a.horizon} 天；同框 {box} 条不展开')
    prec = collections.Counter(r[1][3] for r in rows); P(f'精度：{dict(prec)}')
    odd = [r for r in rows if '没见过的类型' in r[1][4] or '认不出' in r[1][4]]
    if odd: P(f'⚠️ {len(odd)} 条时间写法没见过，已照抄原文')
    for kind in ('本标的', '关联', '待锚定·本标的', '待锚定·关联'):
        for st in ('窗口内', '不判', '远期', '已过期'):
            g = [r for r in rows if r[0] == kind and r[1][0] == st]
            if not g: continue
            g.sort(key=lambda r: (r[1][2] or date.max, ORDER.index(r[1][3]) if r[1][3] in ORDER else 9))
            P(f'### {kind} · {"没有明确日期（不判是否已过）" if st == "不判" else st}（{len(g)}）')
            for _, w, k, c, ss in g:
                P(f"- {show(*w, k.get('time'))}｜{'/'.join(ss)}｜{k.get('type')}｜{cut(k.get('event'), 200)}〔{c['_i']} {c['report_date']}{'' if c.get('match_type') == 'subject' else ' 提及'}〕")
    P('同一节点被几家点名：按意思合并，按机构数家数，同机构多篇算 1 家')

def chain(today, cards, mens, SELF):
    P = print; P('\n## 产业链（只用近 30 天的提及报告）'); P(f"近 30 天提及 {len(mens)} 篇" + (f"（{min(c['report_date'] for c in mens)}~{max(c['report_date'] for c in mens)}）" if mens else '') + f'；本标的代码 {sorted(SELF)}')
    names = {firm((c.get('mention_context') or {}).get('mention_name')) for c in mens} - {''}
    seen, ver = set(), 0
    edges, own, rev, now, drop, done = [], [], {}, {}, [], set()
    for c in mens:
        k = (c['_i'], series(c.get('report_title')))
        if k in seen: ver += 1; continue
        seen.add(k); g = gate(c); m = c.get('mention_context') or {}
        if firm(c.get('subject_name')) in names: own.append((c, '本公司专题，挂在另一个代码上')); continue
        edges.append((g, c, m))
        if (m.get('mention_rating') or '').lower() not in ('', 'not rated', 'none') or tp(c): own.append((c, '行业报告顺带给的'))
        text = f"{m.get('rationale')} {m.get('context_snippet')}".lower()
        for r in (c.get('revision_summary') or {}).get('by_name') or []:
            t, o, n = r.get('ticker'), r.get('old_target_price'), r.get('new_target_price')
            if not t or t in SELF or not n or 'not covered' in (r.get('rating_action') or '').lower(): continue
            real = bool(o) and o != n
            word = re.split(r'[\s,]', r.get('name') or '')[0].lower()
            if g == '🚫' or g == '⚠️' and not real and not (len(word) > 2 and word in text): drop.append(t); continue
            ks = {(c['_i'], t), (c['_i'], firm(r.get('name')) or t)}          # 同机构同标的只留最新一篇；多地上市按公司名合并
            if ks & done: continue
            done |= ks; (rev if real else now)[(c['_i'], t)] = (c, r, g)
    P(f'过闸建议按标题词判，跨行业拼盘要你再看一眼：✅ {sum(e[0] == "✅" for e in edges)} 篇 ⚠️ {sum(e[0] == "⚠️" for e in edges)} 篇 🚫 {sum(e[0] == "🚫" for e in edges)} 篇；丢弃名单 {len(drop)} 行；同系列旧版 {ver} 篇已并掉')
    P(f'### 关系边（{len(edges)}）')
    for d in ('beneficiary', 'negative', 'competitor', 'neutral', None):
        for g, c, m in edges:
            md = m.get('mention_direction')
            if md != d and not (d is None and md not in ('beneficiary', 'negative', 'competitor', 'neutral')): continue
            P(f"- {g} {md}｜{c['_i']} {c['report_date']}《{cut(c.get('report_title'), 80)}》｜{cut(m.get('rationale') or m.get('context_snippet'), 330)}")
    P(f'### 真改价（{len(rev)}）')
    for c, r, g in rev.values(): P(f"- {r['ticker']} {r.get('name')} {num(r['old_target_price'])}→{num(r['new_target_price'])} ({r['new_target_price']/r['old_target_price']-1:+.1%}) {cut(r.get('rating_action'), 60)}〔{c['_i']} {c['report_date']}《{cut(c.get('report_title'), 50)}》{g if g != '✅' else ''}〕")
    P(f'### 当前价位，不是改价（{len(now)}）')
    by = collections.OrderedDict()
    for c, r, g in now.values(): by.setdefault((c['_i'], c['report_date'], cut(c.get('report_title'), 50)), []).append(f"{r['ticker']} {num(r['new_target_price'])}" + (f"（{cut(r.get('rating_action'), 40)}）" if re.search('upgrade|downgrade|initiat|assume', r.get('rating_action') or '', re.I) else ''))
    for (i, d, t), v in by.items(): P(f'- {i} {d}《{t}》：' + '｜'.join(v))
    P('### 链上节点（没过期的）'); past = box = 0
    for c, k, ss in cats(cards):
        if set(ss) & SELF: continue
        g = gate(c) if c.get('match_type') != 'subject' else '✅'
        if g == '🚫' or g == '⚠️' and ss == ['未指明']: box += 1; continue
        w = when(k, c.get('report_date'), today, 3650, None, False)
        if w[0] == '已过期': past += 1; continue
        P(f"- {show(*w, k.get('time'))}｜{'/'.join(ss)}｜{cut(k.get('event'), 170)}〔{c['_i']} {c['report_date']}{'' if g == '✅' else ' ' + g}〕")
    P(f'已过期 {past} 条、同框 {box} 条只计数')
    if own:
        P('### 本标的单家读数（不进评级统计）')
        for c, why in own:
            mv = next((r for r in (c.get('revision_summary') or {}).get('by_name') or [] if r.get('ticker') in SELF and r.get('new_target_price')), {})
            was = f"，旧价 {num(mv['old_target_price'])}（{'没变' if mv['old_target_price'] == mv['new_target_price'] else '改价'}）" if mv.get('old_target_price') else ''
            P(f"- {c['_i']} {c['report_date']} {(c.get('mention_context') or {}).get('mention_rating') or c.get('rating_current') or ''} {money(c) if tp(c) else ''}{was}（{why}）《{cut(c.get('report_title'), 60)}》")

def rough(v): return f'{v/1e8:.1f} 亿美元' if v >= 1e8 else f'{v/1e4:,.0f} 万美元' if v >= 1e4 else f'{v:,.0f} 美元'
def signal_cmd(a):
    today = D(a.today) or date.today(); r = load(a.files[0])['results']; P = print
    if not isinstance(r, dict): sys.exit('读不懂：results 不是按类分的')
    rows = r.get('insider_trading') or []
    td = lambda x: D(x.get('transactionDate')); pid = lambda x: x.get('reportingCik') or x.get('reportingName') or '未署名'
    def f(v):
        try: return float(v or 0)
        except (TypeError, ValueError): return 0.0
    P(f'## 内部人与议员（{len(rows)} 行）')
    if rows:
        lo = today - timedelta(90); allf = [x for x in rows if x.get('formType')]; form = [x for x in allf if td(x)]
        first = min(map(td, form), default=None)          # 返回按交易日倒序、满 50 行截断，所以起点看交易日
        if not allf: P('没有公司内部人申报行，只有议员：多半是外国发行人，写「外国发行人无 Form 4」')
        elif len(form) < len(allf): P(f'有 {len(allf) - len(form)} 行申报缺日期，没算进去')
        if first: P(f'只能说「{first} 以来」（交易日；更早的看不到）' if first > lo else '覆盖满「近 90 天」')
        ok = [x for x in form if str(x['formType']) in ('4', '4/A') and x.get('transactionType') in ('P-Purchase', 'S-Sale') and x.get('include_in_effective') is not False and td(x) >= lo]
        joint = {}; co = []; dupe = 0
        for x in ok:
            k = tuple(x.get(n) for n in ('transactionDate', 'transactionType', 'securitiesTransacted', 'price', 'securitiesOwned'))
            if None not in k and k in joint: joint[k].add(pid(x)); dupe += 1; continue     # 夫妻 / 关联实体各报一次的同一笔
            x['_who'] = joint[k] = {pid(x)}; co.append(x)
        if dupe: P(f'联合申报重复 {dupe} 行已合并')
        name = {}
        for x in form: name.setdefault(pid(x), (x.get('reportingName') or '未署名', cut(x.get('typeOfOwner'), 40)))
        for t, w in (('P-Purchase', '买'), ('S-Sale', '卖')):
            g = [x for x in co if x['transactionType'] == t]
            if not g: P(f'公司内部人{w}：无'); continue
            by = {}
            for x in g: q = by.setdefault(pid(x), [0, set(), False]); v = f(x.get('price')) * f(x.get('securitiesTransacted')); q[0] += v; q[1].add(td(x)); q[2] |= not v
            tot = sum(q[0] for q in by.values()); miss = any(q[2] for q in by.values())
            P(f'公司内部人{w}：{len(by)} 人、{len({td(x) for x in g})} 个交易日，' + (f'至少约 {rough(tot)}' if tot else '金额缺') + ('（部分行没有价格）' if tot and miss else ''))
            for p, q in sorted(by.items(), key=lambda z: -z[1][0]): P(f"- {name[p][0]}（{name[p][1]}）{len(q[1])} 天，" + (f'约 {rough(q[0])}' if q[0] else '金额缺'))
        plan = collections.defaultdict(set)
        for x in co:
            if x['transactionType'] == 'P-Purchase' and f(x.get('price')): plan[(td(x), f(x['price']))].add(pid(x))
        for (d, p), s in sorted(plan.items()):
            if len(s) >= 3: P(f'疑似持股计划：{d} 有 {len(s)} 人以同一价格 {p:g} 买入，不当看多证据，和其余买入分开写')
        sell = [x for x in co if x['transactionType'] == 'S-Sale']; sus, same, cutoff = set(), set(), set()
        boss = lambda x: 'officer' in (x.get('typeOfOwner') or '').lower()
        covered = set()                                                   # 卖出能被行权股数盖住的（日期, 人）；按先后扣，前面卖掉的部分不能再抵后面的
        for p in {pid(x) for x in sell}:
            mine = [x for x in sell if pid(x) == p]; who = set().union(*(x['_who'] for x in mine))
            lots = [[td(y), f(y.get('securitiesTransacted')) / 2] for y in form if pid(y) in who and (y.get('transactionType') or '-')[0] == 'M' and y.get('include_in_effective') is not False]     # 同一笔行权占两行（衍生品腿＋普通股腿）
            for d in sorted({td(x) for x in mine}):
                left = sum(f(x.get('securitiesTransacted')) for x in mine if td(x) == d)
                use = sorted(l for l in lots if 0 <= (d - l[0]).days <= (4 if d.weekday() < 2 else 2))
                if 0 < left <= sum(l[1] for l in use) * 1.01: covered.add((d, p))
                for l in use: q = min(l[1], left); l[1] -= q; left -= q
        for x in sell:
            near = (td(x), pid(x)) in covered
            twin = any(pid(y) != pid(x) and td(y) == td(x) and boss(x) and boss(y) and f(x.get('price')) and f(x.get('price')) == f(y.get('price')) for y in sell)
            if near or twin: sus.add((td(x), pid(x)))
            elif len(rows) >= 50 and first > lo and (td(x) - first).days < 3: cutoff.add((td(x), pid(x)))
        for x in sell:
            if (td(x), pid(x)) not in sus | cutoff and any(td(y) == td(x) and pid(y) != pid(x) for y in sell): same.add((td(x), pid(x)))
        say = lambda s: '；'.join(f'{name[p][0]} {d}' for d, p in sorted(s))
        if sus: P('疑似代扣 / 行权，不当看空证据：' + say(sus))
        if cutoff: P('离截断点太近、行权行可能没返回，无法判断是否行权后卖出：' + say(cutoff))
        if same: P('同日多人卖出、对不上行权，原因不明：' + say(same))
        if sell: P('写到卖出时带一句：内部人数据有缺行，仅供参考')
        kept = [id(x) for x in ok]
        P(f"不算主动交易、已作废或窗口外：{dict(collections.Counter(x.get('transactionType') for x in allf if id(x) not in kept))}")
        cg = {}
        for x in rows:
            if x.get('formType') or not (x.get('office') or x.get('lastName')) or not td(x) or td(x) < lo: continue
            side = '买' if 'urchase' in (x.get('type') or '') else '卖' if 'ale' in (x.get('type') or '') else x.get('type')
            cg.setdefault((x.get('office') or f"{x.get('firstName')} {x.get('lastName')}", x.get('transactionDate'), side, x.get('assetType') or '类型没写'), x)
        kind = lambda t: {'Stock': '', '类型没写': '（资产类型没写，先当股票）', 'Corporate Bond': '公司债', 'Stock Option': '期权（返回里没写看涨还是看跌）', 'Other': '其他资产'}.get(t, t)
        st = [k for k in cg if k[3] in ('Stock', '类型没写')]; rest = collections.Counter(kind(k[3]).split('（')[0] for k in cg if k not in st)
        P(f"议员（近 90 天交易日）：股票 {len({k[0] for k in st})} 人 {len(st)} 笔，买 {sum(k[2] == '买' for k in st)} / 卖 {sum(k[2] == '卖' for k in st)}" + (f"；另有{'、'.join(f'{t} {n} 笔' for t, n in rest.items())}，不算买卖股票" if rest else ''))
        for (n, d, s, t), x in cg.items(): P(f"- {n} {d} {s}{kind(t)} {x.get('amount')}（披露 {x.get('disclosureDate')}）")
    kc = r.get('kol_call') or []; u = {}
    for x in kc: u.setdefault(x.get('source_url'), x)
    P(f'## 喊单（{len(kc)} 行 → {len(u)} 帖）')
    for x in u.values():
        k = x.get('kol_info') or {}
        P(f"- @{x.get('username')} {k.get('tier')}/{k.get('signal_level')} 标 {x.get('symbol')} {x.get('direction')}：{cut(x.get('content'), 260)}")
    for b in r.get('institutional') or []:
        hs = b.get('holders') or []
        if not hs: continue
        per = max((h.get('report_period') or '')[:10] for h in hs); done = D(per) and D(per) + timedelta(45) < today
        P(f'## 13F（{per}，{"申报期已过" if done else "新季度还没报完，不引用"}）')
        if done:
            m = {}
            for h in hs: q = m.setdefault(h.get('cik'), [h.get('manager_name'), 0, 0]); q[1] += h.get('ownership_percent') or 0; q[2] += h.get('shares_change') or 0
            for n, o, s in sorted(m.values(), key=lambda q: -q[1])[:5]: P(f'- {n} {o:.2f}%，较上季 {s:+,} 股')
    tpz = r.get('trader_position')
    P('## 实盘仓位（永续合约，只列 A 级账户）')
    pos = [(g, p) for g in ((tpz or {}).get('top_trader') or [] if isinstance(tpz, dict) else []) for p in g.get('positions') or []]
    top = [(g, p) for g, p in pos if ((p.get('profile') or {}).get('tier') or '').startswith('A')]
    for g, p in top: P(f"- {p.get('trader')} {(p.get('profile') or {}).get('tier')} {g.get('symbol')} {p.get('direction')} " + (rough(p['notional_value_usd']) if p.get('notional_value_usd') is not None else '金额缺') + f" 事件 {(p.get('event_time') or '?')[:16]}")
    P(f'共 {len(pos)} 仓，A 级 {len(top)} 仓')

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('cards'); c.add_argument('files', nargs='+'); c.add_argument('--ticker', required=True)
    c.add_argument('--view', default='all', choices=['readout', 'audit', 'timeline', 'chain', 'all'])
    c.add_argument('--earnings'); c.add_argument('--next-earnings'); c.add_argument('--price', type=float); c.add_argument('--consensus'); c.add_argument('--horizon', type=int, default=180); c.add_argument('--today')
    s = sp.add_parser('signal'); s.add_argument('files', nargs=1); s.add_argument('--today')
    a = ap.parse_args(); (cards_cmd if a.cmd == 'cards' else signal_cmd)(a)
if __name__ == '__main__': main()
