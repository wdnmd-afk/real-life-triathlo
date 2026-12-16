# 本地 3D 美术资源测试查看器（`asset-viewer.html`）执行单

2026-12-16 · 对齐 `docs/execution/06-ai-semi-realistic-assets.md` 与 `docs/execution/08-scooter-02.md`，为本项目提供一个面向电脑浏览器的独立 3D 美术资源检视页面，用于实时查看 `.data/art/` 产出的草稿 GLB（如 `gz-scooter-02` 各版本）、后续入库 `client/public/models/` 的正式模型，以及任意拖入的本地 `.glb` / `.gltf` 文件。

## 目标

1. **零侵入独立查看页**：新增 `client/asset-viewer.html` + `client/assetViewer.ts`，通过本机 Vite 开发服务（`http://127.0.0.1:5173/asset-viewer.html`）直接访问，不改动游戏主界面、玩法、存档与碰撞逻辑。
2. **自动发现本地美术产物 + 支持拖放任意 GLB**：通过只读开发接口 `/api/art` 自动扫描 `.data/art/<资产>/<版本>/` 与 `client/public/models/<资产>/<版本>/`，一键切换版本对比并展示同版本 Blender 渲染图（`front.png` / `side.png` / `rear-open.png`）；同时支持直接拖放或选择任意本机 `.glb` / `.gltf` 文件查看。
3. **贴合游戏验收标准的三维体检能力**：
   - 复刻 `client/drive3d/scene3d.ts` 的早班 / 午班 / 晚班三时段半写实光照 + 棚拍中性光对比；
   - 自动识别并驱动可动枢轴（`Steering` 转向、`Lid` 开盖、`Stand` 中撑收放、`FrontWheel` / `RearWheel` 滚轮），验证转向不带灯、开盖不穿模、卡钳不跟转；
   - 实时计算并展示 GLB 实际尺寸（米）、最低点 Y（接地检查）、网格数、三角面、材质清单、节点层级显隐控制与挂点/枢轴 3D 浮标。

## 范围

- 新增：`server/artApi.ts`（仅本地开发服务挂载的只读 `/api/art` 中间件，严格限定在 `.data/art` 与 `client/public/models` 内，绝不暴露 `.data/week.sqlite`）
- 修改：`vite.config.ts`（注册 `/api/art` 中间件）
- 新增：`client/asset-viewer.html`（独立 3D 美术资源检视页面）
- 新增：`client/assetViewer.ts`（Three.js + OrbitControls + GLTFLoader + RoomEnvironment 查看器逻辑与完整资源释放）

不在本轮范围内：不修改游戏运行时渲染与存档接口，不将 `gz-scooter-02` 入库 `client/public/models/`，不引入新 npm 依赖。

## 操作步骤

1. 实现 `server/artApi.ts`：
   - `GET /api/art`：扫描 `.data/art` 与 `client/public/models` 下的 `<资产>/<版本>` 目录，按版本号倒序返回 `.glb`/`.gltf`、预览 `.png`/`.jpg`/`.webp` 与 `asset.json`。
   - `GET /api/art/file/<source>/<assetId>/<version>/<fileName>`：严格校验段名与扩展名白名单，校验解析路径位于根目录内后返回静态文件。
2. 在 `vite.config.ts` 的 `configureServer` 中挂载 `/api/art`。
3. 编写 `client/asset-viewer.html` 与 `client/assetViewer.ts`：
   - 建立左（资产与节点树）、中（WebGL 2 全高视口 + 机位快捷条 + 拖放区）、右（体检参数、三时段光照、活动枢轴联调、检视辅助、Blender 渲染对比）三栏工作台；
   - 每次切换模型前完整遍历并 `dispose()` 上一模型的几何体、材质与纹理，同时释放 `URL.createObjectURL` 临时地址。

## 实施建议与潜在风险

- **路径安全**：`/api/art/file/...` 必须拒绝 `..`、斜杠、空段以及白名单之外的扩展名（如 `.sqlite`、`.blend`、`.py`），并用 `resolve` 前缀比对防止目录穿越。
- **坐标系与旋转方向**：Blender 导出 `export_yup=True` 后，Three.js 中 `+Z` 为车头、`+Y` 向上、`+X` 为骑手左侧；因此 `Steering` 绕 `Y` 轴转动，`FrontWheel`/`RearWheel` 绕 `+X` 向前滚，`Lid` 绕 `-X` 向后开启，`Stand` 绕 `+X` 向后收起。
- **仅限本地开发服务访问**：由于浏览器 `file://` 协议受 ES Module 与 CORS 限制，本页面需通过 `npm run dev` 启动后访问 `http://127.0.0.1:5173/asset-viewer.html`。

## 验证方式

1. 审阅 `server/artApi.ts` 的路径边界校验、HTTP 状态码与响应类型，核对 `vite.config.ts` 中间件挂载顺序。
2. 审阅 `client/asset-viewer.html` 与 `client/assetViewer.ts` 的字段契约、Three.js 导入路径、枢轴旋转方向和 GPU 资源释放链路。
3. 未经用户明确要求，不执行 `tsc`、`lint`、`build` 或浏览器自动化；在最终汇报中如实告知并给出本机访问地址。
