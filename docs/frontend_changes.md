# 龙溪河数字孪生前端二次开发与多 Skill 设计说明（阶段四 · 任务 4.2 & 4.3）

本前端在标准 Leaflet 矢量图层导出骨架（`web/js/longxi_layers.js`）之上，综合应用了 4 个开源设计/可视化 Skill 完成全面定制：

| Skill | 仓库来源 | 在本项目中的实际落地 |
| :--- | :--- | :--- |
| **Hallmark** | `Nutlope/hallmark` | 采用专属数字孪生观测台主题 **`Vantage`**（深蓝黑底色、11px 精密测绘角标细线框 `.ticks`、`Geologica` 锐角标题与等宽数字排版、三维龙溪河地形点云扫掠舞台），全面消除 AI 模板感（零紫蓝渐变、零套娃卡片、零 Emoji 图标） |
| **UI/UX Pro Max** | `nextlevelbuilder/ui-ux-pro-max-skill` | 运行 `--design-system` 生成深水青 `#0F766E` 浅色水文制图主题令牌并支持一键日/夜双主题切换；严格遵守对比度 ≥4.5:1、`:focus-visible` 焦点环、表内联报错与响应式断点规范 |
| **Archify** | `tt-a1i/archify` | 通过官方 `finalize architecture --quality showcase` 生成通过全套质量与浏览器门禁的可交互四层系统架构图 `web/architecture.html`，可直接在顶部导航打开缩放与查看各模块说明 |
| **Scroll World** | `oso95/scroll-world` | 借鉴其滚动驱动飞行运镜编排理念（规避其原生付费视频渲染开销），改为零成本、真实的 **4 航段 Leaflet 河道飞行巡航**（和林上游 → 普顺中游 → 狮子滩/但渡 → 全流域总览） |

## 核心代码修改位置说明

1. **`web/js/longxi_layers.js`**：由 `scripts/step5_export_qgis_temporal.py` 从用户 SAGA 流域边界/主干流/支流及 SQLite 测站表导出，兼容 `qgis2web` 本地加载模式与离线快照兜底。
2. **`web/css/tokens.css` & `web/css/app.css`**：全部颜色与字体通过 `:root` 与 `[data-theme="light"]` 语义变量声明，包含三档强制洪峰分级色（`<500` 浅蓝、`500–2000` 深蓝、`>2000` 红色）。
3. **`web/js/app.js`**：
   - `loadAllData()`：页面加载自动请求 `GET /api/health` 与 `GET /api/rivers`，刷新状态徽标与大字号洪峰及置信区间；
   - `handleRiverClick()`：点击地图龙溪河主干流调用 `GET /api/rivers/F4B00000000L/history`，弹出历史列表与「查看详情」按钮；
   - `handleCompute()`：点击「触发洪峰孪生计算」调用 `POST /api/peakflow`，实时更新河道分级颜色、过程线与数据库记录，并就地显示 `400` 校验错误；
   - `setStatus()`：后端服务不可达时自动切换离线徽标与非阻塞提示条，保持地图与快照完整可浏览，杜绝白屏。
