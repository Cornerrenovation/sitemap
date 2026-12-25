#!/usr/bin/env python3
"""Keeps the public sitemap of cornerrenovation.com current. Runs twice a day in GitHub Actions, needs no key.
It opens every page it knows, follows the links on them, and lists each page that is public: in one of the sections
below, answers 200, is not noindex, names itself as canonical, and is not disallowed in robots.txt. Anything else stays
out. lastmod changes only when the page's own text changes. Each page also names its own pictures (Google reads them for
picture search): every photo of the page, but not the menu, the footer, icons, pictures that lead to another page, and
pictures that stand on more than SHARED pages.
A run that would lose more than 5% of the pages writes nothing and fails, so an outage cannot empty the sitemap.
report.json also lists dead_links: a page of ours that answers 404 or 410, and the live pages that still link to it,
and unclosed_tags: pages where a block of code opens a tag and never closes it, or closes it twice. Such a page still
shows its text, but everything after that place gets squeezed or shifted."""
import collections, concurrent.futures as cf, datetime, hashlib, html.parser, json, re, sys, urllib.error, urllib.parse, urllib.request
BASE = 'https://cornerrenovation.com'
PUBLIC = re.compile(r'^(/(blog|our-kitchens|projects|styles|ideas|designers)/[^/]+|/[^/]+|)$')
UA = {'User-Agent': 'Mozilla/5.0 (compatible; sitemap-robot)'}
VOID = set('area base br col embed hr img input link meta source track wbr'.split())
SHARED = 12
PAIRS = set('div section main article figure details summary ul ol table'.split())   # tags that must close as often as they open

class Page(html.parser.HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=True); s.stack = []; s.skip = 0; s.text = []; s.links = set(); s.canon = None; s.noindex = False; s.pairs = collections.Counter(); s.pics = []; s.out = 0; s.at = None
    def handle_starttag(s, t, a):
        a = dict(a); c = a.get('class') or ''
        if t == 'a' and a.get('href'): s.links.add(a['href'])
        if t == 'link' and (a.get('rel') or '').lower() == 'canonical': s.canon = a.get('href')
        if t == 'meta' and (a.get('name') or '').lower() in ('robots', 'googlebot') and 'noindex' in (a.get('content') or '').lower(): s.noindex = True
        if t == 'meta' and (a.get('name') or '').lower() == 'description': s.text.append(a.get('content') or '')
        if t == 'a': s.at = a.get('href')
        if t == 'img' and not s.out:
            u = (a.get('src') or '').strip()
            if re.match(r'https://[^/]*website-files\.com/', u) and not u.lower().split('?')[0].endswith('.svg') and not (s.at and not s.at.startswith('#') and norm(s.at, BASE)) and u not in s.pics: s.pics.append(u)
        if t in VOID: return
        if t in PAIRS: s.pairs[t] += 1
        off = t in ('script', 'style', 'nav', 'footer', 'noscript', 'svg') or 'w-dyn-list' in c or 'footer' in c   # lists of other pages and the footer are not this page's text
        out = t in ('script', 'style', 'nav', 'footer', 'noscript') or 'footer' in c
        s.stack.append((t, off, out)); s.skip += off; s.out += out
    def handle_endtag(s, t):
        if t in PAIRS: s.pairs[t] -= 1
        if t == 'a': s.at = None
        if t in VOID or not any(x[0] == t for x in s.stack): return
        while s.stack:
            n, off, out = s.stack.pop(); s.skip -= off; s.out -= out
            if n == t: break
    def handle_data(s, d):
        if not s.skip and d.strip(): s.text.append(d)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
OP = urllib.request.build_opener(NoRedirect)

def norm(href, at):
    u = urllib.parse.urlsplit(urllib.parse.urljoin(at, href))
    if u.scheme not in ('http', 'https') or u.netloc not in ('cornerrenovation.com', 'www.cornerrenovation.com'): return None
    q = '?' + u.query if u.path.rstrip('/') == '/blog' and re.fullmatch(r'[0-9a-f]+_page=\d+', u.query) else ''   # blog list pages are read for links only
    return BASE + (u.path.rstrip('/') or '') + q

