# kilnfire · 陶瓷窑炉烧成台账

## 所属领域 / 子方向

- **所属领域**：其它垂类
- **子方向**：工艺窑业 · 陶瓷窑炉烧成与出窑检选（非电力现货、非种业田间、非矿石化验、非跨链桥）

## 产品一句话

窑车编组装窑 → 烧成窑次起停与测温曲线采集 → **曲线封存 → 峰温轴闭合** → 出窑检选分级 → 釉料批次追溯 → 成品货位入仓。  
关键不变量：曲线封存后禁改测温点；出窑检选必须对齐已封存窑次；**峰温轴未闭合前不得落正式优级章**；外置测温仪/窑内湿度为空桩，未接通不得用缓存顶替。

## 技术栈

- FastAPI + SQLite + Vue 3（CDN）全中文 UI
- 单服务 Docker：`docker compose up -d --build`
- 开发回路：`uvicorn app:app --reload --port 12640` + `pytest`

## 一键起

```bash
docker compose up -d --build
# 浏览器 http://localhost:12640
# 默认账密 chief / kiln-demo（显示名：窑长）
```

## 模块

后端：`kiln_svc` / `firing_svc` / `curve_svc` / `glaze_svc` / `inspect_svc` / `cart_svc` / `warehouse_svc` / `locks_svc` / `audit_svc` / `stubs_thermo` / `stubs_humidity`  
前端页：窑次看板、测温曲线、出窑检选、釉料批次、窑车装窑、货位仓、空桩桥、操作审计、争用锁位

## 峰温闭合闸（kilnfire-01）

- 甲写法（唯一写路径）：峰温闭合校验与正式检选落表在同一数据库事务提交，失败时正式检选区零新增行。
- 峰温闭合戳由 `POST /api/curves/{id}/peak-close` 在 `curve-seal` 锁下盖戳；未闭合时正式检选返回 409「峰温未闭合，禁止落优级章」。
- 出窑检选页的「可落级」只看峰温闭合戳，不以 `aligned_seal` 角标顶替。
- 占位键「峰温检选互斥」原子占位；落败方只记争用痕，正式检选位禁写第二笔。
- 并发脚本：`python scripts/race_kf_f01_peak.py --base http://127.0.0.1:12640`

## 种子

`fixtures/seed.json` 冷启动导入；含窑炉、窑车、釉料、未封/已封窑次样例。
