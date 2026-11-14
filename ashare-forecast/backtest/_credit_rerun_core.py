import pandas as pd, numpy as np, json, os, warnings
warnings.filterwarnings('ignore')
from scipy.stats import spearmanr
src=open('04_v1_model.py').read()
exec(src[src.index('def stable_select'):src.index('def run(')])
nowsrc=src[src.index('def now('):src.index('wl = pd.concat')]
exec(nowsrc)
R='results'
M=pd.read_csv(f'{R}/monthly_panel.csv'); M['p']=pd.PeriodIndex(M['p'],freq='M'); M=M.set_index('p')
d=pd.read_csv(f'{R}/daily_panel.csv',parse_dates=['date']).set_index('date')
LAG=['m1','m1_chg3','m1m2','m1m2_chg3','m2','credit_imp','credit_imp_chg3','ppi','ppi_chg3','cpi','cpi_chg3','ppi_cpi','ip']
MONEY=['m1','m1_chg3','m1m2','m1m2_chg3','m2','credit_imp','credit_imp_chg3']
MF=['m1','m1_chg3','m1m2','m1m2_chg3','m2','credit_imp_chg3','pmi','pmi_chg3','ppi','ppi_chg3','cpi','cpi_chg3','ppi_cpi','cn10_chg3','cn10_pct','us10_chg3']
def build(use_oct):
    Mm=M.copy()
    for c in LAG: Mm[c]=Mm[c].shift(1)
    if use_oct:
        for c in MONEY: Mm.at[pd.Period('2026-10','M'),c]=M.at[pd.Period('2026-10','M'),c]
    dd=d['dy_spread_pct'].resample('ME').last(); dd.index=dd.index.to_period('M'); Mm['dy_spread_pct']=dd
    return Mm.loc['2008-01':]
S=json.load(open(f'{R}/v1_summary.json'))['current']
an=pd.read_csv(f'{R}/macro_analogs.csv')
res={}
for tag,uo in [('baseline_sep',False),('with_oct',True)]:
    Mm=build(uo)
    m1=now(Mm,MF+['dy_spread_pct'],'fwd1m',24,10,1); m3=now(Mm,MF+['dy_spread_pct'],'fwd3m',24,10,3)
    p_dir1m=.5*m1['p_up']+.2*S['daily20']['p_up']+.3*float((an['后1月%']>0).mean()*.3+.7*m1['base_up'])
    # 3M Rapach (same as 17)
    F=['m1','m1_chg3','m1m2','m1m2_chg3','m2','credit_imp_chg3','pmi','pmi_chg3','ppi','ppi_chg3','cpi','cpi_chg3','ppi_cpi','cn10_chg3','cn10_pct','us10_chg3','dy_spread_pct']
    tnow=pd.Period('2026-10','M'); tr=Mm.loc[:tnow-3].dropna(subset=['fwd3m']); up=(tr['fwd3m']>0).astype(int); base=up.mean(); ps={}
    for f in F:
        x=tr[f]; m=x.notna(); v=Mm.at[tnow,f]
        if pd.isna(v): continue
        qq=x[m].quantile([1/3,2/3]).values
        sel=((x<qq[0]) if v<qq[0] else ((x>qq[1]) if v>qq[1] else ((x>=qq[0])&(x<=qq[1]))))&m
        ps[f]=round(float((up[sel].sum()+10*base)/(sel.sum()+10)),3)
    res[tag]={'macro1m':m1,'macro3m':m3,'1M_p_dir':round(p_dir1m,4),'3M_rapach':round(float(np.mean(list(ps.values()))),4),'3M_base':round(float(base),3),'3M_factors':ps,
              'row':{c:(None if pd.isna(Mm.at[tnow,c]) else round(float(Mm.at[tnow,c]),4)) for c in MONEY}}
json.dump(res,open('rerun_credit.json','w'),ensure_ascii=False,indent=1,default=str)
for k,v in res.items():
    print(k,'row',v['row']); print(' macro1m',{kk:v['macro1m'][kk] for kk in ['selected','comp','comp_pct','p_up','base_up']})
    print(' macro3m',{kk:v['macro3m'][kk] for kk in ['selected','comp','p_up']}); print(' 1M p_dir',v['1M_p_dir'],' 3M rapach',v['3M_rapach'],v['3M_base'])
    print(' 3M factors', v['3M_factors'])
