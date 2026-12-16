import { REGEN_CONFIG } from '../../shared/taxi'
import type { RegenLevel } from '../../shared/taxi'
import {
  BODY_DIMENSIONS,
  buildForwardProbe,
  classifySeverity,
  detectForwardWarning,
  detectImpactZone,
  obbAxes,
  relativeImpactKmh,
  SEVERITY_LABEL,
  SpatialHashOBB,
  SPEED_TO_KMH,
  testOBB,
  ZONE_LABEL,
} from './collision3d'
import type { AccidentRecord, ForwardWarning, OBB } from './collision3d'
import { entityToOBB, stepDynamicEntities } from './traffic3d'
import type { DynamicEntity } from './traffic3d'
import {
  chunkCoordAt,
  districtNameAt,
  findRoadRoute,
  INTERSECTIONS,
  laneZoneAt,
  nearestRoadSpot,
  roadHeightAt,
  roadInfoAt,
  roadNameAt,
  roadPitchAt,
  signalStateAt,
} from './world'
import type { GzOrder, LaneZone, RoadGrade, RoadRouteResult } from './world'

export interface DriveControls {
  gas: boolean
  brake: boolean
  left: boolean
  right: boolean
  handbrake: boolean
}

export interface VehicleState {
  x: number
  y: number
  z: number
  yaw: number
  pitch: number
  /** 纵向车速（m/s，正为前进，负为倒车） */
  speed: number
  /** 当前前轮转向角（弧度，左正右负，用于车轮与第一人称方向盘同步） */
  steerAngle: number
  wheelSpin: number
  comfort: number
  /** Aion Y 电池剩余电量（0~100%），加速耗电、松油门动能回收实时充电 */
  batteryPct: number
  /** 当前动能回收档位（关 / 低 / 中 / 高） */
  regenLevel: RegenLevel
  /** 本帧是否正处于动能回收制动充电状态 */
  regenActive: boolean
  elapsed: number
  stoppedInZone: number
  impactFlashUntil: number
  feedback: string
  feedbackUntil: number
}

export class DriveEngine3D {
  order: GzOrder
  carrying: boolean
  hasActiveTarget = true
  readonly reduced: boolean
  readonly staticColliders: readonly OBB[]
  readonly staticHash: SpatialHashOBB
  readonly state: VehicleState
  entities: DynamicEntity[]
  accidents: AccidentRecord[] = []
  warning: ForwardWarning | null = null
  nearbyStaticCount = 0
  /** 每次碰撞/违章发生后供上层触发对应网约车突发事件弹窗 */
  lastCollisionHook: AccidentRecord | null = null
  private nextAccidentId = 1
  private staticCooldown = new Map<string, number>()
  private redLightCooldown = new Map<string, number>()
  private bikeLaneViolationCooldown = 0
  private hardBrakeLock = false

  constructor(
    order: GzOrder,
    carrying: boolean,
    reduced: boolean,
    staticColliders: readonly OBB[],
    entities: DynamicEntity[],
  ) {
    this.order = order
    this.carrying = carrying
    this.reduced = reduced
    this.staticColliders = staticColliders
    this.staticHash = new SpatialHashOBB(staticColliders, 50)
    this.entities = entities
    this.state = {
      x: order.startX,
      y: roadHeightAt(order.startX, order.startZ),
      z: order.startZ,
      yaw: order.startYaw,
      pitch: roadPitchAt(order.startX, order.startZ, order.startYaw),
      speed: 0,
      steerAngle: 0,
      wheelSpin: 0,
      comfort: 100,
      batteryPct: 86,
      regenLevel: 'medium',
      regenActive: false,
      elapsed: 0,
      stoppedInZone: 0,
      impactFlashUntil: 0,
      feedback: '',
      feedbackUntil: 0,
    }
  }

  /** 无缝切换网约车当前目标（空车听单 / 去接乘客 / 送至终点），不重建 3D 场景与车位 */
  setMissionTarget(target: {
    active: boolean
    carrying: boolean
    destinationName?: string
    task?: string
    finishLabel?: string
    passenger?: string
    passengerNote?: string
    targetX?: number
    targetZ?: number
    targetRadius?: number
  }) {
    this.hasActiveTarget = target.active
    this.carrying = target.carrying
    this.state.stoppedInZone = 0
    if (target.targetX !== undefined && target.targetZ !== undefined) {
      this.order = {
        ...this.order,
        destinationName: target.destinationName ?? this.order.destinationName,
        task: target.task ?? this.order.task,
        finishLabel: target.finishLabel ?? this.order.finishLabel,
        passenger: target.passenger ?? this.order.passenger,
        passengerNote: target.passengerNote ?? this.order.passengerNote,
        targetX: target.targetX,
        targetZ: target.targetZ,
        targetRadius: target.targetRadius ?? 12,
      }
    }
  }

