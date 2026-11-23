#!/usr/bin/env python3
"""Frozen retrospective sequential-OOS statistical experiment. No repository imports/network.
Run: python3 run_experiment.py --output results
Only files under --output are written. Inputs are verified decompressed SHA256 snapshots.
"""
from pathlib import Path
import argparse, gzip, hashlib, json, math, platform, sys
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / 'protocol.json').read_text())
MANIFEST = json.loads((HERE / 'input-manifest.json').read_text())
N = CFG['calibration_n']
NAMES = {'sh_index_daily_em': '上证综指', 'hs300_daily_em': '沪深300', 'csi500': '中证500', 'cyb': '创业板'}


REFERENCE = pd.read_csv(HERE / MANIFEST[0]['snapshot'], parse_dates=['date'])['date']
REFERENCE = pd.DatetimeIndex(REFERENCE).sort_values()


def load(m):
    raw = gzip.decompress((HERE / m['snapshot']).read_bytes())
    assert hashlib.sha256(raw).hexdigest() == m['sha256']
    d = pd.read_csv(HERE / m['snapshot'], parse_dates=['date']).set_index('date').sort_index()
    assert not d.index.duplicated().any()
    d = d.loc[CFG['history_start']: CFG['cutoff']].copy()
    v = d[['open', 'high', 'low', 'close']]
    assert np.isfinite(v.to_numpy()).all() and (v.to_numpy() > 0).all()
    assert (d.high + .011 >= v.max(axis=1)).all()
    assert (d.low - .011 <= v.min(axis=1)).all()
    grid = REFERENCE[(REFERENCE >= d.index.min()) & (REFERENCE <= d.index.max())]
    return d.reindex(grid)  # missing exchange sessions remain NaN, never filled


def build(d, h):
    r = np.log(d.close).diff()
    v20 = r.rolling(20).std(ddof=1) * np.sqrt(252)
    v250 = r.rolling(250).std(ddof=1) * np.sqrt(252)
    f = pd.DataFrame(index=d.index)
    f['v20'] = v20
    f['s_base'] = v20 * np.sqrt(h / 252)
    f['s_mix'] = np.sqrt(.5 * v20**2 + .5 * v250**2) * np.sqrt(h / 252)
    complete = d[['close', 'high', 'low']].notna().all(axis=1).rolling(h).sum().shift(-h).eq(h)
    f['ret'] = np.log(d.close.shift(-h) / d.close).where(complete)
    f['up'] = np.log(d.high.rolling(h).max().shift(-h) / d.close)
    f['dn'] = -np.log(d.low.rolling(h).min().shift(-h) / d.close)
    f['path'] = np.maximum(0, np.maximum(f.up, f.dn)).where(complete)
    f['pos'] = np.arange(len(d))
    # Grid is fixed before looking at returns; holiday gaps are actual sessions, not business-day fills.
    return f.iloc[250::CFG['origin_step']].copy()


def conf_q(x, p):
    return float(np.quantile(x, min(1., np.ceil((len(x) + 1) * p) / len(x))))


def predict(f, i, h):
    cur = f.iloc[i]
    cal = f.iloc[:i]
    cal = cal[(cal.pos + h <= cur.pos)]
    cal = cal.dropna(subset=['ret', 'path', 's_base', 's_mix', 'v20']).iloc[-N:]
    if len(cal) < N or not np.isfinite(cur[['s_base', 's_mix']].to_numpy(dtype=float)).all():
        return None
    assert (cal.pos + h <= cur.pos).all()
    q1, q2 = np.quantile(cal.v20, [1/3, 2/3])
    out = {'bin': 'low' if cur.v20 <= q1 else 'mid' if cur.v20 <= q2 else 'high',
           'bin_q1': q1, 'bin_q2': q2, 'cal_first': str(cal.index[0].date()),
           'cal_last': str(cal.index[-1].date()), 'n_cal': len(cal),
           'max_label_end_pos': int((cal.pos + h).max())}
    for method in ['base', 'mix']:
        s = cal['s_' + method].to_numpy()
        out['w_end_' + method] = conf_q(np.abs(cal.ret.to_numpy()) / s, .8) * cur['s_' + method]
        out['w_path_' + method] = conf_q(cal.path.to_numpy() / s, .9) * cur['s_' + method]
    return out


