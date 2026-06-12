"""
A股选股脚本
功能：基于8个技术指标筛选主力已建仓、近期洗盘的股票
数据来源：本地保存的60天历史数据
"""

import pandas as pd
import numpy as np
import os


# ============================================================
# 技术指标计算函数
# ============================================================

def calculate_kdj(df, n=9, m1=3, m2=3):
    """
    计算KDJ指标
    
    KDJ指标说明:
        - K值：快速随机指标，反映当前价格在近期价格区间中的位置
        - D值：K值的移动平均，更平滑
        - J值：3K-2D，更敏感，用于判断超买超卖
    
    参数:
        df: 包含high, low, close列的DataFrame
        n: 计算RSV的周期，默认9天
        m1: K值的平滑周期，默认3
        m2: D值的平滑周期，默认3
    
    返回:
        j: J值序列（核心指标，选股条件之一）
    """
    # 计算最近n天的最低价和最高价
    low_list = df['low'].rolling(n, min_periods=1).min()
    high_list = df['high'].rolling(n, min_periods=1).max()
    
    # 计算RSV（未成熟随机值）
    rsv = (df['close'] - low_list) / (high_list - low_list) * 100
    
    # 初始化K值和D值
    k = pd.Series(np.nan, index=df.index)
    d = pd.Series(np.nan, index=df.index)
    
    # 初始值设为50
    k.iloc[0] = 50
    d.iloc[0] = 50
    
    # 递推计算K值和D值
    for i in range(1, len(df)):
        k.iloc[i] = (m1 - 1) / m1 * k.iloc[i-1] + 1 / m1 * rsv.iloc[i]
        d.iloc[i] = (m2 - 1) / m2 * d.iloc[i-1] + 1 / m2 * k.iloc[i]
    
    # J = 3K - 2D
    j = 3 * k - 2 * d
    return j


def calculate_macd_dif(df, short=12, long=26, signal=9):
    """
    计算MACD指标的DIF值
    
    MACD指标说明:
        - DIF：快速EMA与慢速EMA的差值，反映短期趋势
        - DEA：DIF的移动平均线
        - MACD柱：DIF与DEA的差值
    
    参数:
        df: 包含close列的DataFrame
        short: 快速EMA周期，默认12
        long: 慢速EMA周期，默认26
        signal: 信号线周期，默认9
    
    返回:
        dif: DIF值序列
    """
    # 计算快速EMA（12日）
    ema_short = df['close'].ewm(span=short, adjust=False).mean()
    # 计算慢速EMA（26日）
    ema_long = df['close'].ewm(span=long, adjust=False).mean()
    # DIF = 快速EMA - 慢速EMA
    dif = ema_short - ema_long
    return dif


def calculate_short_trend(df):
    """
    计算短期趋势线：EMA(EMA(C,10),10)
    
    这是一个双重指数移动平均线，计算方法:
        1. 先计算收盘价的10日EMA
        2. 再对结果计算10日EMA
    
    特点:
        - 比单重EMA更平滑
        - 对趋势变化反应较快
        - 用于判断短期趋势方向
    
    参数:
        df: 包含close列的DataFrame
    
    返回:
        ema2: 短期趋势线值序列
    """
    # 第一次EMA
    ema1 = df['close'].ewm(span=10, adjust=False).mean()
    # 第二次EMA
    ema2 = ema1.ewm(span=10, adjust=False).mean()
    return ema2


def calculate_bull_bear_line(df):
    """
    计算知行多空线：(MA(C,14)+MA(C,28)+MA(C,57)+MA(C,114))/4
    
    这是一个综合均线指标，计算方法:
        1. 分别计算14日、28日、57日、114日的简单移动平均
        2. 将四个均线值取平均
    
    特点:
        - 综合了短期、中期、长期均线
        - 作为多空分界线使用
        - 价格在其上方为多头市场，下方为空头市场
    
    参数:
        df: 包含close列的DataFrame
    
    返回:
        知行多空线值序列
    """
    ma14 = df['close'].rolling(14).mean()  # 14日均线
    ma28 = df['close'].rolling(28).mean()  # 28日均线
    ma57 = df['close'].rolling(57).mean()  # 57日均线
    ma114 = df['close'].rolling(114).mean()  # 114日均线
    return (ma14 + ma28 + ma57 + ma114) / 4


