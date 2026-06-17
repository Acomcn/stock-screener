"""
A股智能选股 - 后端服务
提供数据采集API，支持AkShare和Tushare双数据源
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import pandas as pd
import numpy as np
import os
import json
from datetime import datetime, timedelta
import threading

app = Flask(__name__, static_folder='web_app')
CORS(app)

DATA_DIR = 'stock_data'
ALL_DATA_FILE = os.path.join(DATA_DIR, 'all_stock_data.pkl')
TUSHARE_TOKEN = os.environ.get('TUSHARE_TOKEN', '')

# 全局变量：采集状态
collect_status = {
    'running': False,
    'progress': '',
    'error': None,
    'last_update': None
}


@app.route('/')
def index():
    return send_from_directory('web_app', 'index.html')


@app.route('/<path:path>')
def static_files(path):
    return send_from_directory('web_app', path)


@app.route('/api/status')
def get_status():
    """获取系统状态"""
    data_exists = os.path.exists(ALL_DATA_FILE)
    data_info = None

    if data_exists:
        try:
            df = pd.read_pickle(ALL_DATA_FILE)
            data_info = {
                'stock_count': int(df['ts_code'].nunique()),
                'record_count': len(df),
                'date_range': f"{df['trade_date'].min()} ~ {df['trade_date'].max()}"
            }
        except Exception as e:
            data_info = {'error': str(e)}

    return jsonify({
        'data_exists': data_exists,
        'data_info': data_info,
        'collect_status': collect_status
    })


@app.route('/api/collect', methods=['POST'])
def start_collect():
    """开始采集数据"""
    if collect_status['running']:
        return jsonify({'error': '采集正在进行中'}), 400

    params = request.json
    source = params.get('source', 'akshare')
    token = params.get('token', '') or TUSHARE_TOKEN

    if source == 'tushare' and not token:
        return jsonify({'error': 'Tushare需要提供Token，请在设置中输入或配置TUSHARE_TOKEN环境变量'}), 400

    def collect_task():
        global collect_status
        collect_status['running'] = True
        collect_status['error'] = None
        collect_status['progress'] = '正在初始化...'

        try:
            if source == 'akshare':
                collect_akshare()
            else:
                collect_tushare(token)

            collect_status['progress'] = '采集完成'
            collect_status['last_update'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        except Exception as e:
            collect_status['error'] = str(e)
            collect_status['progress'] = f'采集失败: {str(e)}'
        finally:
            collect_status['running'] = False

    thread = threading.Thread(target=collect_task)
    thread.daemon = True
    thread.start()

    return jsonify({'message': '开始采集'})


@app.route('/api/collect/progress')
def collect_progress():
    """获取采集进度"""
    return jsonify(collect_status)


def collect_akshare():
    """使用AkShare采集数据"""
    global collect_status

    try:
        import akshare as ak
    except ImportError:
        os.system('pip install akshare -q')
        import akshare as ak

    collect_status['progress'] = '正在获取股票列表...'

    stock_info = ak.stock_info_a_code_name()
    stock_list = stock_info['code'].tolist()
    stock_names = dict(zip(stock_info['code'], stock_info['name']))

    collect_status['progress'] = f'共 {len(stock_list)} 只股票，开始采集...'

    end_date = datetime.now().strftime('%Y%m%d')
    start_date = (datetime.now() - timedelta(days=90)).strftime('%Y%m%d')

    all_data = []
    failed_count = 0

    for i, code in enumerate(stock_list):
        if i % 100 == 0:
            collect_status['progress'] = f'采集中: {i}/{len(stock_list)} (成功:{len(all_data)} 失败:{failed_count})'

        for attempt in range(3):
            try:
                df = ak.stock_zh_a_hist(
                    symbol=code,
                    period='daily',
                    start_date=start_date,
                    end_date=end_date,
                    adjust='qfq'
                )

                if df is not None and len(df) > 0:
                    df = df.rename(columns={
                        '日期': 'trade_date',
                        '开盘': 'open',
                        '收盘': 'close',
                        '最高': 'high',
                        '最低': 'low',
                        '成交量': 'vol',
                        '成交额': 'amount'
                    })
                    df['ts_code'] = code + ('.SZ' if code.startswith(('0', '3')) else '.SH')
                    df['name'] = stock_names.get(code, '')
                    df['trade_date'] = df['trade_date'].astype(str).str.replace('-', '')
                    df = df[['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol', 'amount', 'name']]
                    all_data.append(df)
                break
            except Exception:
                if attempt < 2:
                    import time
                    time.sleep(1 + attempt)
                continue
        else:
            failed_count += 1

        if failed_count > 50 and len(all_data) == 0:
            collect_status['error'] = 'AkShare数据接口连接失败，建议使用Tushare'
            collect_status['progress'] = '采集失败: 网络连接问题'
            return

    if all_data:
        final_df = pd.concat(all_data, ignore_index=True)

        os.makedirs(DATA_DIR, exist_ok=True)
        final_df.to_pickle(ALL_DATA_FILE)

        collect_status['progress'] = f'采集完成: {final_df["ts_code"].nunique()} 只股票 (失败:{failed_count})'
    else:
        collect_status['error'] = 'AkShare数据接口连接失败，建议使用Tushare'
        collect_status['progress'] = '采集失败: 无法获取数据'


def collect_tushare(token):
    """使用Tushare采集数据"""
    global collect_status

    try:
        import tushare as ts
    except ImportError:
        os.system('pip install tushare -q')
        import tushare as ts

    pro = ts.pro_api(token)

    collect_status['progress'] = '正在获取交易日历...'

    # 获取最近交易日
    trade_cal = pro.trade_cal(
        exchange='SSE',
        is_open='1',
        start_date=(datetime.now() - timedelta(days=90)).strftime('%Y%m%d'),
        end_date=datetime.now().strftime('%Y%m%d')
    )
    trade_dates = trade_cal[trade_cal['is_open'] == 1]['cal_date'].tolist()

    all_data = []
    total = len(trade_dates)

    stock_basic = pro.stock_basic(exchange='', list_status='L', fields='ts_code,name,industry')

    for i, date in enumerate(trade_dates):
        collect_status['progress'] = f'采集第 {i+1}/{total} 个交易日...'

        try:
            df = pro.daily(trade_date=date)
            if df is not None and len(df) > 0:
                df = df.merge(stock_basic[['ts_code', 'name', 'industry']], on='ts_code', how='left')
                df['trade_date'] = date
                all_data.append(df)
        except Exception:
            continue

    if all_data:
        final_df = pd.concat(all_data, ignore_index=True)
        final_df = final_df[['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol', 'amount', 'name']]

        os.makedirs(DATA_DIR, exist_ok=True)
        final_df.to_pickle(ALL_DATA_FILE)

        collect_status['progress'] = f'采集完成: {final_df["ts_code"].nunique()} 只股票'


@app.route('/api/stocks')
def get_stocks():
    """获取股票数据（用于前端筛选）"""
    if not os.path.exists(ALL_DATA_FILE):
        return jsonify({'error': '请先采集数据'}), 404

    try:
        df = pd.read_pickle(ALL_DATA_FILE)

        cutoff = (datetime.now() - timedelta(days=45)).strftime('%Y%m%d')
        df = df[df['trade_date'] >= cutoff]

        cols = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 'vol', 'amount', 'name']
        records = df[cols].to_dict('records')

        for r in records:
            for k in ['open', 'high', 'low', 'close']:
                if k in r and r[k] is not None:
                    r[k] = round(float(r[k]), 2)
            if 'vol' in r and r['vol'] is not None:
                r['vol'] = int(r['vol'])
            if 'amount' in r and r['amount'] is not None:
                r['amount'] = round(float(r['amount']), 2)
            if 'trade_date' in r:
                r['trade_date'] = str(r['trade_date'])

        return jsonify({
            'stocks': records,
            'count': int(df['ts_code'].nunique())
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================
# 后端选股逻辑
# ============================================================

def calc_kdj(df, n=9, m1=3, m2=3):
    low_list = df['low'].rolling(n, min_periods=1).min()
    high_list = df['high'].rolling(n, min_periods=1).max()
    rsv = (df['close'] - low_list) / (high_list - low_list) * 100
    k = pd.Series(np.nan, index=df.index)
    d = pd.Series(np.nan, index=df.index)
    k.iloc[0] = 50
    d.iloc[0] = 50
    for i in range(1, len(df)):
        k.iloc[i] = (m1 - 1) / m1 * k.iloc[i-1] + 1 / m1 * rsv.iloc[i]
        d.iloc[i] = (m2 - 1) / m2 * d.iloc[i-1] + 1 / m2 * k.iloc[i]
    return 3 * k - 2 * d


def calc_macd_dif(df, short=12, long=26):
    ema_short = df['close'].ewm(span=short, adjust=False).mean()
    ema_long = df['close'].ewm(span=long, adjust=False).mean()
    return ema_short - ema_long


def calc_short_trend(df):
    ema1 = df['close'].ewm(span=10, adjust=False).mean()
    return ema1.ewm(span=10, adjust=False).mean()


def calc_bull_bear_line(df):
    ma14 = df['close'].rolling(14).mean()
    ma28 = df['close'].rolling(28).mean()
    ma57 = df['close'].rolling(57).mean()
    ma114 = df['close'].rolling(114).mean()
    return (ma14 + ma28 + ma57 + ma114) / 4


@app.route('/api/screen', methods=['POST'])
def api_screen():
    """后端选股接口"""
    if not os.path.exists(ALL_DATA_FILE):
        return jsonify({'error': '请先采集数据'}), 404

    params = request.json or {}
    conditions = params.get('conditions', {})
    kdj_threshold = params.get('kdj_threshold', 13)

    try:
        all_df = pd.read_pickle(ALL_DATA_FILE)
    except Exception as e:
        return jsonify({'error': f'数据加载失败: {e}'}), 500

    stock_groups = all_df.groupby('ts_code')
    results = []

    for ts_code, group in stock_groups:
        try:
            name = group['name'].iloc[0] if 'name' in group.columns else ''
            industry = group['industry'].iloc[0] if 'industry' in group.columns else ''

            df = group.sort_values('trade_date').reset_index(drop=True)
            if len(df) < 30:
                continue

            j = calc_kdj(df)
            dif = calc_macd_dif(df)
            short_trend = calc_short_trend(df)
            bull_bear_line = calc_bull_bear_line(df)

            latest = len(df) - 1
            latest_j = j.iloc[latest]
            latest_dif = dif.iloc[latest]
            latest_short_trend = short_trend.iloc[latest]
            latest_bull_bear = bull_bear_line.iloc[latest]
            latest_close = df['close'].iloc[latest]

            if conditions.get('kdj', True) and latest_j >= kdj_threshold:
                continue
            if conditions.get('macd', True) and latest_dif <= 0:
                continue
            if conditions.get('trend', True):
                if not np.isnan(latest_short_trend) and not np.isnan(latest_bull_bear):
                    if latest_short_trend <= latest_bull_bear:
                        continue

            if conditions.get('support', True):
                recent_close = df['close'].iloc[-2:].values
                recent_bb = bull_bear_line.iloc[-2:].values
                valid = [i for i in range(2) if not np.isnan(recent_bb[i])]
                if len(valid) == 2 and all(recent_close[i] < recent_bb[i] for i in valid):
                    continue

            if conditions.get('volume', True):
                has_double = False
                lookback = min(60, len(df) - 1)
                for i in range(-lookback, 0):
                    if i - 1 >= -len(df):
                        if df['vol'].iloc[i] > 0 and df['vol'].iloc[i-1] > 0:
                            vol_ratio = df['vol'].iloc[i] / df['vol'].iloc[i-1]
                            price_chg = df['close'].iloc[i] - df['close'].iloc[i-1]
                            if vol_ratio >= 1.8 and price_chg > 0:
                                has_double = True
                                break
                if not has_double:
                    continue

            if conditions.get('distribution', True):
                recent_df = df.iloc[-60:] if len(df) >= 60 else df
                if len(recent_df) > 0:
                    high_prices = recent_df['high'].nlargest(2)
                    has_dist = False
                    for high_idx in high_prices.index:
                        idx_pos = recent_df.index.get_loc(high_idx)
                        nearby = recent_df['vol'].iloc[max(0, idx_pos-3):idx_pos+4]
                        if recent_df['vol'].iloc[idx_pos] >= nearby.max() * 0.9:
                            has_dist = True
                            break
                    if has_dist:
                        continue

            if conditions.get('bullish', True):
                recent_10 = df.iloc[-10:] if len(df) >= 10 else df
                bull = sum(1 for _, r in recent_10.iterrows() if r['close'] > r['open'])
                bear = len(recent_10) - bull
                if bull <= bear:
                    continue

            if conditions.get('shrink', True):
                recent5_amt = df['amount'].iloc[-5:].mean()
                latest_amt = df['amount'].iloc[-1]
                if latest_amt >= recent5_amt * 1.5:
                    continue

            recent_10 = df.iloc[-10:] if len(df) >= 10 else df
            bullish_days = sum(1 for _, r in recent_10.iterrows() if r['close'] > r['open'])
            bearish_days = len(recent_10) - bullish_days
            recent5_amt = df['amount'].iloc[-5:].mean()
            latest_amt = df['amount'].iloc[-1]

            results.append({
                'code': ts_code,
                'name': name,
                'industry': industry,
                'close': round(float(latest_close), 2),
                'jValue': round(float(latest_j), 2),
                'dif': round(float(latest_dif), 2),
                'shortTrend': round(float(latest_short_trend), 2) if not np.isnan(latest_short_trend) else '-',
                'bullBearLine': round(float(latest_bull_bear), 2) if not np.isnan(latest_bull_bear) else '-',
                'bullishDays': bullish_days,
                'bearishDays': bearish_days,
                'amountRatio': round(float(latest_amt / recent5_amt), 2) if recent5_amt > 0 else '-'
            })

        except Exception:
            continue

    return jsonify({'results': results, 'count': len(results)})


if __name__ == '__main__':
    os.makedirs(DATA_DIR, exist_ok=True)
    port = int(os.environ.get('PORT', 5000))
    print("=" * 50)
    print("  A股智能选股系统")
    print(f"  访问地址: http://localhost:{port}")
    print("=" * 50)

    if not os.path.exists(ALL_DATA_FILE) and TUSHARE_TOKEN:
        print("\n首次启动，自动采集数据...")
        def auto_collect():
            try:
                collect_tushare(TUSHARE_TOKEN)
                collect_status['last_update'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            except Exception as e:
                collect_status['error'] = str(e)
        t = threading.Thread(target=auto_collect, daemon=True)
        t.start()

    app.run(host='0.0.0.0', port=port)
