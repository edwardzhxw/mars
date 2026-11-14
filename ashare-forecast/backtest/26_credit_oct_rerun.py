"""2026-11-14 证伪检查：把 10 月金融数据（央行官方 2026-11-13 发布）代入月度层与 3 个月组合，看机械输出变化。
只做“候选/临时”读数，不改 v1.2 正式预测，不改 data/ 与 results/ 中的正式文件（在临时目录重跑）。
10 月数据：M2 7.1%（余额 359.06 万亿）、M1 4.4%（116.9 万亿）、M0 10.7%（15 万亿）；
社融口径对实体经济人民币贷款：前十月 10.91 万亿 − 前三季度 11.50 万亿 ≈ −5895 亿（与 data/new_credit.csv 同口径）。
方法：评估行（2026-10）的货币/信用列改用 10 月值（原 v1.2 因 10 月数据未出而用 9 月），其余列与 v1.2 相同。"""
import os, shutil, subprocess, sys, json, tempfile
import pandas as pd
B = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(B); PY = sys.executable
tmp = tempfile.mkdtemp(); shutil.copytree(f'{ROOT}/backtest', f'{tmp}/backtest'); shutil.copytree(f'{ROOT}/data', f'{tmp}/data')
ms = pd.read_csv(f'{tmp}/data/money_supply.csv')
if not ms['月份'].astype(str).str.startswith('2026年10月').any():
    row = {c: None for c in ms.columns}
    row.update({'月份': '2026年10月份', '货币和准货币(M2)-数量(亿元)': 3590600.0, '货币和准货币(M2)-同比增长': 7.1, '货币(M1)-数量(亿元)': 1169000.0,
                '货币(M1)-同比增长': 4.4, '流通中的现金(M0)-数量(亿元)': 150000.0, '流通中的现金(M0)-同比增长': 10.7})
    pd.concat([pd.DataFrame([row]), ms]).to_csv(f'{tmp}/data/money_supply.csv', index=False)
nc = pd.read_csv(f'{tmp}/data/new_credit.csv')
if not nc['月份'].astype(str).str.startswith('2026年10月').any():
    pd.concat([pd.DataFrame([{'月份': '2026年10月份', '当月': -5895.0, '累计': 109100.0}]), nc]).to_csv(f'{tmp}/data/new_credit.csv', index=False)
tb = f'{tmp}/backtest'
subprocess.run([PY, '02_build_panel.py'], cwd=tb, check=True, capture_output=True)
shutil.copy(f'{B}/_credit_rerun_core.py', tb)
subprocess.run([PY, '_credit_rerun_core.py'], cwd=tb, check=True)
res = json.load(open(f'{tb}/rerun_credit.json'))
subprocess.run([PY, '17_forecast_v12.py'], cwd=tb, check=True, capture_output=True); base17 = json.load(open(f'{tb}/results/v12_current.json'))
s = json.load(open(f'{tb}/results/v1_summary.json')); s['current']['macro1m']['p_up'] = float(res['with_oct']['macro1m']['p_up'])
json.dump(s, open(f'{tb}/results/v1_summary.json', 'w'), ensure_ascii=False)
subprocess.run([PY, '17_forecast_v12.py'], cwd=tb, check=True, capture_output=True); oct17 = json.load(open(f'{tb}/results/v12_current.json'))
out = {'monthly_and_3m': res, 'v12_baseline': {k: base17[k] for k in ('1W', '1M')}, 'candidate_with_oct': {k: oct17[k] for k in ('1W', '1M')}}
json.dump(out, open(f'{B}/results/credit_oct_rerun_2026-11-14.json', 'w'), ensure_ascii=False, indent=1, default=str)
for k in ('1W', '1M'):
    print(k, 'v1.2', base17[k]['跌/震荡/涨(含事件层)'], '-> 候选', oct17[k]['跌/震荡/涨(含事件层)'])
shutil.rmtree(tmp)
