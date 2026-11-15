import pandas as pd, numpy as np, glob, os
def spearmanr(a,b): return (pd.Series(a).rank().corr(pd.Series(b).rank()),)
d='/workspace/ashare-forecast/data/sw_l1/'
px={}
for f in glob.glob(d+'801*.csv'):
    s=pd.read_csv(f,parse_dates=['date']).set_index('date')['close']; px[os.path.basename(f)[:6]]=s
P=pd.DataFrame(px).sort_index()
mk=pd.read_csv(d+'sh000001.csv',parse_dates=['date']).set_index('date')['close']
W=P.resample('W-FRI').last().dropna(how='all'); M=mk.resample('W-FRI').last().reindex(W.index)
# only use industries with an observed price that week (avoid ffill of pre-listing)
R=np.log(W).diff(); Rm=np.log(M).diff()
W=W[W.index>='2005-01-01']; R=R.loc[W.index]; Rm=Rm.loc[W.index]
def fwd(h): return np.log(W).shift(-h)-np.log(W)
sig={}
sig['rev1w']=R
sig['mom4w']=R.rolling(4).sum()
sig['mom26s4']=R.shift(4).rolling(22).sum()
sig['mom52s4']=R.shift(4).rolling(48).sum()
# residual momentum: beta from 104w, residual sum over 26w skip 4 scaled by resid std
beta=R.rolling(104,min_periods=52).cov(Rm)
beta=pd.DataFrame({c:R[c].rolling(104,min_periods=52).cov(Rm)/Rm.rolling(104,min_periods=52).var() for c in R})
res=R.sub(beta.mul(Rm,axis=0))
sig['resmom26s4']=res.shift(4).rolling(22).sum()/res.shift(4).rolling(22).std()
sig['resrev1w']=res
out=[]
for h in [1,4]:
    F=fwd(h)
    idx=W.index[::h]
    for name,S in sig.items():
        ics=[]
        for t in idx:
            x=S.loc[t]; y=F.loc[t]; m=x.notna()&y.notna()
            if m.sum()<14: continue
            ics.append((t,spearmanr(x[m].values,y[m].values)[0]))
        s=pd.Series(dict(ics))
        for lab,a,b in [('all','2005','2026'),('05-13','2005','2013'),('14-19','2014','2019'),('20-26','2020','2026')]:
            z=s[a:b]
            out.append(dict(h=h,signal=name,period=lab,n=len(z),meanIC=round(z.mean(),4),t=round(z.mean()/z.std()*np.sqrt(len(z)),2),hit=round((z>0).mean(),3)))
o=pd.DataFrame(out); print(o.to_string()); o.to_csv('ic_results.csv',index=False)
# top-bottom quintile 1w spread, rev1w and mom26s4, ann
F=fwd(1); S=sig['mom4w']; rows=[]
for t in W.index:
    x=S.loc[t]; y=F.loc[t]; m=x.notna()&y.notna()
    if m.sum()<14: continue
    q=x[m].rank(pct=True); rows.append((t,y[m][q>0.8].mean()-y[m][q<=0.2].mean()))
sp=pd.Series(dict(rows))
for a,b in [('2005','2026'),('2005','2013'),('2014','2019'),('2020','2026')]:
    z=sp[a:b]; print(a,b,'weekly Q5-Q1 mean %.3f%%  t %.2f  ann %.1f%%'%(z.mean()*100,z.mean()/z.std()*np.sqrt(len(z)),z.mean()*52*100))
# share of variance of industry weekly return explained by market
F1=fwd(1); mkt=F1.mean(axis=1); 
r2=[(F1[c].corr(mkt))**2 for c in F1]; print('median R2 of industry 1w ret on CS mean: %.2f'%np.nanmedian(r2))