def metrics(g, method, typ):
    alpha = .2 if typ == 'end' else .1
    w = g['w_' + typ + '_' + method].to_numpy()
    if typ == 'end':
        lo = g.ret.to_numpy() < -w
        hi = g.ret.to_numpy() > w
        magnitude = np.abs(g.ret.to_numpy())
    else:
        lo = g.dn.to_numpy() > w
        hi = g.up.to_numpy() > w
        magnitude = g.path.to_numpy()
    covered = ~(lo | hi)
    score = 2*w + 2/alpha * np.maximum(magnitude-w, 0)
    bins = {b: float(covered[(g.bin == b).to_numpy()].mean()) if (g.bin == b).any() else np.nan
            for b in ['low', 'mid', 'high']}
    return {'n': len(g), 'coverage': covered.mean(), 'lower_miss': lo.mean(), 'upper_miss': hi.mean(),
            'width': (2*w).mean(), 'score': score.mean(),
            'low_cov': bins['low'], 'mid_cov': bins['mid'], 'high_cov': bins['high'],
            'bin_gap': np.nanmax(list(bins.values()))-np.nanmin(list(bins.values()))}, score


def hac_mean(x, lags=12):
    x = np.asarray(x, float)
    n = len(x)
    mu = float(x.mean()); z = x-mu
    S = float(z @ z) / n
    for lag in range(1, min(lags, n-1)+1):
        S += 2*(1-lag/(lags+1)) * float(z[lag:] @ z[:-lag]) / n
    se = math.sqrt(max(0., S)/n)
    t = mu/se if se > 0 else np.nan
    p = math.erfc(abs(t)/math.sqrt(2)) if np.isfinite(t) else np.nan
    return mu, se, t, p


def block_ci(x, rng, B=999, block=12):
    x = np.asarray(x, float); n = len(x)
    starts = rng.integers(0, n-block+1, size=(B, math.ceil(n/block)))
    ix = (starts[:, :, None] + np.arange(block)).reshape(B, -1)[:, :n]
    return np.quantile(x[ix].mean(axis=1), [.025, .975])


