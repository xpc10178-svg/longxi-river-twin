(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const num = id => $(id).valueAsNumber;
  const fmt = (v, digits = 2) => Number.isFinite(v) ? v.toFixed(digits) : '—';
  const esc = v => String(v ?? '—').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const shortTime = t => /^\d{4}-/.test(t) ? t.slice(5, 16).replace('T', ' ') : t;
  const pressed = (el, value) => el.setAttribute('aria-pressed', String(value));
  const M = window.LongxiModel, riverId = M.defaults.river_id;
  const names = Object.fromEntries(Object.entries(M.presets).map(([id, p]) => [id, p.label]));
  const label = id => names[id] ?? (id === 'custom_rainfall' ? '自定义暴雨' : id);
  const design = 'design_storm_100mm', extreme = 'extreme_storm_180mm';
  const paths = {
    map: 'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16',
    rain: 'M5 15a4.5 4.5 0 0 1 1-9 6 6 0 0 1 11.5 2 3.5 3.5 0 0 1 1 7M9 13l-2 5m6-4-3 8m7-9-2 6',
    pulse: 'M2 12h5l3-9 4 18 3-9h5',
    sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
    moon: 'M21 14A9 9 0 0 1 10 3a8 8 0 0 0 11 11Z',
    arch: 'M9 3h6v5H9zM3 16h6v5H3zm12 0h6v5h-6zM12 8v4M6 16v-4h12v4',
    code: 'M7 7l-5 5 5 5m10-10 5 5-5 5m-3-14-4 18',
    download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    layers: 'M12 2 2 7l10 5 10-5zM2 12l10 5 10-5M2 17l10 5 10-5',
    plus: 'M4 12h16M12 4v16', minus: 'M4 12h16',
    target: 'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 2v4m0 12v4M2 12h4m12 0h4M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    play: 'M6 4l13 8-13 8Z', pause: 'M6 4h3v16H6zm9 0h3v16h-3z',
    tune: 'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zm6 6h4v4h-4zm-6 6h4v4H7z',
    reset: 'M4 4v6h6M4 10a8 8 0 1 1 1 7', bolt: 'M14 2 4 14h7l-1 8 10-12h-7Z',
    shield: 'M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 12l3 3 5-6',
    waves: 'M2 6q2-3 5 0t5 0 5 0 5 0M2 12q2-3 5 0t5 0 5 0 5 0M2 18q2-3 5 0t5 0 5 0 5 0'
  };
  const icon = key => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
  all('[data-icon]').forEach(el => el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon)));
  function setIcon(el, key) {
    el.dataset.icon = key;
    el.innerHTML = icon(key);
  }
  function badge(text, severity) {
    return `<span class="badge" style="--risk:var(--${['sea', 'amber', 'red'][severity]})">${esc(text)}</span>`;
  }
  const flowBadge = q => badge(M.classify(q), q < 500 ? 0 : q <= 2000 ? 1 : 2);
  function table(id, columns, rows, action = '') {
    const cells = (values, tag) => values.map(v => `<${tag}>${esc(v)}</${tag}>`).join('');
    const body = rows.map((row, i) => `<tr>${cells(row, 'td')}${action ? `<td><button data-row="${i}">${action}</button></td>` : ''}</tr>`).join('');
    $(id).innerHTML = `<table><thead><tr>${cells(columns, 'th')}${action ? '<th>操作</th>' : ''}</tr></thead><tbody>${body || `<tr><td colspan="${columns.length}">暂无记录</td></tr>`}</tbody></table>`;
  }
  function options(id, entries) {
    const el = $(id), prev = el.value;
    el.replaceChildren(...entries.map(([key, title]) => new Option(title, key)));
    if (entries.some(([key]) => key === prev)) el.value = prev;
  }
  let toastTimer;
  function toast(text) {
    clearTimeout(toastTimer);
    $('toast').textContent = text;
    $('toast').hidden = false;
    toastTimer = setTimeout(() => { $('toast').hidden = true; }, 3400);
  }

  let data = window.SNAPSHOT, online = false, workspace = 'gis';
  let current, currentOptions, step = 0, timer = null, speed = 1;
  const preset = id => M.scenario(id, data.weather);
  const charts = new Map();
  const color = key => getComputedStyle(document.documentElement).getPropertyValue('--' + key).trim();
  const hours = n => Array.from({length: n}, (_, i) => `+${i}h`);
  const line = (name, data, extra) => ({name, type: 'line', data, showSymbol: false, lineStyle: {width: 2.3}, ...extra});
  const bar = (name, data, extra) => ({name, type: 'bar', data, barMaxWidth: 32, ...extra});
  function category(data) {
    return {type: 'category', data, axisTick: {show: false}, axisLine: {lineStyle: {color: color('rule')}},
      axisLabel: {color: color('sub'), hideOverlap: true, fontSize: 11}};
  }
  function valueAxis(extra) {
    return {type: 'value', axisLabel: {color: color('sub'), fontSize: 11}, splitNumber: 4,
      splitLine: {lineStyle: {color: color('rule'), type: 'dashed'}}, ...extra};
  }
  function draw(id, option) {
    const el = $(id);
    if (!el.clientWidth || !el.clientHeight || !window.echarts) return;
    if (!charts.has(id)) charts.set(id, echarts.init(el));
    const chart = charts.get(id);
    chart.setOption({animation: false, color: ['accent', 'sea', 'amber', 'red'].map(color),
      textStyle: {color: color('sub'), fontFamily: 'Microsoft YaHei, sans-serif'},
      grid: {left: 10, right: 14, top: 43, bottom: 6, containLabel: true},
      legend: {type: 'scroll', top: 0, textStyle: {color: color('sub')}, pageTextStyle: {color: color('sub')}},
      tooltip: {trigger: 'axis', confine: true, renderMode: 'richText'}, ...option}, true);
    return chart;
  }
  function resize() {
    map?.invalidateSize();
    charts.forEach((chart, id) => { if ($(id).clientWidth) chart.resize(); });
  }
  let resizeFrame;
  window.addEventListener('resize', () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(resize);
  });
  function renderWorkspace() {
    if (workspace === 'gis') drawHydro();
    if (workspace === 'studio') drawStudio();
    if (workspace === 'diagnosis') drawDiagnosis();
    resize();
  }
  const tabs = ['gis', 'studio', 'diagnosis'];
  function show(id) {
    if (id !== 'gis') stop();
    workspace = id;
    tabs.forEach(key => { $(key).hidden = key !== id; });
    all('nav button').forEach((button, i) => pressed(button, tabs[i] === id));
    renderWorkspace();
    window.scrollTo(0, 0);
  }
  all('nav button').forEach((el, i) => { el.onclick = () => show(tabs[i]); });
  $('theme').onclick = () => {
    const root = document.documentElement;
    const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = theme;
    setIcon($('theme'), theme === 'dark' ? 'sun' : 'moon');
    map?.setBase(theme);
    renderWorkspace();
  };

  // 地图、播放器和过程线共享一个时间索引。
  const map = window.LongxiMap.create(i => { stop(); seek(i); });
  function marks() {
    return {silent: true, symbol: 'none', animation: false, label: {position: 'insideEndTop', fontSize: 10}, data: [
      ...[500, 2000].map((q, i) => ({yAxis: q, label: {formatter: String(q), color: color(i ? 'red' : 'amber')},
        lineStyle: {color: color(i ? 'red' : 'amber'), type: 'dashed', opacity: .75}})),
      {xAxis: step, label: {show: false}, lineStyle: {type: 'solid', width: 1.5, color: color('ink')}}
    ]};
  }
  function gridClick(chart, handler) {
    if (!chart) return;
    const zr = chart.getZr();
    if (chart.gridHandler) zr.off('click', chart.gridHandler);
    chart.gridHandler = e => {
      const pixel = [e.offsetX, e.offsetY];
      if (!chart.containPixel({gridIndex: 0}, pixel)) return;
      const [x, y] = chart.convertFromPixel({xAxisIndex: 0, yAxisIndex: 0}, pixel);
      handler(Math.round(x), y);
    };
    zr.on('click', chart.gridHandler);
  }
  function drawHydro() {
    const {hydrograph: rows, lower, upper} = current;
    const rain = rows.map(r => r.rain_mm), q = rows.map(r => r.flow_m3s);
    const band = {stack: 'range', silent: true, lineStyle: {opacity: 0}, tooltip: {show: false}, emphasis: {disabled: true}};
    const chart = draw('hydroChart', {
      legend: {show: false}, grid: {left: 10, right: 14, top: 12, bottom: 5, containLabel: true},
      xAxis: category(hours(rows.length)),
      yAxis: [valueAxis({min: 0, max: Math.ceil(Math.max(2200, ...upper) * 1.08 / 100) * 100}),
        valueAxis({inverse: true, min: 0, max: Math.ceil(Math.max(1, ...rain) * 3), splitLine: {show: false}})],
      tooltip: {trigger: 'axis', confine: true, renderMode: 'richText', formatter: items => {
        const i = items[0]?.dataIndex;
        return rows[i] ? `${rows[i].time}  +${i}h\n降雨 ${rain[i]} mm/h\n流量 ${q[i]} m³/s\n扰动 ${lower[i]} – ${upper[i]} m³/s` : '';
      }},
      series: [bar('降雨', rain, {yAxisIndex: 1, color: color('accent'), barWidth: '66%'}),
        line('下界', lower, band), line('参数扰动', upper.map((v,i) => v - lower[i]), {...band, areaStyle: {color: color('sea'), opacity: .2}}),
        line('流量', q, {id: 'flow', color: color('sea'), markLine: marks()})]
    });
    gridClick(chart, i => { stop(); seek(i); });
  }
  function seek(i, updateChart = true) {
    const rows = current.hydrograph;
    step = Math.max(0, Math.min(rows.length - 1, i));
    const r = rows[step];
    $('step').textContent = `+${step} h`;
    $('timeline').value = step;
    $('hud').innerHTML = `<small>演进时刻</small><time>${esc(shortTime(r.time))}</time>
      <div><small>雨强</small><b>${fmt(r.rain_mm)}<small>mm/h</small></b></div>
      <meter max="${Math.max(1,...rows.map(item => item.rain_mm))}" value="${r.rain_mm}"></meter>
      <div><small>流量</small><b>${fmt(r.flow_m3s)}<small>m³/s</small></b></div>
      <footer>当前预警 ${flowBadge(r.flow_m3s)}</footer>`;
    map?.update(r, step, rows.length, !!timer);
    if (updateChart && workspace === 'gis') charts.get('hydroChart')?.setOption({series: [{id: 'flow', markLine: marks()}]});
  }
  function stop() {
    clearInterval(timer);
    timer = null;
    setIcon($('play'), 'play');
    $('play').setAttribute('aria-label', '播放');
    $('map').classList.add('paused');
  }
  function play() {
    stop();
    if (step >= current.hydrograph.length - 1) seek(0);
    setIcon($('play'), 'pause');
    $('play').setAttribute('aria-label', '暂停');
    $('map').classList.remove('paused');
    timer = setInterval(() => {
      seek(step + 1);
      if (step >= current.hydrograph.length - 1) stop();
    }, 1000 / speed);
  }
  $('play').onclick = () => timer ? stop() : play();
  $('speed').onclick = () => {
    speed = speed === 4 ? 1 : speed * 2;
    $('speed').textContent = speed + 'x';
    if (timer) play();
  };
  $('timeline').oninput = () => { stop(); seek(num('timeline')); };
  function updateAmc() {
    all('#amc button').forEach(b => pressed(b, Number(b.value) === num('cn')));
  }
  function setParams(p) {
    $('cn').value = p.cn;
    $('lag').value = p.lag_k_hours;
    $('bf').value = p.baseflow_m3s;
    updateAmc();
  }
  all('#amc button').forEach(b => { b.onclick = () => { $('cn').value = b.value; updateAmc(); }; });
  $('cn').oninput = updateAmc;
  $('reset').onclick = () => setParams(M.defaults);
  function activate(p, mode, saved = null) {
    stop();
    currentOptions = p;
    current = {...M.forecast(p), ...saved};
    setParams(p);
    const r = current, title = label(r.scenario_name), rows = r.hydrograph;
    $('mode').textContent = mode;
    $('active').textContent = title;
    $('end').textContent = `${rows.length} h`;
    $('timeline').max = rows.length - 1;
    all('#presets button').forEach(b => pressed(b, b.value === r.scenario_name));
    const peakHour = rows.findIndex(v => v.time === r.peak_time);
    $('metrics').innerHTML = [
      ['rain','累计面雨量',fmt(r.total_rain_mm),'mm',r.scenario_name === 'msn_72h_realtime' && data.weather?.fetch_time ? `MSN 更新 ${shortTime(data.weather.fetch_time)}` : title],
      ['waves','累计净雨',fmt(r.total_runoff_mm),'mm',`产流系数 ${r.total_rain_mm ? fmt(r.total_runoff_mm / r.total_rain_mm) : '—'}`],
      ['pulse','预测洪峰',fmt(r.peak_flow),'m³/s',M.classify(r.peak_flow)],
      ['target','峰现时刻',`+${peakHour}`,'h',shortTime(r.peak_time)],
      ['shield','洪峰扰动区间',`${fmt(r.ci_lower,0)} – ${fmt(r.ci_upper,0)}`,'m³/s','CN × K 双参数 ±10%']
    ].map(([key,name,v,unit,note]) => `<div class="metric"><div>${icon(key)}${name}</div><strong>${v}<small> ${unit}</small></strong><small>${esc(note)}</small></div>`).join('');
    $('risks').innerHTML = M.risks(r.peak_flow).map(a => `<div>${a.district}${badge(a.level,a.severity)}<small>${a.advice}</small></div>`).join('');
    seek(0, false);
    if (workspace === 'gis') drawHydro();
    else show('gis');
  }
  for (const [id,title] of Object.entries(names)) {
    const b = document.createElement('button');
    b.value = id;
    b.innerHTML = icon(id === 'msn_72h_realtime' ? 'rain' : 'waves') + title;
    b.onclick = () => activate(preset(id), '情景预览');
    $('presets').append(b);
  }
  $('demo').onclick = () => {
    activate(preset(extreme), '涨水演示');
    speed = 4; $('speed').textContent = '4x';
    seek(6); play();
  };
  $('params').onsubmit = e => {
    e.preventDefault();
    compute({...currentOptions, cn: num('cn'), lag_k_hours: num('lag'), baseflow_m3s: num('bf')});
  };

  // 暴雨草案独立于 GIS 当前记录，编辑时不写入台账。
  let draft = M.storm(), draftRun;
  const customOptions = () => ({...preset(design), ...M.defaults, scenario_name: 'custom_rainfall', rainfall_mm: draft});
  const sources = [['active','当前 GIS 过程'], ['draft','自定义暴雨草案'], ...Object.entries(names)];
  const sourceName = id => sources.find(s => s[0] === id)[1];
  function getRun(id) {
    if (id === 'active') return current;
    if (id === 'draft') return draftRun ??= M.forecast(customOptions());
    return M.forecast(preset(id));
  }
  const flows = r => r.hydrograph.map(v => v.flow_m3s);
  function outputs() {
    all('.sliders input').forEach(el => { el.previousElementSibling.value = `${el.value} ${el.dataset.unit}`; });
  }
  function drawRain() {
    const chart = draw('rainChart', {xAxis: category(hours(72)), yAxis: valueAxis({min: 0}),
      series: [bar(`逐时降雨 (mm) · 合计 ${fmt(draft.reduce((a,b) => a+b,0))} mm`, draft, {barWidth: '75%'})]});
    gridClick(chart, (i, y) => {
      if (i < 0 || i >= draft.length) return;
      draft = M.adjustRain(draft, i, y);
      refreshDraft();
    });
  }
  function refreshDraft() {
    draftRun = null;
    outputs(); drawRain();
    if ($('inflow').value === 'draft') drawRoute();
    if (selected().includes('draft')) drawCompare();
  }
  function generate(jitter) {
    if (num('duration') + num('start') > 72) $('start').value = 72 - num('duration');
    draft = M.storm({total: num('total'), start: num('start'), duration: num('duration'), pattern: $('pattern').value, jitter});
    refreshDraft();
  }
  for (const id of ['total','duration','start','pattern']) $(id).oninput = () => generate(false);
  $('jitter').onclick = () => generate(true);
  $('custom').onclick = () => compute(customOptions());
  options('inflow', sources);
  function routeResult() {
    return M.route(flows(getRun($('inflow').value)), {enabled: $('enabled').checked, rate: num('rate'), delay: num('delay')});
  }
  function drawRoute() {
    outputs();
    $('rate').disabled = $('delay').disabled = !$('enabled').checked;
    const a = routeResult();
    $('reservoir').innerHTML = [['天然峰值 m³/s',a.peak],['调蓄后 m³/s',a.after],['削峰量 m³/s',a.reduction],
      ['削峰率 %',a.rate],['最大拦蓄 万m³',a.maxStorage]].map(([k,v]) => `<div>${k}<b>${fmt(v)}</b></div>`).join('');
    draw('routeChart', {xAxis: category(hours(a.inflow.length)), yAxis: valueAxis(),
      series: [line('入库 (m³/s)', a.inflow, {areaStyle: {opacity: .09}}), line('出库 (m³/s)', a.outflow.map(q => +fmt(q)))]});
  }
  for (const id of ['inflow','enabled','rate','delay']) $(id).oninput = drawRoute;
  const selected = () => all('#choices input:checked').map(b => b.value);
  $('choices').innerHTML = sources.map(([key,title]) => `<label class="choice"><input type="checkbox" value="${key}" ${['draft',design,extreme].includes(key) ? 'checked' : ''}>${title}</label>`).join('');
  $('choices').onchange = e => {
    const n = selected().length;
    if (n < 2 || n > 4) {
      e.target.checked = !e.target.checked;
      toast('请选择 2–4 个情景进行对比');
    } else drawCompare();
  };
  function drawCompare() {
    const items = selected().map(id => [sourceName(id), getRun(id)]);
    draw('compareChart', {xAxis: category(hours(Math.max(...items.map(([,r]) => r.hydrograph.length)))),
      yAxis: valueAxis({name: 'm³/s'}), series: items.map(([name,r]) => line(name, flows(r)))});
    table('compare', ['情景','降雨 mm','净雨 mm','洪峰 m³/s','峰现时刻','扰动范围 m³/s','分级'],
      items.map(([name,r]) => [name,fmt(r.total_rain_mm),fmt(r.total_runoff_mm),fmt(r.peak_flow),
        `+${r.hydrograph.findIndex(x => x.time === r.peak_time)} h`,`${r.ci_lower} – ${r.ci_upper}`,M.classify(r.peak_flow)]));
  }
  function drawStudio() {
    drawRain(); drawRoute(); drawCompare();
  }

  // 诊断工作区按站号合并元数据和最新一次实测，缺测值不补零。
  function drawLevels() {
    const rows = data.river.stations.map(s => {
      const o = data.history.flow_observations.find(v => v.station_id === s.station_id);
      if (!o || !Number.isFinite(o.water_level_m)) return null;
      const margin = level => Number.isFinite(level) ? +fmt(level - o.water_level_m) : null;
      return {...s, ...o, warn: margin(s.warning_level_m), guarantee: margin(s.guarantee_level_m)};
    }).filter(Boolean);
    $('stations').innerHTML = rows.map(s => {
      const risk = s.guarantee !== null && s.guarantee <= 0 ? 2 : s.warn !== null && s.warn <= 0 ? 1 : 0;
      return `<button data-id="${esc(s.station_id)}"><strong>${esc(s.station_name)}${badge(s.warn === null ? '无阈值' : ['正常','达警戒','达保证'][risk],risk)}</strong>
        <b>${fmt(s.water_level_m)} m</b><small>${esc(s.water_trend)} · ${fmt(s.flow_m3s)} m³/s</small><small>${esc(shortTime(s.obs_time))}</small></button>`;
    }).join('');
    all('#stations button').forEach(b => { b.onclick = () => { show('gis'); map?.locate(b.dataset.id); }; });
    draw('levelChart', {xAxis: category(rows.map(s => s.station_name)), yAxis: valueAxis(),
      series: [bar('距警戒水位 (m)', rows.map(s => s.warn), {color: color('amber')}),bar('距保证水位 (m)', rows.map(s => s.guarantee))]});
  }
  const weatherFields = {rain_mm: ['雨量','mm'], precip_prob_pct: ['降水概率','%'], temp_c: ['气温','°C'],
    humidity_pct: ['湿度','%'], wind_spd_kmh: ['风速','km/h']};
  let weatherField = 'rain_mm';
  $('weatherTabs').innerHTML = Object.entries(weatherFields).map(([key,[name]]) => `<button value="${key}">${name}</button>`).join('');
  all('#weatherTabs button').forEach(b => { b.onclick = () => { weatherField = b.value; drawWeather(); }; });
  function drawWeather() {
    const stations = data.weather.stations;
    const times = [...new Set(stations.flatMap(s => s.records.map(r => r.time)))].sort().slice(0,72);
    const updated = data.weather.fetch_time ? ` · 更新 ${shortTime(data.weather.fetch_time)}` : '';
    $('weatherDate').textContent = times.length ? `${shortTime(times[0])} 至 ${shortTime(times.at(-1))}${updated}` : '暂无预报';
    all('#weatherTabs button').forEach(b => pressed(b, b.value === weatherField));
    const unit = weatherFields[weatherField][1];
    draw('weatherChart', {xAxis: category(times.map(shortTime)), yAxis: valueAxis({name: unit, max: unit === '%' ? 100 : undefined, scale: unit === '°C'}),
      series: stations.map(s => {
        const values = new Map(s.records.map(r => [r.time, r[weatherField]]));
        return line(s.station_name, times.map(t => values.get(t) ?? null));
      })});
    table('summary',['站点','总雨 mm','峰雨 mm/h','最高降水概率','均温 °C','湿度','最大风速 km/h'], stations.map(s => {
      const winds = s.records.map(r => r.wind_spd_kmh).filter(Number.isFinite);
      return [s.station_name,fmt(s.total_rain_mm),fmt(s.max_rain_mm),fmt(s.max_precip_prob_pct,0)+'%',
        fmt(s.avg_temp_c,1),fmt(s.avg_humidity_pct,0)+'%',fmt(Math.max(...winds),1)];
    }));
  }
  options('sensitivity', Object.entries(names));
  $('sensitivity').value = design;
  let heatRequest = 0, heatCache;
  function drawHeat(result) {
    const {matrix,cn_values,lag_k_values,base_peak,min_peak,max_peak} = result;
    $('baseline').textContent = `基准洪峰 ${fmt(base_peak)} m³/s · 变化范围 ${fmt(min_peak)} – ${fmt(max_peak)} m³/s`;
    draw('heatChart', {
      legend: {show: false}, grid: {top: 28, left: 12, bottom: 45, right: 35, containLabel: true},
      xAxis: {...category(cn_values.map(v => fmt(v))), name: 'CN'},
      yAxis: {...category(lag_k_values.map(v => fmt(v))), name: 'K (h)'},
      visualMap: {min: min_peak, max: Math.max(max_peak,min_peak+.01), orient: 'horizontal', left: 'center', bottom: 0,
        text: ['高','低'], textStyle: {color: color('sub')}, inRange: {color: ['#15539a','#087c7d','#99600e','#ab3443']}},
      tooltip: {trigger: 'item', renderMode: 'richText', confine: true, formatter: ({value: [x,y,v]}) => `CN ${cn_values[x]} · K ${lag_k_values[y]} h\n洪峰 ${v} m³/s`},
      series: [{type: 'heatmap', data: matrix.map(p => [p.cn_idx,p.k_idx,p.peak_flow]), itemStyle: {borderColor: color('field'), borderWidth: 2},
        label: {show: true, color: '#fff', fontSize: 11, formatter: p => fmt(p.value[2],p.value[2] >= 100 ? 0 : 1)}}]
    });
  }
  async function sensitivity() {
    const id = $('sensitivity').value, ticket = ++heatRequest;
    if (heatCache?.scenario_name === id) { drawHeat(heatCache); return; }
    const p = preset(id);
    drawHeat(M.sensitivity(p));
    if (!online) return;
    try {
      const result = await request('/api/sensitivity', {river_id: riverId, scenario_name: id,
        cn_center: p.cn, lag_k_center: p.lag_k_hours, baseflow_m3s: p.baseflow_m3s});
      if (heatRequest !== ticket) return;
      if (result.matrix?.length !== 25) throw new Error('敏感性结果不完整');
      heatCache = result;
      if (workspace === 'diagnosis') drawHeat(result);
    } catch {
      if (ticket === heatRequest) connection(false);
    }
  }
  $('sensitivity').onchange = sensitivity;
  let ledgerType = 'runs', ledgerRows, ledgerCsv;
  function drawLedger() {
    const runs = ledgerType === 'runs';
    pressed($('runs'),runs); pressed($('obs'),!runs);
    const records = runs ? data.history.forecast_runs : data.history.flow_observations;
    const key = runs ? 'scenario_name' : 'station_name';
    const values = [...new Set(records.map(r => r[key]))];
    options('filter', [['',runs ? '全部情景' : '全部站点'], ...values.map(v => [v,runs ? label(v) : v])]);
    ledgerRows = records.filter(r => !$('filter').value || r[key] === $('filter').value);
    $('count').textContent = `${ledgerRows.length} / ${records.length} 条`;
    const columns = runs ? ['计算时间','情景','雨量 mm','CN','K (h)','洪峰 m³/s','峰现时刻','下限','上限','等级']
      : ['实测时间','站名','区县','水位 m','流量 m³/s','水势','超警戒 m','超保证 m','来源'];
    const rows = ledgerRows.map(r => runs ? [r.run_time,label(r.scenario_name),r.total_rain_mm,r.cn_used,r.lag_k_hours,
      r.peak_flow,r.peak_time,r.ci_lower,r.ci_upper,M.classify(r.peak_flow)] : [r.obs_time,r.station_name,r.district,
      fmt(r.water_level_m),fmt(r.flow_m3s),r.water_trend,fmt(r.over_warning_m),fmt(r.over_guarantee_m),r.data_source]);
    ledgerCsv = [columns, ...rows];
    table('ledger', columns, rows, runs ? '加载演进' : '');
  }
  for (const id of ['runs','obs']) $(id).onclick = () => { ledgerType = id; drawLedger(); };
  $('filter').onchange = drawLedger;
  $('ledger').onclick = e => {
    const b = e.target.closest('button[data-row]');
    if (!b) return;
    const r = ledgerRows[b.dataset.row];
    if (!r.hydrograph?.length) return toast('该次计算没有可用的过程线');
    activate(runOptions(r), '历史回放', r);
  };
  $('csv').onclick = () => M.csv(`龙溪河-${ledgerType}.csv`,ledgerCsv);
  all('.export').forEach(b => { b.onclick = () => {
    const report = {generated_at: new Date().toISOString(), river_id: riverId, source: $('mode').textContent,
      forecast: current, current_hour: step, risk_estimates: M.risks(current.peak_flow)};
    if (workspace === 'studio') report.studio = {custom: getRun('draft'), source: sourceName($('inflow').value),
      reservoir: routeResult(), comparison: selected().map(getRun)};
    if (workspace === 'diagnosis') report.ledger = {type: ledgerType, filter: $('filter').value, records: ledgerRows};
    M.json('龙溪河洪峰简报.json',report);
  }; });
  function drawDiagnosis() {
    drawLevels(); drawWeather(); drawLedger(); sensitivity();
  }

  // 历史表未单列基流。若首小时已有产流，扣除模型计算的首小时直接径流。
  function runOptions(r, base = r.baseflow_m3s) {
    const p = {river_id: riverId, scenario_name: r.scenario_name, cn: r.cn_used,
      lag_k_hours: r.lag_k_hours, baseflow_m3s: 0,
      rainfall_mm: r.hydrograph.map(v => v.rain_mm), timestamps: r.hydrograph.map(v => v.time)};
    if (base == null) {
      const runoff = p.rainfall_mm[0] ? M.forecast(p).hydrograph[0].flow_m3s : 0;
      base = Math.max(0, r.hydrograph[0].flow_m3s - runoff);
    }
    return {...p, baseflow_m3s: base};
  }
  const API_ORIGIN = /(^|\.)github\.io$/i.test(location.hostname)
    ? 'https://longxi-river-twin.onrender.com'
    : '';
  if (API_ORIGIN && $('docs')) $('docs').href = `${API_ORIGIN}/docs`;

  async function request(url, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), API_ORIGIN ? 30000 : 15000);
    try {
      const options = {signal: controller.signal, cache: 'no-store'};
      if (body) Object.assign(options, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
      const response = await fetch(`${API_ORIGIN}${url}`, options);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } finally {
      clearTimeout(timeout);
    }
  }
  function updateWeatherHints() {
    const ft = data.weather?.fetch_time ? shortTime(data.weather.fetch_time) : '未知';
    const ttl = data.weather?.ttl_minutes || 30;
    if ($('syncWeather')) $('syncWeather').title = `立即从 MSN 刷新未来 72h 实时气象（当前更新：${ft}，每 ${ttl} 分钟自动同步）`;
    if ($('status')) $('status').title = online ? `服务在线 · 气象更新于 ${ft}（点击重新同步）` : '点击重新连接服务';
  }
  function syncActiveWithWeather(prevFetch) {
    if (!currentOptions) return;
    const sid = currentOptions.scenario_name;
    const isPreview = $('mode').textContent === '情景预览';
    if (isPreview && Object.hasOwn(names, sid) && (sid === 'msn_72h_realtime' || prevFetch !== data.weather?.fetch_time)) {
      const savedWorkspace = workspace;
      const savedStep = step;
      const next = preset(sid);
      currentOptions = next;
      current = M.forecast(next);
      setParams(next);
      const r = current, title = label(r.scenario_name), rows = r.hydrograph;
      const peakHour = rows.findIndex(v => v.time === r.peak_time);
      $('metrics').innerHTML = [
        ['rain','累计面雨量',fmt(r.total_rain_mm),'mm',sid === 'msn_72h_realtime' && data.weather?.fetch_time ? `MSN 更新 ${shortTime(data.weather.fetch_time)}` : title],
        ['waves','累计净雨',fmt(r.total_runoff_mm),'mm',`产流系数 ${r.total_rain_mm ? fmt(r.total_runoff_mm / r.total_rain_mm) : '—'}`],
        ['pulse','预测洪峰',fmt(r.peak_flow),'m³/s',M.classify(r.peak_flow)],
        ['target','峰现时刻',`+${peakHour}`,'h',shortTime(r.peak_time)],
        ['shield','洪峰扰动区间',`${fmt(r.ci_lower,0)} – ${fmt(r.ci_upper,0)}`,'m³/s','CN × K 双参数 ±10%']
      ].map(([key,name,v,unit,note]) => `<div class="metric"><div>${icon(key)}${name}</div><strong>${v}<small> ${unit}</small></strong><small>${esc(note)}</small></div>`).join('');
      $('risks').innerHTML = M.risks(r.peak_flow).map(a => `<div>${a.district}${badge(a.level,a.severity)}<small>${a.advice}</small></div>`).join('');
      seek(Math.min(savedStep, rows.length - 1), false);
      workspace = savedWorkspace;
    }
  }
  function connection(ok) {
    online = ok;
    $('status').classList.toggle('online', ok);
    $('status').textContent = ok ? '服务在线' : '离线快照';
    $('banner').hidden = ok;
    $('banner').textContent = ok ? '' : '后端不可用，当前使用缓存数据和本地模型，离线计算不入库。点击「离线快照」重新连接。';
    updateWeatherHints();
  }
  async function connect() {
    if (location.protocol === 'file:') { connection(false); return; }
    if ($('status').disabled || $('compute').disabled) return;
    $('status').disabled = true;
    const prevFetch = data.weather?.fetch_time;
    const path = `/api/rivers/${riverId}`;
    try {
      const [list, history, weather] = await Promise.all([
        request('/api/rivers'), request(`${path}/history?limit=200`), request(`${path}/weather`)
      ]);
      const river = list.rivers.find(r => r.river_id === riverId);
      if (!river || !Array.isArray(history.forecast_runs) || !Array.isArray(history.flow_observations) || !weather.stations?.length) {
        throw new Error('流域数据不完整');
      }
      data = {river, history, weather};
    } catch {
      connection(false);
      return;
    } finally {
      $('status').disabled = false;
    }
    heatRequest++;
    heatCache = draftRun = null;
    connection(true);
    map?.setObservations(data.history.flow_observations);
    syncActiveWithWeather(prevFetch);
    renderWorkspace();
    if (data.weather?.refreshed && data.weather?.fetch_time) {
      toast(`已自动同步最新 MSN 72h 气象（更新于 ${shortTime(data.weather.fetch_time)}）`);
    }
  }
  let weatherRefreshing = false;
  async function syncWeather(silent = false) {
    if (weatherRefreshing) return;
    if (location.protocol === 'file:') {
      if (!silent) toast('当前为本地文件离线模式，请通过在线服务刷新实时气象');
      return;
    }
    if (!online) {
      await connect();
      if (!online) {
        if (!silent) toast('后端服务暂不可达，无法刷新实时气象');
        return;
      }
    }
    weatherRefreshing = true;
    const btnTop = $('syncWeather'), btnCard = $('refreshWeather');
    if (btnTop) btnTop.disabled = true;
    if (btnCard) { btnCard.disabled = true; btnCard.innerHTML = icon('reset') + '刷新中…'; }
    const prevFetch = data.weather?.fetch_time;
    try {
      const weather = await request(`/api/rivers/${riverId}/weather/refresh`, {});
      if (!weather.stations?.length) throw new Error('气象数据为空');
      data = {...data, weather};
      heatRequest++;
      heatCache = null;
      updateWeatherHints();
      syncActiveWithWeather(prevFetch);
      renderWorkspace();
      if (!silent) toast(`MSN 72h 气象已实时更新（${shortTime(weather.fetch_time || '')}）`);
    } catch {
      if (!silent) toast('MSN 实时气象刷新失败，当前继续展示已有预报');
    } finally {
      weatherRefreshing = false;
      if (btnTop) btnTop.disabled = false;
      if (btnCard) { btnCard.disabled = false; btnCard.innerHTML = icon('reset') + '刷新实时气象'; }
    }
  }
  async function compute(p) {
    if ($('compute').disabled) return;
    const previous = current, from = workspace;
    let result, message = '已在本地计算，未写入数据库';
    if (online) {
      $('compute').disabled = $('custom').disabled = true;
      try {
        const {river_id, scenario_name, cn, lag_k_hours, baseflow_m3s} = p;
        const body = {river_id, scenario_name, cn, lag_k_hours, baseflow_m3s};
        if (!Object.hasOwn(names, scenario_name)) Object.assign(body, {rainfall_mm: p.rainfall_mm, timestamps: p.timestamps});
        const saved = await request('/api/peakflow', body);
        if (!saved.hydrograph?.length) throw new Error('缺少过程线');
        result = saved;
        data.history.forecast_runs.unshift(result);
        message = '计算完成，记录已入库';
      } catch {
        connection(false);
        message = '已切换本地计算，入库状态待重连后核实';
      } finally {
        $('compute').disabled = $('custom').disabled = false;
      }
    }
    if (previous === current && workspace === from && (from !== 'studio' || draft === p.rainfall_mm)) {
      if (result) activate(runOptions(result,p.baseflow_m3s), '已入库', result);
      else activate(p, '本地计算');
    } else if (workspace === 'diagnosis') drawLedger();
    toast(message);
  }

  $('status').onclick = connect;
  if ($('syncWeather')) $('syncWeather').onclick = () => syncWeather(false);
  if ($('refreshWeather')) $('refreshWeather').onclick = () => syncWeather(false);
  updateWeatherHints();
  map?.setObservations(data.history.flow_observations);
  activate(preset(design), '情景预览');
  resize();
  connect();
  setInterval(() => { if (online && !document.hidden) syncWeather(true); }, 30 * 60 * 1000);
})();
