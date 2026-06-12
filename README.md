# A股智能选股系统

基于技术指标的A股筛选工具，支持Tushare和AkShare双数据源。

## 功能特点

- 支持AkShare（免费）和Tushare（需要Token）双数据源
- 8项技术指标智能筛选
- 精美移动端UI界面
- 本地数据缓存，离线可用

## 文件说明

```
stock_screener/
├── server.py               # 后端服务（Flask）
├── collect_stock_data.py   # 独立数据采集脚本
├── screen_screener.py      # 独立选股脚本
├── requirements.txt        # Python依赖
├── README.md               # 说明文档
├── stock_data/             # 股票数据存储
│   └── all_stock_data.pkl  # 全市场历史数据
└── web_app/                # 前端界面
    ├── index.html
    ├── app.js
    └── style.css
```

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 启动Web服务

```bash
python server.py
```

启动后访问 http://localhost:5000

### 3. 使用流程

1. **采集数据**：进入"数据"页面，选择数据源（推荐AkShare），点击"开始采集"
2. **运行选股**：进入"选股"页面，勾选筛选条件，点击"开始选股"
3. **查看结果**：进入"结果"页面查看筛选出的股票

## 独立使用（无需Web服务）

### 数据采集

```bash
python collect_stock_data.py
```

### 运行选股

```bash
python screen_screener.py
```

## 筛选条件

| # | 条件 | 说明 |
|---|------|------|
| 1 | KDJ超卖 | J值 < 13 |
| 2 | MACD趋势向上 | DIF > 0 |
| 3 | 趋势线多头 | 短期趋势线 > 多空线 |
| 4 | 支撑有效 | 不连续两天跌破多空线 |
| 5 | 倍阳量柱 | 60天内量比≥1.8且上涨 |
| 6 | 无出货形态 | 最高点未放巨量 |
| 7 | 红肥绿瘦 | 近10天阳线 > 阴线 |
| 8 | 缩量洗盘 | 成交额 < 5日均量1.5倍 |

## 数据源说明

### AkShare（推荐）

- 完全免费，无需注册
- 数据来源：东方财富、新浪等
- 首次采集约5-10分钟

### Tushare

- 需要注册获取Token
- 访问 https://tushare.pro 注册
- 数据更稳定，适合专业用户

## 注意事项

- 仅供学习研究，不构成投资建议
- 建议每日运行一次采集脚本更新数据
- 筛选条件较严格，某些市场环境下可能无结果
