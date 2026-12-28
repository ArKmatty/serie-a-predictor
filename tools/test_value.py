import sys; S=sys.argv[1]; sys.argv=[sys.argv[0],S]
from test_lineups import *
from datetime import timedelta
def vals(H,lag,kind):
    """log lineup value using only prices recorded at least `lag` days before the match"""
    log=defaultdict(list); usual=defaultdict(list); out={}
    def v(pid,day):
        c=[x for d,x in log[pid] if d<=day-timedelta(days=lag)] 
        return c[-1] if c else 3e6
    for day in sorted({r['date'] for r in H if r['p']}):
        ms=[r for r in H if r['date']==day and r['p']]
        for r in ms:
            f=[]
            for t in (r['HomeTeam'],r['AwayTeam']):
                L=[[x[0] for x in r['p'] if x[1]==t and x[2]]] if kind=='actual' else usual[t][-5:]
                if len(usual[t])<4: f=None;break
                f.append(sum(math.log(sum(v(p,day) for p in l)) for l in L)/len(L))
            if f: out[id(r)]=f[0]-f[1]
        for r in ms:
            for t in (r['HomeTeam'],r['AwayTeam']): usual[t].append([x[0] for x in r['p'] if x[1]==t and x[2]])
            for x in r['p']:
                if x[7]: log[x[0]].append((day,x[7]))
    return out
if __name__=='__main__':
    H=data(); R=[r for r in H if r['s'] in ('2425','2526','2627')]
    with ProcessPoolExecutor(2) as ex: B=dict(ex.map(base,(0,.25)))
    V={(l,k):vals(H,l,k) for l,k in ((1,'actual'),(60,'actual'),(180,'actual'),(1,'recent XI'))}
    use=[i for i,r in enumerate(R) if all(id(r) in v for v in V.values()) and app.market(r) and app.implied(r,('AvgCH','AvgCD','AvgCA'))]
    act={i:0 if R[i]['FTHG']>R[i]['FTAG'] else 1 if R[i]['FTHG']==R[i]['FTAG'] else 2 for i in use}
    ll=lambda p,i:-math.log(max(p[act[i]],1e-6)); mean=lambda P,I:sum(ll(P[i],i) for i in I)/len(I)
    hit=lambda P,I:sum(max(range(3),key=P[i].__getitem__)==act[i] for i in I)/len(I)
    mk={i:app.market(R[i])[0] for i in use}; b0={i:p3(*B[0][i]) for i in use}
    half=len(use)//2; folds=((use[:half],use[half:]),(use[half:],use[:half])); G=(0,.05,.1,.15,.2,.25,.3,.35,.4,.5)
    print(len(use),'matches; model now',round(mean(b0,use),4),f'{hit(b0,use):.1%}','| odds',round(mean(mk,use),4),f'{hit(mk,use):.1%}')
    for x in (0,.25):
        for key,v in V.items():
            tab={b:{i:p3(B[x][i][0]*math.exp(b*v[id(R[i])]/2),B[x][i][1]*math.exp(-b*v[id(R[i])]/2)) for i in use} for b in G}
            q={};ch=[]
            for tr,te in folds:
                b=min(G,key=lambda b:mean(tab[b],tr)); ch.append(b); q.update({i:tab[b][i] for i in te})
            seas={s:(round(mean(b0,I),3),round(mean(q,I),3),round(mean(mk,I),3)) for s in ('2425','2526','2627') for I in [[i for i in use if R[i]['s']==s]]}
            print(f'xG {x} value lag {key[0]:3}d {key[1]:9} strength {ch} {mean(q,use):.4f} {hit(q,use):.1%} vs now {ci([ll(q[i],i)-ll(b0[i],i) for i in use])} vs odds {ci([ll(q[i],i)-ll(mk[i],i) for i in use])}')
            if x==0: print('     now/new/odds by season',seas)