# ============================================================
# 选股主函数
# ============================================================

def screen_stocks():
    """
    选股主函数
    
    筛选逻辑:
        通过8个技术指标筛选出主力已建仓、近期洗盘的股票
        
    返回:
        DataFrame: 符合所有条件的股票列表
    """
    
    # ============================================================
    # 加载数据
    # ============================================================
    data_dir = 'stock_data'
    all_file = os.path.join(data_dir, 'all_stock_data.pkl')
    
    # 检查数据文件是否存在
    if not os.path.exists(all_file):
        print("未找到数据文件，请先运行 collect_stock_data.py")
        return pd.DataFrame()
    
    print("加载股票数据...")
    all_df = pd.read_pickle(all_file)
    
    # 按股票代码分组
    stock_groups = all_df.groupby('ts_code')
    total_stocks = len(stock_groups)
    
    print(f"共 {total_stocks} 只股票数据")
    print(f"数据日期范围: {all_df['trade_date'].min()} 至 {all_df['trade_date'].max()}")
    
    results = []  # 存储筛选结果
    
    # ============================================================
    # 遍历所有股票进行筛选
    # ============================================================
    for i, (ts_code, group) in enumerate(stock_groups):
        try:
            # 获取股票基本信息
            name = group['name'].iloc[0]
            industry = group['industry'].iloc[0]
            
            # 按日期排序
            df = group.sort_values('trade_date').reset_index(drop=True)
            
            # 至少需要30天数据才能计算指标
            if len(df) < 30:
                continue
            
            # ============================================================
            # 计算技术指标
            # ============================================================
            j = calculate_kdj(df)                    # KDJ指标
            dif = calculate_macd_dif(df)              # MACD DIF值
            short_trend = calculate_short_trend(df)   # 短期趋势线
            bull_bear_line = calculate_bull_bear_line(df)  # 知行多空线
            
            # 获取最新一天的指标值
            latest_j = j.iloc[-1]
            latest_dif = dif.iloc[-1]
            latest_short_trend = short_trend.iloc[-1]
            latest_bull_bear = bull_bear_line.iloc[-1]
            latest_close = df['close'].iloc[-1]
            
            # ============================================================
            # 条件1: 核心J值小于13（KDJ超卖信号）
            # ============================================================
            # J值小于13表示股票处于超卖状态，可能即将反弹
            if latest_j >= 13:
                continue
            
            # ============================================================
            # 条件2: MACD DIF值在0轴以上（趋势向上）
            # ============================================================
            # DIF大于0表示短期趋势强于长期趋势，整体向上
            if latest_dif <= 0:
                continue
            
            # ============================================================
            # 条件3: 短期趋势线在知行多空线上（多头排列）
            # ============================================================
            # 短期趋势线在多空线上方，表示短期趋势向好
            if latest_short_trend <= latest_bull_bear:
                continue
            
            # ============================================================
            # 条件4: 收盘价不能连续两天低于黄线（支撑有效）
            # ============================================================
            # 如果连续两天收盘价都在多空线下方，说明支撑可能失效
            recent_close = df['close'].iloc[-2:].values
            recent_bull_bear = bull_bear_line.iloc[-2:].values
            
            if all(recent_close[i] < recent_bull_bear[i] for i in range(2)):
                continue
            
            # ============================================================
            # 条件5: 近期出现倍阳量柱（60天内，主力进场信号）
            # ============================================================
            # 倍阳量柱：成交量是前一天的1.8倍以上，且价格上涨
            # 这通常是主力资金进场的信号
            has_double_volume = False
            lookback = min(60, len(df) - 1)  # 回看60天
            
            for i in range(-lookback, 0):
                if i-1 >= -len(df):
                    # 计算量比（当日成交量/前一日成交量）
                    volume_ratio = df['vol'].iloc[i] / df['vol'].iloc[i-1]
                    # 计算价格变化
                    price_change = df['close'].iloc[i] - df['close'].iloc[i-1]
                    
                    # 量比>=1.8且价格上涨，视为倍阳量柱
                    if volume_ratio >= 1.8 and price_change > 0:
                        has_double_volume = True
                        break
            
            if not has_double_volume:
                continue
            
            # ============================================================
            # 条件6: 无出货形态（最高点未放巨量）
            # ============================================================
            # 出货形态：在最高点或次高点出现巨量，通常是主力出货的信号
            has_distribution = False
            recent_df = df.iloc[-60:] if len(df) >= 60 else df
            
            if len(recent_df) > 0:
                # 找出近期最高点和次高点
                high_prices = recent_df['high'].nlargest(2)
                
                for high_idx in high_prices.index:
                    idx_pos = recent_df.index.get_loc(high_idx)
                    # 获取该点附近3天的成交量
                    nearby_volume = recent_df['vol'].iloc[max(0, idx_pos-3):idx_pos+4]
                    max_volume = nearby_volume.max()
                    
                    # 如果该点成交量是附近最大值的90%以上，视为出货形态
                    if recent_df['vol'].iloc[idx_pos] >= max_volume * 0.9:
                        has_distribution = True
                        break
            
            if has_distribution:
                continue
            
            # ============================================================
            # 条件7: 近期红肥绿瘦（阳柱多于阴柱）
            # ============================================================
            # 最近10天内，上涨天数多于下跌天数，说明多头占优
            recent_10 = df.iloc[-10:] if len(df) >= 10 else df
            bullish_days = 0  # 阳柱天数（上涨）
            bearish_days = 0  # 阴柱天数（下跌）
            
            for _, row in recent_10.iterrows():
                if row['close'] > row['open']:
                    bullish_days += 1
                else:
                    bearish_days += 1
            
            if bullish_days <= bearish_days:
                continue
            
            # ============================================================
            # 条件8: 当日成交额小于5日均量1.5倍（缩量洗盘）
            # ============================================================
            # 缩量说明抛压减轻，洗盘接近尾声
            recent_5_amount = df['amount'].iloc[-5:].mean()  # 5日平均成交额
            latest_amount = df['amount'].iloc[-1]             # 当日成交额
            
            # 如果当日成交额超过5日均量的1.5倍，说明放量，不符合洗盘特征
            if latest_amount >= recent_5_amount * 1.5:
                continue
            
            # ============================================================
            # 通过所有筛选条件，记录结果
            # ============================================================
            results.append({
                'code': ts_code,           # 股票代码
                'name': name,              # 股票名称
                'industry': industry,      # 所属行业
                'close': latest_close,     # 最新收盘价
                'j_value': round(latest_j, 2),           # J值
                'dif': round(latest_dif, 2),             # DIF值
                'short_trend': round(latest_short_trend, 2),  # 短期趋势线
                'bull_bear_line': round(latest_bull_bear, 2),  # 多空线
                'bullish_days': bullish_days,    # 阳柱天数
                'bearish_days': bearish_days,    # 阴柱天数
                'amount_ratio': round(latest_amount / recent_5_amount, 2)  # 量比
            })
            
            print(f"  找到符合条件的股票: {ts_code} {name}")
            
        except Exception as e:
            # 出错时跳过该股票，继续处理下一只
            continue
        
        # 每500只股票打印一次进度
        if (i + 1) % 500 == 0:
            print(f"  已分析 {i+1}/{total_stocks} 只股票")
    
    return pd.DataFrame(results)


