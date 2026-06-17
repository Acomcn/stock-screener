"""
A股数据收集脚本
功能：从Tushare或AkShare获取全市场股票的历史数据
特点：支持增量更新，启动时选择数据来源
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import os
import sys

# ============================================================
# 全局配置
# ============================================================
DATA_DIR = 'stock_data'
DATA_DAYS = 60


# ============================================================
# 数据源：Tushare
# ============================================================
class TushareSource:
    def __init__(self, token):
        import tushare as ts
        self.pro = ts.pro_api(token)
        self.name = 'Tushare'

    def get_stock_list(self):
        df = self.pro.stock_basic(exchange='', list_status='L', fields='ts_code,symbol,name,industry')
        return df

    def get_trade_dates(self, start_date, end_date):
        cal = self.pro.trade_cal(exchange='SSE', start_date=start_date, end_date=end_date, is_open='1')
        return sorted(cal['cal_date'].tolist())

    def get_daily(self, ts_code=None, trade_date=None, start_date=None, end_date=None):
        kwargs = {}
        if ts_code:
            kwargs['ts_code'] = ts_code
        if trade_date:
            kwargs['trade_date'] = trade_date
        if start_date:
            kwargs['start_date'] = start_date
        if end_date:
            kwargs['end_date'] = end_date
        return self.pro.daily(**kwargs)

    def code_field(self):
        return 'ts_code'


# ============================================================
# 数据源：AkShare（免费，无需Token）
# ============================================================
class AkShareSource:
    def __init__(self):
        import akshare as ak
        self.ak = ak
        self.name = 'AkShare'
        self._stock_list_cache = None

    def get_stock_list(self):
        if self._stock_list_cache is not None:
            return self._stock_list_cache
        print("  获取A股股票列表...")
        df = self.ak.stock_info_a_code_name()
        df = df.rename(columns={'code': 'symbol', 'name': 'name'})
        df['ts_code'] = df['symbol'].apply(
            lambda x: f"{x}.SH" if x.startswith('6') else f"{x}.SZ"
        )
        df['industry'] = ''
        self._stock_list_cache = df[['ts_code', 'symbol', 'name', 'industry']]
        return self._stock_list_cache

    def get_trade_dates(self, start_date, end_date):
        sd = f"{start_date[:4]}-{start_date[4:6]}-{start_date[6:]}"
        ed = f"{end_date[:4]}-{end_date[4:6]}-{end_date[6:]}"
        df = self.ak.tool_trade_date_hist_sina()
        df['trade_date'] = pd.to_datetime(df['trade_date']).dt.strftime('%Y%m%d')
        mask = (df['trade_date'] >= start_date) & (df['trade_date'] <= end_date)
        return sorted(df.loc[mask, 'trade_date'].tolist())

    def get_daily(self, ts_code=None, trade_date=None, start_date=None, end_date=None):
        if ts_code:
            symbol = ts_code.split('.')[0]
            for attempt in range(3):
                try:
                    df = self.ak.stock_zh_a_hist(
                        symbol=symbol, period='daily',
                        start_date=start_date, end_date=end_date, adjust='qfq'
                    )
                    if df is None or len(df) == 0:
                        return pd.DataFrame()
                    df = df.rename(columns={
                        '日期': 'trade_date', '开盘': 'open', '收盘': 'close',
                        '最高': 'high', '最低': 'low', '成交量': 'vol',
                        '成交额': 'amount'
                    })
                    df['trade_date'] = pd.to_datetime(df['trade_date']).dt.strftime('%Y%m%d')
                    df['ts_code'] = ts_code
                    return df
                except Exception:
                    if attempt < 2:
                        time.sleep(1 + attempt)
                    continue
            return pd.DataFrame()
        return pd.DataFrame()

    def code_field(self):
        return 'ts_code'


# ============================================================
# 数据收集主逻辑（数据源无关）
# ============================================================
def collect_stock_data(source):
    print(f"\n数据来源: {source.name}")
    print("=" * 60)

    # 第一步：获取股票列表
    print("\n[1/5] 获取股票列表...")
    stock_list = source.get_stock_list()
    total_stocks = len(stock_list)
    print(f"共 {total_stocks} 只股票")

    # 第二步：创建数据目录
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)

    # 第三步：确定日期范围
    end_date = datetime.now().strftime('%Y%m%d')
    start_date = (datetime.now() - timedelta(days=90)).strftime('%Y%m%d')

    print("\n[2/5] 获取交易日历...")
    trade_dates = source.get_trade_dates(start_date, end_date)
    if not trade_dates:
        print("未获取到交易日，请检查网络")
        return
    print(f"交易日范围: {trade_dates[0]} 至 {trade_dates[-1]}，共 {len(trade_dates)} 个交易日")

    # 第四步：检查已有数据
    all_file = os.path.join(DATA_DIR, 'all_stock_data.pkl')
    existing_df = None
    existing_stocks = set()

    if os.path.exists(all_file):
        print("\n[3/5] 检查已有数据...")
        existing_df = pd.read_pickle(all_file)
        existing_stocks = set(existing_df['ts_code'].unique())
        print(f"已有 {len(existing_stocks)} 只股票数据")

        existing_dates = set(existing_df['trade_date'].unique())
        missing_dates = set(trade_dates) - existing_dates
        if missing_dates:
            print(f"发现 {len(missing_dates)} 个缺失交易日")
        else:
            print("数据日期完整")
    else:
        missing_dates = set(trade_dates)

    # 第五步：收集数据
    all_stocks = set(stock_list[source.code_field()].tolist())
    missing_stocks = all_stocks - existing_stocks
    print(f"\n[4/5] 需要收集: {len(missing_stocks)} 只新股票, {len(missing_dates)} 天缺失数据")

    if len(missing_stocks) == 0 and len(missing_dates) == 0:
        print("\n所有数据已收集完成")
        return

    new_data = []

    # 收集新股票数据
    if missing_stocks:
        print(f"\n收集 {len(missing_stocks)} 只新股票数据...")
        missing_list = list(missing_stocks)
        batch_size = 500

        for batch_start in range(0, len(missing_list), batch_size):
            batch_end = min(batch_start + batch_size, len(missing_list))
            batch_codes = missing_list[batch_start:batch_end]
            print(f"\n  处理第 {batch_start+1} - {batch_end} 只...")

            for code in batch_codes:
                try:
                    stock_info = stock_list[stock_list[source.code_field()] == code]
                    if len(stock_info) == 0:
                        continue
                    stock_info = stock_info.iloc[0]

                    df = source.get_daily(
                        ts_code=code,
                        start_date=start_date,
                        end_date=end_date
                    )

                    if df is None or len(df) == 0:
                        continue

                    df = df.sort_values('trade_date').reset_index(drop=True)
                    df['name'] = stock_info['name']
                    df['industry'] = stock_info.get('industry', '')
                    new_data.append(df)

                    if len(new_data) % 50 == 0:
                        print(f"    已收集 {len(new_data)} 只")
                        time.sleep(0.3)

                except Exception:
                    continue

    # 补充缺失日期
    if missing_dates and existing_df is not None:
        print(f"\n补充 {len(missing_dates)} 个缺失交易日...")
        for trade_date in sorted(missing_dates):
            try:
                df = source.get_daily(trade_date=trade_date)
                if df is not None and len(df) > 0:
                    df = df.merge(
                        stock_list[['ts_code', 'name', 'industry']],
                        on='ts_code', how='left'
                    )
                    new_data.append(df)
                time.sleep(0.1)
            except Exception:
                continue

    # 合并保存
    if new_data:
        new_df = pd.concat(new_data, ignore_index=True)
        if existing_df is not None:
            all_df = pd.concat([existing_df, new_df], ignore_index=True)
        else:
            all_df = new_df

        all_df = all_df.drop_duplicates(subset=['ts_code', 'trade_date'], keep='last')
        all_df = all_df[all_df['trade_date'] >= start_date]
        all_df.to_pickle(all_file)

        final_count = all_df['ts_code'].nunique()
        coverage = final_count / total_stocks * 100
        print(f"\n[5/5] 数据更新完成")
        print(f"  总股票数: {final_count}")
        print(f"  覆盖率: {coverage:.1f}%")
        print(f"  日期范围: {all_df['trade_date'].min()} 至 {all_df['trade_date'].max()}")
        if coverage < 95:
            print(f"\n  警告: 覆盖率未达到95%，建议再次运行")
    else:
        print("\n没有新数据需要收集")


# ============================================================
# 主程序入口
# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("       A股数据收集脚本")
    print("       支持 Tushare / AkShare 双数据源")
    print("=" * 60)

    print("\n请选择数据来源:")
    print("  [1] AkShare（免费，无需Token，推荐）")
    print("  [2] Tushare（需要Token）")

    while True:
        choice = input("\n请输入 1 或 2: ").strip()
        if choice in ('1', '2'):
            break
        print("请输入 1 或 2")

    if choice == '1':
        try:
            import akshare
        except ImportError:
            print("\n正在安装 akshare...")
            os.system('pip install akshare -q')
            import akshare
        source = AkShareSource()
    else:
        token = input("请输入 Tushare Token: ").strip()
        if not token:
            print("Token 不能为空")
            sys.exit(1)
        try:
            import tushare
        except ImportError:
            print("\n正在安装 tushare...")
            os.system('pip install tushare -q')
            import tushare
        source = TushareSource(token)

    print()
    start_time = time.time()
    collect_stock_data(source)
    elapsed = (time.time() - start_time) / 60
    print(f"\n耗时: {elapsed:.1f} 分钟")
    print("=" * 60)
