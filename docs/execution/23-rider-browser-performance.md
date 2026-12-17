# 23 · 外卖骑手（3D 广州骑行）专项性能优化执行单

- 日期：2026-12-17
- 承接：`docs/execution/20-taxi-browser-performance.md`、`docs/execution/22-driving-characters-and-detail.md`

---

## 一、目标与范围

解决送外卖（`client/delivery/RiderWorkspace.vue` + `client/drive3d/scene3d.ts` `scooter` 模式）在电脑浏览器中出现的明显掉帧与卡顿问题。目标：在 1920×1080 硬件加速浏览器下，送外卖静止与按 `W` 连续骑行（含上线接单/有导航折线）平均 FPS 达到 ≥ 45 FPS、P95 帧间隔尽量控制在 ~33.3ms 档、`>50ms` 长帧显著归零。

仅改动：
- `client/drive3d/scene3d.ts`（将桥梁与全城 14 处路口的 `addStaticDetails` 静态几何合批开放给 `scooter` 模式共用，避免外卖比网约车多出数百至上千个零碎 Mesh Draw Call）；
- `client/delivery/RiderWorkspace.vue`（消除每帧重跑全城 Dijkstra 寻路、增加小地图 Canvas 2D 节流与视野裁剪、将骑行高频坐标改为非响应式局部变量、打开手机/全图/暂停时冻结 3D `rAF` 渲染循环）。

不修改服务端结算逻辑、存档结构、物理碰撞规则或美术模型资产。

---

## 二、问题定位与实施步骤

1. **采集优化前基线**：在当前运行中的本机 Vite 服务（先备份 `.data/week.sqlite`，测完无痕还原）打开外卖模式并上线接单，采样静止 2.5s + 按 `W` 连续骑行 3.5s（第三人称 & 第一人称）的 FPS、平均/P95/最大帧间隔及 `>50ms` 长帧数。
2. **修复 GPU Draw Call 瓶颈（`scene3d.ts`）**：
   - `addStaticDetails()` 移除 `if (this.vehicleKind !== 'car')` 早退，让 `scooter` 模式与 `car` 模式同样合并桥梁护栏/立柱/灯杆/桥墩与全部路口标线/斑马线/导流箭头；
   - `buildChunkedTrafficLights()` 统一 `arrowGeo.clone()` 并在结束后释放母本 `arrowGeo.dispose()`，防止 `applyMatrix4` 污染共享几何体。
3. **修复 CPU 每帧寻路与高频渲染瓶颈（`RiderWorkspace.vue`）**：
   - 取消依赖每帧 `riderX/riderZ` 的 `navRoute = computed(...)`，改为带空间移动阈值（≥ 8m 或目标 POI 变化时重算）的缓存路径 `cachedRoute`，彻底消除 60Hz 全城 Dijkstra 计算；
   - 高频坐标与速度（`poseX / poseZ / poseYaw / poseSpeed`）放在普通闭包变量里，`riderX/riderZ` 仅在打开虚拟手机、重置、tick 同步或到达状态变化时同步；顶部 `speedKmh / currentZone / currentRoad / currentDistrict / isStopped / arrivedAtFocus / navDistanceM` 仅在显示值真正变化时写入 Vue `ref`，大幅降低每帧 Vue 模板重渲染；
   - 左下角 2D 雷达 Canvas 增加 ~25Hz 节流重绘与视野外街区/道路裁剪，全城总览图仅在打开或移动明显时绘制；
   - 当暂停弹窗/窗口失焦/打开虚拟手机/打开全城大地图时，暂停 3D `scene3d.render()` 与小地图重绘，避免弹窗背后空烧 GPU。
4. **优化后同条件复测与无痕还原**：使用相同起点、相同订单与采样时长复测第三人称 & 第一人称静止与骑行帧率，对比基线数据，检查控制台零报错，并还原 `.data/week.sqlite`。

---

## 三、潜在风险与回退

- 巡航模式（`autoCruise`）需要实时获取当前路径下一点：在 `stepAutoCruise` 中按当前航点推进，抵达航点或偏离时立即刷新缓存路径，确保自动巡航流畅不抖动；
- 停靠到达判断（`arrivedAtFocus`）与交警执勤路口检测（`checkEnforcementIntersections`）改为直接读取实时 `poseX / poseZ / poseSpeed`，保证判定精度零延迟。
- 失败时直接回退 `scene3d.ts` 与 `RiderWorkspace.vue` 本次改动即可，不涉及数据库变更。
