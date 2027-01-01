// Evaluates technical indicators, 3-strategy consensus Buy/Sell advice, and Risk Level
// across an array of TradingView symbols on the active chart (1D timeframe), then restores
// the original chart symbol. Run in batches of <= 8 tickers to finish well within 15s CDP timeouts.
(async (tickersToScan) => {
  const api = window.TradingViewApi;
  if (!api || typeof api.activeChart !== "function") {
    throw new Error("TradingViewApi.activeChart() is unavailable");
  }
  const ch = api.chart ? api.chart(0) : api.activeChart();
  const origSymbol = ch.symbol();
  const origRes = ch.resolution();

  const setSym = (sym) => new Promise((resolve) => {
    let done = false;
    const finish = () => { if (!done) { done = true; resolve(); } };
    ch.setSymbol(sym, () => setTimeout(finish, 450));
    setTimeout(finish, 2500);
  });

  if (origRes !== "1D" && origRes !== "D") {
    await new Promise((resolve) => {
      ch.setResolution("1D", () => setTimeout(resolve, 450));
      setTimeout(resolve, 2000);
    });
  }

  const calcEMA = (vals, period) => {
    const out = new Array(vals.length).fill(null);
    if (vals.length < period) return out;
    let sum = 0;
    for (let i = 0; i < period; i++) sum += vals[i];
    let prev = sum / period;
    out[period - 1] = prev;
    const k = 2 / (period + 1);
    for (let i = period; i < vals.length; i++) {
      prev = vals[i] * k + prev * (1 - k);
      out[i] = prev;
    }
    return out;
  };

  const calcRSI = (closes, period = 14) => {
    const out = new Array(closes.length).fill(null);
    if (closes.length <= period) return out;
    let gain = 0, loss = 0;
    for (let i = 1; i <= period; i++) {
      const d = closes[i] - closes[i - 1];
      if (d >= 0) gain += d; else loss -= d;
    }
    let avgG = gain / period;
    let avgL = loss / period;
    out[period] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    for (let i = period + 1; i < closes.length; i++) {
      const d = closes[i] - closes[i - 1];
      avgG = (avgG * (period - 1) + (d > 0 ? d : 0)) / period;
      avgL = (avgL * (period - 1) + (d < 0 ? -d : 0)) / period;
      out[i] = avgL === 0 ? 100 : 100 - 100 / (1 + avgG / avgL);
    }
    return out;
  };

  const calcATR = (bars, period = 14) => {
    const tr = bars.map((b, i) => {
      if (i === 0) return b.h - b.l;
      const pc = bars[i - 1].c;
      return Math.max(b.h - b.l, Math.abs(b.h - pc), Math.abs(b.l - pc));
    });
    const out = new Array(bars.length).fill(null);
    if (bars.length < period) return out;
    let sum = 0;
    for (let i = 0; i < period; i++) sum += tr[i];
    let prev = sum / period;
    out[period - 1] = prev;
    for (let i = period; i < bars.length; i++) {
      prev = (prev * (period - 1) + tr[i]) / period;
      out[i] = prev;
    }
    return out;
  };

  const calcSupertrend = (bars, factor = 3.0, period = 10) => {
    const atr = calcATR(bars, period);
    const dir = new Array(bars.length).fill(1);
    const st = new Array(bars.length).fill(null);
    let prevUpper = null, prevLower = null, prevDir = 1;
    for (let i = 0; i < bars.length; i++) {
      if (atr[i] === null) continue;
      const hl2 = (bars[i].h + bars[i].l) / 2;
      let upper = hl2 + factor * atr[i];
      let lower = hl2 - factor * atr[i];
      if (prevLower !== null) {
        lower = (lower > prevLower || bars[i - 1].c < prevLower) ? lower : prevLower;
        upper = (upper < prevUpper || bars[i - 1].c > prevUpper) ? upper : prevUpper;
      }
      let d = prevDir;
        if (prevUpper === null) {
          d = 1;
        } else if (prevDir === 1 && bars[i].c > upper) {
          d = -1; // bullish
        } else if (prevDir === -1 && bars[i].c < lower) {
          d = 1;  // bearish
        }
      dir[i] = d;
      st[i] = d === -1 ? lower : upper;
      prevUpper = upper;
      prevLower = lower;
      prevDir = d;
    }
    return { st, dir };
  };

  const results = [];
  try {
  for (const sym of tickersToScan) {
    await setSym(sym);
    const ms = ch._chartWidget.model().mainSeries();
    const raw = [];
    ms.bars().each((_, b) => {
      raw.push({ t: b[0], o: b[1], h: b[2], l: b[3], c: b[4], v: b[5] || 0 });
      return false;
    });
    if (raw.length < 55) {
      results.push({ symbol: sym, error: "Insufficient daily bars (" + raw.length + ")" });
      continue;
    }

    const closes = raw.map(b => b.c);
    const n = raw.length - 1;
    const cur = raw[n];
    const prev = raw[n - 1];
    const chgPct = prev && prev.c ? ((cur.c - prev.c) / prev.c) * 100 : 0;

    const ema50Arr = calcEMA(closes, 50);
    const ema200Arr = calcEMA(closes, 200);
    const rsiArr = calcRSI(closes, 14);
    const atrArr = calcATR(raw, 14);
    const { st: stArr, dir: stDirArr } = calcSupertrend(raw, 3.0, 10);

    // MACD (12, 26, 9)
    const ema12 = calcEMA(closes, 12);
    const ema26 = calcEMA(closes, 26);
    const macdLine = closes.map((_, i) => (ema12[i] !== null && ema26[i] !== null) ? ema12[i] - ema26[i] : 0);
    const sigLine = calcEMA(macdLine, 9);
    const macdHist = sigLine[n] !== null ? macdLine[n] - sigLine[n] : 0;

    // Bollinger Bands (20, 2.0) & 20D Volume / Support / Resistance
    const win20 = raw.slice(-20);
    const basis = win20.reduce((a, b) => a + b.c, 0) / win20.length;
    const variance = win20.reduce((a, b) => a + Math.pow(b.c - basis, 2), 0) / win20.length;
    const dev = 2.0 * Math.sqrt(variance);
    const upperBB = basis + dev;
    const lowerBB = basis - dev;
    const volAvg20 = win20.reduce((a, b) => a + b.v, 0) / win20.length;
    const support20d = Math.min(...win20.map(b => b.l));
    const resist20d = Math.max(...win20.map(b => b.h));

    const ema50 = ema50Arr[n];
    const ema200 = ema200Arr[n] ?? ema50;
    const rsi = rsiArr[n];
    const rsiLow5 = Math.min(...rsiArr.slice(-5).filter(v => v !== null));
    const atr = atrArr[n];
    const stVal = stArr[n];
    const stDir = stDirArr[n]; // -1 bullish, +1 bearish

    // 4th Engine: Anchored VWAP (20-bar swing low anchor) + Volume / Turnover
    const winStart = Math.max(0, n - 19);
    let anchorIdx = winStart;
    for (let k = winStart + 1; k <= n; k++) {
      if (raw[k].l < raw[anchorIdx].l) anchorIdx = k;
    }
    let pvSum = 0, vSum = 0;
    for (let k = anchorIdx; k <= n; k++) {
      const tp = (raw[k].h + raw[k].l + raw[k].c) / 3;
      pvSum += tp * raw[k].v;
      vSum += raw[k].v;
    }
    const avwap = vSum > 0 ? pvSum / vSum : cur.c;
    const volRatio = volAvg20 > 0 ? cur.v / volAvg20 : 1.0;

    // 5th Engine: Relative Strength vs QQQ (placeholder 0% when not fetched separately) -> 15%
    // 6th Engine: Squeeze / VCP Breakout (BB inside Keltner 1.5x ATR) -> 10%
    const kcUpper = basis + 1.5 * atr;
    const kcLower = basis - 1.5 * atr;
    const inSqueeze = upperBB <= kcUpper && lowerBB >= kcLower;

    // 6-Engine Weighted Consensus (AVWAP+Vol 25%, ST+MACD 25%, RS vs QQQ 15%, BB+RSI 15%, Squeeze/VCP 10%, EMA Pullback 10%)
    const e1Bull = cur.c > ema200 && ema50 > ema200 && (rsiLow5 <= 45.0 || rsi > 50.0);
    const e1Bear = cur.c < ema200 && rsi < 48.0;
    const s1 = e1Bull ? 1 : e1Bear ? -1 : 0;

    const e2Bull = cur.c > ema200 && stDir < 0 && rsi > 50.0 && macdHist > 0;
    const e2Bear = stDir > 0 && (cur.c < ema200 || (rsi < 48.0 && macdHist < 0));
    const s2 = e2Bull ? 1 : e2Bear ? -1 : 0;

    const e3Bull = cur.c > ema200 && ((cur.c > basis && rsi > 52.0) || (cur.l <= lowerBB && cur.c > lowerBB && rsi <= 42.0));
    const e3Bear = cur.c < basis && rsi < 46.0 && (cur.c < ema200 || cur.c < lowerBB || cur.v > volAvg20);
    const s3 = e3Bull ? 1 : e3Bear ? -1 : 0;

    const e4Bull = cur.c > avwap && (cur.c > ema200 || volRatio >= 1.0);
    const e4Bear = cur.c < avwap && volRatio >= 1.0;
    const s4 = e4Bull ? 1 : e4Bear ? -1 : 0;

    const s5 = 0; // RS vs QQQ requires benchmark fetch (remote scanner provides live QQQ RS)
    const s6 = (inSqueeze && cur.c > basis && cur.c > ema200) ? 1 : (inSqueeze && cur.c < basis && cur.c < ema200) ? -1 : 0;

    const score = s1 + s2 + s3 + s4 + s5 + s6;
    const weightedScore = s4 * 25 + s2 * 25 + s5 * 15 + s3 * 15 + s6 * 10 + s1 * 10;
    const wTag = (weightedScore >= 0 ? "+" : "") + weightedScore + "%";
    const trailCandidate = stVal ? Math.max(stVal, avwap) : avwap;
    const trailExit = trailCandidate < cur.c ? +trailCandidate.toFixed(2) : +(cur.c - 2.0 * atr).toFixed(2);

    let advice = "HOLD / WAIT (" + wTag + ")";
    if (weightedScore >= 80) advice = rsi >= 75 ? "HOLD (OVERBOUGHT " + wTag + ")" : "STRONG BUY (" + wTag + ")";
    else if (weightedScore >= 60) advice = rsi >= 75 ? "HOLD (EXTENDED " + wTag + ")" : "BUY (" + wTag + ")";
    else if (weightedScore >= 20) advice = "HOLD / BUY DIPS (" + wTag + ")";
    else if (weightedScore <= -80) advice = "STRONG SELL (" + wTag + ")";
    else if (weightedScore <= -60) advice = "SELL (" + wTag + ")";
    else if (weightedScore <= -20) advice = "CAUTION / TRIM (" + wTag + ")";

    // Quantitative Risk Scoring
    const atrPct = (atr / cur.c) * 100;
    const distEma200Pct = ((cur.c - ema200) / ema200) * 100;
    let riskPts = 0;
    const riskReasons = [];
    if (atrPct >= 4.5) { riskPts += 3; riskReasons.push("high daily ATR " + atrPct.toFixed(1) + "%"); }
    else if (atrPct >= 3.0) { riskPts += 2; riskReasons.push("elevated ATR " + atrPct.toFixed(1) + "%"); }
    else if (atrPct >= 2.0) { riskPts += 1; }

    if (cur.c < ema200) { riskPts += 2; riskReasons.push("below 200D EMA"); }
    else if (distEma200Pct > 25) { riskPts += 1; riskReasons.push("+" + distEma200Pct.toFixed(0) + "% extended vs 200D EMA"); }

    if (rsi >= 75) { riskPts += 1; riskReasons.push("overbought RSI " + rsi.toFixed(1)); }
    else if (rsi <= 28) { riskPts += 1; riskReasons.push("oversold RSI " + rsi.toFixed(1)); }

    let riskLevel = "LOW";
    if (riskPts >= 5) riskLevel = "EXTREME";
    else if (riskPts === 4) riskLevel = "HIGH";
    else if (riskPts >= 2) riskLevel = "MODERATE";

    const fmtBarTime = (ts) => {
      if (!ts) return "—";
      const d = new Date(ts > 1e12 ? ts : ts * 1000);
      return d.toISOString().slice(0, 10);
    };

    results.push({
      symbol: sym,
      price: +cur.c.toFixed(2),
      change_pct: +chgPct.toFixed(2),
      advice,
      score,
      weighted_score: weightedScore,
      signal_time: fmtBarTime(cur.t),
      engines: {
        ema_pullback: s1 === 1 ? "BULL" : s1 === -1 ? "BEAR" : "WAIT",
        supertrend_macd: s2 === 1 ? "BULL" : s2 === -1 ? "BEAR" : "WAIT",
        bb_rsi: s3 === 1 ? "BULL" : s3 === -1 ? "BEAR" : "WAIT",
        avwap_vol: s4 === 1 ? "BULL" : s4 === -1 ? "BEAR" : "WAIT",
        rs_qqq: s5 === 1 ? "BULL" : s5 === -1 ? "BEAR" : "WAIT",
        squeeze_vcp: s6 === 1 ? "BULL" : s6 === -1 ? "BEAR" : "WAIT"
      },
      avwap: +avwap.toFixed(2),
      vol_ratio: +volRatio.toFixed(2),
      trail_exit: trailExit,
      event_risk: "CLEAR",
      risk_level: riskLevel,
      risk_points: riskPts,
      risk_reasons: riskReasons,
      rsi_14: +rsi.toFixed(1),
      atr_14: +atr.toFixed(2),
      atr_pct: +atrPct.toFixed(2),
      ema_50: +ema50.toFixed(2),
      ema_200: +ema200.toFixed(2),
      dist_ema200_pct: +distEma200Pct.toFixed(1),
      supertrend: stVal ? +stVal.toFixed(2) : null,
      supertrend_dir: stDir < 0 ? "BULL" : "BEAR",
      macd_hist: +macdHist.toFixed(3),
      suggested_atr_stop: +(cur.c - 2.5 * atr).toFixed(2),
      support_20d: +support20d.toFixed(2),
      resistance_20d: +resist20d.toFixed(2)
    });
  }

  } finally {
    await setSym(origSymbol);
    if (origRes !== "1D" && origRes !== "D") {
      await new Promise((resolve) => {
        ch.setResolution(origRes, () => setTimeout(resolve, 350));
        setTimeout(resolve, 1500);
      });
    }
  }
  return results;
})