# ============================================================
# 主程序入口
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("A股选股脚本 - 8个条件筛选主力洗盘股票")
    print("=" * 60)
    
    print("\n筛选条件:")
    print("1. 核心J值小于13 (KDJ超卖)")
    print("2. MACD DIF值在0轴以上 (趋势向上)")
    print("3. 短期趋势线在知行多空线上")
    print("4. 收盘价不能连续两天低于黄线")
    print("5. 近期出现倍阳量柱 (60天内，主力进场信号)")
    print("6. 无出货形态 (最高点未放巨量)")
    print("7. 近期红肥绿瘦 (阳柱多于阴柱)")
    print("8. 当日成交额小于5日均量1.5倍 (缩量洗盘)")
    print("=" * 60)
    
    # 运行选股
    results = screen_stocks()
    
    print("=" * 60)
    
    # 输出结果
    if len(results) > 0:
        print(f"\n共筛选出 {len(results)} 只股票：\n")
        print(results.to_string(index=False))
        
        # 保存结果到CSV文件
        results.to_csv('screening_results.csv', index=False, encoding='utf-8-sig')
        print(f"\n结果已保存到 screening_results.csv")
    else:
        print("\n未找到符合条件的股票")
    
    print("\n" + "=" * 60)
    print("脚本运行完成")
    print("=" * 60)