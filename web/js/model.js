/* 龙溪河逐时模型，与 model/peakflow_model.py 使用相同单位和参数。 */
(() => {
  'use strict';
  const defaults = Object.freeze({ river_id: 'F4B00000000L', area_km2: 3447.58, cn: 70.01,
    lag_k_hours: 10.5, n_reservoirs: 3, baseflow_m3s: 48.3, ia_ratio: 0.05 });
  const presets = {
    msn_72h_realtime: { label: 'MSN 实时预报 · 72 h', cn: 70.01, baseflow_m3s: 48.3 },
    era5_202407_flood: { label: 'ERA5 · 2024.07', cn: 76, baseflow_m3s: 52, start: 6,
      rain: [1.2,2.5,4.8,6.4,9.2,11.5,10.8,8.6,6.9,5.1,3.8,2.4,1.78] },
    design_storm_100mm: { label: '设计暴雨 100 mm', cn: 75, baseflow_m3s: 54, start: 8,
      rain: [2,4,7,11,16,18,14,10,7,5,3,2,1] },
    double_peak_storm: { label: '双峰复合暴雨', cn: 77.5, baseflow_m3s: 56, start: 4,
      rain: [3,6,11,15,12,7,4,2,1,1,2,5,10,17,21,15,9,5,3,1] },
    extreme_storm_180mm: { label: '极端暴雨 180 mm', cn: 80, baseflow_m3s: 60, start: 6,
      rain: [5,10,18,26,34,30,22,15,10,6,4] }
  };
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const sum = a => a.reduce((s, v) => s + v, 0);
  function round(v, digits = 2) {
    // Python round uses ties to even for exact binary midpoints.
    const n = v * 2 ** (digits + 1);
    const rounded = Number(v.toFixed(digits));
    return Number.isInteger(n) && n % 4 === 1 ? Number((rounded - 10 ** -digits).toFixed(digits)) : rounded;
  }
  const classify = q => q < 500 ? '常态低水' : q <= 2000 ? '中常洪水' : '高危大洪水';
  function scenario(id, weather) {
    const p = presets[id];
    const weights = { CQ_LX_HL: .25, CQ_LX_PSRH: .35, CQ_LX_DD: .25, LX_OUTLET: .15 };
    const byTime = new Map();
    for (const station of weather.stations) {
      const w = weights[station.station_id] ?? .25;
      for (const r of station.records) {
        const [s, t] = byTime.get(r.time) || [0, 0];
        byTime.set(r.time, [s + r.rain_mm * w, t + w]);
      }
    }
    const times = Array.from(byTime.keys()).sort().slice(0, 72);
    const timestamps = Array.from({length: 72}, (_, i) => times[i] || `T+${i}h`);
    const rainfall_mm = timestamps.map((time, i) => {
      if (p.rain) return p.rain[i - p.start] || 0;
      const [s, w] = byTime.get(time) || [0, 1];
      return round(s / w, 3);
    });
    return {river_id: defaults.river_id, scenario_name: id, cn: p.cn, lag_k_hours: defaults.lag_k_hours,
      baseflow_m3s: p.baseflow_m3s, rainfall_mm, timestamps};
  }
  function simulate(rain, cn, k, base) {
    const s = 25400 / cn - 254;
    let p = 0, prev = 0;
    const net = rain.map(r => {
      if (cn === 100) return r;
      p += r;
      const excess = p - defaults.ia_ratio * s;
      const runoff = excess > 0 ? excess ** 2 / (excess + s) : 0;
      const increment = Math.max(0, runoff - prev);
      prev = runoff;
      return increment;
    });
    const alpha = Math.exp(-1 / k);
    let flow = net.map(v => v * defaults.area_km2 / 3.6);
    for (let stage = 0; stage < defaults.n_reservoirs; stage++) {
      let q = 0;
      flow = flow.map(input => (q = alpha * q + (1 - alpha) * input));
    }
    return {net, flow: flow.map(q => q + base)};
  }
  function validate(rain, cn, k, base) {
    if (!Array.isArray(rain) || !rain.length || !rain.every(v => Number.isFinite(v) && v >= 0))
      throw new RangeError('降雨过程必须是非空、非负的数值序列');
    if (![cn, k, base].every(Number.isFinite) || cn <= 0 || cn > 100 || k <= 0 || base < 0)
      throw new RangeError('请检查 CN、滞时 K 和基流');
  }
  function forecast(options) {
    const {rainfall_mm: rain, timestamps, cn, lag_k_hours: k, baseflow_m3s: base, scenario_name} = {...defaults, ...options};
    validate(rain, cn, k, base);
    if (timestamps && timestamps.length !== rain.length) throw new RangeError('雨量与时间序列长度不一致');
    const {flow, net} = simulate(rain, cn, k, base);
    const peak = Math.max(...flow), lower = flow.slice(), upper = flow.slice();
    const perturbation_summary = [], peaks = [peak];
    for (const cf of [.9, 1, 1.1]) for (const kf of [.9, 1, 1.1]) {
      const c = clamp(cn * cf, 1, 100), lag = Math.max(.5, k * kf);
      const series = simulate(rain, c, lag, base).flow;
      const pk = Math.max(...series);
      peaks.push(pk);
      perturbation_summary.push({cn: round(c), lag_k: round(lag), peak_flow: round(pk)});
      series.forEach((q, i) => { lower[i] = Math.min(lower[i], q); upper[i] = Math.max(upper[i], q); });
    }
    const hydrograph = flow.map((v, i) => ({time: timestamps?.[i] ?? `T+${i}h`, rain_mm: round(rain[i], 3),
      net_rain_mm: round(net[i], 4), flow_m3s: round(v)}));
    return {scenario_name, river_id: defaults.river_id, cn_used: round(cn), lag_k_hours: round(k),
      baseflow_m3s: round(base), n_reservoirs: defaults.n_reservoirs, total_rain_mm: round(sum(rain)),
      total_runoff_mm: round(sum(net), 3), peak_flow: round(peak), peak_time: hydrograph[flow.indexOf(peak)].time,
      flow_level: classify(peak), ci_lower: round(Math.min(...peaks)), ci_upper: round(Math.max(...peaks)),
      lower: lower.map(v => round(v)), upper: upper.map(v => round(v)), perturbation_summary, hydrograph,
      run_time: new Date().toLocaleString('sv-SE', {timeZone: 'Asia/Shanghai'}), model_version: 'SCS-CN + Nash (JS)'};
  }
  function sensitivity(options) {
    const p = {...defaults, ...options};
    const cn = p.cn_center ?? p.cn, lag = p.lag_k_center ?? p.lag_k_hours;
    validate(p.rainfall_mm, cn, lag, p.baseflow_m3s);
    const factors = [.85, .925, 1, 1.075, 1.15];
    const cn_values = factors.map(f => round(clamp(cn * f, 35, 98)));
    const lag_k_values = factors.map(f => round(Math.max(2, lag * f)));
    const matrix = lag_k_values.flatMap((lag_k, k_idx) => cn_values.map((c, cn_idx) => ({
      cn_idx, k_idx, cn: c, lag_k, peak_flow: round(Math.max(...simulate(p.rainfall_mm, c, lag_k, p.baseflow_m3s).flow))
    })));
    const peaks = matrix.map(m => m.peak_flow);
    return {cn_values, lag_k_values, matrix, base_peak: peaks[12], min_peak: Math.min(...peaks), max_peak: Math.max(...peaks),
      scenario_name: p.scenario_name, river_id: p.river_id, total_rain_mm: round(sum(p.rainfall_mm))};
  }
  // 按 0.001 mm 分配整数份额，余量优先补给小数余数最大的时段。
  function allocate(weights, units) {
    const total = sum(weights);
    const raw = weights.map(v => units * (total ? v / total : 1 / weights.length));
    const parts = raw.map(Math.floor);
    const order = raw.map((v, i) => ({i, frac: v - parts[i]})).sort((a, b) => b.frac - a.frac);
    for (let i = 0, n = units - sum(parts); i < n; i++) parts[order[i].i]++;
    return parts.map(v => v / 1000);
  }
  function storm({total = 120, duration = 24, start = 6, pattern = '单峰居中', jitter = false} = {}) {
    const len = clamp(Math.round(duration), 6, 48), offset = clamp(Math.round(start), 0, Math.min(48, 72 - len));
    const weights = Array.from({length: len}, (_, i) => {
      const x = (i + .5) / len, peak = (center, width) => Math.exp(-.5 * ((x - center) / width) ** 2);
      const y = pattern === '双峰复合' ? .8 * peak(.24, .095) + peak(.72, .12)
        : peak(pattern === '前峰暴雨' ? .2 : pattern === '后峰暴雨' ? .8 : .5, .165);
      return (.03 + y) * (jitter ? .82 + Math.random() * .36 : 1);
    });
    const rain = Array(72).fill(0);
    rain.splice(offset, len, ...allocate(weights, Math.round(clamp(total, 20, 300) * 1000)));
    return rain;
  }
  function adjustRain(rain, hour, mm) {
    const units = Math.round(sum(rain) * 1000), target = clamp(Math.round(mm * 1000), 0, units);
    const rest = rain.filter((_, i) => i !== hour);
    const result = allocate(rest, units - target);
    result.splice(hour, 0, target / 1000);
    return result;
  }
  function route(inflow, {enabled = true, rate = 25, delay = 2} = {}) {
    const lag = enabled ? clamp(Math.round(delay), 0, 6) : 0;
    const peak = Math.max(...inflow), cap = peak * (1 - (enabled ? clamp(rate, 0, 45) / 100 : 0));
    const base = Math.min(...inflow);
    let stored = 0, maximum = 0;
    // 延迟洪水分量，按指定峰值限泄，退水时在限泄范围内回补拦蓄量。
    let held = 0;
    const outflow = inflow.map((q, i) => {
      const source = i < lag ? base : inflow[i - lag];
      const release = Math.min(cap, source + held / 8);
      held += source - release;
      stored += (q - release) * .36;
      maximum = Math.max(maximum, stored);
      return release;
    });
    const after = Math.max(...outflow);
    return {inflow, outflow, peak, after, reduction: peak - after, rate: peak ? (peak - after) / peak * 100 : 0,
      maxStorage: maximum};
  }
  function risks(peak) {
    // 示意性分区估算，非防汛部门发布的站点警戒阈值。
    return [['梁平区', .45, '巡查上游河道', '关注山洪沟口', '转移沟口低洼区人员'],
      ['垫江县', .75, '关注支流汇入', '加强堤岸巡查', '排查险工险段并避险'],
      ['长寿区', 1, '跟踪库区水位', '关注库区调度', '联动预警并组织避险']].map(([district, factor, ...advice]) => {
        const q = peak * factor, severity = q < 500 ? 0 : q <= 2000 ? 1 : 2;
        return {district, severity, level: ['低风险', '中风险', '高风险'][severity], advice: advice[severity]};
      });
  }
  function download(filename, data, type) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([data], {type}));
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }
  function csv(filename, rows) {
    const quote = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
    download(filename, '\uFEFF' + rows.map(row => row.map(quote).join(',')).join('\r\n'), 'text/csv;charset=utf-8');
  }
  const json = (filename, data) => download(filename, JSON.stringify(data, null, 2), 'application/json;charset=utf-8');
  window.LongxiModel = {defaults, presets, scenario, forecast, sensitivity, classify, storm, adjustRain, route, risks, csv, json};
})();
