/* SAGA 矢量图层独立于网络底图，所有时刻共用一套 Leaflet 对象。 */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const point = ([lng, lat]) => [lat, lng];
  function create(onSeek) {
    const L = window.L, data = window.LONGXI_LAYERS;
    if (!L || !data) { $('source').textContent = '地图资源未加载'; return null; }
    const map = L.map('map', {zoomControl: false, attributionControl: false, zoomSnap: .25, minZoom: 6, maxZoom: 18});
    const basin = L.geoJSON(data.watershed, {interactive: false, style: {
      weight: 1.6, color: '#20bcae', dashArray: '6 4', fillColor: '#159dd6', fillOpacity: .1
    }});
    const padding = () => ({paddingTopLeft: [10, 50], paddingBottomRight: [10, map.getSize().x < 640 ? 120 : 58]});
    map.fitBounds(basin.getBounds(), padding());
    let tiles;
    function setBase(key) {
      $('map').dataset.base = $('base').value = key;
      if (tiles) tiles.remove();
      const sat = key === 'sat';
      const url = sat ? 'https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}'
        : 'https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}';
      const layer = L.tileLayer(url, {subdomains: '1234', maxZoom: 18, updateWhenIdle: true});
      tiles = layer;
      const info = 'SAGA · 龙溪河流域';
      $('source').textContent = info;
      let loaded = false;
      layer.on('tileload', () => {
        if (tiles !== layer || loaded) return;
        loaded = true;
        $('source').textContent = info + (sat ? ' · 高德卫星影像' : ' · 高德地图');
      }).on('tileerror', () => {
        if (tiles === layer && !loaded) $('source').textContent = info + ' · 离线矢量';
      }).addTo(map);
    }
    setBase(document.documentElement.dataset.theme);
    $('base').onchange = e => setBase(e.target.value);
    const tributaries = L.geoJSON(data.tributaries, {renderer: L.canvas(), interactive: false,
      style: {color: '#219ddb', weight: .95, opacity: .63}});
    // SAGA 主干流按上游至入江口顺序分段，沿真实累积里程插值。
    const path = data.mainstem.features.flatMap(f => f.geometry.coordinates.flat()).map(p => L.latLng(point(p)));
    const distance = [0];
    for (let i = 1; i < path.length; i++) distance.push(distance[i - 1] + path[i - 1].distanceTo(path[i]));
    const length = distance[distance.length - 1];
    function position(t) {
      if (t <= 0) return path[0];
      if (t >= 1) return path[path.length - 1];
      const d = t * length, i = distance.findIndex(v => v >= d);
      const a = path[i - 1], b = path[i], w = (d - distance[i - 1]) / (distance[i] - distance[i - 1]);
      return L.latLng(a.lat + (b.lat - a.lat) * w, a.lng + (b.lng - a.lng) * w);
    }
    const halo = L.polyline(path, {opacity: .24, interactive: false});
    const channel = L.polyline(path);
    const stream = L.polyline(path, {className: 'stream', color: '#fff', weight: 1.5, opacity: .8,
      dashArray: '4 10', interactive: false});
    const river = L.layerGroup([halo, channel, stream]);
    const clouds = L.layerGroup();
    const cells = Array.from({length: 9}, () => L.circle(path[0], {radius: 5000, stroke: false,
      interactive: false, fillColor: '#248af4'}).addTo(clouds));
    const wave = L.marker(path[0], {icon: L.divIcon({className: 'front', iconSize: [15, 15]}),
      title: '洪水波锋面 · 演进示意', zIndexOffset: 600});
    let current, hours = 72, observations = [], popupId;
    const sites = L.layerGroup(), locations = {};
    function popupContent(id) {
      const p = locations[id].props;
      const obs = observations.find(r => r.station_id === id);
      const level = obs?.water_level_m ?? p.water_level_m;
      const flow = obs ? obs.flow_m3s : p.flow_m3s;
      const box = document.createElement('div');
      const heading = document.createElement('b');
      heading.textContent = p.station_name + ' · ' + p.district;
      box.append(heading);
      const details = [];
      if (level != null) details.push(`实测水位 ${level} m`, `观测 ${obs?.obs_time || p.latest_time}`);
      if (flow != null) details.push(`实测流量 ${flow} m³/s`);
      if (p.warning_level_m != null) details.push(`警戒水位 ${p.warning_level_m} m`);
      if (id === 'reservoir') details.push('库容 10.27 亿 m³ · 调蓄节点');
      if (current) details.push(`流域模拟 ${current.flow_m3s} m³/s`, `面雨量 ${current.rain_mm} mm/h`);
      for (const text of details) box.append(document.createElement('br'), text);
      return box;
    }
    const popup = L.popup({offset: [0, -6], autoPan: false});
    function open(id) {
      popupId = id;
      popup.setLatLng(locations[id].latlng).setContent(popupContent(id)).openOn(map);
    }
    function addSite(props, latlng) {
      const id = props.station_id;
      locations[id] = {props, latlng};
      const marker = L.marker(latlng, {title: props.station_name,
        icon: L.divIcon({className: 'site', iconSize: [11, 11]})}).addTo(sites);
      const left = ['CQ_LX_PSRH', 'CQ_LX_DD'].includes(id);
      const label = document.createElement('span');
      label.textContent = props.station_name;
      const name = L.marker(latlng, {keyboard: false, icon: L.divIcon({className: 'station-label',
        html: label, iconSize: null, iconAnchor: [left ? props.station_name.length * 12 + 28 : -10,
          id === 'CQ_LX_PSXQ' ? 22 : id === 'CQ_LX_PSRH' ? 3 : 12]})}).addTo(sites);
      for (const m of [marker, name]) m.on('click', () => locate(id));
    }
    data.stations.features.forEach(f => addSite(f.properties, point(f.geometry.coordinates)));
    addSite({station_name: '狮子滩水库', district: '长寿区', station_id: 'reservoir'}, [29.935948, 107.280661]);
    function locate(id) {
      if (id && !locations[id]) return;
      map.stop().closePopup();
      for (const b of $('flight').children) b.setAttribute('aria-pressed', b.dataset.site === id);
      if (!id) {
        map.flyToBounds(basin.getBounds(), {...padding(), duration: 1});
        return;
      }
      if (!map.hasLayer(sites)) {
        sites.addTo(map);
        $('toggles').querySelector('[value="sites"]').checked = true;
      }
      map.flyTo(locations[id].latlng, id === 'reservoir' ? 11 : 12, {duration: 1});
      open(id);
    }
    for (const [id, label] of [['', '全流域总览'], ['CQ_LX_HL','和林(上游)'], ['CQ_LX_PSRH','普顺仁合(中游)'],
      ['reservoir','狮子滩水库'], ['CQ_LX_DD','但渡(下游)'], ['LX_OUTLET','入江口']]) {
      const b = document.createElement('button');
      b.textContent = label;
      b.dataset.site = id;
      b.setAttribute('aria-pressed', !id);
      b.onclick = () => locate(id);
      $('flight').append(b);
    }
    channel.on('click', e => {
      let nearest = 0, best = Infinity;
      path.forEach((p, i) => {
        const d = p.distanceTo(e.latlng);
        if (d < best) {best = d; nearest = i;}
      });
      onSeek(Math.round(distance[nearest] / length * (hours - 1)));
      L.popup().setLatLng(path[nearest]).setContent(`距源头约 ${(distance[nearest] / 1000).toFixed(1)} km<br>流域模拟 ${current.flow_m3s} m³/s`).openOn(map);
    });
    const overlays = {basin: [basin,'流域边界'], rain: [clouds,'降雨云层'], tributaries: [tributaries,'支流水系'],
      river: [river,'主干流'], sites: [sites,'水文站与水库'], wave: [wave,'洪水波锋面']};
    for (const [key, [layer, name]] of Object.entries(overlays)) {
      const label = document.createElement('label'), box = document.createElement('input');
      box.type = 'checkbox'; box.checked = true; box.value = key;
      label.append(box, name); $('toggles').append(label);
      layer.addTo(map);
      box.onchange = () => {
        if (box.checked) layer.addTo(map); else layer.remove();
        if (layer === basin) basin.bringToBack();
        if (layer === sites && !box.checked) map.closePopup();
      };
    }
    $('layers').onclick = () => {
      $('layersBox').hidden = !$('layersBox').hidden;
      $('layers').setAttribute('aria-expanded', !$('layersBox').hidden);
    };
    $('plus').onclick = () => map.zoomIn();
    $('minus').onclick = () => map.zoomOut();
    $('home').onclick = () => locate('');
    function update(row, step, count, playing) {
      current = row; hours = count;
      $('map').classList.toggle('paused', !playing);
      const q = row.flow_m3s, rain = Math.min(1, Math.sqrt(row.rain_mm / 25));
      const token = q < 500 ? '--low' : q <= 2000 ? '--mid' : '--red';
      const color = getComputedStyle($('map')).getPropertyValue(token).trim();
      const weight = 3 + Math.min(5, q / 580);
      halo.setStyle({color, weight: weight + 8});
      channel.setStyle({color, weight});
      basin.setStyle({fillOpacity: .08 + rain * .33});
      cells.forEach((cell, i) => {
        const t = (i * .117 + step * .013) % 1, center = position(t);
        cell.setLatLng([center.lat, center.lng + .054 * Math.sin(i + step * .35)])
          .setRadius(4500 + rain * 10400).setStyle({fillOpacity: rain * (.2 + .09 * Math.cos(i + step))});
      });
      wave.setLatLng(position(step / Math.max(1, hours - 1)));
      if (popup.isOpen()) popup.setContent(popupContent(popupId));
    }
    let lastSize = map.getSize();
    function invalidateSize() {
      if (!$('map').clientWidth) return;
      map.invalidateSize({animate: false});
      const size = map.getSize();
      if (!size.equals(lastSize) && $('flight').firstElementChild.getAttribute('aria-pressed') === 'true') {
        map.fitBounds(basin.getBounds(), {...padding(), animate: false});
      }
      lastSize = size;
    }
    return {update, locate, setBase, invalidateSize,
      setObservations: rows => { observations = rows; }};
  }
  window.LongxiMap = {create};
})();