def fetch(url):
    for turn in (1, 2, 3):
        try:
            r = OP.open(urllib.request.Request(url or BASE, headers=UA), timeout=30)
            if 'html' not in r.headers.get('Content-Type', ''): return url, 'not html', None
            noidx = 'noindex' in (r.headers.get('X-Robots-Tag') or '').lower()
            p = Page(); p.feed(r.read().decode('utf-8', 'replace')); p.noindex |= noidx
            return url, 200, p
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429: return url, e.code, None
        except Exception: pass
        __import__('time').sleep(3 * turn)
    return url, 'no answer', None

def disallowed():
    t = OP.open(urllib.request.Request(BASE + '/robots.txt', headers=UA), timeout=30).read().decode()
    return tuple(x for x in re.findall(r'(?im)^disallow:\s*(/\S+)', t))

def main():
    dis = disallowed()
    ok = lambda path: bool(PUBLIC.match(path)) and not path.startswith(dis) and not (path + '/').startswith(dis)
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    state = json.load(open('state.json')); known = state['pages']
    todo, seen, out, held, linked, dead, broken = {norm(u, BASE) for u in known} | {BASE, BASE + '/blog'}, set(), {}, [], {}, set(), {}
    with cf.ThreadPoolExecutor(8) as ex:
        while todo:
            batch = sorted(todo - seen); seen |= todo; todo = set()
            for url, code, p in ex.map(fetch, batch):
                path = urllib.parse.urlsplit(url).path
                if code == 'no answer' and url in known: out[url] = known[url]; held.append(url); continue   # a page that does not answer today stays listed
                if code in (404, 410): dead.add(url)
                if code != 200: continue
                if '?' not in url and any(p.pairs.values()): broken[path or '/'] = {t: n for t, n in sorted(p.pairs.items()) if n}
                for h in p.links:
                    n = norm(h, url or BASE)
                    if n: linked.setdefault(n, set()).add(path or '/')
                    if n and n not in seen and ok(urllib.parse.urlsplit(n).path): todo.add(n)
                if '?' in url or p.noindex or not ok(path): continue
                if p.canon and norm(p.canon, url) != url: continue
                h = hashlib.sha256(re.sub(r'\s+', ' ', ' '.join(p.text)).strip().encode()).hexdigest()[:16]
                old = known.get(url)
                out[url] = {'lastmod': old['lastmod'] if old and old.get('hash') in (None, h) else today, 'hash': h, 'pics': p.pics}
    added, gone = sorted(set(out) - set(known)), sorted(set(known) - set(out))
    changed = sorted(u for u in out if u in known and out[u]['lastmod'] != known[u]['lastmod'])
    if len(out) < 0.95 * len(known): sys.exit(f'STOP: {len(out)} pages now, {len(known)} before. Nothing written. Gone: {gone[:20]}')
    on = collections.Counter(i for x in out.values() for i in x.get('pics', []))
    own = lambda u: [i for i in out[u].get('pics', []) if on[i] <= SHARED][:1000]
    rows = ''.join(f'  <url><loc>{html.escape(u)}</loc><lastmod>{out[u]["lastmod"]}</lastmod>' + ''.join(f'<image:image><image:loc>{html.escape(i)}</image:loc></image:image>' for i in own(u)) + '</url>\n' for u in sorted(out))
    open('sitemap.xml', 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' + rows + '</urlset>\n')
    json.dump({'pages': dict(sorted(out.items()))}, open('state.json', 'w'), indent=0)
    rep = {'checked': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'pages': len(out), 'pictures': sum(len(own(u)) for u in out), 'added': added, 'removed': gone, 'changed': changed, 'no_answer': held,
           'dead_links': {u.replace(BASE, ''): sorted(linked[u])[:40] for u in sorted(dead) if u in linked},
           'unclosed_tags': dict(sorted(broken.items()))}
    json.dump(rep, open('report.json', 'w'), indent=1); print(json.dumps(rep, indent=1)[:3000])
main()
