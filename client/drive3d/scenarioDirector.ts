/**
 * 广州 3D 网约车真实物理场景导演（零凭空近距闪现 + 100% 吸附合法机动车道中心）：
 * 1) rear_ender：在玩家正后方 42m 合法同车道中心生成分心车高速追近（加速/打灯变道可真躲过，撞上车尾才进追尾定责）
 * 2) cut_offer：在玩家侧后方 24m 合法旁车道盲区生成黑车加速超车，并行至车头前方后不打灯强行切入玩家车道
 * 3) traffic_jam：在玩家前方 125~155m 远处合法同车道生成 3 辆龟速车龙（远望减速，自主跟车或打灯变道绕行）
 * 4) scam_ped：在玩家前方 68m 远处人行道边生成可疑行人，待玩家驶近至 32m 时再突然冲出车道假摔
 */
import { BODY_DIMENSIONS, obbAxes } from './collision3d'
import type { DriveEngine3D } from './physics3d'
import type { DynamicEntity } from './traffic3d'
import { INTERSECTIONS, roadHeightAt, roadInfoAt, roadPitchAt } from './world'

export type RealScenarioKind = 'rear_ender' | 'cut_offer' | 'traffic_jam' | 'scam_ped'

export interface DirectorOutcome {
  type: 'warning' | 'cut_off_dodged' | 'rear_end_dodged' | 'scam_stopped' | 'jam_notice'
  text: string
  roadName: string
}

interface RoadLaneSnap {
  roadName: string
  axis: 'x' | 'z'
  coord: number
  dir: 1 | -1
  /** 严格平行于当前道路顺行方向的弧度（0 / PI / ±PI/2） */
  roadYaw: number
  /** 当前玩家所在或最接近的合法机动车道中心偏移（带符号） */
  playerLaneOffset: number
  /** 旁边的合法同向相邻车道中心偏移（用于恶意别车从盲区超车切入） */
  adjacentLaneOffset: number
  /** 人行道外缘偏移（带符号，位于机非分隔线外侧） */
  curbSidewalkOffset: number
  /** 沿道路当前坐标 */
  alongPos: number
  minPos: number
  maxPos: number
}

interface ActiveScenario {
  kind: RealScenarioKind
  entityIds: string[]
  startedAt: number
  maxDuration: number
  collided: boolean
  resolved: boolean
  snap: RoadLaneSnap
  /** cut_offer 切入状态 */
  cutTriggered?: boolean
  /** scam_ped 是否已开始冲入车道 */
  scamDashStarted?: boolean
  scamDashElapsed?: number
}

let dirSeq = 1

