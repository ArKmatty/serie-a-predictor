import sys,json,math,time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
sys.path.insert(0,'.')
import app,players
S=sys.argv[1] if len(sys.argv)>1 else '.'
def data():
    hist=[]
    for y in ('2223','2324','2425','2526'):
        rs=app.parse_results(open(f'data/past_{y}.csv',encoding='utf-8').read(),xg=False)
        for r in rs: r['s']=y
        hist+=rs
    cur=app.load()[0]
    for r in cur: r['s']='2627'; r.pop('xg',None)  # the scripts blend xG themselves
    hist+=cur
    rich=json.load(open(S+'/rich.json')); recs={}
    fix=lambda t:{'Hellas Verona':'Verona'}.get(t,t)
    for y,s in ((2024,'2425'),(2025,'2526'),(2026,'2627')):
        for i,m in json.loads((players.CACHE/f'matches_{y}.json').read_text(encoding='utf-8')).items():
            info={r[0]:r for r in rich[i]}
            rows=[(r['id'],fix(r['team']),r['start'],r['min'],(info[r['id']][2] or 0)+(info[r['id']][3] or 0),info[r['id']][2] or 0,info[r['id']][5] or info[r['id']][4],info[r['id']][6]) for r in m['rows']]
            recs[(s,fix(m['home']),fix(m['away']))]=rows
    for r in hist:
        r['p']=recs.get((r['s'],r['HomeTeam'],r['AwayTeam']))
        if r['p']:
            r['xh']=sum(x[5] for x in r['p'] if x[1]==r['HomeTeam']); r['xa']=sum(x[5] for x in r['p'] if x[1]==r['AwayTeam'])
    return hist
def features(H):
    """Lineup features for each match, from earlier matches only (starters of the match itself are known)."""
    P=defaultdict(lambda:[0.,0.,0.,0.]); mv={}; usual=defaultdict(list); out={}
    for day in sorted({r['date'] for r in H if r['p']}):
        ms=[r for r in H if r['date']==day and r['p']]
        def val(pid):
            m,g,rt,n=P[pid]; return (g+3*.18)/(m/90+3),(rt+5*6.8)/(n+5),mv.get(pid,3e6)
        def team(ids):
            v=[val(i) for i in ids]; return sum(x[0] for x in v),sum(x[1] for x in v)/len(v),math.log(sum(x[2] for x in v))
        for r in ms:
            f=[]
            for t in (r['HomeTeam'],r['AwayTeam']):
                now=team([x[0] for x in r['p'] if x[1]==t and x[2]]); past=[team(l) for l in usual[t][-10:]]
                if len(past)<4: f=None; break
                avg=[sum(p[k] for p in past)/len(past) for k in range(3)]
                f.append((math.log(now[0]/avg[0]),now[1]-avg[1],now[2]-avg[2],now[2]))
            if f: out[id(r)]=f
        for r in ms:
            for t in (r['HomeTeam'],r['AwayTeam']): usual[t].append([x[0] for x in r['p'] if x[1]==t and x[2]])
            for pid,t,st,mn,g,xg,rt,v in r['p']:
                p=P[pid]; p[0]+=mn;p[1]+=g
                if rt: p[2]+=rt;p[3]+=1
                if v: mv[pid]=v
    return out
def base(x):
    """expected goals per match, with share x of xG in the signal"""
    H=data(); 
    if x:
        for r in H:
            r['gh'],r['ga']=r['FTHG'],r['FTAG']
            if r['p']: r['FTHG']=(1-x)*r['FTHG']+x*r['xh']; r['FTAG']=(1-x)*r['FTAG']+x*r['xa']
    prev={'2425':{r['HomeTeam'] for r in H if r['s']=='2324'},'2526':{r['HomeTeam'] for r in H if r['s']=='2425'},'2627':{r['HomeTeam'] for r in H if r['s']=='2526'}}
    c={};out=[]
    for r in H:
        if r['s'] not in prev: continue
        if r['date'] not in c: c[r['date']]=app.fit(H,r['date'],prev[r['s']])
        out.append(app.expected_goals(c[r['date']],r['HomeTeam'],r['AwayTeam']))
    return x,out