  setRegenLevel(level: RegenLevel) {
    this.state.regenLevel = level
    const cfg = REGEN_CONFIG[level]
    this.tell(`${cfg.label}：${cfg.desc}`, 2.4)
  }

  adjustBattery(delta: number) {
    this.state.batteryPct = Math.max(5, Math.min(100, this.state.batteryPct + delta))
  }

  adjustComfort(delta: number) {
    this.state.comfort = Math.max(0, Math.min(100, this.state.comfort + delta))
  }

  applySpeedAction(action?: 'stop' | 'slow' | 'none') {
    if (action === 'stop') this.state.speed = 0
    else if (action === 'slow') this.state.speed *= 0.35
  }

  consumeCollisionHook(): AccidentRecord | null {
    const rec = this.lastCollisionHook
    this.lastCollisionHook = null
    return rec
  }

  get speedKmh(): number {
    return Math.min(80, Math.round(Math.abs(this.state.speed) * SPEED_TO_KMH))
  }

  get gear(): 'D' | 'R' | 'P' {
    if (this.state.speed < -0.3) return 'R'
    if (this.state.speed > 0.3) return 'D'
    return 'P'
  }

  get roadName(): string {
    return roadNameAt(this.state.x, this.state.z)
  }

  get roadHasBikeLane(): boolean {
    return Boolean(roadInfoAt(this.state.x, this.state.z)?.hasBikeLane)
  }

  get roadGrade(): RoadGrade | null {
    return roadInfoAt(this.state.x, this.state.z)?.grade ?? null
  }

  get chunkCoord(): { cx: number; cz: number } {
    return chunkCoordAt(this.state.x, this.state.z)
  }

  get laneZone(): LaneZone {
    return laneZoneAt(this.state.x, this.state.z, this.state.yaw)
  }

  get districtName(): string {
    return districtNameAt(this.state.x, this.state.z)
  }

  /** 按真实共享广州路网计算当前沿路折线导航与路网里程 */
  get roadRoute(): RoadRouteResult {
    return findRoadRoute(this.state.x, this.state.z, this.order.targetX, this.order.targetZ, 'car')
  }

  /** 五星服务评分（贴合 GTA6 右上角星标布局，随平稳度实时变动） */
  get starRating(): number {
    return Math.max(1, Math.min(5, Math.ceil(this.state.comfort / 20)))
  }

  get distanceToTarget(): number {
    return Math.round(Math.hypot(this.order.targetX - this.state.x, this.order.targetZ - this.state.z))
  }

  get insideTarget(): boolean {
    if (!this.hasActiveTarget) return false
    return Math.hypot(this.order.targetX - this.state.x, this.order.targetZ - this.state.z) <= this.order.targetRadius
  }

  get parked(): boolean {
    return this.hasActiveTarget && this.insideTarget && this.state.stoppedInZone >= 0.4
  }

  get regenBrakingLights(): boolean {
    return this.state.regenActive && REGEN_CONFIG[this.state.regenLevel].lightsBrake
  }

  get impactFlash(): boolean {
    return this.state.elapsed < this.state.impactFlashUntil
  }

  playerOBB(): OBB {
    const dim = BODY_DIMENSIONS.taxi
    const { fx, fz } = obbAxes(this.state.yaw)
    return {
      id: 'player-taxi',
      category: 'traffic',
      label: '粤A网约车',
      solid: true,
      x: this.state.x,
      z: this.state.z,
      yaw: this.state.yaw,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      minY: this.state.y,
      maxY: this.state.y + dim.height,
      vx: fx * this.state.speed,
      vz: fz * this.state.speed,
    }
  }

  forwardProbeOBB(): OBB {
    const lookAhead = Math.max(14, Math.min(34, Math.abs(this.state.speed) * 1.15 + 12))
    return buildForwardProbe(this.playerOBB(), lookAhead)
  }

  tell(msg: string, duration = 2.6) {
    this.state.feedback = msg
    this.state.feedbackUntil = this.state.elapsed + duration
  }

  private penalize(points: number, msg: string) {
    if (this.carrying) {
      this.state.comfort = Math.max(0, this.state.comfort - points)
    }
    this.tell(msg)
  }

