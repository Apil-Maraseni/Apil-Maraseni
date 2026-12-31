"""Run with --demo in a temporary folder for sample output, or use GitHub Actions."""
import json, math, os, sys
from collections import Counter
from datetime import date, datetime, timezone, timedelta
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

QUERY = """
query($login:String!, $cursor:String, $first:Boolean!) {
 user(login:$login) {
  contributionsCollection @include(if:$first) { contributionYears }
  repositories(first:30, after:$cursor, ownerAffiliations:[OWNER], privacy:PUBLIC, isFork:false) {
   pageInfo { hasNextPage endCursor }
   nodes { stargazerCount languages(first:100, orderBy:{field:SIZE,direction:DESC}) {
    totalSize edges { size node { name } }
   } }
  }
 }
}
"""

YEAR_QUERY = """
query($login:String!, $start:DateTime!, $end:DateTime!) {
 user(login:$login) {
  contributionsCollection(from:$start,to:$end) {
   totalCommitContributions totalPullRequestContributions
   contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
  }
 }
}
"""

def query(document, **variables):
    variables['login'] = os.environ['GITHUB_REPOSITORY_OWNER']
    req = Request('https://api.github.com/graphql',
                  data=json.dumps(dict(query=document, variables=variables)).encode(),
                  headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],
                           'Content-Type':'application/json','User-Agent':'mint-profile'})
    with urlopen(req, timeout=45) as response:
        result = json.load(response)
    if result.get('errors'):
        raise RuntimeError(result['errors'])
    return result['data']['user']

def streaks(days, today):
    previous = None
    run = longest = 0
    for day in sorted(days):
        if day > today or not days[day]:
            continue
        run = run + 1 if previous and (day - previous).days == 1 else 1
        longest = max(longest, run)
        previous = day
    current = run if previous and (today - previous).days <= 1 else 0
    return current, longest

def history(years, today):
    days = {}
    total = commits = prs = 0
    for year in sorted(set(years) | {today.year}):
        if year > today.year:
            continue
        last = min(today, date(year, 12, 31))
        activity = query(YEAR_QUERY, start=f'{year}-01-01T00:00:00Z',
                         end=f'{last}T23:59:59Z')['contributionsCollection']
        cal = activity['contributionCalendar']
        for week in cal['weeks']:
            for item in week['contributionDays']:
                day = date.fromisoformat(item['date'])
                if day.year == year and day <= last:
                    days[day] = item['contributionCount']
        print(f"{year} contributions: {cal['totalContributions']}")
        total += cal['totalContributions']
        commits += activity['totalCommitContributions']
        prs += activity['totalPullRequestContributions']
    if sum(days.values()) != total:
        raise ValueError('Daily and yearly contribution totals disagree')
    return total, *streaks(days, today), commits, prs

def fetch():
    cursor, stars, langs = None, 0, Counter()
    while True:
        user = query(QUERY, cursor=cursor, first=cursor is None)
        if cursor is None:
            stats = history(user['contributionsCollection']['contributionYears'],
                            datetime.now(timezone.utc).date())
        repos = user['repositories']
        for repo in repos['nodes']:
            stars += repo['stargazerCount']
            data = repo['languages']
            for e in data['edges']:
                langs[e['node']['name']] += e['size']
            langs['Other'] += data['totalSize'] - sum(e['size'] for e in data['edges'])
        if not repos['pageInfo']['hasNextPage']:
            break
        cursor = repos['pageInfo']['endCursor']
    return (*stats, stars, langs)

mint, white, gray = '#5eead4','#effafa','#a4b8c0'
def label(x,y,value,size,color=white,anchor='start',weight=600):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
            f'font-family="Segoe UI,Arial,sans-serif" font-size="{size}" '
            f'font-weight="{weight}">{escape(str(value))}</text>')

def card(width,title,body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="250" viewBox="0 0 {width} 250" role="img">
<title>{escape(title)}</title>
<defs><linearGradient id="wave"><stop stop-color="#219b99"/><stop offset=".52" stop-color="#83ffdf"/><stop offset="1" stop-color="#37c3c6"/></linearGradient></defs>
<rect x="1" y="1" width="{width-2}" height="248" rx="20" fill="#101c21" stroke="#284347" stroke-width="2"/>
{body}</svg>"""

def render(total,run,longest,commits,prs,stars,langs):
    a = label(26,37,'All-time contributions',16,gray)
    a += label(24,98,f'{total:,}',48 if total < 100000 else 36)
    for x, title, value in [(286,'Current streak',run),(435,'Longest streak',longest)]:
        a += label(x,37,title,16,gray,'middle')
        a += label(x,89,f"{value} day{'s' if value != 1 else ''}",29 if value < 100 else 24,mint,'middle')
    for j in range(16):
        points=[]
        for x in range(0,469,3):
            y=150+1.7*j+math.sin(x/39+j*.16)*14+math.cos(x/25)*6-x*.038
            points.append(f'{26+x},{y:.1f}')
        a += '<polyline fill="none" stroke="url(#wave)" stroke-opacity="'+str(round(.92-j*.04,2))+'" stroke-width="1.25" points="'+' '.join(points)+'"/>'
    for x,anchor,value in [(26,'start',f'{commits:,} commits'),(260,'middle',f'{prs:,} pull requests'),(494,'end',f'{stars:,} stars')]:
        a += label(x,221,value,17,white,anchor)
    b = label(25,36,'Most used languages',18,gray)
    entries = [(k,v) for k,v in langs.most_common() if v and k!='Other']
    size = sum(langs.values())
    if len(entries)>4 or langs['Other']:
        entries=entries[:3]
        entries.append(('Other', size-sum(v for k,v in entries)))
    if not size:
        b += label(25,132,'No public language data',17)
    pos=25
    for i,(name,value) in enumerate(entries):
        color=[mint,'#70acff','#ffca76','#b89aff'][i]
        share=value/size
        width=350*share
        b += f'<rect x="{pos:.2f}" y="60" width="{max(.1,width-2):.2f}" height="16" rx="5" fill="{color}"/>'
        pos+=width
        y=113+36*i
        b+=f'<circle cx="31" cy="{y-6}" r="5" fill="{color}"/>'
        b+=label(48,y,name if len(name)<=23 else name[:22]+'…',17)
        b+=label(374,y,f'{share:.1%}' if share>=.0005 else '<0.1%',17,white,'end')
    return card(520,'All-time GitHub contributions, current and longest streaks, and public repository stars',a),card(400,'Languages by bytes in public non-fork repositories',b)

if __name__=='__main__':
    demo = '--demo' in sys.argv
    data = (1284,18,36,846,42,63,Counter(Python=54,JavaScript=26,**{'C++':12,'Other':8})) if demo else fetch()
    out=Path('demo' if demo else 'profile')
    out.mkdir(exist_ok=True)
    for name,svg in zip(['stats','top-langs'],render(*data)):
        (out/(name+'.svg')).write_text(svg,encoding='utf-8')
