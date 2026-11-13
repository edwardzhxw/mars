"""拉取申万一级行业指数（31 个）日线，以及上证综指对照序列。
来源：akshare.index_hist_sw / index_realtime_sw（申万宏源研究官网 swsresearch.com），
上证综指用 ak.stock_zh_index_daily_em。失败写入 coverage，不编造。
本脚本不改动 data/sh_index_daily_em.csv（指数层 v1.2 基准文件保持不动）。
"""
import os, time, json, traceback
import pandas as pd
import akshare as ak
CUTOFF = os.environ.get('CUTOFF', '2026-11-12')

B = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(B, '..', 'data', 'sw_l1')
os.makedirs(OUT, exist_ok=True)

SW_L1 = [
    ('801010', '农林牧渔'), ('801030', '基础化工'), ('801040', '钢铁'),
    ('801050', '有色金属'), ('801080', '电子'), ('801110', '家用电器'),
    ('801120', '食品饮料'), ('801130', '纺织服饰'), ('801140', '轻工制造'),
    ('801150', '医药生物'), ('801160', '公用事业'), ('801170', '交通运输'),
    ('801180', '房地产'), ('801200', '商贸零售'), ('801210', '社会服务'),
    ('801230', '综合'), ('801710', '建筑材料'), ('801720', '建筑装饰'),
    ('801730', '电力设备'), ('801740', '国防军工'), ('801750', '计算机'),
    ('801760', '传媒'), ('801770', '通信'), ('801780', '银行'),
    ('801790', '非银金融'), ('801880', '汽车'), ('801890', '机械设备'),
    ('801950', '煤炭'), ('801960', '石油石化'), ('801970', '环保'),
    ('801980', '美容护理'),
]

def retry(fn, n=3, wait=1.5):
    last = None
    for i in range(n):
        try:
            return fn()
        except Exception as e:
            last = e
            time.sleep(wait * (i + 1))
    raise last

rows = []
# 实时列表（用于核对 31 个代码，今值为盘中价，不作为收盘）
rt_ok, rt_err = False, ''
try:
    rt = retry(lambda: ak.index_realtime_sw(symbol='一级行业'))
    rt.to_csv(os.path.join(OUT, 'realtime_snapshot.csv'), index=False)
    rt_ok, rt_err = True, f'n={len(rt)}'
    print('OK realtime', rt.shape)
except Exception as e:
    rt_err = repr(e)[:300]
    print('FAIL realtime', rt_err)

for code, name in SW_L1:
    t0 = time.time()
    rec = {'code': code, 'name': name, 'status': 'fail', 'rows': 0,
           'start': '', 'end': '', 'error': '', 'sec': 0}
    try:
        df = retry(lambda: ak.index_hist_sw(symbol=code, period='day'))
        df = df.rename(columns={'代码': 'code', '日期': 'date', '收盘': 'close',
                                '开盘': 'open', '最高': 'high', '最低': 'low',
                                '成交量': 'volume', '成交额': 'amount'})
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date').drop_duplicates('date')
        # 11-13 若为未收盘的不完整 bar，不纳入；本任务以 11-12 为最新完整收盘
        df = df[df['date'] <= CUTOFF]
        path = os.path.join(OUT, f'{code}.csv')
        df.to_csv(path, index=False)
        rec.update(status='ok', rows=len(df),
                   start=str(df['date'].min().date()),
                   end=str(df['date'].max().date()),
                   sec=round(time.time() - t0, 1))
        print('OK', code, name, rec['rows'], rec['start'], rec['end'])
    except Exception as e:
        rec['error'] = repr(e)[:400]
        rec['sec'] = round(time.time() - t0, 1)
        print('FAIL', code, name, rec['error'])
    rows.append(rec)
    time.sleep(0.25)

# 上证综指对照（独立文件，不覆盖指数层基准）
t0 = time.time()
sh_rec = {'code': 'sh000001', 'name': '上证综指', 'status': 'fail', 'rows': 0,
          'start': '', 'end': '', 'error': '', 'sec': 0}
try:
    sh = retry(lambda: ak.stock_zh_index_daily_em(symbol='sh000001'))
    sh['date'] = pd.to_datetime(sh['date'])
    sh = sh.sort_values('date')
    sh = sh[sh['date'] <= CUTOFF]
    sh.to_csv(os.path.join(OUT, 'sh000001.csv'), index=False)
    sh_rec.update(status='ok', rows=len(sh),
                  start=str(sh['date'].min().date()),
                  end=str(sh['date'].max().date()),
                  sec=round(time.time() - t0, 1))
    print('OK sh000001', sh_rec['rows'], sh_rec['start'], sh_rec['end'])
except Exception as e:
    sh_rec['error'] = repr(e)[:400]
    sh_rec['sec'] = round(time.time() - t0, 1)
    print('FAIL sh000001', sh_rec['error'])
rows.append(sh_rec)

cov = pd.DataFrame(rows)
cov.to_csv(os.path.join(OUT, 'coverage.csv'), index=False)
meta = {
    'fetched_at': pd.Timestamp.now(tz='Asia/Shanghai').isoformat(),
    'source': 'akshare.index_hist_sw -> swsresearch.com; sh000001=stock_zh_index_daily_em',
    'cutoff': CUTOFF,
    'n_ok': int((cov['status'] == 'ok').sum()),
    'n_fail': int((cov['status'] != 'ok').sum()),
    'realtime_ok': rt_ok,
    'realtime_note': rt_err,
}
json.dump(meta, open(os.path.join(OUT, 'fetch_meta.json'), 'w'), ensure_ascii=False, indent=1)
print(cov.to_string(index=False))
print(meta)