  /** 将车辆复位至最近道路中心，防止测试极端角落卡住 */
  resetToRoad() {
    const spot = nearestRoadSpot(this.state.x, this.state.z)
    this.state.x = spot.x
    this.state.z = spot.z
    this.state.yaw = spot.yaw
    this.state.y = roadHeightAt(spot.x, spot.z)
    this.state.pitch = roadPitchAt(spot.x, spot.z, spot.yaw)
    this.state.speed = 0
    this.state.steerAngle = 0
    this.tell('已复位至最近车道中心')
  }

  replaceEntities(entities: DynamicEntity[]) {
    this.entities = entities
    this.warning = null
    this.tell(`已重抽 ${entities.length} 个广州随机路况`)
  }

  clearAccidents() {
    this.accidents = []
  }

  step(dt: number, controls: DriveControls) {
    const s = this.state
    s.elapsed += dt
    if (s.elapsed >= s.feedbackUntil) s.feedback = ''

    // 1. 步进广州动态社会车流与横穿电瓶车
    stepDynamicEntities(this.entities, s.x, s.z, dt, s.elapsed, this.reduced)

    if (this.parked) return

    // 2. Aion Y 城市平稳动力学 + 动能回收模式（关 / 低 / 中 / 高：松油门自动触发不同力度电制动并回充电量）
    const maxForward = this.reduced ? 16.67 : 22.22 // 60 km/h / 80 km/h
    const maxReverse = -5.5 // ~20 km/h
    const accel = 5.2
    const brakePower = 18.0
    const handbrakePower = 25
    const regenCfg = REGEN_CONFIG[s.regenLevel]
    s.regenActive = false

    if (controls.handbrake) {
      if (s.speed > 16.5 && !this.hardBrakeLock) {
        this.hardBrakeLock = true
        this.penalize(14, '急拉手刹，车内物品晃了一下')
      }
      const sign = Math.sign(s.speed)
      s.speed = Math.abs(s.speed) <= handbrakePower * dt ? 0 : s.speed - sign * handbrakePower * dt
    } else if (controls.gas && !controls.brake) {
      this.hardBrakeLock = false
      if (s.speed < 0) s.speed = Math.min(0, s.speed + brakePower * dt)
      else {
        s.speed = Math.min(maxForward, s.speed + accel * dt)
        // 加速时平滑消耗电车电量
        s.batteryPct = Math.max(5, s.batteryPct - dt * (0.09 + (s.speed / maxForward) * 0.14))
      }
    } else if (controls.brake && !controls.gas) {
      if (s.speed > 0.25) {
        if (s.speed > 17.5 && !this.hardBrakeLock) {
          this.hardBrakeLock = true
          this.penalize(12, '高速急刹，乘客赶紧扶住扶手')
        }
        s.speed = Math.max(0, s.speed - brakePower * dt)
      } else {
        s.speed = Math.max(maxReverse, s.speed - 5.2 * dt)
      }
    } else {
      this.hardBrakeLock = false
      if (s.speed > 0.08) {
        // 松开油门时按当前动能回收档位施加减速力，并按速度比例回充电池电量
        const decel = regenCfg.decel
        s.speed = s.speed <= decel * dt ? 0 : s.speed - decel * dt
        if (s.regenLevel !== 'off' && s.speed > 0.6) {
          s.regenActive = true
          s.batteryPct = Math.min(100, s.batteryPct + dt * regenCfg.chargeRate * Math.min(1, s.speed / 12))
        }
      } else if (s.speed < -0.08) {
        const revDrag = 3.2
        s.speed = Math.abs(s.speed) <= revDrag * dt ? 0 : s.speed + revDrag * dt
      } else {
        s.speed = 0
      }
    }

    const steerInput = (controls.left ? 1 : 0) - (controls.right ? 1 : 0)
    const absSpeed = Math.abs(s.speed)
    const speedRatio = Math.min(1, absSpeed / maxForward)
    // 速度自适应沉稳转向：低速(0~20km/h)保持灵活拐弯，中高速(40~80km/h)大幅收敛前轮转角避免变道过快发飘
    const maxSteer = 0.068 + Math.pow(1 - speedRatio, 1.9) * 0.36
    const targetSteer = steerInput * maxSteer
    const steerRate = steerInput ? 2.5 : 9.5
    s.steerAngle += (targetSteer - s.steerAngle) * Math.min(1, dt * steerRate)

    if (absSpeed > 0.06) {
      const wheelBase = 2.75 // Aion Y 轴距 2750mm
      const rawTurnRate = (s.speed / wheelBase) * Math.tan(s.steerAngle)
      // 限制高速横摆角速度上限（80km/h 时上限约 0.56 rad/s），让变一条车道从容平滑
      const maxYawRate = 0.56 + Math.pow(1 - speedRatio, 1.7) * 1.05
      const turnRate = Math.max(-maxYawRate, Math.min(maxYawRate, rawTurnRate))
      s.yaw += turnRate * dt
      if (this.carrying && Math.abs(turnRate) > 1.05 && absSpeed > 14) {
        s.comfort = Math.max(0, s.comfort - 14 * dt)
      }
    }

    // 直道智能回正辅助：松开转向键前行且车头与最近正交道路轴线偏差 <= 10° 时，自动柔和拉直，彻底解决直路开歪
    if (steerInput === 0 && Math.abs(s.steerAngle) < 0.025 && s.speed > 1.2) {
      const nearestCardinal = Math.round(s.yaw / (Math.PI / 2)) * (Math.PI / 2)
      const diff = nearestCardinal - s.yaw
      if (Math.abs(diff) <= 0.175) {
        if (Math.abs(diff) < 0.002) s.yaw = nearestCardinal
        else s.yaw += diff * Math.min(1, dt * 4.8)
      }
    }

    // 推进世界 XZ 坐标并贴合桥面高度
    const { fx, fz } = obbAxes(s.yaw)
    s.x += fx * s.speed * dt
    s.z += fz * s.speed * dt
    s.y = roadHeightAt(s.x, s.z)
    s.pitch = roadPitchAt(s.x, s.z, s.yaw)
    s.wheelSpin += s.speed * dt * 2.6

    // 3. 3D SAT OBB 精确碰撞检测、路口红绿灯检测与占用非机动车道交规监测
    this.resolveCollisions()
    this.checkTrafficSignals()
    if (s.speed > 5.5 && this.laneZone === 'bike_lane' && this.roadHasBikeLane && s.elapsed >= this.bikeLaneViolationCooldown) {
      this.bikeLaneViolationCooldown = s.elapsed + 6.5
      this.penalize(8, '交规提醒：网约车请勿长期占用青绿色非机动车道！')
    }

    // 平稳行驶缓慢恢复平稳度
    if (this.carrying && s.speed > 2.5 && s.speed <= 16.5 && !controls.brake && !controls.handbrake) {
      s.comfort = Math.min(100, s.comfort + dt * 1.1)
    }

    // 到站低速停稳计时
    if (this.insideTarget && Math.abs(s.speed) < 0.45) {
      s.speed = 0
      s.stoppedInZone += dt
    } else {
      s.stoppedInZone = 0
    }
  }

