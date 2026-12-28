import sys,math,itertools
# Card model tuning and test. Run from the project folder: python tools/tune_cards.py
sys.path.insert(0,".")
import players
from datetime import date
M,_=players.load()
def season(m): y,mo=int(m['date'][:4]),int(m['date'][5:7]); return y if mo>=7 else y-1
tune=[m for m in M if season(m)==2025 and m['date']<'2026-01-15']
hold=[m for m in M if season(m)==2025 and m['date']>='2026-01-15']+[m for m in M if season(m)==2026]
def run(ms,settings,variant='model'):
    ll=n=pred=act=0; cache={}; rows=[]
    for m in ms:
        d=m['date']
        if d not in cache: cache[d]=players.Model(M,date.fromisoformat(d),settings)
        md=cache[d]
        for r in m['rows']:
            if not r['start']: continue
            opp=m['away'] if r['team']==m['home'] else m['home']
            if variant=='model': p=md.card_chance(r['id'],opp,m['referee'])
            else:
                pl=md.players.get(r['id'],{}); base=1-math.exp(-md.card_rate*.9)
                p=base if variant=='flat' else (pl.get('yellow',0)+10*base)/(pl.get('apps',0)+10)
            p=min(max(p,1e-3),.999)
            ll-=math.log(p if r['yellow'] else 1-p); n+=1; pred+=p; act+=r['yellow']; rows.append((p,r['yellow']))
    return ll/n,n,pred/n,act/n,rows
P=dict(players.SETTINGS)
grid=dict(half_life=[180,365,800,3000],prior_90s=[4,8,12,20,35],foul_prior_90s=[2,5,10],foul_share=[0,.3,.6,.9,1.2],referee_power=[0,.25,.5,.75,1],opponent_power=[0,.25,.5,1],scale=[.85,.95,1,1.05,1.15])
best=run(tune,P)[0]
for k,vals in grid.items():
    for v in vals:
        x=run(tune,{**P,k:v})[0]
        if x<best-1e-6: best,P=x,{**P,k:v}
    print(k,P[k],round(best,5),flush=True)
print(P)
for name,ms in (('tune',tune),('unseen',hold)):
    for var in ('flat','own rate','model'):
        ll,n,pr,ac,rows=run(ms,P,'model' if var=='model' else ('flat' if var=='flat' else 'own'))
        print(f"{name:7}{var:9} logloss {ll:.4f} n={n} mean predicted {pr:.1%} actual {ac:.1%}")
    rows.sort()
    q=len(rows)//5
    print('  calibration (model, five groups): ',[f"{sum(p for p,_ in rows[i*q:(i+1)*q])/q:.0%}->{sum(a for _,a in rows[i*q:(i+1)*q])/q:.0%}" for i in range(5)])
    top=0;hit=0
    for m in ms:
        md=players.Model(M,date.fromisoformat(m['date']),P)
        st=[(md.card_chance(r['id'],m['away'] if r['team']==m['home'] else m['home'],m['referee']),r['yellow']) for r in m['rows'] if r['start']]
        for p,a in sorted(st,reverse=True)[:3]: top+=1;hit+=a
    print(f'  top-3 card risks booked: {hit/top:.1%}')
