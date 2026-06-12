const App = {
    stockData: null,
    results: [],
    config: {
        source: 'akshare',
        token: ''
    },
    serverUrl: '',

    init() {
        this.serverUrl = window.location.origin;
        this.loadConfig();
        this.bindEvents();
        this.checkDataStatus();
    },

    loadConfig() {
        const saved = localStorage.getItem('stock_config');
        if (saved) {
            this.config = JSON.parse(saved);
            document.querySelectorAll('input[name="data-source"]').forEach(radio => {
                radio.checked = radio.value === this.config.source;
            });
            document.getElementById('tushare-token').value = this.config.token || '';
        }
    },

    saveConfig() {
        this.config.source = document.querySelector('input[name="data-source"]:checked').value;
        this.config.token = document.getElementById('tushare-token').value;
        localStorage.setItem('stock_config', JSON.stringify(this.config));
        this.showToast('设置已保存');
    },

    bindEvents() {
        document.querySelectorAll('.tab').forEach(tab => {
            tab.addEventListener('click', (e) => {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
                e.target.classList.add('active');
                document.getElementById('tab-' + e.target.dataset.tab).classList.add('active');
            });
        });

        document.querySelectorAll('input[name="data-source"]').forEach(radio => {
            radio.addEventListener('change', (e) => {
                const tokenGroup = document.getElementById('token-input-group');
                if (e.target.value === 'tushare') {
                    tokenGroup.classList.remove('hidden');
                } else {
                    tokenGroup.classList.add('hidden');
                }
            });
        });

        document.getElementById('btn-screen').addEventListener('click', () => this.runScreen());
        document.getElementById('btn-collect').addEventListener('click', () => this.startCollect());
        document.getElementById('btn-import').addEventListener('click', () => this.importData());
        document.getElementById('detail-close').addEventListener('click', () => this.closeDetail());
        document.getElementById('stock-detail').addEventListener('click', (e) => {
            if (e.target === document.getElementById('stock-detail')) this.closeDetail();
        });
    },

    showToast(msg) {
        const toast = document.getElementById('toast');
        toast.textContent = msg;
        toast.classList.remove('hidden');
        setTimeout(() => toast.classList.add('hidden'), 2000);
    },

    async checkDataStatus() {
        try {
            const resp = await fetch(this.serverUrl + '/api/status');
            const data = await resp.json();

            if (data.data_exists && data.data_info) {
                document.getElementById('data-status').textContent = '已就绪';
                document.getElementById('data-status').style.color = '#2ecc71';
                document.getElementById('data-count').textContent = data.data_info.stock_count + ' 只';
                document.getElementById('data-date').textContent = data.data_info.date_range;

                await this.loadData();
            } else {
                document.getElementById('data-status').textContent = '未采集';
                document.getElementById('data-status').style.color = '#f39c12';
            }
        } catch (e) {
            document.getElementById('data-status').textContent = '离线模式';
            document.getElementById('data-status').style.color = '#e74c3c';
            this.loadLocalData();
        }
    },

    async loadData() {
        try {
            const resp = await fetch(this.serverUrl + '/api/stocks');
            const data = await resp.json();
            if (data.stocks) {
                this.stockData = data.stocks;
                localStorage.setItem('stock_data', JSON.stringify(data.stocks));
            }
        } catch (e) {
            this.loadLocalData();
        }
    },

    loadLocalData() {
        const data = localStorage.getItem('stock_data');
        if (data) {
            this.stockData = JSON.parse(data);
            const count = new Set(this.stockData.map(s => s.ts_code)).size;
            document.getElementById('data-status').textContent = '本地缓存';
            document.getElementById('data-status').style.color = '#4a90d9';
            document.getElementById('data-count').textContent = count + ' 只';
        }
    },

    async startCollect() {
        const source = document.querySelector('input[name="data-source"]:checked').value;
        const token = document.getElementById('tushare-token').value;

        if (source === 'tushare' && !token) {
            this.showToast('请输入Tushare Token');
            return;
        }

        const btn = document.getElementById('btn-collect');
        btn.disabled = true;
        btn.innerHTML = '<div class="btn-spinner"></div> 采集中...';

        document.getElementById('collect-progress').classList.remove('hidden');

        try {
            const resp = await fetch(this.serverUrl + '/api/collect', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ source, token })
            });

            const result = await resp.json();
            if (result.error) {
                this.showToast(result.error);
                btn.disabled = false;
                btn.innerHTML = '<span class="btn-icon">&#8635;</span> 开始采集';
                return;
            }

            this.pollCollectProgress();
        } catch (e) {
            this.showToast('采集请求失败');
            btn.disabled = false;
            btn.innerHTML = '<span class="btn-icon">&#8635;</span> 开始采集';
        }
    },

    async pollCollectProgress() {
        const poll = async () => {
            try {
                const resp = await fetch(this.serverUrl + '/api/collect/progress');
                const status = await resp.json();

                document.getElementById('collect-status').textContent = status.progress;

                if (status.running) {
                    setTimeout(poll, 1000);
                } else {
                    const btn = document.getElementById('btn-collect');
                    btn.disabled = false;
                    btn.innerHTML = '<span class="btn-icon">&#8635;</span> 开始采集';
                    document.getElementById('collect-progress').classList.add('hidden');

                    if (status.error) {
                        this.showToast('采集失败: ' + status.error);
                    } else {
                        this.showToast('采集完成');
                        await this.checkDataStatus();
                    }
                }
            } catch (e) {
                setTimeout(poll, 2000);
            }
        };
        poll();
    },

    importData() {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.json';
        input.onchange = async (e) => {
            const file = e.target.files[0];
            if (!file) return;
            try {
                const text = await file.text();
                this.stockData = JSON.parse(text);
                localStorage.setItem('stock_data', text);
                const count = new Set(this.stockData.map(s => s.ts_code)).size;
                document.getElementById('data-status').textContent = '已导入';
                document.getElementById('data-status').style.color = '#2ecc71';
                document.getElementById('data-count').textContent = count + ' 只';
                this.showToast('数据导入成功');
            } catch (err) {
                this.showToast('数据格式错误');
            }
        };
        input.click();
    },

    getActiveConditions() {
        const conditions = {};
        document.querySelectorAll('[data-condition]').forEach(cb => {
            conditions[cb.dataset.condition] = cb.checked;
        });
        return conditions;
    },

    calculateKDJ(df, n = 9, m1 = 3, m2 = 3) {
        const len = df.length;
        const lowList = new Array(len);
        const highList = new Array(len);
        const k = new Array(len);
        const d = new Array(len);
        const j = new Array(len);

        for (let i = 0; i < len; i++) {
            const start = Math.max(0, i - n + 1);
            lowList[i] = Math.min(...df.slice(start, i + 1).map(r => r.low));
            highList[i] = Math.max(...df.slice(start, i + 1).map(r => r.high));
        }

        const rsv = df.map((r, i) => {
            const range = highList[i] - lowList[i];
            return range === 0 ? 50 : (r.close - lowList[i]) / range * 100;
        });

        k[0] = 50;
        d[0] = 50;

        for (let i = 1; i < len; i++) {
            k[i] = (m1 - 1) / m1 * k[i - 1] + 1 / m1 * rsv[i];
            d[i] = (m2 - 1) / m2 * d[i - 1] + 1 / m2 * k[i];
        }

        for (let i = 0; i < len; i++) {
            j[i] = 3 * k[i] - 2 * d[i];
        }

        return j;
    },

    calculateMACD(df, short = 12, long = 26) {
        const len = df.length;
        const emaShort = new Array(len);
        const emaLong = new Array(len);
        const dif = new Array(len);

        const kShort = 2 / (short + 1);
        const kLong = 2 / (long + 1);

        emaShort[0] = df[0].close;
        emaLong[0] = df[0].close;

        for (let i = 1; i < len; i++) {
            emaShort[i] = df[i].close * kShort + emaShort[i - 1] * (1 - kShort);
            emaLong[i] = df[i].close * kLong + emaLong[i - 1] * (1 - kLong);
            dif[i] = emaShort[i] - emaLong[i];
        }

        return dif;
    },

    calculateMA(df, period) {
        const len = df.length;
        const ma = new Array(len).fill(null);
        for (let i = period - 1; i < len; i++) {
            let sum = 0;
            for (let j = i - period + 1; j <= i; j++) {
                sum += df[j].close;
            }
            ma[i] = sum / period;
        }
        return ma;
    },

    calculateShortTrend(df) {
        const len = df.length;
        const k = 2 / 11;
        const ema1 = new Array(len);
        const ema2 = new Array(len);

        ema1[0] = df[0].close;
        ema2[0] = df[0].close;

        for (let i = 1; i < len; i++) {
            ema1[i] = df[i].close * k + ema1[i - 1] * (1 - k);
            ema2[i] = ema1[i] * k + ema2[i - 1] * (1 - k);
        }

        return ema2;
    },

    calculateBullBearLine(df) {
        const ma14 = this.calculateMA(df, 14);
        const ma28 = this.calculateMA(df, 28);
        const ma57 = this.calculateMA(df, 57);
        const ma114 = this.calculateMA(df, 114);

        return df.map((_, i) => {
            if (ma14[i] === null || ma28[i] === null || ma57[i] === null || ma114[i] === null) {
                return null;
            }
            return (ma14[i] + ma28[i] + ma57[i] + ma114[i]) / 4;
        });
    },

    screenStock(stock, conditions, kdjThreshold) {
        const df = stock.data.sort((a, b) => a.trade_date.localeCompare(b.trade_date));
        if (df.length < 30) return null;

        const j = this.calculateKDJ(df);
        const dif = this.calculateMACD(df);
        const shortTrend = this.calculateShortTrend(df);
        const bullBear = this.calculateBullBearLine(df);

        const latest = df.length - 1;
        const latestJ = j[latest];
        const latestDif = dif[latest];
        const latestShortTrend = shortTrend[latest];
        const latestBullBear = bullBear[latest];
        const latestClose = df[latest].close;

        if (conditions.kdj && latestJ >= kdjThreshold) return null;
        if (conditions.macd && latestDif <= 0) return null;
        if (conditions.trend && (latestShortTrend === null || latestBullBear === null || latestShortTrend <= latestBullBear)) return null;

        if (conditions.support) {
            const prev = latest - 1;
            if (prev >= 0 && bullBear[prev] !== null) {
                if (df[latest].close < bullBear[latest] && df[prev].close < bullBear[prev]) {
                    return null;
                }
            }
        }

        if (conditions.volume) {
            let found = false;
            const lookback = Math.min(60, df.length - 1);
            for (let i = df.length - lookback; i < df.length; i++) {
                if (i > 0 && df[i].vol > 0 && df[i - 1].vol > 0) {
                    const volRatio = df[i].vol / df[i - 1].vol;
                    const priceChange = df[i].close - df[i - 1].close;
                    if (volRatio >= 1.8 && priceChange > 0) {
                        found = true;
                        break;
                    }
                }
            }
            if (!found) return null;
        }

        if (conditions.distribution) {
            const recent = df.slice(-60);
            const highs = recent.map((r, i) => ({ idx: i, high: r.high }))
                .sort((a, b) => b.high - a.high)
                .slice(0, 2);

            let hasDistribution = false;
            for (const h of highs) {
                const start = Math.max(0, h.idx - 3);
                const end = Math.min(recent.length, h.idx + 4);
                const nearbyVols = recent.slice(start, end).map(r => r.vol);
                const maxVol = Math.max(...nearbyVols);
                if (recent[h.idx].vol >= maxVol * 0.9) {
                    hasDistribution = true;
                    break;
                }
            }
            if (hasDistribution) return null;
        }

        if (conditions.bullish) {
            const recent10 = df.slice(-10);
            let bullish = 0, bearish = 0;
            for (const r of recent10) {
                if (r.close > r.open) bullish++;
                else bearish++;
            }
            if (bullish <= bearish) return null;
        }

        if (conditions.shrink) {
            const recent5Amount = df.slice(-5).reduce((s, r) => s + (r.amount || 0), 0) / 5;
            const latestAmount = df[latest].amount || 0;
            if (latestAmount >= recent5Amount * 1.5) return null;
        }

        const recent10 = df.slice(-10);
        let bullishDays = 0, bearishDays = 0;
        for (const r of recent10) {
            if (r.close > r.open) bullishDays++;
            else bearishDays++;
        }

        const recent5Amount = df.slice(-5).reduce((s, r) => s + (r.amount || 0), 0) / 5;
        const latestAmount = df[latest].amount || 0;

        return {
            code: stock.ts_code,
            name: stock.name,
            industry: stock.industry,
            close: latestClose,
            jValue: latestJ.toFixed(2),
            dif: latestDif.toFixed(2),
            shortTrend: latestShortTrend ? latestShortTrend.toFixed(2) : '-',
            bullBearLine: latestBullBear ? latestBullBear.toFixed(2) : '-',
            bullishDays,
            bearishDays,
            amountRatio: recent5Amount > 0 ? (latestAmount / recent5Amount).toFixed(2) : '-'
        };
    },

    async runScreen() {
        if (!this.stockData || this.stockData.length === 0) {
            this.showToast('请先采集或导入数据');
            return;
        }

        const conditions = this.getActiveConditions();
        const kdjThreshold = parseInt(document.getElementById('kdj-threshold').value) || 13;

        document.getElementById('btn-screen').disabled = true;
        document.getElementById('loading').classList.remove('hidden');

        const grouped = {};
        for (const item of this.stockData) {
            if (!grouped[item.ts_code]) {
                grouped[item.ts_code] = {
                    ts_code: item.ts_code,
                    name: item.name,
                    industry: item.industry,
                    data: []
                };
            }
            grouped[item.ts_code].data.push(item);
        }

        const stocks = Object.values(grouped);
        const total = stocks.length;
        this.results = [];

        await new Promise(resolve => setTimeout(resolve, 100));

        for (let i = 0; i < total; i++) {
            if (i % 100 === 0) {
                document.getElementById('loading-detail').textContent = `分析中: ${i}/${total}`;
                await new Promise(resolve => setTimeout(resolve, 0));
            }
            try {
                const result = this.screenStock(stocks[i], conditions, kdjThreshold);
                if (result) this.results.push(result);
            } catch (e) {
                continue;
            }
        }

        document.getElementById('btn-screen').disabled = false;
        document.getElementById('loading').classList.add('hidden');

        this.renderResults();
        document.querySelector('[data-tab="results"]').click();
        this.showToast(`筛选完成: ${this.results.length} 只股票`);
    },

    renderResults() {
        const list = document.getElementById('result-list');
        document.getElementById('result-count').textContent = `${this.results.length} 只`;

        if (this.results.length === 0) {
            list.innerHTML = '<div class="empty-state"><p>未找到符合条件的股票</p><p class="empty-hint">可尝试放宽筛选条件</p></div>';
            return;
        }

        list.innerHTML = this.results.map((s, i) => `
            <div class="result-item" data-index="${i}">
                <div class="result-item-header">
                    <div>
                        <span class="stock-name">${s.name}</span>
                        <span class="stock-code">${s.code}</span>
                    </div>
                    <span class="stock-price ${parseFloat(s.jValue) < 0 ? 'down' : ''}">${s.close}</span>
                </div>
                <div class="result-tags">
                    <span class="tag tag-red">J: ${s.jValue}</span>
                    <span class="tag tag-blue">DIF: ${s.dif}</span>
                    <span class="tag tag-green">阳${s.bullishDays}/阴${s.bearishDays}</span>
                    <span class="tag tag-yellow">量比: ${s.amountRatio}</span>
                </div>
            </div>
        `).join('');

        list.querySelectorAll('.result-item').forEach(item => {
            item.addEventListener('click', () => {
                this.showDetail(this.results[parseInt(item.dataset.index)]);
            });
        });
    },

    showDetail(stock) {
        document.getElementById('detail-title').textContent = `${stock.name} (${stock.code})`;
        document.getElementById('detail-body').innerHTML = `
            <div class="detail-row">
                <span class="detail-label">收盘价</span>
                <span class="detail-value">${stock.close}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">所属行业</span>
                <span class="detail-value">${stock.industry || '-'}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">J值 (KDJ)</span>
                <span class="detail-value ${parseFloat(stock.jValue) < 0 ? 'negative' : 'positive'}">${stock.jValue}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">DIF (MACD)</span>
                <span class="detail-value ${parseFloat(stock.dif) > 0 ? 'positive' : 'negative'}">${stock.dif}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">短期趋势线</span>
                <span class="detail-value">${stock.shortTrend}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">知行多空线</span>
                <span class="detail-value">${stock.bullBearLine}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">近10天阳线/阴线</span>
                <span class="detail-value">${stock.bullishDays} / ${stock.bearishDays}</span>
            </div>
            <div class="detail-row">
                <span class="detail-label">量比 (vs 5日均量)</span>
                <span class="detail-value">${stock.amountRatio}</span>
            </div>
        `;
        document.getElementById('stock-detail').classList.remove('hidden');
    },

    closeDetail() {
        document.getElementById('stock-detail').classList.add('hidden');
    }
};

document.addEventListener('DOMContentLoaded', () => App.init());
