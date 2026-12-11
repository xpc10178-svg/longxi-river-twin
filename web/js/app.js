/**
 * 龙溪河洪峰流量数字孪生观测台前端逻辑 (web/js/app.js)
 * 整合能力：
 * 1. Hallmark Vantage 三维流域点云激光扫掠画布（自动暂停、支持 reduced-motion）
 * 2. Scroll World 灵感改编：滚动驱动的龙溪河 4 航段 GIS 飞行巡航
 * 3. UI/UX Pro Max 暗/亮双主题制图底图同步切换
 * 4. 完整 FastAPI 联调：GET /api/health、GET /api/rivers、GET /api/rivers/{id}/history、POST /api/peakflow
 * 5. 72h 动态演进播放、SVG 双轴过程线与后端离线优雅容错
 */

(function () {
  "use strict";

  const RIVER_ID = "F4B00000000L";
  const API_BASE = window.location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8088";
  const LAYERS = window.LONGXI_LAYERS || {};

  const state = {
    theme: "dark",
    online: false,
    runs: [],
    observations: [],
    hydrograph: [],
    activeTab: "runs",
    playTimer: null,
    playIdx: 0,
    activeBeat: 0,
  };

  let twinMap, flightMap;
  let twinMainstem, twinMainstemGlow, twinFlowStreak, floodWaveDot, twinWatershed;
  let mainstemCoordsFlat = [];
  let twinDarkTile, twinLightTile, flightDarkTile, flightLightTile;

  // -------------------------------------------------------------------------
  // 工具函数
  // -------------------------------------------------------------------------
  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function flowColor(q) {
    if (q < 500) return cssVar("--flood-low") || "#38bdf8";
    if (q <= 2000) return cssVar("--flood-mid") || "#2563eb";
    return cssVar("--flood-high") || "#ef4444";
  }

  function flowClass(q) {
    if (q < 500) return "is-low";
    if (q <= 2000) return "is-mid";
    return "is-high";
  }

  function flowLevelText(q) {
    if (q < 500) return "常态低水 (<500 m³/s)";
    if (q <= 2000) return "中常洪水 (500–2000 m³/s)";
    return "高危大洪水 (>2000 m³/s)";
  }

  function scenarioName(code) {
    return (
      {
        msn_72h_realtime: "MSN 未来72h实时预报",
        design_storm_100mm: "24h 100mm 中常暴雨",
        extreme_storm_180mm: "24h 180mm 高危暴雨",
        era5_202407_flood: "2024年7月汛期复盘",
        custom_rainfall: "自定义降雨情景",
      }[code] || code
    );
  }

  function showToast(msg, isError = false) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = "toast is-shown" + (isError ? " is-error" : "");
    clearTimeout(el._t);
    el._t = setTimeout(() => {
      el.className = "toast";
    }, 3600);
  }

  function setStatus(isOnline, text) {
    state.online = isOnline;
    const pill = document.getElementById("statusPill");
    const label = document.getElementById("statusText");
    const strip = document.getElementById("offlineStrip");
    if (isOnline) {
      pill.className = "status-pill is-online";
      label.textContent = text || "服务在线";
      strip.classList.remove("is-visible");
    } else {
      pill.className = "status-pill is-offline";
      label.textContent = text || "服务离线（本地快照）";
      strip.classList.add("is-visible");
    }
  }

  async function apiFetch(path, options = {}) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const resp = await fetch(`${API_BASE}${path}`, { ...options, signal: ctrl.signal });
      clearTimeout(timer);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const err = new Error(data.detail || data.message || `HTTP ${resp.status}`);
        err.status = resp.status;
        throw err;
      }
      return data;
    } catch (e) {
      clearTimeout(timer);
      throw e;
    }
  }

  // -------------------------------------------------------------------------
  // 1. Hallmark Vantage Hero 三维地形点云激光扫掠画布
  // -------------------------------------------------------------------------
  function initTerrainPointCloud() {
    const canvas = document.getElementById("terrainCanvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // 从真实龙溪河主干流坐标采样，构建斜视地形点云场
    const mainCoords = [];
    const msFeat = LAYERS.mainstem?.features?.[0];
    if (msFeat?.geometry?.coordinates) {
      const flatten = (arr) => {
        if (typeof arr[0] === "number") mainCoords.push(arr);
        else arr.forEach(flatten);
      };
      flatten(msFeat.geometry.coordinates);
    }

    // 归一化到 [-1, 1] 空间，生成流域河谷三维点云（约 1800 个高程测点）
    const pts = [];
    const lonMin = 107.02, lonMax = 107.76, latMin = 29.70, latMax = 30.65;
    for (let gy = 0; gy < 46; gy++) {
      for (let gx = 0; gx < 42; gx++) {
        const u = gx / 41;
        const v = gy / 45;
        // 龙溪河呈东北-西南向狭长谷地轮廓
        const diag = (u - 0.12) * 0.85 - (v - 0.12) * 0.65;
        if (Math.abs(diag) > 0.24) continue;
        // 谷底沿中轴下切，两侧山脊抬升，东北上游高于西南下游
        const ridge = Math.pow(Math.abs(diag) / 0.24, 1.8) * 0.55;
        const slope = (u + v) * 0.34;
        const noise = Math.sin(gx * 0.65) * Math.cos(gy * 0.52) * 0.045;
        const isRiver = Math.abs(diag) < 0.028;
        const z = Math.max(0.02, ridge + slope + noise - (isRiver ? 0.12 : 0));
        pts.push({
          x: (u - 0.5) * 1.9,
          y: (0.5 - v) * 1.9,
          z,
          isRiver,
        });
      }
    }

    // 叠加主干流加密高亮测点
    const step = Math.max(1, Math.floor(mainCoords.length / 260));
    for (let i = 0; i < mainCoords.length; i += step) {
      const [lon, lat] = mainCoords[i];
      const u = (lon - lonMin) / (lonMax - lonMin);
      const v = (lat - latMin) / (latMax - latMin);
      pts.push({
        x: (u - 0.5) * 1.9,
        y: (0.5 - v) * 1.9,
        z: 0.06 + (u + v) * 0.26,
        isRiver: true,
      });
    }

    let width = 0, height = 0, visible = true, t0 = performance.now();
    let tiltX = 0, tiltY = 0;

    function resize() {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    canvas.addEventListener("pointermove", (e) => {
      const r = canvas.getBoundingClientRect();
      tiltX = ((e.clientX - r.left) / r.width - 0.5) * 0.14;
      tiltY = ((e.clientY - r.top) / r.height - 0.5) * 0.1;
    });
    canvas.addEventListener("pointerleave", () => {
      tiltX = 0;
      tiltY = 0;
    });

    const io = new IntersectionObserver((entries) => {
      visible = entries[0].isIntersecting;
    });
    io.observe(canvas);
    window.addEventListener("resize", resize);
    resize();

    function draw(now) {
      if (visible) {
        const elapsed = reduced ? 3.2 : (now - t0) / 1000;
        const rotY = -0.35 + (reduced ? 0 : Math.sin(elapsed * 0.12) * 0.18) + tiltX;
        const rotX = 0.72 + tiltY;
        const sweepPos = ((elapsed % 7.5) / 7.5) * 2.2 - 1.1;

        const isLight = state.theme === "light";
        ctx.clearRect(0, 0, width, height);

        const cosY = Math.cos(rotY), sinY = Math.sin(rotY);
        const cosX = Math.cos(rotX), sinX = Math.sin(rotX);
        const scale = Math.min(width, height) * 0.44;
        const cx = width * 0.52;
        const cy = height * 0.56;

        for (let i = 0; i < pts.length; i++) {
          const p = pts[i];
          const x1 = p.x * cosY - p.y * sinY;
          const y1 = p.x * sinY + p.y * cosY;
          const y2 = y1 * cosX - p.z * sinX;
          const z2 = y1 * sinX + p.z * cosX;

          const persp = 3.2 / (3.2 - z2 * 0.45);
          const sx = cx + x1 * scale * persp;
          const sy = cy + y2 * scale * persp;

          const distSweep = Math.abs(p.y - sweepPos);
          const inSweep = distSweep < 0.13;
          const sweepBoost = inSweep ? 1 - distSweep / 0.13 : 0;

          let color;
          let radius = p.isRiver ? 1.85 : 1.25;
          if (p.isRiver && inSweep) {
            color = isLight ? "#0f766e" : "#c7f951";
            radius = 2.6;
          } else if (p.isRiver) {
            color = isLight ? "rgba(15, 118, 110, 0.82)" : "rgba(56, 189, 248, 0.82)";
          } else if (inSweep) {
            color = isLight ? `rgba(15, 23, 42, ${0.45 + sweepBoost * 0.45})` : `rgba(241, 245, 249, ${0.45 + sweepBoost * 0.5})`;
            radius = 1.65;
          } else {
            const hAlpha = 0.22 + Math.min(0.6, p.z * 0.65);
            color = isLight ? `rgba(71, 85, 105, ${hAlpha})` : `rgba(148, 175, 200, ${hAlpha})`;
          }

          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(sx, sy, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (!reduced) requestAnimationFrame(draw);
    }

    requestAnimationFrame(draw);
  }

  // -------------------------------------------------------------------------
  // 2. Scroll-Choreographed 流域飞行巡航地图（灵感源自 Scroll World）
  // -------------------------------------------------------------------------
  const FLIGHT_STOPS = [
    { center: [30.5699, 107.6669], zoom: 12, label: "当前聚焦：和林水文站（梁平上游，海拔 428 m，率定误差 1.61%）" },
    { center: [30.4671, 107.6016], zoom: 11, label: "当前聚焦：普顺河段（垫江中游核心产流区，CN = 70.01）" },
    { center: [29.8484, 107.1622], zoom: 12, label: "当前聚焦：狮子滩水库与但渡控制站（实测基流 48.3 m³/s）" },
    { center: [30.18, 107.38], zoom: 9.5, label: "当前聚焦：龙溪河全流域总览（3447.58 km²，215.56 km）" },
  ];

  function createTileLayers() {
    const dark = L.tileLayer(
      "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
      { subdomains: "1234", maxZoom: 18, attribution: "&copy; 高德地图（暗夜测绘模式）", className: "dark-map-tiles" }
    );
    const light = L.tileLayer(
      "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
      { subdomains: "1234", maxZoom: 18, attribution: "&copy; 高德地图" }
    );
    return { dark, light };
  }

  function initFlightMap() {
    flightMap = L.map("flightMap", {
      center: FLIGHT_STOPS[0].center,
      zoom: FLIGHT_STOPS[0].zoom,
      zoomControl: false,
      scrollWheelZoom: false,
    });

    const tiles = createTileLayers();
    flightDarkTile = tiles.dark;
    flightLightTile = tiles.light;
    flightDarkTile.addTo(flightMap);

    if (LAYERS.watershed) {
      L.geoJSON(LAYERS.watershed, {
        style: { color: "#22d3ee", weight: 2, dashArray: "6 5", fillColor: "#38bdf8", fillOpacity: 0.08 },
      }).addTo(flightMap);
    }
    if (LAYERS.mainstem) {
      L.geoJSON(LAYERS.mainstem, {
        style: { color: "#38bdf8", weight: 4.5, opacity: 0.92 },
      }).addTo(flightMap);
    }
    if (LAYERS.stations) {
      L.geoJSON(LAYERS.stations, {
        pointToLayer: (_f, ll) =>
          L.circleMarker(ll, { radius: 7, fillColor: "#c7f951", color: "#0f172a", weight: 2, fillOpacity: 0.95 }),
        onEachFeature: (f, l) => l.bindTooltip(f.properties.station_name, { permanent: true, direction: "right", offset: [8, 0] }),
      }).addTo(flightMap);
    }

    const beats = Array.from(document.querySelectorAll(".beat-item"));
    function activateBeat(idx) {
      if (idx === state.activeBeat && flightMap._inited) return;
      flightMap._inited = true;
      state.activeBeat = idx;
      beats.forEach((el, i) => el.classList.toggle("is-active", i === idx));
      const stop = FLIGHT_STOPS[idx];
      if (!stop) return;
      document.getElementById("flightHud").textContent = stop.label;
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      flightMap.flyTo(stop.center, stop.zoom, { duration: reduced ? 0.01 : 1.15, easeLinearity: 0.25 });
    }

    beats.forEach((el, idx) => {
      el.addEventListener("click", () => activateBeat(idx));
      el.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          activateBeat(idx);
        }
      });
    });

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            activateBeat(Number(entry.target.dataset.beat));
          }
        });
      },
      { rootMargin: "-35% 0px -45% 0px", threshold: 0.2 }
    );
    beats.forEach((b) => observer.observe(b));
  }

  // -------------------------------------------------------------------------
  // 3. 主孪生工作台 Leaflet 地图
  // -------------------------------------------------------------------------
  function initTwinMap() {
    twinMap = L.map("twinMap", {
      center: [30.18, 107.38],
      zoom: 10,
      zoomControl: true,
    });

    const tiles = createTileLayers();
    twinDarkTile = tiles.dark;
    twinLightTile = tiles.light;
    const satTile = L.tileLayer(
      "https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
      { subdomains: "1234", maxZoom: 18, attribution: "&copy; 高德卫星影像" }
    );
    const osmTile = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap",
    });

    twinDarkTile.addTo(twinMap);

    twinWatershed = L.geoJSON(LAYERS.watershed, {
      style: { color: "#22d3ee", weight: 2.2, dashArray: "7 5", fillColor: "#38bdf8", fillOpacity: 0.1 },
      onEachFeature: (_f, lyr) => lyr.bindTooltip("龙溪河流域边界 (3447.58 km²)", { sticky: true }),
    }).addTo(twinMap);

    const tributaries = L.geoJSON(LAYERS.tributaries, {
      style: { color: "#7dd3fc", weight: 1.2, opacity: 0.55 },
    }).addTo(twinMap);

    const initPeak = LAYERS.offline_snapshot?.peak_flow ?? 48.74;
    // 展平主干流坐标用于播放时沿河道推进汇流波前光点
    mainstemCoordsFlat = [];
    const msGeom = LAYERS.mainstem?.features?.[0]?.geometry?.coordinates;
    if (msGeom) {
      const walk = (arr) => {
        if (typeof arr[0] === "number") mainstemCoordsFlat.push([arr[1], arr[0]]);
        else arr.forEach(walk);
      };
      walk(msGeom);
      // 按纬度从高到低排序（上游梁平 -> 下游长寿入江口）
      mainstemCoordsFlat.sort((a, b) => b[0] - a[0]);
    }

    // 洪峰水波外晕层（流量增大时同步变宽显影）
    twinMainstemGlow = L.geoJSON(LAYERS.mainstem, {
      style: { color: flowColor(initPeak), weight: 12, opacity: 0.22 },
      interactive: false,
    }).addTo(twinMap);

    twinMainstem = L.geoJSON(LAYERS.mainstem, {
      style: { color: flowColor(initPeak), weight: 5.5, opacity: 0.96 },
      onEachFeature: (_f, lyr) => {
        lyr.bindTooltip(`龙溪河主干流 ${initPeak.toFixed(2)} m³/s`, { sticky: true });
        lyr.on("click", (ev) => handleRiverClick(ev.latlng));
      },
    }).addTo(twinMap);

    // 顺流推进水纹虚线层（播放时沿河道向下游流动）
    twinFlowStreak = L.geoJSON(LAYERS.mainstem, {
      style: { color: "#e0f2fe", weight: 2.2, opacity: 0.85, dashArray: "8 14", dashOffset: "0" },
      interactive: false,
    }).addTo(twinMap);

    // 汇流波前移动光点（播放时沿河道从上游梁平推进到入江口）
    const startPt = mainstemCoordsFlat[0] || [30.57, 107.67];
    floodWaveDot = L.circleMarker(startPt, {
      radius: 8,
      fillColor: "#c7f951",
      color: "#0f172a",
      weight: 2.5,
      fillOpacity: 0.95,
    }).addTo(twinMap);
    floodWaveDot.bindTooltip("72h 洪波演进前锋", { direction: "right", offset: [10, 0] });

    const stations = L.geoJSON(LAYERS.stations, {
      pointToLayer: (_f, ll) =>
        L.circleMarker(ll, { radius: 7, fillColor: "#f59e0b", color: "#ffffff", weight: 2, fillOpacity: 0.96 }),
      onEachFeature: (feat, lyr) => {
        const p = feat.properties;
        const flowTxt = p.flow_m3s != null ? `${p.flow_m3s} m³/s` : "水位监测站";
        const wlTxt = p.water_level_m != null ? `${p.water_level_m} m` : "—";
        const warnTxt = p.warning_level_m != null ? `${p.warning_level_m} m` : "—";
        lyr.bindPopup(`
          <div style="min-width:210px;font-size:13px;line-height:1.6;">
            <strong style="font-size:14px;">${p.station_name}</strong>
            <span style="float:right;opacity:0.75;font-size:12px;">${p.district}</span>
            <div style="margin-top:6px;padding-top:6px;border-top:1px solid var(--color-rule);">
              <div>站类：${p.station_type}</div>
              <div>最新水位：<b>${wlTxt}</b>（警戒 ${warnTxt}）</div>
              <div>实测流量：<b>${flowTxt}</b></div>
              <div style="opacity:0.7;font-size:11px;margin-top:4px;">观测时间：${p.latest_time || "出口控制点"}</div>
            </div>
          </div>
        `);
        lyr.bindTooltip(p.station_name, { direction: "top", offset: [0, -7] });
      },
    }).addTo(twinMap);

    L.control
      .layers(
        { 暗夜制图底图: twinDarkTile, 高德矢量底图: twinLightTile, 高德卫星影像: satTile, OpenStreetMap: osmTile },
        { 龙溪河流域边界: twinWatershed, 龙溪河主干流: twinMainstem, 支流水系: tributaries, 重庆水文站: stations },
        { collapsed: true }
      )
      .addTo(twinMap);

    twinMap.fitBounds(twinWatershed.getBounds(), { padding: [26, 26] });
  }

  function styleRiver(flowVal, suffix = "", rainVal = 0, stepIdx = 0) {
    if (!twinMainstem) return;
    const c = flowColor(flowVal);
    // 流量越大河道实时涨宽，洪峰光晕越强
    const ratio = Math.min(1, Math.max(0, (flowVal - 40) / 1800));
    const w = 4.6 + ratio * 6.4;
    const glowW = 10 + ratio * 16;
    const glowOp = 0.16 + ratio * 0.34;

    twinMainstem.setStyle({ color: c, weight: w, opacity: 0.98 });
    twinMainstem.eachLayer((l) => l.setTooltipContent(`龙溪河主干流 ${flowVal.toFixed(2)} m³/s${suffix}`));

    if (twinMainstemGlow) {
      twinMainstemGlow.setStyle({ color: c, weight: glowW, opacity: glowOp });
    }
    if (twinFlowStreak) {
      twinFlowStreak.setStyle({
        dashOffset: String(-(stepIdx * 10)),
        opacity: flowVal > 120 ? 0.92 : 0.65,
      });
    }
    // 流域多边形按当前小时雨强动态叠加雨云着色
    if (twinWatershed) {
      const rainRatio = Math.min(1, rainVal / 18);
      twinWatershed.setStyle({
        fillColor: rainVal > 5 ? "#2563eb" : "#38bdf8",
        fillOpacity: 0.08 + rainRatio * 0.38,
        weight: rainVal > 1 ? 3.0 : 2.2,
      });
    }
    // 汇流波前光点沿主干流自上游推进至下游
    if (floodWaveDot && mainstemCoordsFlat.length > 1) {
      const total = Math.max(1, state.hydrograph.length - 1);
      const ptIdx = Math.min(mainstemCoordsFlat.length - 1, Math.floor((stepIdx / total) * (mainstemCoordsFlat.length - 1)));
      floodWaveDot.setLatLng(mainstemCoordsFlat[ptIdx]);
      floodWaveDot.setStyle({
        radius: 6 + ratio * 6,
        fillColor: flowVal > 2000 ? "#ef4444" : flowVal >= 500 ? "#c7f951" : "#38bdf8",
      });
    }
  }

  // -------------------------------------------------------------------------
  // 4. 看板数值、SVG 双轴过程线与 72h 播放控制
  // -------------------------------------------------------------------------
  function renderForecast(fc) {
    if (!fc) return;
    const pf = Number(fc.peak_flow);
    const el = document.getElementById("heroPeakFlow");
    el.innerHTML = `${pf.toFixed(2)}<span class="unit">m³/s</span>`;
    el.className = `peak-figure num ${flowClass(pf)}`;

    document.getElementById("heroCi").textContent = `[${Number(fc.ci_lower).toFixed(2)}, ${Number(fc.ci_upper).toFixed(2)}] m³/s`;
    document.getElementById("heroLevel").textContent = fc.flow_level || flowLevelText(pf);
    document.getElementById("heroPeakTime").textContent = (fc.peak_time || "—").slice(5, 16);
    document.getElementById("heroRain").textContent = `${Number(fc.total_rain_mm || 0).toFixed(2)} mm`;
    document.getElementById("heroScenario").textContent = scenarioName(fc.scenario_name);

    styleRiver(pf);
    if (Array.isArray(fc.hydrograph) && fc.hydrograph.length > 0) {
      state.hydrograph = fc.hydrograph;
      renderHydroSvg("mainChart", fc.hydrograph, pf);
      setupTimeline(fc.hydrograph);
    }
  }

  function renderHydroSvg(containerId, hydro, peakFlow, activeIdx = -1) {
    const box = document.getElementById(containerId);
    if (!box || !hydro || !hydro.length) return;
    const isWide = containerId === "mainChart" || containerId === "modalChart";
    const W = isWide ? 720 : 380;
    const H = isWide ? 236 : 176;
    const padL = 52, padR = 56, padT = 22, padB = 30;
    const pw = W - padL - padR, ph = H - padT - padB;
    const flows = hydro.map((d) => Number(d.flow_m3s));
    const rains = hydro.map((d) => Number(d.rain_mm));
    const maxQ = Math.max(Math.max(...flows) * 1.16, 65);
    const minQ = Math.min(Math.min(...flows) * 0.9, 0);
    const maxR = Math.max(Math.max(...rains) * 1.25, 2.0);
    const n = hydro.length;

    const xAt = (i) => padL + (i / Math.max(1, n - 1)) * pw;
    const yQ = (q) => padT + ph - ((q - minQ) / Math.max(1e-6, maxQ - minQ)) * ph;
    const barH = (r) => (r / maxR) * (ph * 0.42);
    const stroke = flowColor(peakFlow);
    const muted = cssVar("--color-muted") || "#94a3b8";
    const rule = cssVar("--color-rule") || "#334155";
    const rainFill = cssVar("--flood-low") || "#38bdf8";
    const accent = cssVar("--color-accent") || "#c7f951";

    const pts = flows.map((q, i) => `${xAt(i).toFixed(1)},${yQ(q).toFixed(1)}`).join(" ");
    const area = `${padL},${padT + ph} ${pts} ${(padL + pw).toFixed(1)},${padT + ph}`;
    const bw = Math.max(3, pw / n - 1.5);
    const bars = rains
      .map((r, i) => (r > 0 ? `<rect x="${(xAt(i) - bw / 2).toFixed(1)}" y="${padT}" width="${bw.toFixed(1)}" height="${barH(r).toFixed(1)}" fill="${rainFill}" opacity="${i === activeIdx ? "1" : "0.55"}"/>` : ""))
      .join("");

    const peakIdx = flows.indexOf(Math.max(...flows));
    const px = xAt(peakIdx).toFixed(1);
    const py = yQ(flows[peakIdx]).toFixed(1);

    let cursorSvg = "";
    if (activeIdx >= 0 && activeIdx < n) {
      const cx = xAt(activeIdx).toFixed(1);
      const cy = yQ(flows[activeIdx]).toFixed(1);
      cursorSvg = `
        <line x1="${cx}" y1="${padT}" x2="${cx}" y2="${padT + ph}" stroke="${accent}" stroke-width="1.8" stroke-dasharray="4 3"/>
        <circle cx="${cx}" cy="${cy}" r="5.5" fill="${accent}" stroke="var(--color-paper)" stroke-width="2"/>
      `;
    }

    const tickPositions = isWide
      ? [0, Math.floor(n / 5), Math.floor((2 * n) / 5), Math.floor((3 * n) / 5), Math.floor((4 * n) / 5), n - 1]
      : [0, Math.floor(n / 3), Math.floor((2 * n) / 3), n - 1];
    const ticks = tickPositions
      .map((i) => `<text x="${xAt(i).toFixed(1)}" y="${H - 10}" font-size="11" fill="${muted}" text-anchor="middle">${hydro[i].time.slice(5, 13)}h</text>`)
      .join("");

    box.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + ph}" stroke="${rule}"/>
        <line x1="${padL}" y1="${padT + ph}" x2="${padL + pw}" y2="${padT + ph}" stroke="${rule}"/>
        <line x1="${padL}" y1="${(padT + ph / 2).toFixed(1)}" x2="${padL + pw}" y2="${(padT + ph / 2).toFixed(1)}" stroke="${rule}" stroke-dasharray="4 4"/>
        ${bars}
        <polygon points="${area}" fill="${stroke}" opacity="0.16"/>
        <polyline points="${pts}" fill="none" stroke="${stroke}" stroke-width="2.4"/>
        <circle cx="${px}" cy="${py}" r="4.5" fill="${stroke}" stroke="var(--color-paper)" stroke-width="1.8"/>
        <text x="${Math.min(W - 110, Number(px) + 9)}" y="${Math.max(padT + 14, Number(py) - 7)}" font-size="12" font-weight="500" fill="${stroke}">洪峰 ${flows[peakIdx].toFixed(1)} m³/s</text>
        ${cursorSvg}
        <text x="${padL - 8}" y="${padT + 9}" font-size="11" fill="${muted}" text-anchor="end">${maxQ.toFixed(0)}</text>
        <text x="${padL - 8}" y="${(padT + ph / 2 + 4).toFixed(1)}" font-size="11" fill="${muted}" text-anchor="end">${((maxQ + minQ) / 2).toFixed(0)}</text>
        <text x="${padL - 8}" y="${padT + ph}" font-size="11" fill="${muted}" text-anchor="end">${minQ.toFixed(0)}</text>
        <text x="${padL + pw + 8}" y="${padT + 9}" font-size="11" fill="${rainFill}">0</text>
        <text x="${padL + pw + 8}" y="${(padT + ph * 0.44).toFixed(1)}" font-size="11" fill="${rainFill}">${maxR.toFixed(1)}mm</text>
        ${ticks}
      </svg>
    `;
  }

  function setupTimeline(hydro) {
    stopPlay();
    const slider = document.getElementById("timelineSlider");
    slider.max = Math.max(0, hydro.length - 1);
    slider.value = 0;
    state.playIdx = 0;
    applyStep(0);
  }

  function applyStep(idx) {
    const pt = state.hydrograph[idx];
    if (!pt) return;
    state.playIdx = idx;
    document.getElementById("timelineSlider").value = idx;

    const maxR = Math.max(2, ...state.hydrograph.map((d) => Number(d.rain_mm)));
    const maxQ = Math.max(100, ...state.hydrograph.map((d) => Number(d.flow_m3s)));
    const rVal = Number(pt.rain_mm);
    const qVal = Number(pt.flow_m3s);

    // 同步更新地图顶部醒目大字遥测浮窗 + 进度条
    document.getElementById("hudTime").textContent = pt.time.slice(5, 16);
    document.getElementById("hudRain").innerHTML = `${rVal.toFixed(2)}<span class="hud-u">mm/h</span>`;
    const flowEl = document.getElementById("hudFlow");
    flowEl.innerHTML = `${qVal.toFixed(2)}<span class="hud-u">m³/s</span>`;
    flowEl.className = `hud-v num ${flowClass(qVal)}`;

    const rainBar = document.getElementById("hudRainBar");
    const flowBar = document.getElementById("hudFlowBar");
    if (rainBar) rainBar.style.width = `${Math.min(100, (rVal / maxR) * 100).toFixed(1)}%`;
    if (flowBar) {
      flowBar.style.width = `${Math.min(100, (qVal / maxQ) * 100).toFixed(1)}%`;
      flowBar.style.backgroundColor = flowColor(qVal);
    }

    document.getElementById("timelineReadout").textContent =
      `第 ${idx + 1} / ${state.hydrograph.length} 小时`;

    // 同步驱动地图河道涨宽/雨云/洪波前锋与右侧过程线游标
    styleRiver(qVal, ` (${pt.time.slice(5, 16)})`, rVal, idx);
    renderHydroSvg("mainChart", state.hydrograph, maxQ, idx);
  }

  function stopPlay() {
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
      document.getElementById("playBtnText").textContent = "播放 72h 演进";
    }
  }

  function togglePlay() {
    if (!state.hydrograph.length) return;
    if (state.playTimer) {
      stopPlay();
      return;
    }
    document.getElementById("playBtnText").textContent = "暂停演进";
    state.playTimer = setInterval(() => {
      applyStep((state.playIdx + 1) % state.hydrograph.length);
    }, 320);
  }

  // -------------------------------------------------------------------------
  // 5. 历史记录列表与详情弹窗
  // -------------------------------------------------------------------------
  function renderRecords() {
    const box = document.getElementById("recordList");
    if (state.activeTab === "runs") {
      if (!state.runs.length) {
        box.innerHTML = `<div class="record-sub" style="padding:12px 0;">暂无历史记录（离线快照模式）</div>`;
        return;
      }
      box.innerHTML = state.runs
        .map(
          (r, i) => `
          <div class="record-row">
            <div class="record-main">
              <div class="record-title num">#${r.run_id}  ${Number(r.peak_flow).toFixed(2)} m³/s</div>
              <div class="record-sub">${scenarioName(r.scenario_name)} · CI [${Number(r.ci_lower).toFixed(1)}, ${Number(r.ci_upper).toFixed(1)}]</div>
            </div>
            <button class="btn-sm" type="button" data-run-idx="${i}">查看详情</button>
          </div>`
        )
        .join("");

      box.querySelectorAll("[data-run-idx]").forEach((btn) => {
        btn.addEventListener("click", () => openDetailModal(state.runs[Number(btn.dataset.runIdx)]));
      });
    } else {
      if (!state.observations.length) {
        box.innerHTML = `<div class="record-sub" style="padding:12px 0;">离线模式或暂无实测记录</div>`;
        return;
      }
      box.innerHTML = state.observations
        .slice(0, 12)
        .map(
          (o) => `
          <div class="record-row">
            <div class="record-main">
              <div class="record-title">${o.station_name}（${o.district || ""}） 水位 ${o.water_level_m ?? "—"} m</div>
              <div class="record-sub">流量 ${o.flow_m3s != null ? o.flow_m3s + " m³/s" : "仅测水位"} · ${o.obs_time}</div>
            </div>
          </div>`
        )
        .join("");
    }
  }

  function openDetailModal(run) {
    if (!run) return;
    renderForecast(run);
    document.getElementById("modalTitle").textContent = `龙溪河洪峰孪生计算详情 — Run #${run.run_id || "快照"} (${scenarioName(run.scenario_name)})`;
    document.getElementById("modalKpis").innerHTML = `
      <div class="kv-cell"><span class="kv-k">预报洪峰</span><span class="kv-v num">${Number(run.peak_flow).toFixed(2)} m³/s</span></div>
      <div class="kv-cell"><span class="kv-k">±10% 置信区间</span><span class="kv-v num">[${Number(run.ci_lower).toFixed(2)}, ${Number(run.ci_upper).toFixed(2)}]</span></div>
      <div class="kv-cell"><span class="kv-k">峰现时间</span><span class="kv-v num">${run.peak_time}</span></div>
      <div class="kv-cell"><span class="kv-k">面雨量 / CN</span><span class="kv-v num">${run.total_rain_mm ?? "—"} mm / ${run.cn_used ?? "70.01"}</span></div>
    `;
    renderHydroSvg("modalChart", run.hydrograph || [], Number(run.peak_flow));

    const rows = (state.observations || [])
      .filter((o) => o.flow_m3s != null)
      .slice(0, 6)
      .map((o) => `<tr><td>${o.station_name}</td><td class="num">${o.obs_time}</td><td class="num">${o.water_level_m}</td><td class="num"><b>${o.flow_m3s}</b></td><td>${o.water_trend || "—"}</td></tr>`)
      .join("");
    document.getElementById("modalObsBody").innerHTML = rows || `<tr><td colspan="5">暂无实测流量数据</td></tr>`;
    document.getElementById("detailModal").classList.add("is-open");
  }

  // -------------------------------------------------------------------------
  // 6. FastAPI 联调逻辑
  // -------------------------------------------------------------------------
  async function loadAllData() {
    try {
      await apiFetch("/api/health");
      setStatus(true, "服务在线");

      const rv = await apiFetch("/api/rivers");
      const river = (rv.rivers || [])[0];
      if (river?.latest_forecast) {
        renderForecast(river.latest_forecast);
      }
      const hist = await apiFetch(`/api/rivers/${RIVER_ID}/history?limit=15`);
      state.runs = hist.forecast_runs || [];
      state.observations = hist.flow_observations || [];
      renderRecords();
    } catch (_err) {
      setStatus(false, "服务离线");
      if (LAYERS.offline_snapshot) {
        renderForecast(LAYERS.offline_snapshot);
      }
      renderRecords();
    }
  }

  async function handleRiverClick(latlng) {
    if (state.online) {
      try {
        const hist = await apiFetch(`/api/rivers/${RIVER_ID}/history?limit=10`);
        state.runs = hist.forecast_runs || [];
        state.observations = hist.flow_observations || [];
        renderRecords();
      } catch (_e) {
        setStatus(false, "服务离线");
      }
    }

    const rowsHtml = state.runs.length
      ? state.runs
          .slice(0, 5)
          .map(
            (r) =>
              `<tr><td>#${r.run_id}</td><td>${scenarioName(r.scenario_name)}</td><td class="num"><b style="color:${flowColor(r.peak_flow)}">${Number(r.peak_flow).toFixed(1)}</b></td><td class="num">[${Number(r.ci_lower).toFixed(0)}, ${Number(r.ci_upper).toFixed(0)}]</td></tr>`
          )
          .join("")
      : `<tr><td colspan="4">离线快照：${LAYERS.offline_snapshot?.peak_flow ?? "—"} m³/s</td></tr>`;

    const html = `
      <div style="min-width:305px;font-size:12px;">
        <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
          <strong style="font-size:14px;">龙溪河 (F4B00000000L)</strong>
          <span style="opacity:0.75;">3447.58 km²</span>
        </div>
        <table class="data-table" style="margin-bottom:10px;font-size:12px;">
          <thead><tr><th>ID</th><th>情景</th><th>洪峰</th><th>±10% CI</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
        <button id="popupDetailBtn" class="btn-primary" type="button" style="width:100%;min-height:36px;font-size:13px;">查看详情与 72h 过程线</button>
      </div>
    `;

    L.popup({ maxWidth: 360 }).setLatLng(latlng).setContent(html).openOn(twinMap);
    setTimeout(() => {
      const b = document.getElementById("popupDetailBtn");
      if (b) {
        b.addEventListener("click", () => {
          twinMap.closePopup();
          openDetailModal(state.runs[0] || LAYERS.offline_snapshot);
        });
      }
    }, 40);
  }

  async function handleCompute() {
    const btn = document.getElementById("btnTriggerCalc");
    const errEl = document.getElementById("formError");
    errEl.classList.remove("is-visible");

    const scenario = document.getElementById("scenarioSelect").value;
    const cnRaw = document.getElementById("inputCn").value.trim();
    const kRaw = document.getElementById("inputLagK").value.trim();
    const payload = { river_id: RIVER_ID, scenario_name: scenario };
    if (cnRaw !== "") payload.cn = Number(cnRaw);
    if (kRaw !== "") payload.lag_k_hours = Number(kRaw);

    btn.disabled = true;
    btn.querySelector("span").textContent = "正在计算产汇流与 ±10% 扰动...";
    try {
      const res = await apiFetch("/api/peakflow", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setStatus(true, "服务在线");
      renderForecast(res);
      showToast(`计算完成：Run #${res.run_id} 洪峰 ${res.peak_flow} m³/s，已写入 SQLite`);
      const hist = await apiFetch(`/api/rivers/${RIVER_ID}/history?limit=15`);
      state.runs = hist.forecast_runs || [];
      renderRecords();
    } catch (err) {
      if (err.status === 400 || err.status === 404) {
        errEl.textContent = `参数校验失败 (${err.status})：${err.message}`;
        errEl.classList.add("is-visible");
        showToast(errEl.textContent, true);
      } else {
        setStatus(false, "服务离线");
        showToast("后端服务不可达，请先启动 uvicorn api.app:app --port 8088", true);
      }
    } finally {
      btn.disabled = false;
      btn.querySelector("span").textContent = "触发洪峰孪生计算";
    }
  }

  // -------------------------------------------------------------------------
  // 7. 暗/亮双主题同步切换（Vantage Dark <-> UI/UX Pro Max Light）
  // -------------------------------------------------------------------------
  function toggleTheme() {
    state.theme = state.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = state.theme === "light" ? "light" : "";
    document.getElementById("themeLabel").textContent = state.theme === "light" ? "暗夜观测" : "浅色制图";

    if (twinMap) {
      if (state.theme === "light") {
        if (twinMap.hasLayer(twinDarkTile)) twinMap.removeLayer(twinDarkTile);
        twinLightTile.addTo(twinMap);
        if (flightMap && flightMap.hasLayer(flightDarkTile)) flightMap.removeLayer(flightDarkTile);
        if (flightMap) flightLightTile.addTo(flightMap);
      } else {
        if (twinMap.hasLayer(twinLightTile)) twinMap.removeLayer(twinLightTile);
        twinDarkTile.addTo(twinMap);
        if (flightMap && flightMap.hasLayer(flightLightTile)) flightMap.removeLayer(flightLightTile);
        if (flightMap) flightDarkTile.addTo(flightMap);
      }
    }
    if (state.hydrograph.length) {
      renderHydroSvg("mainChart", state.hydrograph, Math.max(...state.hydrograph.map((d) => d.flow_m3s)));
    }
  }

  // -------------------------------------------------------------------------
  // 启动
  // -------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    initTerrainPointCloud();
    initFlightMap();
    initTwinMap();
    loadAllData();
    if (new URLSearchParams(window.location.search).get("view") === "workbench") {
      document.getElementById("workbench")?.scrollIntoView({ behavior: "instant" });
      setTimeout(() => twinMap && twinMap.invalidateSize(), 200);
    }

    document.getElementById("btnThemeToggle").addEventListener("click", toggleTheme);
    document.getElementById("btnRetryApi").addEventListener("click", loadAllData);
    document.getElementById("btnTriggerCalc").addEventListener("click", handleCompute);
    document.getElementById("btnPlayTimeline").addEventListener("click", togglePlay);
    document.getElementById("btnQuickStormPlay").addEventListener("click", async () => {
      document.getElementById("scenarioSelect").value = "design_storm_100mm";
      document.getElementById("inputCn").value = "";
      document.getElementById("inputLagK").value = "";
      await handleCompute();
      if (!state.playTimer) togglePlay();
    });
    document.getElementById("timelineSlider").addEventListener("input", (e) => {
      stopPlay();
      applyStep(Number(e.target.value));
    });
    document.getElementById("btnFitBasin").addEventListener("click", () => {
      if (twinMap && twinWatershed) twinMap.fitBounds(twinWatershed.getBounds(), { padding: [26, 26] });
    });

    document.getElementById("tabRuns").addEventListener("click", () => {
      state.activeTab = "runs";
      document.getElementById("tabRuns").classList.add("is-active");
      document.getElementById("tabObs").classList.remove("is-active");
      renderRecords();
    });
    document.getElementById("tabObs").addEventListener("click", () => {
      state.activeTab = "obs";
      document.getElementById("tabObs").classList.add("is-active");
      document.getElementById("tabRuns").classList.remove("is-active");
      renderRecords();
    });

    document.getElementById("modalCloseBtn").addEventListener("click", () => {
      document.getElementById("detailModal").classList.remove("is-open");
    });
    document.getElementById("detailModal").addEventListener("click", (e) => {
      if (e.target.id === "detailModal") e.currentTarget.classList.remove("is-open");
    });

    setInterval(async () => {
      try {
        await apiFetch("/api/health");
        if (!state.online) setStatus(true, "服务在线");
      } catch (_e) {
        if (state.online) setStatus(false, "服务离线");
      }
    }, 15000);
  });
})();