def p3(lh,la):
    p=app.probabilities(lh,la); return [p['home'],p['draw'],p['away']]
def ci(d): n=len(d);m=sum(d)/n;return f"{m:+.4f} +-{1.96*(sum((v-m)**2 for v in d)/n/n)**.5:.4f}"
if __name__=='__main__':
    t0=time.time(); H=data(); F=features(H); R=[r for r in H if r['s'] in ('2425','2526','2627')]
    with ProcessPoolExecutor(4) as ex: B=dict(ex.map(base,(0,.25,.5,.75)))
    use=[i for i,r in enumerate(R) if id(r) in F and app.market(r) and app.implied(r,('AvgCH','AvgCD','AvgCA'))]
    act={i:0 if R[i]['FTHG']>R[i]['FTAG'] else 1 if R[i]['FTHG']==R[i]['FTAG'] else 2 for i in use}
    mk={i:app.market(R[i])[0] for i in use}; cl={i:app.implied(R[i],('AvgCH','AvgCD','AvgCA')) for i in use}
    ll=lambda p,i:-math.log(max(p[act[i]],1e-6)); mean=lambda P,I:sum(ll(P[i],i) for i in I)/len(I)
    print('matches',len(use),'ready',round(time.time()-t0),'s')
    b0={i:p3(*B[0][i]) for i in use}
    print('model now',round(mean(b0,use),4),'market',round(mean(mk,use),4),'closing',round(mean(cl,use),4))
    for x in (.25,.5,.75):
        q={i:p3(*B[x][i]) for i in use}; print(f'xG share {x}: {mean(q,use):.4f}  change {ci([ll(q[i],i)-ll(b0[i],i) for i in use])}')
    half=len(use)//2; folds=((use[:half],use[half:]),(use[half:],use[:half]))
    def adj(b,k,i,x):
        lh,la=B[x][i]; h,a=F[id(R[i])]; d=b*((h[k]-a[k]) if k!=0 else 0)
        if k==0: return p3(lh*math.exp(b*h[0]),la*math.exp(b*a[0]))
        return p3(lh*math.exp(d/2),la*math.exp(-d/2))
    X=.5
    bx={i:p3(*B[X][i]) for i in use}
    best={}
    for k,name,grid in ((0,'attackers missing',(0,.2,.4,.7,1)),(1,'ratings vs usual XI',(0,.3,.6,1,1.5,2.5)),(2,'value vs usual XI',(0,.1,.2,.35,.5,.8)),(3,'lineup market value',(0,.05,.1,.15,.2,.3,.4))):
        tab={b:{i:adj(b,k,i,X) for i in use} for b in grid}; q={};ch=[]
        for tr,te in folds:
            b=min(grid,key=lambda b:mean(tab[b],tr)); ch.append(b); q.update({i:tab[b][i] for i in te})
        best[name]=q; print(f'{name:22} strength {ch}: {mean(q,use):.4f} change vs xG model {ci([ll(q[i],i)-ll(bx[i],i) for i in use])}')
    print('--- does it add anything to the odds? (weight chosen on the other half; negative = better than odds)')
    def pool(m,o,w): v=[a**(1-w)*b**w for a,b in zip(o,m)]; s=sum(v); return [z/s for z in v]
    for oname,o in (('odds',mk),('kick-off odds',cl)):
        for name,m in [('model now',b0),('xG model',bx)]+list(best.items()):
            G=(0,.05,.1,.2,.3,.4,.5); tab={w:{i:pool(m[i],o[i],w) for i in use} for w in G}; q={};ch=[]
            for tr,te in folds:
                w=min(G,key=lambda w:mean(tab[w],tr)); ch.append(w); q.update({i:tab[w][i] for i in te})
            print(f'{oname:14}+ {name:22} weight {ch} change {ci([ll(q[i],i)-ll(o[i],i) for i in use])}')
    print(round(time.time()-t0),'s')
