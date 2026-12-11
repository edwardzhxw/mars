#!/usr/bin/env python3
"""Re-run adopted recession_clim on point-in-time growth-inflation clocks.

Research-layer only. Copies the v1.1 / recession_clim probability construction
from backtest/15_round1_v12.py (build_weekly, vol3_row, zframe) and the untilted
weekly_probs / circular block bootstrap pattern from 16_round2_v12.py and
16b_round2_tilted.py. Does not rewrite official backtest results, retune
sigma-mix, or change v1.2.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA = os.path.join(ROOT, 'data')
BT_RES = os.path.join(ROOT, 'backtest', 'results')
PIT_PATH = os.path.join(
    ROOT,
    'research-progress',
    '2026-12-03-macro-release-vintage',
    'results',
    'daily_point_in_time_regimes.csv',
)
OUT = os.path.join(HERE, 'results')
os.makedirs(OUT, exist_ok=True)
CUTOFF = '2026-11-10'
TZ = ZoneInfo('Asia/Shanghai')

# Published round-1 targets (r3_calib_skill.csv / validation-2026-11-11.md)
TARGETS = {
    '1W': {
        '全': {'N': 671, 'skill_v11': 0.0361, 'skill_recession_clim': 0.0507},
        '2013-19': {'N': 341, 'skill_v11': 0.0557, 'skill_recession_clim': 0.0700},
        '2020-26': {'N': 330, 'skill_v11': 0.0129, 'skill_recession_clim': 0.0278},
        '衰退': {'N': 216, 'skill_v11': -0.0438, 'skill_recession_clim': 0.0000},
    },
    '1M': {
        '全': {'N': 669, 'skill_v11': 0.0206, 'skill_recession_clim': 0.0257},
        '2013-19': {'N': 341, 'skill_v11': 0.0352, 'skill_recession_clim': 0.0352},
        '2020-26': {'N': 328, 'skill_v11': 0.0039, 'skill_recession_clim': 0.0150},
        '衰退': {'N': 216, 'skill_v11': -0.0157, 'skill_recession_clim': 0.0000},
    },
}


class NpEnc(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o) if not pd.isna(o) else None
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return super().default(o)


def now_sh():
    return datetime.now(TZ).isoformat(timespec='seconds')


def b3(P, y):
    Y = np.eye(3)[y]
    return float(np.mean(np.sum((P - Y) ** 2, 1)))


def b3row(P, y):
    Y = np.eye(3)[y]
    return np.sum((P - Y) ** 2, 1)


def skill(P, C, y):
    bc = b3(C, y)
    return np.nan if bc == 0 else 1 - b3(P, y) / bc


def r4(x):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return float(np.round(x, 4))


def matches_target(got, target):
    if got is None or (isinstance(got, float) and np.isnan(got)):
        return False
    return r4(got) == r4(target) or abs(float(got) - float(target)) <= 5e-5


def as_bool(s):
    if isinstance(s, (bool, np.bool_)):
        return bool(s)
    if pd.isna(s):
        return False
    return str(s).strip().lower() in {'true', '1', 'yes'}


def as_mask(x):
    if isinstance(x, np.ndarray):
        return x.astype(bool)
    if hasattr(x, 'to_numpy'):
        return x.to_numpy(dtype=bool)
    if hasattr(x, 'values'):
        return np.asarray(x.values, dtype=bool)
    return np.asarray(x, dtype=bool)


def zframe(c, mix, h):
    f = pd.DataFrame({'ret': c.shift(-h) / c - 1, 's': mix * np.sqrt(h / 252), 'vol': mix})
    f['z'] = np.log(1 + f['ret']) / f['s']
    return f.loc['2005':].iloc[::5]


def vol3_row(t, h, band, p_tilt, f, mix, vol=None, mask=None, N=520):
    gap_days = int(h * 1.5) + 2
    cal = f.loc[:t - pd.Timedelta(days=gap_days)].dropna(subset=['z'])
    if mask is not None:
        m = mask.reindex(cal.index).fillna(False)
        cal2 = cal[m.values]
        if len(cal2) >= 16:
            cal = cal2
    cal = cal.iloc[-N:]
    vv = mix if vol is None else vol
    s = float(vv.loc[:t].iloc[-1]) * np.sqrt(h / 252)
    zz = cal['z'].values
    d = 0.0
    if p_tilt is not None:
        d = -np.quantile(zz, 1 - p_tilt)
    pu = float(np.mean(zz + d > np.log(1 + band) / s))
    pdn = float(np.mean(zz + d < np.log(1 - band) / s))
    pf = 1 - pu - pdn
    if pf < 0:
        pu += pf / 2
        pdn += pf / 2
        pf = 0
    hist = cal['ret'].dropna()
    clim = np.array([
        (hist < -band).mean(),
        ((hist >= -band) & (hist <= band)).mean(),
        (hist > band).mean(),
    ], dtype=float)
    return np.array([pdn, pf, pu], dtype=float), clim


def build_weekly(r, h, band, dir_shrink, c, mix, clk_obs, mc_obs):
    """Exact 15_round1_v12.py build_weekly, minus the unused untilted P0 call."""
    f = zframe(c, mix, h)
    rows = []
    for t, rec in r.iterrows():
        if pd.isna(rec['y']) or t not in mix.index:
            continue
        p_dir = dir_shrink * rec['p_up'] + (1 - dir_shrink) * rec['base']
        p_tilt = 0.5 * p_dir + 0.5 * rec['base']
        P, C = vol3_row(t, h, band, p_tilt, f, mix)
        per = t.to_period('M')
        rows.append({
            't': t,
            'y': rec['y'],
            'y3': 2 if rec['y'] > band else (0 if rec['y'] < -band else 1),
            'p_dir': p_dir,
            'p_tilt': p_tilt,
            'base': rec['base'],
            'p_dn': P[0], 'p_flat': P[1], 'p_up3': P[2],
            'c_dn': C[0], 'c_flat': C[1], 'c_up': C[2],
            'clk_obs': clk_obs.get(per, np.nan),
            'mc_obs': mc_obs.get(per, np.nan),
            'vol': float(mix.loc[:t].iloc[-1]),
            'month': t.month,
            'year': t.year,
        })
    return pd.DataFrame(rows).set_index('t')


def apply_rec_clim(P, C, clk):
    out = P.copy()
    rec = np.array([x == '衰退' for x in clk])
    out[rec] = C[rec]
    return out


def cbb_pair(e_new, e_old, e_clim, reps=2000, blk=26, seed=4):
    rng = np.random.default_rng(seed)
    n = len(e_new)
    sk, dsk = [], []
    for _ in range(reps):
        st = rng.integers(0, n, int(np.ceil(n / blk)))
        ix = np.concatenate([(s + np.arange(blk)) % n for s in st])[:n]
        sk.append(1 - e_new[ix].mean() / e_clim[ix].mean())
        dsk.append(e_old[ix].mean() - e_new[ix].mean())
    sk, dsk = np.array(sk), np.array(dsk)
    return {
        'sk5': r4(np.percentile(sk, 5)),
        'sk50': r4(np.percentile(sk, 50)),
        'sk95': r4(np.percentile(sk, 95)),
        'p_sk_pos': round(float((sk > 0).mean()), 3),
        'd5': r4(np.percentile(dsk, 5)),
        'd50': r4(np.percentile(dsk, 50)),
        'd95': r4(np.percentile(dsk, 95)),
        'p_better': round(float((dsk > 0).mean()), 3),
        'dmean': round(float(dsk.mean()), 6),
        'reps': int(reps),
        'blk': int(blk),
        'seed': int(seed),
        'n': int(n),
    }


def attach_pit(df, pit):
    cols = [
        'is_friday', 'is_month_end', 'dom', 'week_of_month',
        'shift1_clock', 'complete_clock', 'mixed_clock',
        'clock_Tm1_ready', 'pmi_Tm1_in_calendar', 'ppi_Tm1_in_calendar',
        'clock_lookahead', 'recession_shift1', 'recession_early_fire',
    ]
    part = pit.reindex(df.index)
    missing = int(part['shift1_clock'].isna().sum()) if 'shift1_clock' in part else len(df)
    out = df.copy()
    for c in cols:
        out[c] = part[c]
    for c in ['is_friday', 'is_month_end', 'clock_Tm1_ready', 'pmi_Tm1_in_calendar',
              'ppi_Tm1_in_calendar', 'clock_lookahead', 'recession_shift1', 'recession_early_fire']:
        out[c] = out[c].map(as_bool)
    out['calendar_complete'] = out['pmi_Tm1_in_calendar'] & out['ppi_Tm1_in_calendar']
    out['_pit_missing'] = part['shift1_clock'].isna() if 'shift1_clock' in part else True
    return out, missing


def pack_PC(df):
    P = np.column_stack([df['p_dn'], df['p_flat'], df['p_up3']]).astype(float)
    C = np.column_stack([df['c_dn'], df['c_flat'], df['c_up']]).astype(float)
    y = df['y3'].astype(int).values
    return P, C, y


def eval_skill_row(obj, sample, group, P, C, y, mask=None):
    if mask is None:
        mask = np.ones(len(y), dtype=bool)
    n = int(mask.sum())
    if n == 0:
        return {'对象': obj, '样本': sample, '分组': group, 'N': 0,
                '技能_v11': None, '技能_shift1规则': None, '技能_complete规则': None,
                '技能_mixed规则': None, '相对v11_complete增量': None,
                '相对shift1规则_complete增量': None}
    # increment in skill points (skill_new - skill_old); also store brier delta separately by caller
    return {
        '对象': obj, '样本': sample, '分组': group, 'N': n,
        '技能_v11': r4(skill(P['v11'][mask], C[mask], y[mask])),
        '技能_shift1规则': r4(skill(P['shift1'][mask], C[mask], y[mask])),
        '技能_complete规则': r4(skill(P['complete'][mask], C[mask], y[mask])),
        '技能_mixed规则': r4(skill(P['mixed'][mask], C[mask], y[mask])),
    }


def add_increments(row, P, C, y, mask):
    if mask is None or mask.sum() == 0:
        row['相对v11_complete增量'] = None
        row['相对shift1规则_complete增量'] = None
        row['相对v11_shift1增量'] = None
        return row
    s_v = skill(P['v11'][mask], C[mask], y[mask])
    s_s = skill(P['shift1'][mask], C[mask], y[mask])
    s_c = skill(P['complete'][mask], C[mask], y[mask])
    row['相对v11_shift1增量'] = r4(s_s - s_v)
    row['相对v11_complete增量'] = r4(s_c - s_v)
    row['相对shift1规则_complete增量'] = r4(s_c - s_s)
    return row


def weekly_probs_untilted(px, h, band, clk_obs, mc_obs):
    """16_round2_v12.py weekly_probs (no directional tilt)."""
    c, lr = px['close'], np.log(px['close']).diff()
    v20 = lr.rolling(20).std() * np.sqrt(252)
    v250 = lr.rolling(250, min_periods=120).std() * np.sqrt(252)
    mix = np.sqrt(0.5 * v20 ** 2 + 0.5 * v250 ** 2)
    f = pd.DataFrame({'s': mix * np.sqrt(h / 252), 'ret': c.shift(-h) / c - 1, 'vol': mix})
    f['z'] = np.log(1 + f['ret']) / f['s']
    f = f.dropna(subset=['s']).iloc[::5]
    rows = []
    for i in range(len(f)):
        t = f.index[i]
        if i < 80 or pd.isna(f['ret'].iloc[i]):
            continue
        if t > pd.Timestamp(CUTOFF):
            continue
        gap_days = int(h * 1.5) + 2
        cal = f.loc[:t - pd.Timedelta(days=gap_days)].dropna(subset=['z']).iloc[-520:]
        if len(cal) < 80:
            continue
        s = float(f['s'].iloc[i])
        zz = cal['z'].values
        pu = float(np.mean(zz > np.log(1 + band) / s))
        pdn = float(np.mean(zz < np.log(1 - band) / s))
        pf = 1 - pu - pdn
        if pf < 0:
            pu += pf / 2
            pdn += pf / 2
            pf = 0
        hist = cal['ret'].dropna()
        clim = np.array([
            (hist < -band).mean(),
            ((hist >= -band) & (hist <= band)).mean(),
            (hist > band).mean(),
        ])
        y3 = 2 if f['ret'].iloc[i] > band else (0 if f['ret'].iloc[i] < -band else 1)
        rows.append({
            't': t, 'y': float(f['ret'].iloc[i]), 'y3': y3,
            'p_dn': pdn, 'p_flat': pf, 'p_up3': pu,
            'c_dn': clim[0], 'c_flat': clim[1], 'c_up': clim[2],
            'clk_obs': clk_obs.get(t.to_period('M'), np.nan),
            'mc_obs': mc_obs.get(t.to_period('M'), np.nan),
        })
    return pd.DataFrame(rows).set_index('t')


def trigger_summary(df, sample_name, obj):
    s = (df['shift1_clock'] == '衰退')
    c = (df['complete_clock'] == '衰退')
    m = (df['mixed_clock'] == '衰退')
    early = df['recession_early_fire']
    ready = df['clock_Tm1_ready']
    out = {
        '对象': obj,
        '样本': sample_name,
        'N': int(len(df)),
        'shift1_衰退次数': int(s.sum()),
        'complete_衰退次数': int(c.sum()),
        'mixed_衰退次数': int(m.sum()),
        '两者都触发': int((s & c).sum()),
        '仅shift1触发': int((s & ~c).sum()),
        '仅complete触发': int((~s & c).sum()),
        'clock不一致日': int((df['shift1_clock'] != df['complete_clock']).sum()),
        'shift1与mixed不一致日': int((df['shift1_clock'] != df['mixed_clock']).sum()),
        'shift1提前触发(recession_early_fire)': int((s & early).sum()),
        '提前触发且complete取消': int((s & early & ~c).sum()),
        '提前触发但complete仍触发': int((s & early & c).sum()),
        '仅shift1且当时未齐备': int((s & ~c & ~ready).sum()),
        '仅shift1且当时已齐备': int((s & ~c & ready).sum()),
        '仅complete且当时未齐备': int((~s & c & ~ready).sum()),
        '仅complete且当时已齐备': int((~s & c & ready).sum()),
    }
    return out


def load_index(name):
    x = pd.read_csv(os.path.join(DATA, f'{name}.csv'), parse_dates=['date']).set_index('date').sort_index()
    return x.loc[:CUTOFF]


def main():
    started = now_sh()
    print(f'start {started}', flush=True)

    sh = pd.read_csv(
        os.path.join(DATA, 'sh_index_daily_em.csv'), parse_dates=['date']
    ).set_index('date').sort_index().loc['2002':CUTOFF]
    c = sh['close']
    lr = np.log(c).diff()
    v20 = lr.rolling(20).std() * np.sqrt(252)
    v250 = lr.rolling(250, min_periods=120).std() * np.sqrt(252)
    mix = np.sqrt(0.5 * v20 ** 2 + 0.5 * v250 ** 2)

    M = pd.read_csv(os.path.join(BT_RES, 'monthly_panel.csv'))
    M['p'] = pd.PeriodIndex(M['p'], freq='M')
    M = M.set_index('p')
    clk_obs = M['clock'].shift(1)
    mc_obs = M['mc_regime'].shift(1)

    r5 = pd.read_csv(os.path.join(BT_RES, 'r1_daily5_oos.csv'), parse_dates=['t']).set_index('t')
    r20 = pd.read_csv(os.path.join(BT_RES, 'v1_daily_oos.csv'), parse_dates=['t']).set_index('t')

    pit = pd.read_csv(PIT_PATH, parse_dates=['date']).set_index('date').sort_index()

    print('building tilted weekly v1.1 probabilities (round-1 protocol) ...', flush=True)
    W1 = build_weekly(r5, 5, 0.015, 0.3, c, mix, clk_obs, mc_obs)
    W2 = build_weekly(r20, 20, 0.03, 1.0, c, mix, clk_obs, mc_obs)
    print(f'N 1W {len(W1)} 1M {len(W2)}', flush=True)

    W1, miss1 = attach_pit(W1, pit)
    W2, miss2 = attach_pit(W2, pit)

    # ---------- consistency: shift1_clock vs monthly_panel shift(1) ----------
    cons_rows = []
    cons_detail = []
    for obj, df in [('1W', W1), ('1M', W2)]:
        a = df['clk_obs'].astype('string')
        b = df['shift1_clock'].astype('string')
        both_na = a.isna() & b.isna()
        disagree = (a != b) & ~both_na
        # pandas NA != comparison is True when one is NA; treat NA vs value as disagree
        cons_rows.append({
            '对象': obj,
            'N': int(len(df)),
            'pit缺失': int(df['_pit_missing'].sum()) if '_pit_missing' in df else miss1 if obj == '1W' else miss2,
            '双方都缺失': int(both_na.sum()),
            '不一致N': int(disagree.sum()),
            '不一致率': r4(float(disagree.mean())),
            'clk_obs为NA': int(a.isna().sum()),
            'shift1_clock为NA': int(b.isna().sum()),
        })
        if int(disagree.sum()) > 0:
            tmp = df.loc[disagree, ['clk_obs', 'shift1_clock', 'complete_clock', 'y', 'y3']].copy()
            tmp['对象'] = obj
            cons_detail.append(tmp.reset_index())
    cons = pd.DataFrame(cons_rows)
    cons.to_csv(os.path.join(OUT, 'consistency_shift1_vs_clk_obs.csv'), index=False)
    if cons_detail:
        pd.concat(cons_detail, ignore_index=True).to_csv(
            os.path.join(OUT, 'consistency_disagreements.csv'), index=False
        )
    print('consistency:\n', cons.to_string(index=False), flush=True)

    # ---------- replication on original sample using clk_obs AND shift1_clock ----------
    repl_rows = []
    repl_ok = True
    repl_notes = []
    for obj, df, _h, _band in [('1W', W1, 5, 0.015), ('1M', W2, 20, 0.03)]:
        P, C, y = pack_PC(df)
        methods = {
            'clk_obs': apply_rec_clim(P, C, df['clk_obs'].values),
            'shift1_clock': apply_rec_clim(P, C, df['shift1_clock'].values),
        }
        groups = {
            '全': np.ones(len(df), dtype=bool),
            '2013-19': df.index.year < 2020,
            '2020-26': df.index.year >= 2020,
        }
        for src, Prec in methods.items():
            rec_mask_map = {
                'clk_obs': as_mask(df['clk_obs'] == '衰退'),
                'shift1_clock': as_mask(df['shift1_clock'] == '衰退'),
            }
            groups_src = dict(groups)
            groups_src['衰退'] = rec_mask_map[src]
            for g, m in groups_src.items():
                got_v = skill(P[m], C[m], y[m])
                got_r = skill(Prec[m], C[m], y[m])
                tgt = TARGETS[obj][g]
                ok_n = int(m.sum()) == tgt['N']
                ok_v = matches_target(got_v, tgt['skill_v11'])
                ok_r = matches_target(got_r, tgt['skill_recession_clim'])
                ok = ok_n and ok_v and ok_r
                if src == 'clk_obs' or src == 'shift1_clock':
                    # official replication uses either; both must pass if they agree
                    pass
                repl_rows.append({
                    '对象': obj, '时钟源': src, '分组': g, 'N': int(m.sum()),
                    '目标N': tgt['N'], '技能_v11': r4(got_v), '目标_v11': tgt['skill_v11'],
                    '技能_recession_clim': r4(got_r), '目标_recession_clim': tgt['skill_recession_clim'],
                    'N匹配': ok_n, 'v11匹配': ok_v, '规则匹配': ok_r, '通过': ok,
                })
                # Primary replication requirement: clk_obs OR shift1, we require BOTH if consistent
                if not ok:
                    repl_ok = False
                    repl_notes.append(
                        f"{obj}/{src}/{g}: N={int(m.sum())} (target {tgt['N']}), "
                        f"v11={r4(got_v)} (target {tgt['skill_v11']}), "
                        f"clim={r4(got_r)} (target {tgt['skill_recession_clim']})"
                    )

    repl = pd.DataFrame(repl_rows)
    repl.to_csv(os.path.join(OUT, 'replication.csv'), index=False)
    # A source is considered a successful official replication if all of its groups pass
    src_pass = repl.groupby(['对象', '时钟源'])['通过'].all().to_dict()
    any_full_pass = all(src_pass.get((obj, src), False) for obj in ['1W', '1M'] for src in ['clk_obs', 'shift1_clock'])
    # Protocol: must reproduce using shift1 OR original clk_obs. If one source fully matches
    # both horizons, replication passes even if the other disagrees (that disagreement is
    # reported in the consistency check). If neither source fully matches, fail.
    clk_pass = all(src_pass.get((obj, 'clk_obs'), False) for obj in ['1W', '1M'])
    shift_pass = all(src_pass.get((obj, 'shift1_clock'), False) for obj in ['1W', '1M'])
    replication_passed = bool(clk_pass or shift_pass)
    if not replication_passed:
        repl_ok = False
    else:
        # If at least one official source passes all targets, do not fail the run solely
        # because a second source failed (that belongs to consistency).
        repl_ok = True
        if not (clk_pass and shift_pass):
            repl_notes.append(
                'One clock source fully replicated official skills; the other did not. '
                'See consistency check. Comparison may proceed using the passing source '
                'and will also be reported on both.'
            )

    repl_meta = {
        'passed': replication_passed,
        'clk_obs_passed': clk_pass,
        'shift1_clock_passed': shift_pass,
        'both_passed': bool(clk_pass and shift_pass),
        'notes': repl_notes,
        'targets_source': 'backtest/results/r3_calib_skill.csv and validation-2026-11-11.md',
    }
    json.dump(repl_meta, open(os.path.join(OUT, 'replication.json'), 'w'), ensure_ascii=False, indent=2)
    print('replication passed=', replication_passed, 'clk_obs=', clk_pass, 'shift1=', shift_pass, flush=True)
    print(repl.to_string(index=False), flush=True)

    if not replication_passed:
        print('REPLICATION FAILED. Stopping complete_clock comparison as pre-registered.', flush=True)
        meta = {
            'status': 'replication_failed; comparison not run',
            'started_at_shanghai': started,
            'finished_at_shanghai': now_sh(),
            'cutoff': CUTOFF,
            'replication': repl_meta,
            'consistency': cons.to_dict(orient='records'),
        }
        json.dump(meta, open(os.path.join(OUT, 'metadata.json'), 'w'), ensure_ascii=False, indent=2, cls=NpEnc)
        # still write weekly frames for diagnosis
        W1.drop(columns=['_pit_missing'], errors='ignore').to_csv(os.path.join(OUT, 'weekly_sample_1w.csv'))
        W2.drop(columns=['_pit_missing'], errors='ignore').to_csv(os.path.join(OUT, 'weekly_sample_1m.csv'))
        return 2

    # ---------- main comparison ----------
    skill_rows = []
    boot_rows = []
    trig_rows = []
    disagree_rows = []

    for obj, df0 in [('1W', W1), ('1M', W2)]:
        samples = {
            '原样本': df0,
            '日历完整主样本': df0[df0['calendar_complete']].copy(),
        }
        dropped = df0.index.difference(samples['日历完整主样本'].index)
        drop_rec = pd.DataFrame({
            '对象': obj,
            't': dropped,
            'shift1_clock': df0.loc[dropped, 'shift1_clock'].values if len(dropped) else [],
            'complete_clock': df0.loc[dropped, 'complete_clock'].values if len(dropped) else [],
            'pmi_Tm1_in_calendar': df0.loc[dropped, 'pmi_Tm1_in_calendar'].values if len(dropped) else [],
            'ppi_Tm1_in_calendar': df0.loc[dropped, 'ppi_Tm1_in_calendar'].values if len(dropped) else [],
            'y': df0.loc[dropped, 'y'].values if len(dropped) else [],
            'y3': df0.loc[dropped, 'y3'].values if len(dropped) else [],
        })
        drop_rec.to_csv(os.path.join(OUT, f'dropped_vs_original_{obj}.csv'), index=False)

        for sample_name, df in samples.items():
            Pv, C, y = pack_PC(df)
            meth = {
                'v11': Pv,
                'shift1': apply_rec_clim(Pv, C, df['shift1_clock'].values),
                'complete': apply_rec_clim(Pv, C, df['complete_clock'].values),
                'mixed': apply_rec_clim(Pv, C, df['mixed_clock'].values),
            }
            groups = [
                ('全', np.ones(len(df), dtype=bool)),
                ('2013-19', as_mask(df.index.year < 2020)),
                ('2020-26', as_mask(df.index.year >= 2020)),
                ('衰退_shift1定义', as_mask(df['shift1_clock'] == '衰退')),
                ('衰退_complete定义', as_mask(df['complete_clock'] == '衰退')),
                ('衰退_mixed定义', as_mask(df['mixed_clock'] == '衰退')),
                ('衰退_clk_obs定义', as_mask(df['clk_obs'] == '衰退')),
            ]
            for g, m in groups:
                if m.sum() < 1:
                    continue
                row = eval_skill_row(obj, sample_name, g, meth, C, y, m)
                add_increments(row, meth, C, y, m)
                skill_rows.append(row)

            # other official clock quadrants should be unchanged vs v1.1 when using complete
            for q in ['复苏', '过热', '滞胀']:
                for src, col in [('shift1', 'shift1_clock'), ('complete', 'complete_clock')]:
                    m = as_mask(df[col] == q)
                    if m.sum() < 12:
                        continue
                    row = eval_skill_row(obj, sample_name, f'{q}_{src}定义', meth, C, y, m)
                    add_increments(row, meth, C, y, m)
                    skill_rows.append(row)

            trig_rows.append(trigger_summary(df, sample_name, obj))

            # disagreement-day realized outcomes
            dis = df[df['shift1_clock'] != df['complete_clock']].copy()
            if len(dis):
                tmp = dis[['y', 'y3', 'shift1_clock', 'complete_clock', 'mixed_clock',
                           'dom', 'is_friday', 'clock_Tm1_ready', 'clock_lookahead',
                           'recession_early_fire']].reset_index()
                tmp['对象'] = obj
                tmp['样本'] = sample_name
                y3map = {0: '跌', 1: '震荡', 2: '涨'}
                tmp['分档'] = tmp['y3'].map(y3map)
                disagree_rows.append(tmp)

            # pre-registered subsets (descriptive / multiple testing)
            subset_masks = [
                ('月初dom1-10', (df['dom'] >= 1) & (df['dom'] <= 10)),
                ('月中后dom>=16', df['dom'] >= 16),
                ('周五', df['is_friday']),
                ('clock_lookahead', df['clock_lookahead']),
                ('shift1与complete不一致', df['shift1_clock'] != df['complete_clock']),
            ]
            for g, m0 in subset_masks:
                m = as_mask(m0)
                if m.sum() < 12:
                    row = eval_skill_row(obj, sample_name, g, meth, C, y, m)
                    add_increments(row, meth, C, y, m)
                    skill_rows.append(row)
                    continue
                row = eval_skill_row(obj, sample_name, g, meth, C, y, m)
                add_increments(row, meth, C, y, m)
                skill_rows.append(row)

            # bootstrap on this sample: complete rule vs climate, and vs shift1 rule
            eC = b3row(C, y)
            e_v = b3row(meth['v11'], y)
            e_s = b3row(meth['shift1'], y)
            e_c = b3row(meth['complete'], y)
            e_m = b3row(meth['mixed'], y)
            seed = 4
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'complete规则',
                '对照': '气候', **cbb_pair(e_c, e_s, eC, seed=seed),
                '点估计技能': r4(skill(meth['complete'], C, y)),
                '点估计对照技能': 0.0,
            })
            # overwrite 对照 labeling more clearly with two rows
            boot_rows[-1]['对照'] = '气候(技能分位); 增量对照为shift1规则'
            st_vs_shift = cbb_pair(e_c, e_s, eC, seed=seed)
            st_vs_v11 = cbb_pair(e_c, e_v, eC, seed=seed)
            st_shift_vs_clim = cbb_pair(e_s, e_v, eC, seed=seed)
            st_mix_vs_shift = cbb_pair(e_m, e_s, eC, seed=seed)
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'complete规则', '对照': '气候',
                '点估计技能': r4(skill(meth['complete'], C, y)),
                **{k: st_vs_shift[k] for k in ['sk5', 'sk50', 'sk95', 'p_sk_pos', 'reps', 'blk', 'seed', 'n']},
                'd5': None, 'd50': None, 'd95': None, 'p_better': None, 'dmean': None,
            })
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'complete规则', '对照': 'shift1规则',
                '点估计技能': r4(skill(meth['complete'], C, y)),
                '点估计对照技能': r4(skill(meth['shift1'], C, y)),
                'sk5': None, 'sk50': None, 'sk95': None, 'p_sk_pos': None,
                **{k: st_vs_shift[k] for k in ['d5', 'd50', 'd95', 'p_better', 'dmean', 'reps', 'blk', 'seed', 'n']},
            })
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'complete规则', '对照': 'v1.1',
                '点估计技能': r4(skill(meth['complete'], C, y)),
                '点估计对照技能': r4(skill(meth['v11'], C, y)),
                'sk5': None, 'sk50': None, 'sk95': None, 'p_sk_pos': None,
                **{k: st_vs_v11[k] for k in ['d5', 'd50', 'd95', 'p_better', 'dmean', 'reps', 'blk', 'seed', 'n']},
            })
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'shift1规则', '对照': '气候',
                '点估计技能': r4(skill(meth['shift1'], C, y)),
                **{k: st_shift_vs_clim[k] for k in ['sk5', 'sk50', 'sk95', 'p_sk_pos', 'reps', 'blk', 'seed', 'n']},
                'd5': None, 'd50': None, 'd95': None, 'p_better': None, 'dmean': None,
            })
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'shift1规则', '对照': 'v1.1',
                '点估计技能': r4(skill(meth['shift1'], C, y)),
                '点估计对照技能': r4(skill(meth['v11'], C, y)),
                'sk5': None, 'sk50': None, 'sk95': None, 'p_sk_pos': None,
                **{k: st_shift_vs_clim[k] for k in ['d5', 'd50', 'd95', 'p_better', 'dmean', 'reps', 'blk', 'seed', 'n']},
            })
            boot_rows.append({
                '对象': obj, '样本': sample_name, '方法': 'mixed规则', '对照': 'shift1规则',
                '点估计技能': r4(skill(meth['mixed'], C, y)),
                '点估计对照技能': r4(skill(meth['shift1'], C, y)),
                'sk5': None, 'sk50': None, 'sk95': None, 'p_sk_pos': None,
                **{k: st_mix_vs_shift[k] for k in ['d5', 'd50', 'd95', 'p_better', 'dmean', 'reps', 'blk', 'seed', 'n']},
            })

    # The first boot_rows append was a messy combined row; drop those with the old label
    boot_rows = [r for r in boot_rows if r.get('对照') != '气候(技能分位); 增量对照为shift1规则']

    skill_tab = pd.DataFrame(skill_rows)
    skill_tab.to_csv(os.path.join(OUT, 'main_skill_table.csv'), index=False)
    boot_tab = pd.DataFrame(boot_rows)
    boot_tab.to_csv(os.path.join(OUT, 'bootstrap_main.csv'), index=False)
    trig_tab = pd.DataFrame(trig_rows)
    trig_tab.to_csv(os.path.join(OUT, 'trigger_counts.csv'), index=False)
    if disagree_rows:
        dis_all = pd.concat(disagree_rows, ignore_index=True)
        dis_all.to_csv(os.path.join(OUT, 'disagreement_days.csv'), index=False)
        # compact summary of disagreement outcomes
        summ = []
        for (obj, sample), g in dis_all.groupby(['对象', '样本']):
            # unique dates: original sample and calendar sample may duplicate
            # already separated by 样本
            y3map = {0: '跌', 1: '震荡', 2: '涨'}
            rec = {
                '对象': obj, '样本': sample, 'N': int(len(g)),
                '均收益': r4(g['y'].mean()),
                '跌': int((g['y3'] == 0).sum()),
                '震荡': int((g['y3'] == 1).sum()),
                '涨': int((g['y3'] == 2).sum()),
                '仅shift1为衰退': int(((g['shift1_clock'] == '衰退') & (g['complete_clock'] != '衰退')).sum()),
                '仅complete为衰退': int(((g['complete_clock'] == '衰退') & (g['shift1_clock'] != '衰退')).sum()),
                '象限都非衰退但不同': int(((g['shift1_clock'] != '衰退') & (g['complete_clock'] != '衰退')).sum()),
            }
            summ.append(rec)
        pd.DataFrame(summ).to_csv(os.path.join(OUT, 'disagreement_summary.csv'), index=False)
    else:
        dis_all = pd.DataFrame()

    W1.drop(columns=['_pit_missing'], errors='ignore').to_csv(os.path.join(OUT, 'weekly_sample_1w.csv'))
    W2.drop(columns=['_pit_missing'], errors='ignore').to_csv(os.path.join(OUT, 'weekly_sample_1m.csv'))

    print('\n===== main skill (原样本 / 日历完整, 全与两段与衰退) =====')
    show = skill_tab[skill_tab['分组'].isin([
        '全', '2013-19', '2020-26', '衰退_shift1定义', '衰退_complete定义'
    ])]
    print(show.to_string(index=False), flush=True)
    print('\n===== triggers =====')
    print(trig_tab.to_string(index=False), flush=True)

    # ---------- 16 untilted robustness ----------
    print('\nbuilding 16_round2 untilted weekly_probs (Shanghai + CSI500 + ChiNext) ...', flush=True)
    idx = {
        '上证综指': load_index('sh_index_daily_em').loc['2002':],
        '中证500': load_index('csi500'),
        '创业板指': load_index('cyb'),
    }
    r2_rows, r2_boot, r2_trig = [], [], []
    for nm, px in idx.items():
        for h, band, lab in [(5, 0.015, '1W'), (20, 0.03, '1M')]:
            o = weekly_probs_untilted(px, h, band, clk_obs, mc_obs)
            o, _ = attach_pit(o, pit)
            o = o.loc[o.index >= '2013-01-01']
            # keep rows with PIT clocks
            o = o[~o['shift1_clock'].isna()].copy()
            if len(o) < 50:
                continue
            samples = {
                '原样本2013起': o,
                '日历完整主样本': o[o['calendar_complete']].copy(),
            }
            for sample_name, df in samples.items():
                Pv, C, y = pack_PC(df)
                meth = {
                    'v11': Pv,
                    'shift1': apply_rec_clim(Pv, C, df['shift1_clock'].values),
                    'complete': apply_rec_clim(Pv, C, df['complete_clock'].values),
                    'mixed': apply_rec_clim(Pv, C, df['mixed_clock'].values),
                }
                groups = [
                    ('全', np.ones(len(df), dtype=bool)),
                    ('2013-19', as_mask(df.index.year < 2020)),
                    ('2020-26', as_mask(df.index.year >= 2020)),
                    ('衰退_shift1定义', as_mask(df['shift1_clock'] == '衰退')),
                    ('衰退_complete定义', as_mask(df['complete_clock'] == '衰退')),
                ]
                for g, m in groups:
                    if m.sum() < 12:
                        continue
                    row = eval_skill_row(lab, sample_name, g, meth, C, y, m)
                    add_increments(row, meth, C, y, m)
                    row['标的'] = nm
                    row['协议'] = '16_untilted'
                    r2_rows.append(row)
                r2_trig.append({**trigger_summary(df, sample_name, lab), '标的': nm, '协议': '16_untilted'})
                if nm == '上证综指' and sample_name in {'原样本2013起', '日历完整主样本'}:
                    eC = b3row(C, y)
                    e_s = b3row(meth['shift1'], y)
                    e_c = b3row(meth['complete'], y)
                    st = cbb_pair(e_c, e_s, eC, seed=2)
                    r2_boot.append({
                        '标的': nm, '对象': lab, '样本': sample_name,
                        '方法': 'complete规则', '对照': '气候',
                        '点估计技能': r4(skill(meth['complete'], C, y)),
                        **{k: st[k] for k in ['sk5', 'sk50', 'sk95', 'p_sk_pos', 'reps', 'blk', 'seed', 'n']},
                    })
                    r2_boot.append({
                        '标的': nm, '对象': lab, '样本': sample_name,
                        '方法': 'complete规则', '对照': 'shift1规则',
                        '点估计技能': r4(skill(meth['complete'], C, y)),
                        '点估计对照技能': r4(skill(meth['shift1'], C, y)),
                        **{k: st[k] for k in ['d5', 'd50', 'd95', 'p_better', 'dmean', 'reps', 'blk', 'seed', 'n']},
                    })

    r2_skill = pd.DataFrame(r2_rows)
    r2_skill.to_csv(os.path.join(OUT, 'round2_untilted_skill.csv'), index=False)
    pd.DataFrame(r2_boot).to_csv(os.path.join(OUT, 'bootstrap_round2_untilted.csv'), index=False)
    pd.DataFrame(r2_trig).to_csv(os.path.join(OUT, 'trigger_counts_round2.csv'), index=False)
    print(r2_skill[r2_skill['分组'].isin(['全', '衰退_shift1定义', '衰退_complete定义'])].to_string(index=False), flush=True)

    # ---------- highlights for write-up ----------
    def pick(tab, obj, sample, group, col):
        sub = tab[(tab['对象'] == obj) & (tab['样本'] == sample) & (tab['分组'] == group)]
        if sub.empty:
            return None
        return sub.iloc[0][col]

    highlights = {
        'cutoff': CUTOFF,
        'timezone': 'Asia/Shanghai',
        'started_at_shanghai': started,
        'finished_at_shanghai': now_sh(),
        'replication': repl_meta,
        'consistency': cons.to_dict(orient='records'),
        'N': {
            '1W_原样本': int(len(W1)),
            '1W_日历完整主样本': int(W1['calendar_complete'].sum()),
            '1W_差额': int((~W1['calendar_complete']).sum()),
            '1M_原样本': int(len(W2)),
            '1M_日历完整主样本': int(W2['calendar_complete'].sum()),
            '1M_差额': int((~W2['calendar_complete']).sum()),
        },
        'main_original': {},
        'main_calendar': {},
        'triggers_original': trig_tab[trig_tab['样本'] == '原样本'].to_dict(orient='records'),
        'triggers_calendar': trig_tab[trig_tab['样本'] == '日历完整主样本'].to_dict(orient='records'),
        'note': (
            'Quasi-real-time: final-vintage values with planned publication dates. '
            'Not true first-release vintages. Research layer only; v1.2 unchanged.'
        ),
    }
    for sample_key, sample_name in [('main_original', '原样本'), ('main_calendar', '日历完整主样本')]:
        block = {}
        for obj in ['1W', '1M']:
            block[obj] = {}
            for g in ['全', '2013-19', '2020-26', '衰退_shift1定义', '衰退_complete定义']:
                block[obj][g] = {
                    'N': pick(skill_tab, obj, sample_name, g, 'N'),
                    '技能_v11': pick(skill_tab, obj, sample_name, g, '技能_v11'),
                    '技能_shift1规则': pick(skill_tab, obj, sample_name, g, '技能_shift1规则'),
                    '技能_complete规则': pick(skill_tab, obj, sample_name, g, '技能_complete规则'),
                    '技能_mixed规则': pick(skill_tab, obj, sample_name, g, '技能_mixed规则'),
                    '相对v11_complete增量': pick(skill_tab, obj, sample_name, g, '相对v11_complete增量'),
                    '相对shift1规则_complete增量': pick(skill_tab, obj, sample_name, g, '相对shift1规则_complete增量'),
                }
        highlights[sample_key] = block
    json.dump(highlights, open(os.path.join(OUT, 'highlights.json'), 'w'), ensure_ascii=False, indent=2, cls=NpEnc)

    meta = {
        'status': 'executed; research-layer robustness only; not a formal adoption or rejection',
        'started_at_shanghai': started,
        'finished_at_shanghai': now_sh(),
        'cutoff': CUTOFF,
        'timezone': 'Asia/Shanghai',
        'formal_model': 'v1.2 unchanged',
        'sigma_mix_weights': 'unchanged (0.5, 0.5)',
        'replication': repl_meta,
        'quasi_real_time': True,
        'true_vintage': False,
        'overlap_note': 'h=20 origins are 5 sessions apart so 1M windows overlap; block bootstrap is used for this.',
        'round2_warning': (
            '16 untilted skills are not interchangeable with round-1 tilted point estimates. '
            'r4 Shanghai h=5 recession v11 skill is -1.33%, not -4.38%.'
        ),
    }
    json.dump(meta, open(os.path.join(OUT, 'metadata.json'), 'w'), ensure_ascii=False, indent=2, cls=NpEnc)
    print(f'\nDONE {meta["finished_at_shanghai"]}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
