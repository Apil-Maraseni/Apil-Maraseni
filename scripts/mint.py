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
  contributionsCollection @include(if:$first) {
   totalCommitContributions totalPullRequestContributions
   contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
  }
  repositories(first:30, after:$cursor, ownerAffiliations:[OWNER], privacy:PUBLIC, isFork:false) {
   pageInfo { hasNextPage endCursor }
   nodes { stargazerCount languages(first:100, orderBy:{field:SIZE,direction:DESC}) {
    totalSize edges { size node { name } }
   } }
  }
 }
}
"""

def streak(days, today):
    day = min(today, max(days))
    if not days[day]:
        day -= timedelta(days=1)
    n = 0
    while days.get(day, 0):
        n += 1
        day -= timedelta(days=1)
    return str(n) + ('+' if n and day < min(days) else '')

def fetch():
    cursor, stars, langs = None, 0, Counter()
    while True:
        args = dict(login=os.environ['GITHUB_REPOSITORY_OWNER'], cursor=cursor, first=cursor is None)
        req = Request('https://api.github.com/graphql',
                      data=json.dumps(dict(query=QUERY, variables=args)).encode(),
                      headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],
                               'Content-Type':'application/json','User-Agent':'mint-profile'})
        with urlopen(req, timeout=45) as response:
            result = json.load(response)
        if result.get('errors'):
            raise RuntimeError(result['errors'])
        user = result['data']['user']
        if cursor is None:
            activity = user['contributionsCollection']
            cal = activity['contributionCalendar']
            days = {date.fromisoformat(d['date']):d['contributionCount']
                    for w in cal['weeks'] for d in w['contributionDays']}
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
    return (cal['totalContributions'], streak(days,datetime.now(timezone.utc).date()),
            activity['totalCommitContributions'],activity['totalPullRequestContributions'],stars,langs)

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

def render(total,run,commits,prs,stars,langs):
    a = label(26,36,'Contributions',18,gray)+label(24,100,f'{total:,}',56)
    a += label(494,37,'Current streak',17,gray,'end')
    a += label(494,91,run+(' day' if run=='1' else ' days'),32,mint,'end')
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
    return card(520,'GitHub activity over the past year and public repository stars',a),card(400,'Languages by bytes in public non-fork repositories',b)

if __name__=='__main__':
    demo = '--demo' in sys.argv
    data = (1284,'18',846,42,63,Counter(Python=54,JavaScript=26,**{'C++':12,'Other':8})) if demo else fetch()
    out=Path('demo' if demo else 'profile')
    out.mkdir(exist_ok=True)
    for name,svg in zip(['stats','top-langs'],render(*data)):
        (out/(name+'.svg')).write_text(svg,encoding='utf-8')
