# 龙溪河洪峰流量数字孪生系统 · API 接口文档（阶段三）

- **启动命令**：`uvicorn api.app:app --host 127.0.0.1 --port 8088 --reload`
- **交互文档**：<http://127.0.0.1:8088/docs>

| 方法与路径 | 说明 | 状态码 |
| :--- | :--- | :---: |
| `GET /api/health` | 服务健康检查与数据库状态 | `200` / `500` |
| `GET /api/rivers` | 返回龙溪河参数、5 测站及最新洪峰预报 | `200` / `500` |
| `GET /api/rivers/{river_id}/history` | 返回历史孪生计算与重庆水文实测记录 | `200` / `400` / `404` |
| `POST /api/peakflow` | 触发产汇流模型实时计算并写入 `forecast_runs` | `200` / `400` / `404` / `500` |

## `curl` 验证命令示例

```powershell
# 1. 查询河流列表 (200)
curl.exe -s http://127.0.0.1:8088/api/rivers

# 2. 查询历史记录 (200)
curl.exe -s http://127.0.0.1:8088/api/rivers/F4B00000000L/history

# 3. 触发 100mm 暴雨计算 (200)
curl.exe -X POST http://127.0.0.1:8088/api/peakflow -H "Content-Type: application/json" -d "{\"river_id\":\"F4B00000000L\",\"scenario_name\":\"design_storm_100mm\"}"

# 4. 非法参数 CN=150 (400)
curl.exe -i -X POST http://127.0.0.1:8088/api/peakflow -H "Content-Type: application/json" -d "{\"river_id\":\"F4B00000000L\",\"cn\":150}"

# 5. 不存在河流 (404)
curl.exe -i http://127.0.0.1:8088/api/rivers/UNKNOWN/history
```