  private resolveCollisions() {
    const s = this.state
    let pBox = this.playerOBB()
    const dynamicOBBs = this.entities.map(entityToOBB)
    // 通过 50m 空间哈希仅检索玩家周边的静态碰撞体（O(1) 常数耗时）
    const nearbyStatics = this.staticHash.query(pBox)
    this.nearbyStaticCount = nearbyStatics.length
    const allObstacles: OBB[] = [...dynamicOBBs, ...nearbyStatics]

    for (const obs of allObstacles) {
      const sat = testOBB(pBox, obs)
      if (!sat.hit) continue

      const cooldownUntil = obs.cooldownUntil ?? this.staticCooldown.get(obs.id) ?? 0
      const impactSpeed = relativeImpactKmh(pBox, obs, sat.normalX, sat.normalZ)
      const zone = detectImpactZone(s.yaw, sat.normalX, sat.normalZ, obs.solid)

      if (!obs.solid) {
        // 非刚性积水区：低速安全涉水，高速触发打滑记录
        if (s.elapsed >= cooldownUntil) {
          const dyn = this.entities.find(e => e.id === obs.id)
          if (dyn) dyn.cooldownUntil = s.elapsed + 2.0
          if (this.speedKmh <= 30) {
            this.tell('低速涉水，平稳通过积水深坑')
          } else {
            const severity = classifySeverity(obs.category, impactSpeed)
            s.speed *= 0.72
            s.impactFlashUntil = s.elapsed + 0.4
            this.recordAccident(obs, zone, impactSpeed, severity)
            this.penalize(14, `高速压过积水（${impactSpeed} km/h），车身打滑`)
          }
        }
        continue
      }

      // 刚性碰撞：立刻按最小分离向量 MTV 推出障碍物，彻底防穿模与卡死
      s.x += sat.mtvX * 1.03
      s.z += sat.mtvZ * 1.03
      s.y = roadHeightAt(s.x, s.z)

      // 将速度沿碰撞法线与切线分解：清除穿入分量，保留部分切向实现平滑擦墙滑行
      const { fx, fz } = obbAxes(s.yaw)
      const vx = fx * s.speed
      const vz = fz * s.speed
      const vn = vx * sat.normalX + vz * sat.normalZ
      if (vn < 0) {
        const align = Math.abs(fx * sat.normalX + fz * sat.normalZ)
        if (align > 0.65) {
          // 正面/车尾直撞：急停并轻微回弹
          s.speed = -Math.sign(s.speed || 1) * Math.min(2.2, Math.abs(s.speed) * 0.18)
        } else {
          // 侧身刮擦：摩擦减速但允许顺着护栏/墙体滑出
          s.speed *= 0.68
        }
      }

      // 冷却外才记入结构化事故清单，避免紧贴滑行时每帧刷屏
      if (s.elapsed >= cooldownUntil && (impactSpeed >= 6 || obs.category === 'pedestrian')) {
        const dyn = this.entities.find(e => e.id === obs.id)
        if (dyn) {
          dyn.cooldownUntil = s.elapsed + 1.15
          if (dyn.category === 'traffic' || dyn.category === 'ebike' || dyn.category === 'pedestrian') {
            dyn.pauseUntil = s.elapsed + 1.6
          }
        } else {
          this.staticCooldown.set(obs.id, s.elapsed + 1.15)
        }

        const severity = classifySeverity(obs.category, impactSpeed)
        s.impactFlashUntil = s.elapsed + 0.5
        this.recordAccident(obs, zone, impactSpeed, severity)
        const penaltyPoints = severity === 'severe' ? 30 : severity === 'moderate' ? 18 : 8
        this.penalize(
          penaltyPoints,
          `${ZONE_LABEL[zone]} · ${obs.label}（${impactSpeed} km/h · ${SEVERITY_LABEL[severity]}）`,
        )
      }

      // 推离后更新玩家包围盒供后续障碍物精确检测
      pBox = this.playerOBB()
    }

    // 4. 前向探测雷达预警（仅针对动态车、电瓶车、行人、施工、积水）
    this.warning = detectForwardWarning(pBox, this.forwardProbeOBB(), dynamicOBBs)
  }