/** 将任意坐标严格对齐到 A/B 级道路的标准机动车道中心线与道路朝向，绝不骑线或压入建筑 */
function snapToRoadLane(x: number, z: number, yaw: number): RoadLaneSnap | null {
  const road = roadInfoAt(x, z)
  if (!road || !road.allowCar || (road.grade !== 'A' && road.grade !== 'B')) return null

  const motorHalf = road.width / 2 - (road.hasBikeLane ? road.bikeLaneWidth : 0)
  const subLanes = road.grade === 'A' ? 3 : 2
  const laneW = motorHalf / subLanes
  const laneCenters = subLanes === 3
    ? [laneW * 0.5, laneW * 1.5, laneW * 2.5]
    : [laneW * 0.5, laneW * 1.5]

  const { fx, fz } = obbAxes(yaw)
  let dir: 1 | -1
  let roadYaw: number
  let sideSign: 1 | -1
  let curOffset: number
  let alongPos: number

  if (road.axis === 'x') {
    dir = fx >= 0 ? 1 : -1
    roadYaw = dir === 1 ? Math.PI / 2 : -Math.PI / 2
    // 中国靠右行驶：向东(+X)在路南(+Z)，向西(-X)在路北(-Z)
    sideSign = dir === 1 ? 1 : -1
    curOffset = z - road.coord
    alongPos = x
  } else {
    dir = fz >= 0 ? 1 : -1
    roadYaw = dir === 1 ? 0 : Math.PI
    // 中国靠右行驶：向南(+Z)在路西(-X)，向北(-Z)在路东(+X)
    sideSign = dir === 1 ? -1 : 1
    curOffset = x - road.coord
    alongPos = z
  }

  // 取离玩家最近的同向合法车道中心
  const absOff = Math.abs(curOffset)
  let bestIdx = 0
  let bestDist = Infinity
  for (let i = 0; i < laneCenters.length; i++) {
    const d = Math.abs(laneCenters[i] - absOff)
    if (d < bestDist) {
      bestDist = d
      bestIdx = i
    }
  }
  // 相邻同向车道（用于旁车道超车切入）
  const adjIdx = bestIdx > 0 ? bestIdx - 1 : Math.min(laneCenters.length - 1, bestIdx + 1)

  return {
    roadName: road.name,
    axis: road.axis,
    coord: road.coord,
    dir,
    roadYaw,
    playerLaneOffset: Number((sideSign * laneCenters[bestIdx]).toFixed(2)),
    adjacentLaneOffset: Number((sideSign * laneCenters[adjIdx]).toFixed(2)),
    curbSidewalkOffset: Number((sideSign * (road.width / 2 - 0.6)).toFixed(2)),
    alongPos,
    minPos: road.start + 55,
    maxPos: road.end - 55,
  }
}

function roadPoint(snap: RoadLaneSnap, along: number, offset: number): { x: number; z: number } {
  if (snap.axis === 'x') {
    return { x: along, z: snap.coord + offset }
  }
  return { x: snap.coord + offset, z: along }
}

export class ScenarioDirector {
  private active: ActiveScenario | null = null
  private cooldownUntil = 20
  private syncEntitiesCallback: (entities: DynamicEntity[]) => void
  private bannerText = ''
  private bannerUntil = 0

  constructor(syncEntities: (entities: DynamicEntity[]) => void) {
    this.syncEntitiesCallback = syncEntities
  }

  get activeScenarioKind(): RealScenarioKind | null {
    return this.active?.kind ?? null
  }

  get liveBanner(): string {
    return this.bannerText
  }

  classifyCollisionEntity(entityId?: string): 'rear_ender' | 'cut_offer' | 'scam_ped' | 'jam_car' | null {
    if (!entityId || !this.active) return null
    if (!this.active.entityIds.includes(entityId)) return null
    this.active.collided = true
    this.active.resolved = true
    if (this.active.kind === 'rear_ender') return 'rear_ender'
    if (this.active.kind === 'cut_offer') return 'cut_offer'
    if (this.active.kind === 'scam_ped') return 'scam_ped'
    return 'jam_car'
  }

