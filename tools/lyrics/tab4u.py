"""Fetches a song's tab4u page (chords + words) by the song's name, as the app saves it.
Usage: tab4u.py "song title" out.txt   (exit 1 when nothing was found)"""
import re, sys, time
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urljoin

BASE = 'https://www.tab4u.com/'
H = {'User-Agent': 'Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36',
     'Accept-Language': 'he,en;q=0.8'}


def get(url):
    r = requests.get(url, headers=H, timeout=30)
    r.raise_for_status()
    enc = r.encoding if r.encoding and r.encoding.lower() != 'iso-8859-1' else r.apparent_encoding
    return r.content.decode(enc or 'utf-8', errors='replace')


def queries(title):
    t = re.sub(r'\.[a-z0-9]{2,4}$', '', title, flags=re.I)
    t = re.sub(r'^[\d\s._\-]+', '', t)                       # track numbers
    t = re.sub(r'[\(\[].*?[\)\]]', ' ', t)                   # (live), [official]
    t = re.sub(r'\b(official|video|audio|lyrics|קליפ רשמי|הקליפ הרשמי|גרסה מלאה)\b', ' ', t, flags=re.I)
    t = re.sub(r'[_|]+', ' ', t)
    parts = [p.strip() for p in re.split(r'\s[-–]\s', t) if p.strip()]
    out = [re.sub(r'\s+', ' ', t.replace(' - ', ' ')).strip()] + parts
    return [q for i, q in enumerate(out) if q and q not in out[:i]]


def find(title):
    for q in queries(title):
        html = get(BASE + 'resultsSimple?tab=songs&q=' + quote(q))
        soup = BeautifulSoup(html, 'html.parser')
        links = [a['href'] for a in soup.select('a[href]') if '/tabs/songs/' in a['href']]
        if links:
            return q, urljoin(BASE, links[0])
        time.sleep(1)
    return None, None


def sheet_text(url):
    soup = BeautifulSoup(get(url), 'html.parser')
    c = soup.select_one('#songContentTPL') or soup.select_one('.song_content') or soup.select_one('#songContent')
    if c is None:
        return None
    rows = c.find_all('tr')
    if rows:
        # one table row = one line (chord line / words line); newlines inside the HTML are layout only
        lines = [re.sub(r'[\r\n]+', '', tr.get_text()).rstrip() for tr in rows]
    else:
        for br in c.find_all('br'):
            br.replace_with('\n')
        lines = [l.rstrip() for l in c.get_text().split('\n')]
    text = '\n'.join(lines)
    text = re.sub(r'\n(\s*\n)+', '\n\n', text)
    return text.strip('\n')


if __name__ == '__main__':
    title, out = sys.argv[1], sys.argv[2]
    # a tab4u link (the page he picked in the app) or a song name to search for
    q, url = (None, title) if title.startswith('http') else find(title)
    if not url:
        print(f"TAB4U nothing found for {title!r}")
        sys.exit(1)
    text = sheet_text(url)
    if not text:
        print(f"TAB4U no song content at {url}")
        sys.exit(1)
    open(out, 'w', encoding='utf-8').write('טאב4יו: ' + url + '\n\n' + text + '\n')
    lines = text.split('\n')
    print(f"TAB4U {title!r} -> query {q!r} -> {url} ({len(lines)} lines)")
