import sys,json,os
sys.path.insert(0,'.')
import players,app
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
out=sys.argv[1]
D={}
if os.path.exists(out): D=json.load(open(out))
ids=[(i,y) for y in (2024,2025,2026) for i in json.loads((players.CACHE/f'matches_{y}.json').read_text(encoding='utf-8'))]
K=('expected_goals','expected_assists','rating','bsd_rating','market_value_eur','goals','minutes_played')
def pull(i):
    try: return i,[[p['player_id'],p['team_id']]+[p.get(k) for k in K] for p in players.get(f'events/{i}/player-stats/')['player_stats']]
    except Exception as e: return i,str(e)
todo=[i for i,_ in ids if i not in D]
bad=[]
with ThreadPoolExecutor(4) as x:
    for i,r in x.map(pull,todo):
        if isinstance(r,str): bad.append(r)
        else: D[i]=r
json.dump(D,open(out,'w'))
print(len(D),'ok',len(bad),'failed',bad[:2])
yr=dict(ids)
for n,k in enumerate(K,2):
    c=defaultdict(lambda:[0,0])
    for i,rows in D.items():
        for r in rows:
            if r[8]: c[yr[i]][0]+=1; c[yr[i]][1]+=r[n] is not None
    print(k,{y:f'{b/a:.0%}' for y,(a,b) in c.items()})
v=defaultdict(lambda:defaultdict(set))
for i,rows in D.items():
    for r in rows: v[r[0]][yr[i]].add(r[6])
print('players whose market value changes within a season',sum(len(s-{None})>1 for p in v.values() for s in p.values()),'across seasons',sum(len(set().union(*p.values())-{None})>1 for p in v.values()),'of',len(v))
teams=set()
for m in players.load()[0]: teams|={m['home'],m['away']}
real=set()
for f in ('past_2425.csv','past_2526.csv'): real|={r['HomeTeam'] for r in app.parse_results(open(f'data/{f}',encoding='utf-8').read(),xg=False)}
real|={r['HomeTeam'] for r in app.load()[0]}
print('BSD only',teams-real,'ours only',real-teams)
