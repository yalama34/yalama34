"""Generate cozy GitHub profile cards from public GitHub data only."""
import collections
import datetime as dt
import html
import json
import math
import os
from pathlib import Path
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

USER = 'yalama34'
TZ = ZoneInfo('Europe/Moscow')
API = 'https://api.github.com'
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
COLORS = ['#d7aa69', '#9cbd96', '#e7c68c', '#9db7c7', '#c89180', '#b6a4c6']


def get(path, params=None):
    url = API + path + ('?' + urllib.parse.urlencode(params) if params else '')
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': USER + '-profile',
               'X-GitHub-Api-Version': '2022-11-28'}
    if os.getenv('GITHUB_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as response:
        return json.load(response)


def repos_and_languages():
    totals = collections.Counter()
    page = 1
    while True:
        repos = get('/users/' + USER + '/repos', {'per_page': 100, 'page': page, 'type': 'owner'})
        for repo in repos:
            if repo['fork'] or repo['private'] or repo['owner']['login'].lower() != USER:
                continue
            totals.update(get('/repos/' + USER + '/' + repo['name'] + '/languages'))
        if len(repos) < 100:
            break
        page += 1
    return totals


def commits_by_hour():
    # Split by month so the search API's 1,000-result cap cannot silently truncate a year.
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=365)
    end = today
    result = []
    cursor = start
    while cursor <= end:
        following_month = (cursor.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        last = min(following_month - dt.timedelta(days=1), end)
        query = f'author:{USER} author-date:{cursor.isoformat()}..{last.isoformat()}'
        page = 1
        while True:
            data = get('/search/commits', {'q': query, 'per_page': 100, 'page': page})
            if data.get('incomplete_results') or data['total_count'] > 1000:
                raise RuntimeError('Incomplete commit search for ' + query)
            for item in data['items']:
                stamp = dt.datetime.fromisoformat(item['commit']['author']['date'].replace('Z', '+00:00'))
                result.append(stamp.astimezone(TZ))
            if page * 100 >= data['total_count']:
                break
            page += 1
        cursor = last + dt.timedelta(days=1)
    return result


def svg_start(title, subtitle):
    esc = html.escape
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="220" viewBox="0 0 900 220" role="img" aria-label="{esc(title)}">'
            '<rect x="1" y="1" width="898" height="218" rx="18" fill="#1c2521" stroke="#53685a"/>'
            '<circle cx="30" cy="30" r="5" fill="#d7aa69"/>'
            f'<text x="45" y="36" fill="#f2e7d4" font-family="Arial,sans-serif" font-size="21" font-weight="700">{esc(title)}</text>'
            f'<text x="30" y="62" fill="#aebdb0" font-family="Arial,sans-serif" font-size="13">{esc(subtitle)}</text>')


def language_card(totals):
    top = totals.most_common(5)
    other = sum(totals.values()) - sum(v for _, v in top)
    if other:
        top.append(('Other', other))
    total = sum(v for _, v in top)
    if total == 0:
        raise RuntimeError('No language data found')
    s = svg_start('Languages in my projects', 'Share of code bytes in public repositories I own � forks excluded')
    x = 30
    for i, (_, value) in enumerate(top):
        width = 840 * value / total
        s += f'<rect x="{x:.2f}" y="85" width="{width:.2f}" height="18" fill="{COLORS[i]}"/>'
        x += width
    for i, (name, value) in enumerate(top):
        x, y = 31 + (i % 3) * 285, 139 + (i // 3) * 31
        s += f'<circle cx="{x}" cy="{y-4}" r="5" fill="{COLORS[i]}"/><text x="{x+13}" y="{y}" fill="#e9e5d7" font-family="Arial,sans-serif" font-size="15">{html.escape(name)}  {100*value/total:.1f}%</text>'
    return s + '</svg>'


def circular_mean(stamps):
    angles = [(t.hour * 60 + t.minute + t.second/60) * 2 * math.pi / 1440 for t in stamps]
    x = sum(math.cos(a) for a in angles)
    y = sum(math.sin(a) for a in angles)
    if not angles or math.hypot(x, y) / len(angles) < 0.05:
        return None
    return round((math.atan2(y, x) % (2 * math.pi)) * 1440 / (2 * math.pi)) % 1440


def activity_card(stamps):
    if not stamps:
        raise RuntimeError('No public commits found for the last year')
    hours = collections.Counter(t.hour for t in stamps)
    average = circular_mean(stamps)
    avg = 'no clear average' if average is None else f'{average//60:02d}:{average%60:02d}'
    s = svg_start('When I tend to commit', f'Public authored commits � last 365 days � Europe/Moscow � {len(stamps)} commits')
    peak = max(hours.values())
    for hour in range(24):
        x = 31 + hour * 25
        height = 66 * hours[hour] / peak
        s += f'<rect x="{x}" y="{158-height:.1f}" width="15" height="{height:.1f}" rx="4" fill="{COLORS[hour % 2]}"/>'
    for h in (0, 6, 12, 18, 23):
        s += f'<text x="{31+h*25}" y="180" fill="#aebdb0" font-family="Arial,sans-serif" font-size="12">{h:02d}</text>'
    s += f'<text x="690" y="117" fill="#aebdb0" font-family="Arial,sans-serif" font-size="13">CIRCULAR AVERAGE</text><text x="690" y="151" fill="#f2e7d4" font-family="Arial,sans-serif" font-size="28" font-weight="700">{avg}</text>'
    s += '<text x="30" y="205" fill="#aebdb0" font-family="Arial,sans-serif" font-size="12">Commit time is not time spent coding.</text>'
    return s + '</svg>'


def main():
    languages, stamps = repos_and_languages(), commits_by_hour()
    cards = {'languages.svg': language_card(languages), 'commit-hours.svg': activity_card(stamps)}
    ASSETS.mkdir(exist_ok=True)
    for name, card in cards.items():
        (ASSETS / name).write_text(card, encoding='utf-8')
    print(f'Generated cards: {len(languages)} languages, {len(stamps)} public commits')


if __name__ == '__main__':
    main()
