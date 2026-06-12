"""
A股智能选股 - 后端服务
提供数据采集API，支持AkShare和Tushare双数据源
"""

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import pandas as pd
import os
import json
from datetime import datetime, timedelta
import threading

app = Flask(__name__, static_folder='web_app')
CORS(app)

DATA_DIR = 'stock_data'
ALL_DATA_FILE = os.path.join(DATA_DIR, 'all_stock_data.pkl')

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
    token = params.get('token', '')

    if source == 'tushare' and not token:
        return jsonify({'error': 'Tushare需要提供Token'}), 400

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

    # 获取股票列表
    stock_info = ak.stock_info_a_code_name()
    stock_list = stock_info['code'].tolist()
    stock_names = dict(zip(stock_info['code'], stock_info['name']))

    collect_status['progress'] = f'共 {len(stock_list)} 只股票，开始采集...'

    # 获取交易日历
    trade_dates = ak.tool_trade_date_hist_sina()
    today = datetime.now().strftime('%Y-%m-%d')
    recent_dates = trade_dates[trade_dates['trade_date'] <= today]['trade_date'].tail(60).tolist()

    all_data = []

    for i, code in enumerate(stock_list):
        if i % 100 == 0:
            collect_status['progress'] = f'采集中: {i}/{len(stock_list)}'

        try:
            df = ak.stock_zh_a_hist(
                symbol=code,
                period='daily',
                start_date=recent_dates[0].replace('-', ''),
                end_date=recent_dates[-1].replace('-', ''),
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
        except Exception:
            continue

    if all_data:
        final_df = pd.concat(all_data, ignore_index=True)

        os.makedirs(DATA_DIR, exist_ok=True)
        final_df.to_pickle(ALL_DATA_FILE)

        collect_status['progress'] = f'采集完成: {final_df["ts_code"].nunique()} 只股票'


def collect_tushare(token):
    """使用Tushare采集数据"""
    global collect_status

    try:
        import tushare as ts
    except ImportError:
        os.system('pip install tushare -q')
        import tushare as ts

    ts.set_token(token)
    pro = ts.pro_api()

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

    for i, date in enumerate(trade_dates):
        collect_status['progress'] = f'采集第 {i+1}/{total} 个交易日...'

        try:
            df = pro.daily(trade_date=date)
            if df is not None and len(df) > 0:
                # 获取股票基本信息
                stock_basic = pro.stock_basic(
                    exchange='',
                    list_status='L',
                    fields='ts_code,name,industry'
                )
                df = df.merge(stock_basic[['ts_code', 'name']], on='ts_code', how='left')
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

        # 只返回最近45天数据
        cutoff = (datetime.now() - timedelta(days=45)).strftime('%Y%m%d')
        df = df[df['trade_date'] >= cutoff]

        # 转换为JSON
        records = df.to_dict('records')

        # 精简数据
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
            'count': df['ts_code'].nunique()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    os.makedirs(DATA_DIR, exist_ok=True)
    port = int(os.environ.get('PORT', 5000))
    print("=" * 50)
    print("  A股智能选股系统")
    print(f"  访问地址: http://localhost:{port}")
    print("=" * 50)
    app.run(host='0.0.0.0', port=port)