  haltActiveScenario(engine: DriveEngine3D, elapsed: number) {
    if (!this.active) return
    this.active.collided = true
    this.active.resolved = true
    for (const id of this.active.entityIds) {
      const e = engine.entities.find(item => item.id === id)
      if (e) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        e.hazardLights = true
        e.pauseUntil = elapsed + 10
      }
    }
    this.bannerText = ''
  }

  cleanup(engine: DriveEngine3D) {
    if (!this.active) return
    const ids = new Set(this.active.entityIds)
    const before = engine.entities.length
    engine.entities = engine.entities.filter(e => !ids.has(e.id))
    this.active = null
    this.bannerText = ''
    if (engine.entities.length !== before) {
      this.syncEntitiesCallback(engine.entities)
    }
  }

  spawnScenario(engine: DriveEngine3D, forcedKind?: RealScenarioKind): DirectorOutcome | null {
    if (this.active) this.cleanup(engine)

    const s = engine.state
    const snap = snapToRoadLane(s.x, s.z, s.yaw)
    if (!snap) return null

    const nearInter = INTERSECTIONS.some(inter => Math.hypot(inter.x - s.x, inter.z - s.z) < 28)
    if (nearInter && !forcedKind) return null

    const kmh = engine.speedKmh
    let kind: RealScenarioKind | null = forcedKind ?? null
    if (!kind) {
      if (kmh <= 26) {
        kind = Math.random() < 0.65 ? 'rear_ender' : 'scam_ped'
      } else if (kmh >= 28) {
        const r = Math.random()
        kind = r < 0.45 ? 'cut_offer' : r < 0.78 ? 'traffic_jam' : 'scam_ped'
      }
    }
    if (!kind) return null

    const spawned: DynamicEntity[] = []
    let outcome: DirectorOutcome | null = null

    if (kind === 'rear_ender') {
      const along = snap.alongPos - snap.dir * 42
      if (along < snap.minPos || along > snap.maxPos) return null
      const pt = roadPoint(snap, along, snap.playerLaneOffset)
      const dim = BODY_DIMENSIONS.sedan
      const id = `dir-rear-${dirSeq++}`
      const spd = Math.max(16.5, Math.abs(s.speed) + 12.5)
      spawned.push({
        id,
        category: 'traffic',
        visual: 'sedan',
        label: '分心追尾轿车',
        solid: true,
        color: 0xd93838,
        hazardLights: false,
        scripted: 'rear_ender',
        baseSpeed: spd,
        speed: spd,
        x: pt.x,
        y: roadHeightAt(pt.x, pt.z),
        z: pt.z,
        yaw: snap.roadYaw,
        pitch: roadPitchAt(pt.x, pt.z, snap.roadYaw),
        halfLength: dim.halfLength,
        halfWidth: dim.halfWidth,
        height: dim.height,
        vx: Math.sin(snap.roadYaw) * spd,
        vz: Math.cos(snap.roadYaw) * spd,
        pauseUntil: 0,
        cooldownUntil: 0,
      })
      this.active = {
        kind: 'rear_ender',
        entityIds: [id],
        startedAt: s.elapsed,
        maxDuration: 10,
        collided: false,
        resolved: false,
        snap,
      }
      outcome = {
        type: 'warning',
        text: '⚠️ 后视镜警报：正后方同车道有轿车未减速高速逼近！可按 Q/E 打灯变道或 Shift 加速避险！',
        roadName: snap.roadName,
      }
    } else if (kind === 'cut_offer') {
      // 从玩家侧后方 24m 合法相邻车道盲区加速超车，绝不在车头正前方凭空出现！
      const along = snap.alongPos - snap.dir * 24
      if (along < snap.minPos || along > snap.maxPos) return null
      const pt = roadPoint(snap, along, snap.adjacentLaneOffset)
      const dim = BODY_DIMENSIONS.coupe
      const id = `dir-cut-${dirSeq++}`
      const spd = Math.max(16.0, Math.abs(s.speed) + 7.5)
      spawned.push({
        id,
        category: 'traffic',
        visual: 'coupe',
        label: '恶意别车轿跑',
        solid: true,
        color: 0x1e2636,
        hazardLights: false,
        scripted: 'cut_offer',
        baseSpeed: spd,
        speed: spd,
        x: pt.x,
        y: roadHeightAt(pt.x, pt.z),
        z: pt.z,
        yaw: snap.roadYaw,
        pitch: roadPitchAt(pt.x, pt.z, snap.roadYaw),
        halfLength: dim.halfLength,
        halfWidth: dim.halfWidth,
        height: dim.height,
        vx: Math.sin(snap.roadYaw) * spd,
        vz: Math.cos(snap.roadYaw) * spd,
        pauseUntil: 0,
        cooldownUntil: 0,
      })
      this.active = {
        kind: 'cut_offer',
        entityIds: [id],
        startedAt: s.elapsed,
        maxDuration: 11,
        collided: false,
        resolved: false,
        snap,
        cutTriggered: false,
      }
      outcome = {
        type: 'warning',
        text: '⚠️ 旁车道后方有黑车猛踩油门超车，注意防备强行加塞别车！',
        roadName: snap.roadName,
      }
    } else if (kind === 'traffic_jam') {
      // 在玩家前方 125~155m 远处合法车道中心生成车龙，让玩家远远自然看见并提前减速或打灯变道
      const leadAlong = snap.alongPos + snap.dir * 130
      if (leadAlong < snap.minPos + 30 || leadAlong > snap.maxPos - 30) return null
      const ids: string[] = []
      const colors = [0x46586e, 0xd8dce3, 0x8c3c3c]
      for (let i = 0; i < 3; i++) {
        const visual = i === 1 ? 'suv' : 'sedan'
        const dim = BODY_DIMENSIONS[visual]
        const id = `dir-jam-${dirSeq++}`
        const along = leadAlong + snap.dir * (i * 11.5)
        const pt = roadPoint(snap, along, snap.playerLaneOffset)
        const spd = 3.2
        ids.push(id)
        spawned.push({
          id,
          category: 'traffic',
          visual,
          label: '前方拥堵缓行车流',
          solid: true,
          color: colors[i % colors.length],
          hazardLights: i === 0,
          scripted: 'jam_car',
          baseSpeed: spd,
          speed: spd,
          x: pt.x,
          y: roadHeightAt(pt.x, pt.z),
          z: pt.z,
          yaw: snap.roadYaw,
          pitch: roadPitchAt(pt.x, pt.z, snap.roadYaw),
          halfLength: dim.halfLength,
          halfWidth: dim.halfWidth,
          height: dim.height,
          vx: Math.sin(snap.roadYaw) * spd,
          vz: Math.cos(snap.roadYaw) * spd,
          pauseUntil: 0,
          cooldownUntil: 0,
        })
      }
      this.active = {
        kind: 'traffic_jam',
        entityIds: ids,
        startedAt: s.elapsed,
        maxDuration: 22,
        collided: false,
        resolved: false,
        snap,
      }
      outcome = {
        type: 'jam_notice',
        text: `前方 ${snap.roadName} 车流缓行拥堵，可开启双闪警示或按 Q/E 打转向灯安全变道！`,
        roadName: snap.roadName,
      }
    } else if (kind === 'scam_ped') {
      // 在前方 68m 远处人行道外缘提前生成，等玩家开近至 32m 时再突然冲出车道（绝不凭空贴脸出现）
      const along = snap.alongPos + snap.dir * 68
      if (along < snap.minPos || along > snap.maxPos) return null
      const pt = roadPoint(snap, along, snap.curbSidewalkOffset)
      const dim = BODY_DIMENSIONS.pedestrian
      const id = `dir-scam-${dirSeq++}`
      spawned.push({
        id,
        category: 'pedestrian',
        visual: 'pedestrian',
        label: '路边可疑行人',
        solid: true,
        color: 0xe05a47,
        scripted: 'scam_ped',
        baseSpeed: 3.1,
        speed: 0,
        walkPhase: 0,
        x: pt.x,
        y: roadHeightAt(pt.x, pt.z),
        z: pt.z,
        yaw: snap.roadYaw + Math.PI / 2,
        pitch: 0,
        halfLength: dim.halfLength,
        halfWidth: dim.halfWidth,
        height: dim.height,
        vx: 0,
        vz: 0,
        pauseUntil: 0,
        cooldownUntil: 0,
      })
      this.active = {
        kind: 'scam_ped',
        entityIds: [id],
        startedAt: s.elapsed,
        maxDuration: 18,
        collided: false,
        resolved: false,
        snap,
        scamDashStarted: false,
        scamDashElapsed: 0,
      }
      outcome = {
        type: 'warning',
        text: '前方路边有一名徘徊的可疑行人，减速通过注意防备碰瓷！',
        roadName: snap.roadName,
      }
    }

    if (spawned.length) {
      engine.entities.push(...spawned)
      this.syncEntitiesCallback(engine.entities)
      this.cooldownUntil = s.elapsed + 30 + Math.random() * 14
      if (outcome) {
        this.bannerText = outcome.text
        this.bannerUntil = s.elapsed + 4.8
      }
    }
    return outcome
  }

  step(engine: DriveEngine3D, dt: number, allowAutoSpawn: boolean): DirectorOutcome | null {
    const s = engine.state
    if (s.elapsed >= this.bannerUntil) this.bannerText = ''

    if (!this.active && allowAutoSpawn && s.elapsed >= this.cooldownUntil) {
      return this.spawnScenario(engine)
    }
    if (!this.active) return null

    const act = this.active
    const snap = act.snap
    const age = s.elapsed - act.startedAt
    const { fx, fz } = obbAxes(s.yaw)

    if (age >= act.maxDuration) {
      this.cleanup(engine)
      return null
    }

    if (act.kind === 'rear_ender') {
      const e = engine.entities.find(item => item.id === act.entityIds[0])
      if (!e) {
        this.cleanup(engine)
        return null
      }
      if (act.collided || s.elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        e.hazardLights = true
        return null
      }
      const efx = Math.sin(snap.roadYaw)
      const efz = Math.cos(snap.roadYaw)
      e.x += efx * e.speed * dt
      e.z += efz * e.speed * dt
      e.y = roadHeightAt(e.x, e.z)
      e.pitch = roadPitchAt(e.x, e.z, snap.roadYaw)
      e.vx = efx * e.speed
      e.vz = efz * e.speed

      const relForward = (e.x - s.x) * fx + (e.z - s.z) * fz
      if (!act.resolved && relForward > 9) {
        act.resolved = true
        this.bannerText = ''
        return {
          type: 'rear_end_dodged',
          text: '漂亮！你及时变道/提速躲过了后方失控来车的追尾！',
          roadName: engine.roadName,
        }
      }
    } else if (act.kind === 'cut_offer') {
      const e = engine.entities.find(item => item.id === act.entityIds[0])
      if (!e) {
        this.cleanup(engine)
        return null
      }
      if (act.collided || s.elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        e.hazardLights = true
        return null
      }
      const efx = Math.sin(snap.roadYaw)
      const efz = Math.cos(snap.roadYaw)
      const relForward = (e.x - s.x) * efx + (e.z - s.z) * efz

      // 阶段 1：沿旁车道中心线加速追超玩家；到达玩家前方 +6m 时触发斜插切线
      if (!act.cutTriggered && relForward >= 6) {
        act.cutTriggered = true
        this.bannerText = '⚠️ 旁车不打灯突然斜插别车！请减速避让！'
        this.bannerUntil = s.elapsed + 3.5
      }

      const curOffset = snap.axis === 'x' ? e.z - snap.coord : e.x - snap.coord
      let nextOffset = curOffset
      let latVel = 0
      if (act.cutTriggered) {
        const diffOff = snap.playerLaneOffset - curOffset
        if (Math.abs(diffOff) > 0.12) {
          const stepOff = Math.sign(diffOff) * Math.min(Math.abs(diffOff), 2.35 * dt)
          nextOffset = curOffset + stepOff
          latVel = stepOff / Math.max(dt, 0.001)
        }
      }
      const fwdSpd = act.cutTriggered
        ? Math.max(9.5, Math.min(16.5, Math.abs(s.speed) * 0.92 + 2.5))
        : Math.max(17.5, Math.abs(s.speed) + 8.5)

      if (snap.axis === 'x') {
        e.x += snap.dir * fwdSpd * dt
        e.z = snap.coord + nextOffset
        e.vx = snap.dir * fwdSpd
        e.vz = latVel
      } else {
        e.z += snap.dir * fwdSpd * dt
        e.x = snap.coord + nextOffset
        e.vz = snap.dir * fwdSpd
        e.vx = latVel
      }
      e.yaw = Math.atan2(e.vx, e.vz)
      e.y = roadHeightAt(e.x, e.z)
      e.pitch = roadPitchAt(e.x, e.z, e.yaw)
      e.speed = Math.hypot(e.vx, e.vz)

      if (act.cutTriggered && !act.resolved && relForward > 22) {
        act.resolved = true
        this.bannerText = ''
        return {
          type: 'cut_off_dodged',
          text: '你稳稳减速避让了恶意别车，全程零剐蹭！',
          roadName: engine.roadName,
        }
      }
    } else if (act.kind === 'traffic_jam') {
      const efx = Math.sin(snap.roadYaw)
      const efz = Math.cos(snap.roadYaw)
      for (const id of act.entityIds) {
        const e = engine.entities.find(item => item.id === id)
        if (!e) continue
        if (s.elapsed < e.pauseUntil) {
          e.speed = 0
          e.vx = 0
          e.vz = 0
          continue
        }
        e.speed = e.baseSpeed
        e.x += efx * e.speed * dt
        e.z += efz * e.speed * dt
        e.y = roadHeightAt(e.x, e.z)
        e.pitch = roadPitchAt(e.x, e.z, snap.roadYaw)
        e.vx = efx * e.speed
        e.vz = efz * e.speed
      }
      const lead = engine.entities.find(item => item.id === act.entityIds[0])
      if (lead && Math.hypot(lead.x - s.x, lead.z - s.z) > 220) {
        this.cleanup(engine)
      }
    } else if (act.kind === 'scam_ped') {
      const e = engine.entities.find(item => item.id === act.entityIds[0])
      if (!e) {
        this.cleanup(engine)
        return null
      }
      if (act.collided || s.elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        return null
      }
      const dist = Math.hypot(e.x - s.x, e.z - s.z)
      const relForward = (e.x - s.x) * fx + (e.z - s.z) * fz

      if (!act.scamDashStarted && relForward > 6 && dist <= 34) {
        act.scamDashStarted = true
        act.scamDashElapsed = 0
        this.bannerText = '⚠️ 路边可疑行人突然冲向你的车道！快踩刹车！'
        this.bannerUntil = s.elapsed + 3.5
      }

      if (act.scamDashStarted) {
        act.scamDashElapsed = (act.scamDashElapsed ?? 0) + dt
        const curOffset = snap.axis === 'x' ? e.z - snap.coord : e.x - snap.coord
        const diffOff = snap.playerLaneOffset - curOffset
        if (Math.abs(diffOff) > 0.35 && act.scamDashElapsed < 2.2) {
          const stepOff = Math.sign(diffOff) * Math.min(Math.abs(diffOff), 3.0 * dt)
          const nextOffset = curOffset + stepOff
          if (snap.axis === 'x') {
            e.z = snap.coord + nextOffset
            e.vx = 0
            e.vz = stepOff / Math.max(dt, 0.001)
          } else {
            e.x = snap.coord + nextOffset
            e.vx = stepOff / Math.max(dt, 0.001)
            e.vz = 0
          }
          e.yaw = Math.atan2(e.vx, e.vz)
          e.speed = 3.0
          e.walkPhase = (e.walkPhase ?? 0) + dt * 13
          e.y = roadHeightAt(e.x, e.z)
        } else {
          e.speed = 0
          e.vx = 0
          e.vz = 0
          e.yaw = Math.atan2(s.x - e.x, s.z - e.z)
        }

        if (!act.resolved && act.scamDashElapsed >= 0.8 && relForward > 1.8 && dist <= 14 && engine.speedKmh <= 3) {
          act.resolved = true
          this.bannerText = ''
          return {
            type: 'scam_stopped',
            text: '你提前稳稳刹停未碰到对方，对方却顺势扑倒喊你撞人！',
            roadName: engine.roadName,
          }
        }
      }
    }

    return null
  }
}