  /** 检测前方路口红灯预警与闯红灯违章行为 */
  private checkTrafficSignals() {
    const s = this.state
    const { fx, fz } = obbAxes(s.yaw)
    const axis: 'x' | 'z' = Math.abs(fx) >= Math.abs(fz) ? 'x' : 'z'

    for (const inter of INTERSECTIONS) {
      const dx = inter.x - s.x
      const dz = inter.z - s.z
      const dist = Math.hypot(dx, dz)
      if (dist > 34) continue
      const color = signalStateAt(inter, s.elapsed, axis)
      if (color !== 'red') continue

      // 前向红灯预警（靠近停止线 11~32m 内）
      const forward = dx * fx + dz * fz
      if (!this.warning && forward > 11 && forward < 32 && Math.abs(dx * fz - dz * fx) < 11) {
        this.warning = {
          id: inter.id,
          category: 'red_light',
          label: `${inter.name}红灯`,
          distance: Math.max(1, Math.round(forward - 10)),
        }
      }

      // 强闯红灯判定：进入路口中心 12m 内且真实车速 > 12 km/h (3.3 m/s)
      const cd = this.redLightCooldown.get(inter.id) ?? 0
      if (dist < 12 && s.speed > 3.3 && s.elapsed >= cd) {
        this.redLightCooldown.set(inter.id, s.elapsed + 7)
        s.impactFlashUntil = s.elapsed + 0.5
        const kmh = this.speedKmh
        this.accidents = [
          {
            id: this.nextAccidentId++,
            time: s.elapsed,
            road: inter.name,
            category: 'red_light',
            label: `${inter.name}红灯`,
            zone: 'front',
            impactSpeed: kmh,
            severity: 'severe',
            carrying: this.carrying,
            x: Math.round(s.x),
            z: Math.round(s.z),
          },
          ...this.accidents,
        ]
        this.penalize(15, `闯红灯违章 · ${inter.name}（${kmh} km/h）`)
      }
    }
  }

  private recordAccident(obs: OBB, zone: AccidentRecord['zone'], impactSpeed: number, severity: AccidentRecord['severity']) {
    const rec: AccidentRecord = {
      id: this.nextAccidentId++,
      time: this.state.elapsed,
      road: this.roadName,
      category: obs.category,
      label: obs.label,
      zone,
      impactSpeed,
      severity,
      carrying: this.carrying,
      x: Math.round(this.state.x),
      z: Math.round(this.state.z),
    }
    this.accidents = [rec, ...this.accidents]
    if (obs.category === 'traffic' || obs.category === 'pedestrian') {
      this.lastCollisionHook = rec
    }
  }
}