def bh(p):
    p = np.asarray(p, float); q = np.full(len(p), np.nan); good = np.flatnonzero(np.isfinite(p))
    order = good[np.argsort(p[good])]
    adj = p[order] * len(order) / np.arange(1, len(order)+1)
    q[order] = np.minimum(1, np.minimum.accumulate(adj[::-1])[::-1])
    return q


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--output', default='results'); args = ap.parse_args()
    out = Path(args.output)
    if not out.is_absolute(): out = HERE/out
    out.mkdir(parents=True, exist_ok=True)
    rows, audit, frames, raw_d = [], [], {}, {}
    for m in MANIFEST:
        asset = Path(m['source']).stem; d = load(m); raw_d[asset] = d
        for h in CFG['horizons']:
            f = build(d, h); nrows = 0
            for i, t in enumerate(f.index):
                cur = f.iloc[i]
                if t < pd.Timestamp(CFG['oos_start']) or not np.isfinite(cur.ret):
                    continue
                p = predict(f, i, h)
                if p is None: continue
                row = {'asset': asset, 'name': NAMES.get(asset, asset), 'sector': asset.startswith('801'),
                       'h': h, 'date': str(t.date()), 'resolve_date': str(d.index[int(cur.pos)+h].date()),
                       'origin_pos': int(cur.pos), 'ret': cur.ret, 'up': cur.up, 'dn': cur.dn,
                       'path': cur.path, 'vol20': cur.v20, **p}
                assert row['max_label_end_pos'] <= row['origin_pos']
                rows.append(row); nrows += 1
            audit.append({'asset':asset, 'h':h, 'reference_calendar_rows':len(d), 'missing_close_sessions':int(d.close.isna().sum()), 'first':str(d.index.min().date()),
                          'last':str(d.index.max().date()), 'oos_n':nrows,
                          'status':'eligible' if nrows else 'excluded: fewer than 520 settled calibration origins'})
            frames[(asset,h)] = f
    o = pd.DataFrame(rows)
    o.to_csv(out/'oos_predictions.csv.gz', index=False, compression={'method':'gzip','mtime':0})
    pd.DataFrame(audit).to_csv(out/'coverage_audit.csv', index=False)
    summaries, tests = [], []
    rng = np.random.default_rng(20261124)
    for (a,h), g in o.groupby(['asset','h'], sort=True):
        for typ in ['end','path']:
            score_map = {}
            for group in ['all','2013-2019','2020-2026']:
                sub = g if group == 'all' else g[g.date < '2020-01-01'] if group == '2013-2019' else g[g.date >= '2020-01-01']
                if sub.empty: continue
                for method in ['base','mix']:
                    m, s = metrics(sub, method, typ)
                    summaries.append({'asset':a,'h':h,'type':typ,'group':group,'method':method,**m})
                    if group == 'all': score_map[method] = s
            gain = score_map['base'] - score_map['mix']  # positive means candidate improves
            mu,se,t,p = hac_mean(gain)
            lo,hi = block_ci(gain,rng)
            tests.append({'asset':a,'h':h,'type':typ,'n':len(gain),'gain_mean':mu,'hac_se':se,'hac_t':t,
                          'p_two_sided':p,'bootstrap_ci_low':lo,'bootstrap_ci_high':hi})
    s = pd.DataFrame(summaries); tests = pd.DataFrame(tests)
    tests['bh_q_family'] = bh(tests.p_two_sided)
    s.to_csv(out/'summary.csv',index=False); tests.to_csv(out/'paired_score_tests.csv',index=False)
    pair = s[s.group == 'all'].drop(columns='group').pivot(index=['asset','h','type'], columns='method')
    pair.columns = ['_'.join(x) for x in pair.columns]; pair = pair.reset_index()
    pair['score_skill'] = 1-pair.score_mix/pair.score_base
    pair['width_change'] = pair.width_mix/pair.width_base-1
    pair['coverage_change'] = pair.coverage_mix-pair.coverage_base
    target = np.where(pair.type == 'end', .8, .9)
    pair['provisional_screen'] = ((np.abs(pair.coverage_mix-target) <= .03) &
                                   (pair.bin_gap_mix < pair.bin_gap_base) & (pair.width_mix <= pair.width_base))
    pair.to_csv(out/'paired_summary.csv',index=False)
    # Audit actual future path indexing against direct slices.
    path_checks = 0
    for (a,h), f in frames.items():
        d = raw_d[a]
        for i in [0, len(f)//2, max(0,len(f)-6)]:
            cur = f.iloc[i]; pos = int(cur.pos)
            if pos+h >= len(d): continue
            future = d.iloc[pos+1:pos+h+1]
            expected = max(0., math.log(future.high.max()/d.close.iloc[pos]), -math.log(future.low.min()/d.close.iloc[pos]))
            if not np.isfinite(cur.path): continue
            assert abs(cur.path-expected) < 1e-12
            path_checks += 1
    # Recompute forecasts from a data prefix with absolutely no future rows.
    prefix_checks = 0
    for a in ['sh_index_daily_em','801010']:
        d = raw_d[a]
        for h in CFG['horizons']:
            f = frames[(a,h)]
            avail = o[(o.asset==a)&(o.h==h)]
            for j in [0,len(avail)//2,len(avail)-1]:
                t = pd.Timestamp(avail.iloc[j].date); i = f.index.get_loc(t)
                p = predict(f,i,h)
                fp = build(d.loc[:t],h); pp = predict(fp,len(fp)-1,h)
                assert p is not None and pp is not None
                for key in ['w_end_base','w_end_mix','w_path_base','w_path_mix','bin_q1','bin_q2']:
                    assert abs(p[key]-pp[key]) < 1e-12, (a,h,t,key)
                assert p['bin'] == pp['bin']
                prefix_checks += 1
    meta = {'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,
            'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'protocol_sha256':hashlib.sha256((HERE/'protocol.json').read_bytes()).hexdigest(),
            'calendar_amendment_sha256':hashlib.sha256((HERE/'protocol-amendment-calendar.json').read_bytes()).hexdigest(),
            'n_assets_input':len(MANIFEST),'n_assets_eligible':int(o.asset.nunique()),
            'n_asset_horizon_interval_tests':len(tests),'n_origin_horizon_rows':len(o),
            'first_oos':o.date.min(),'last_origin':o.date.max(),'last_resolve':o.resolve_date.max(),
            'prefix_invariance_checks':prefix_checks,'direct_path_index_checks':path_checks,
            'availability_assertion':'all training endpoint positions <= forecast origin position',
            'seed':20261124,'block_length':12,'bootstrap_draws':999}
    (out/'run-metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(meta,ensure_ascii=False,indent=2))
    print('\nMedian across assets (not independent replications):')
    print(pair.groupby(['h','type'])[['score_skill','width_change','coverage_change','bin_gap_base','bin_gap_mix']].median().to_string())
    print('\nSH:'); print(pair[pair.asset=='sh_index_daily_em'].to_string(index=False))
    print('\nScreen counts:'); print(pair.groupby(['h','type']).provisional_screen.agg(['sum','count']).to_string())
    print('\nFDR beneficial:',int(((tests.bh_q_family<=.1)&(tests.gain_mean>0)).sum()),'harmful:',int(((tests.bh_q_family<=.1)&(tests.gain_mean<0)).sum()))

if __name__ == '__main__': main()
