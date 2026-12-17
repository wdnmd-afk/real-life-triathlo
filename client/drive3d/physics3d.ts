import { GZ_TRAFFIC_CAMERAS, REGEN_CONFIG } from '../../shared/taxi'
import type { CameraViolationKind, RegenLevel, TrafficCameraPoint } from '../../shared/taxi'
import { driveSettingsState } from '../driveSettings'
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
  signalDetailAt,
  signalStateAt,
} from './world'
import type { GzOrder, LaneZone, RoadGrade, RoadRouteResult, SignalColor } from './world'

export interface DriveControls {
  gas: boolean
  brake: boolean
  left: boolean
  right: boolean
  handbrake: boolean
  /** 按住 Shift 深踩油门（地板电强加速模式） */
  boost?: boolean
}

export type TurnSignalState = 'none' | 'left' | 'right'

export interface TurnSignalEvent {
  kind: 'turn_bonus' | 'hazard_bonus'
  label: string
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
  /** 左右转向灯状态（Q 左 / E 右，转弯回正后自动熄灭） */
  turnSignal: TurnSignalState
  /** 主动双闪警示灯开关 */
  hazardOn: boolean
  /** 本帧是否处于 Shift 深踩地板电强加速状态 */
  boosting: boolean
  elapsed: number
  stoppedInZone: number
  impactFlashUntil: number
  feedback: string
  feedbackUntil: number
}

export interface CameraTriggerEvent {
  kind: CameraViolationKind
  camera: TrafficCameraPoint
  roadName: string
  detail: string
}

export interface NearbyCameraHint {
  camera: TrafficCameraPoint
  distance: number
}

export interface UpcomingSignalHint {
  intersectionId: string
  intersectionName: string
  /** 距离停止线的大致米数 */
  distance: number
  color: SignalColor
  remainingSec: number
  /** 该路口是否有交警执勤（方案 B 路口检查） */
  enforcement: boolean
  /** 红灯或近距黄灯，建议立即减速刹停 */
  mustStop: boolean
}

export type PlayerVehicleKind = 'car' | 'scooter'
export type WeatherMode = 'clear' | 'rain'

export class DriveEngine3D {
  order: GzOrder
  carrying: boolean
  hasActiveTarget = true
  readonly vehicleKind: PlayerVehicleKind
  weather: WeatherMode = 'clear'
  readonly reduced: boolean
  readonly staticColliders: readonly OBB[]
  readonly staticHash: SpatialHashOBB
  readonly state: VehicleState
  entities: DynamicEntity[]
  accidents: AccidentRecord[] = []
  warning: ForwardWarning | null = null
  nearbyStaticCount = 0
  /** 前方 125m 内的电子监控播报提示 */
  nearbyCamera: NearbyCameraHint | null = null
  /** 前方 145m 内顺行十字路口的实时红绿灯与倒计时提示 */
  upcomingSignal: UpcomingSignalHint | null = null
  /** 每次电子监控抓拍事件，由上层消费触发闪光灯 + 服务端扣分罚款 */
  lastCameraTrigger: CameraTriggerEvent | null = null
  /** 每次碰撞/违章发生后供上层触发对应网约车真实事故处理 */
  lastCollisionHook: AccidentRecord | null = null
  /** 规范打转向灯转弯/变道或临停开双闪触发的正向加分事件 */
  lastTurnSignalEvent: TurnSignalEvent | null = null
  private nextAccidentId = 1
  private staticCooldown = new Map<string, number>()
  private redLightCooldown = new Map<string, number>()
  private cameraCooldown = new Map<string, number>()
  private centerLineDwell = 0
  private lastRoadLaneSign = 0
  private lastRoadIdForLine = ''
  private turnAccumYaw = 0
  private turnBonusCooldownUntil = 0
  private hazardBonusCooldownUntil = 0
  private boostHoldSeconds = 0
  private bikeLaneViolationCooldown = 0
  private hardBrakeLock = false
  /** 乘客上下车演出或尾号核验期间锁定驻车，防止车辆误滑 */
  holdBrake = false

  constructor(
    order: GzOrder,
    carrying: boolean,
    reduced: boolean,
    staticColliders: readonly OBB[],
    entities: DynamicEntity[],
    vehicleKind: PlayerVehicleKind = 'car',
  ) {
    this.order = order
    this.carrying = carrying
    this.vehicleKind = vehicleKind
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
      turnSignal: 'none',
      hazardOn: false,
      boosting: false,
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

  /** 从服务端持久化存档恢复车辆坐标、朝向、电量与动能回收档位 */
  restoreVehicle(pose: { x: number; z: number; yaw: number; batteryPct: number; regenLevel: RegenLevel }) {
    this.state.x = pose.x
    this.state.z = pose.z
    this.state.yaw = pose.yaw
    this.state.y = roadHeightAt(pose.x, pose.z)
    this.state.pitch = roadPitchAt(pose.x, pose.z, pose.yaw)
    this.state.speed = 0
    this.state.steerAngle = 0
    this.state.batteryPct = Math.max(5, Math.min(100, pose.batteryPct))
    this.state.regenLevel = pose.regenLevel
    this.state.stoppedInZone = 0
  }

  setHoldBrake(locked: boolean) {
    this.holdBrake = locked
    if (locked) {
      this.state.speed = 0
      this.state.steerAngle = 0
    }
  }

  setRegenLevel(level: RegenLevel) {
    this.state.regenLevel = level
    const cfg = REGEN_CONFIG[level]
    this.tell(`${cfg.label}：${cfg.desc}`, 2.4)
  }

  /** 切换晴朗 / 岭南阵雨天气，同步调整湿滑路面制动抓地力与涉水阈值 */
  setWeather(mode: WeatherMode) {
    if (this.weather === mode) return
    this.weather = mode
    this.tell(mode === 'rain' ? '岭南阵雨：路面湿滑，刹车距离拉长，请留意积水' : '天气转晴：路面恢复干爽抓地力', 2.8)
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

  consumeCameraTrigger(): CameraTriggerEvent | null {
    const ev = this.lastCameraTrigger
    this.lastCameraTrigger = null
    return ev
  }

  consumeTurnSignalEvent(): TurnSignalEvent | null {
    const ev = this.lastTurnSignalEvent
    this.lastTurnSignalEvent = null
    return ev
  }

  /** 切换左右转向灯（Q 左 / E 右；再按同键熄灭，互按切换方向并取消双闪） */
  toggleTurnSignal(dir: 'left' | 'right') {
    const s = this.state
    if (s.turnSignal === dir) {
      s.turnSignal = 'none'
      this.turnAccumYaw = 0
      this.tell(dir === 'left' ? '已关闭左转向灯' : '已关闭右转向灯', 1.4)
      return
    }
    s.hazardOn = false
    s.turnSignal = dir
    this.turnAccumYaw = 0
    this.tell(dir === 'left' ? '◀ 左转向灯已开启（转弯完成自动回弹灭灯）' : '右转向灯已开启 ▶（转弯完成自动回弹灭灯）', 2.0)
  }

  /** 主动开关双闪警示灯（临停、靠边泊位或低速避险开双闪可获规范驾驶加分） */
  toggleHazard() {
    const s = this.state
    s.hazardOn = !s.hazardOn
    if (s.hazardOn) {
      s.turnSignal = 'none'
      this.turnAccumYaw = 0
      const lowSpeedOrPark = this.insideTarget || this.speedKmh <= 12 || Boolean(this.warning)
      if (lowSpeedOrPark && s.elapsed >= this.hazardBonusCooldownUntil) {
        this.hazardBonusCooldownUntil = s.elapsed + 25
        this.lastTurnSignalEvent = { kind: 'hazard_bonus', label: '临停/避险主动开启双闪警示' }
      }
      this.tell('⚠ 双闪警示灯已开启', 2.0)
    } else {
      this.tell('已关闭双闪警示灯', 1.5)
    }
  }

  get speedKmh(): number {
    return Math.min(105, Math.round(Math.abs(this.state.speed) * SPEED_TO_KMH))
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
    return findRoadRoute(this.state.x, this.state.z, this.order.targetX, this.order.targetZ, this.vehicleKind)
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
    return this.hasActiveTarget && this.insideTarget && this.state.stoppedInZone >= 0.35
  }

  /** 在停靠泊位内的刹停稳定进度（0~1） */
  get stopProgress(): number {
    if (!this.hasActiveTarget || !this.insideTarget) return 0
    return Math.max(0, Math.min(1, this.state.stoppedInZone / 0.35))
  }

  get regenBrakingLights(): boolean {
    return this.state.regenActive && REGEN_CONFIG[this.state.regenLevel].lightsBrake
  }

  get impactFlash(): boolean {
    return this.state.elapsed < this.state.impactFlashUntil
  }

  playerOBB(): OBB {
    const isScooter = this.vehicleKind === 'scooter'
    const dim = isScooter
      ? { halfLength: 0.92, halfWidth: 0.42, height: 1.5 }
      : BODY_DIMENSIONS.taxi
    const { fx, fz } = obbAxes(this.state.yaw)
    return {
      id: isScooter ? 'player-scooter' : 'player-taxi',
      category: isScooter ? 'ebike' : 'traffic',
      label: isScooter ? '九号外卖电动车' : '粤A网约车',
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
    const spot = nearestRoadSpot(this.state.x, this.state.z, this.vehicleKind)
    this.state.x = spot.x
    this.state.z = spot.z
    this.state.yaw = spot.yaw
    this.state.y = roadHeightAt(spot.x, spot.z)
    this.state.pitch = roadPitchAt(spot.x, spot.z, spot.yaw)
    this.state.speed = 0
    this.state.steerAngle = 0
    this.tell(this.vehicleKind === 'scooter' ? '已复位至最近非机动车道/路边' : '已复位至最近车道中心')
  }

  /** 供外卖「沿路巡航」模式同步外部沿路轨迹坐标并同步推进动态车流与桥面起伏 */
  syncExternalPose(dt: number, x: number, z: number, yaw: number, speed: number, steerAngle = 0) {
    const s = this.state
    s.elapsed += dt
    if (s.elapsed >= s.feedbackUntil) s.feedback = ''
    stepDynamicEntities(this.entities, x, z, dt, s.elapsed, this.reduced, yaw)
    s.x = x
    s.z = z
    s.yaw = yaw
    s.y = roadHeightAt(x, z)
    s.pitch = roadPitchAt(x, z, yaw)
    s.speed = speed
    s.steerAngle += (steerAngle - s.steerAngle) * Math.min(1, dt * 8)
    s.wheelSpin += speed * dt * (this.vehicleKind === 'scooter' ? 4.2 : 2.6)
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

    // 1. 步进广州动态社会车流与横穿电瓶车（传入 s.yaw，严禁在玩家前方视锥内凭空闪现车辆）
    stepDynamicEntities(this.entities, s.x, s.z, dt, s.elapsed, this.reduced, s.yaw)

    if (this.holdBrake) {
      s.speed = 0
      s.boosting = false
      return
    }

    // 2. 分车型城市动力学 + Shift 深踩地板电强加速 + 动能回收
    const isScooter = this.vehicleKind === 'scooter'
    const wetGrip = this.weather === 'rain' ? 0.82 : 1.0
    const isBoosting = !isScooter && Boolean(controls.boost) && controls.gas && !controls.brake && !controls.handbrake
    s.boosting = isBoosting
    const normalMaxForward = isScooter
      ? (this.reduced ? 12.0 : 15.2) // ~43 / 55 km/h
      : (this.reduced ? 16.67 : 20.0) // 60 / 72 km/h 常规经济巡航极速
    const maxForward = isBoosting ? (this.reduced ? 22.2 : 27.22) : normalMaxForward // Shift 深踩地板电最高 ~98 km/h
    const maxReverse = isScooter ? -3.0 : -5.5
    const accel = (isScooter ? 7.2 : isBoosting ? 9.8 : 5.4) * (this.weather === 'rain' ? 0.92 : 1.0)
    const brakePower = (isScooter ? 20.0 : 18.0) * wetGrip
    const handbrakePower = (isScooter ? 28 : 25) * wetGrip
    const regenCfg = REGEN_CONFIG[s.regenLevel]
    s.regenActive = false

    if (controls.handbrake) {
      this.boostHoldSeconds = 0
      if (!isScooter && s.speed > 16.5 && !this.hardBrakeLock) {
        this.hardBrakeLock = true
        this.penalize(14, '急拉手刹，车内物品晃了一下')
      }
      const sign = Math.sign(s.speed)
      s.speed = Math.abs(s.speed) <= handbrakePower * dt ? 0 : s.speed - sign * handbrakePower * dt
    } else if (controls.gas && !controls.brake) {
      this.hardBrakeLock = false
      if (s.speed < 0) s.speed = Math.min(0, s.speed + brakePower * dt)
      else {
        if (s.speed > maxForward) {
          // 松开 Shift 从极速回落时自然滑行收敛，不产生突兀顿挫
          s.speed = Math.max(maxForward, s.speed - 3.6 * dt)
        } else {
          s.speed = Math.min(maxForward, s.speed + accel * dt)
        }
        if (!isScooter) {
          const drainMul = isBoosting ? 2.4 : 1.0
          s.batteryPct = Math.max(5, s.batteryPct - dt * drainMul * (0.09 + (s.speed / 22.22) * 0.14))
        }
        if (isBoosting) {
          this.boostHoldSeconds += dt
          if (this.carrying && this.boostHoldSeconds > 1.8) {
            this.boostHoldSeconds = 0.6
            this.penalize(4, '深踩地板电推背感强烈，注意限速电子眼与乘客舒适度！')
          }
        } else {
          this.boostHoldSeconds = Math.max(0, this.boostHoldSeconds - dt * 2)
        }
      }
    } else if (controls.brake && !controls.gas) {
      this.boostHoldSeconds = 0
      if (s.speed > 0.25) {
        if (!isScooter && s.speed > 17.5 && !this.hardBrakeLock) {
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
        const decel = isScooter ? 3.2 : regenCfg.decel
        s.speed = s.speed <= decel * dt ? 0 : s.speed - decel * dt
        if (!isScooter && s.regenLevel !== 'off' && s.speed > 0.6) {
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
    const sens = driveSettingsState.steerSensitivity
    const retSpeed = driveSettingsState.steerReturnSpeed
    const baseMaxSteer = isScooter
      ? 0.20 + Math.pow(1 - speedRatio, 1.35) * 0.42
      : 0.145 + Math.pow(1 - speedRatio, 1.45) * 0.415
    const maxSteer = Math.min(0.64, baseMaxSteer * (0.7 + sens * 0.3))
    const targetSteer = steerInput * maxSteer
    const steerRate = steerInput ? (isScooter ? 7.8 * sens : 6.4 * sens) : (12.5 * retSpeed)
    s.steerAngle += (targetSteer - s.steerAngle) * Math.min(1, dt * steerRate)

    if (absSpeed > 0.06) {
      const wheelBase = isScooter ? 1.32 : 2.75
      const rawTurnRate = (s.speed / wheelBase) * Math.tan(s.steerAngle)
      const maxYawRate = (isScooter ? 1.45 + Math.pow(1 - speedRatio, 1.25) * 1.65 : 0.95 + Math.pow(1 - speedRatio, 1.35) * 1.45) * Math.sqrt(sens)
      const turnRate = Math.max(-maxYawRate, Math.min(maxYawRate, rawTurnRate))
      const yawDelta = turnRate * dt
      s.yaw += yawDelta
      if (!isScooter && this.carrying && Math.abs(turnRate) > 1.35 && absSpeed > 15) {
        s.comfort = Math.max(0, s.comfort - 12 * dt)
      }

      // 转向灯累计转弯角监测：规范打灯转弯 >= 42° 后回正自动熄灭并给予安全驾驶加分
      if (!isScooter && s.turnSignal !== 'none' && s.speed > 0.5) {
        this.turnAccumYaw += yawDelta
        const matchedLeft = s.turnSignal === 'left' && this.turnAccumYaw >= 0.72 && steerInput <= 0
        const matchedRight = s.turnSignal === 'right' && this.turnAccumYaw <= -0.72 && steerInput >= 0
        if (matchedLeft || matchedRight) {
          const turnedLabel = matchedLeft ? '规范打左转向灯完成左转' : '规范打右转向灯完成右转'
          s.turnSignal = 'none'
          this.turnAccumYaw = 0
          if (s.elapsed >= this.turnBonusCooldownUntil) {
            this.turnBonusCooldownUntil = s.elapsed + 12
            s.comfort = Math.min(100, s.comfort + 4)
            this.lastTurnSignalEvent = { kind: 'turn_bonus', label: turnedLabel }
          }
        }
      }
    }

    // 轻微直道回正辅助（仅偏差 <= 6° 时温和拉直，避免与玩家微调方向角力）
    if (steerInput === 0 && Math.abs(s.steerAngle) < 0.025 && s.speed > 1.5) {
      const nearestCardinal = Math.round(s.yaw / (Math.PI / 2)) * (Math.PI / 2)
      const diff = nearestCardinal - s.yaw
      if (Math.abs(diff) <= 0.105) {
        if (Math.abs(diff) < 0.002) s.yaw = nearestCardinal
        else s.yaw += diff * Math.min(1, dt * 3.8 * retSpeed)
      }
    }

    // 推进世界 XZ 坐标并贴合桥面高度
    const { fx, fz } = obbAxes(s.yaw)
    s.x += fx * s.speed * dt
    s.z += fz * s.speed * dt
    s.y = roadHeightAt(s.x, s.z)
    s.pitch = roadPitchAt(s.x, s.z, s.yaw)
    s.wheelSpin += s.speed * dt * (isScooter ? 4.2 : 2.6)

    // 3. 3D SAT OBB 精确碰撞检测；双载具均更新前方红绿灯倒计时提示，汽车模式附加闯红灯扣分、电子监控与禁占非机动车道监测
    this.resolveCollisions()
    this.checkTrafficSignals(isScooter)
    if (!isScooter) {
      this.checkTrafficCameras(dt)
      if (s.speed > 5.5 && this.laneZone === 'bike_lane' && this.roadHasBikeLane && s.elapsed >= this.bikeLaneViolationCooldown) {
        this.bikeLaneViolationCooldown = s.elapsed + 6.5
        this.penalize(8, '交规提醒：网约车请勿长期占用青绿色非机动车道！')
      }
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
          const safeWadingKmh = this.weather === 'rain' ? 22 : 30
          if (this.speedKmh <= safeWadingKmh) {
            this.tell('低速涉水，平稳通过积水深坑')
          } else {
            const severity = classifySeverity(obs.category, impactSpeed)
            s.speed *= this.weather === 'rain' ? 0.62 : 0.72
            s.impactFlashUntil = s.elapsed + 0.4
            this.recordAccident(obs, zone, impactSpeed, severity)
            this.penalize(14, `雨天/高速压过积水（${impactSpeed} km/h），车身打滑`)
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

  /** 检测前方路口红绿灯实时倒计时提示（145m 内）、红灯预警与汽车闯红灯违章行为 */
  private checkTrafficSignals(isScooter = false) {
    const s = this.state
    const { fx, fz } = obbAxes(s.yaw)
    const axis: 'x' | 'z' = Math.abs(fx) >= Math.abs(fz) ? 'x' : 'z'

    let nearestSignal: UpcomingSignalHint | null = null
    let nearestStopDist = Infinity

    for (const inter of INTERSECTIONS) {
      const dx = inter.x - s.x
      const dz = inter.z - s.z
      const dist = Math.hypot(dx, dz)
      if (dist > 155) continue

      const forward = dx * fx + dz * fz
      const lateral = Math.abs(dx * fz - dz * fx)
      const detail = signalDetailAt(inter, s.elapsed, axis)

      // 记录前方 145m 内顺行方向最近的信号灯路口（停止线约距中心 16m）
      if (forward > 6 && forward <= 155 && lateral < 18) {
        const stopDist = Math.max(0, Math.round(forward - 16))
        if (stopDist < nearestStopDist) {
          nearestStopDist = stopDist
          nearestSignal = {
            intersectionId: inter.id,
            intersectionName: inter.name,
            distance: stopDist,
            color: detail.color,
            remainingSec: detail.remainingSec,
            enforcement: inter.enforcement,
            mustStop: detail.color === 'red' || (detail.color === 'yellow' && stopDist <= 38),
          }
        }
      }

      if (dist > 34) continue
      const color = detail.color
      if (color !== 'red') continue

      // 前向红灯预警（靠近停止线 11~32m 内）
      if (!this.warning && forward > 11 && forward < 32 && lateral < 11) {
        this.warning = {
          id: inter.id,
          category: 'red_light',
          label: `${inter.name}红灯`,
          distance: Math.max(1, Math.round(forward - 10)),
        }
      }

      // 强闯红灯判定（仅汽车模式计入电子眼扣分与事故流水）：进入路口中心 12m 内且真实车速 > 12 km/h (3.3 m/s)
      const cd = this.redLightCooldown.get(inter.id) ?? 0
      if (!isScooter && dist < 12 && s.speed > 3.3 && s.elapsed >= cd) {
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
        const cam = GZ_TRAFFIC_CAMERAS.find(c => c.intersectionId === inter.id)
        if (cam) {
          this.lastCameraTrigger = {
            kind: 'red_light',
            camera: cam,
            roadName: inter.name,
            detail: `红灯亮起时以 ${kmh} km/h 越过停止线`,
          }
        }
      }
    }
    this.upcomingSignal = nearestSignal
  }

  /**
   * 广州电子监控实时检测：
   * 1) 前方 125m 电子眼语音预警播报（nearbyCamera）
   * 2) 测速电子眼抓拍超速（超出限速 +5 km/h）
   * 3) 压实线抓拍（跨越主干道中央双黄实线，或在监控路口 14~44m 导向实线区跨车道变道）
   */
  private checkTrafficCameras(dt: number) {
    const s = this.state
    const { fx, fz } = obbAxes(s.yaw)
    const kmh = this.speedKmh

    let closestAhead: NearbyCameraHint | null = null
    let nearestCamDist = Infinity
    let nearestCam: TrafficCameraPoint | null = null

    for (const cam of GZ_TRAFFIC_CAMERAS) {
      const dx = cam.x - s.x
      const dz = cam.z - s.z
      const dist = Math.hypot(dx, dz)
      if (dist < nearestCamDist) {
        nearestCamDist = dist
        nearestCam = cam
      }
      if (dist <= 125 && dist >= 8) {
        const forward = dx * fx + dz * fz
        const lateral = Math.abs(dx * fz - dz * fx)
        if (forward > 6 && lateral < 22) {
          if (!closestAhead || dist < closestAhead.distance) {
            closestAhead = { camera: cam, distance: Math.round(dist) }
          }
        }
      }

      // 测速电子眼超速抓拍（进入测速断面 16m 内，实测车速 > 限速 + 5 km/h）
      if (cam.kind === 'speed_line' && dist < 16 && kmh > cam.speedLimitKmh + 5) {
        const cdKey = `spd:${cam.id}`
        const cd = this.cameraCooldown.get(cdKey) ?? 0
        if (s.elapsed >= cd) {
          this.cameraCooldown.set(cdKey, s.elapsed + 12)
          s.impactFlashUntil = s.elapsed + 0.45
          this.penalize(10, `电子眼超速抓拍 · ${cam.name}（${kmh} km/h，限速 ${cam.speedLimitKmh}）`)
          this.lastCameraTrigger = {
            kind: 'speeding',
            camera: cam,
            roadName: cam.roadName,
            detail: `实测 ${kmh} km/h（限速 ${cam.speedLimitKmh} km/h）`,
          }
        }
      }
    }

    this.nearbyCamera = closestAhead

    // 压实线监控检测（仅在 A/B 级道路上、车速 > 10 km/h 且处于电子眼 58m 覆盖范围内触发，绝不误判掉头/起步）
    const road = roadInfoAt(s.x, s.z)
    if (!road || (road.grade !== 'A' && road.grade !== 'B') || kmh <= 10 || !nearestCam || nearestCamDist > 58) {
      this.centerLineDwell = 0
      this.lastRoadIdForLine = road?.id ?? ''
      this.lastRoadLaneSign = 0
      return
    }

    // 排除正处于路口中心转弯过渡区（距任意路口中心 < 15m 允许合法转弯）
    const inIntersectionCenter = INTERSECTIONS.some(inter => Math.hypot(inter.x - s.x, inter.z - s.z) < 16)
    if (inIntersectionCenter) {
      this.centerLineDwell = 0
      this.lastRoadLaneSign = 0
      return
    }

    const offset = road.axis === 'x' ? s.z - road.coord : s.x - road.coord
    const absOff = Math.abs(offset)

    // 情况 A：压中央双黄实线（|offset| < 1.35m 持续 0.28 秒）
    if (absOff < 1.35) {
      this.centerLineDwell += dt
      if (this.centerLineDwell >= 0.28) {
        const cdKey = `line:center:${nearestCam.id}`
        const cd = this.cameraCooldown.get(cdKey) ?? 0
        if (s.elapsed >= cd) {
          this.cameraCooldown.set(cdKey, s.elapsed + 11)
          this.centerLineDwell = 0
          s.impactFlashUntil = s.elapsed + 0.4
          this.penalize(8, `电子眼抓拍 · ${road.name} 跨越中央双黄实线！`)
          this.lastCameraTrigger = {
            kind: 'solid_line',
            camera: nearestCam,
            roadName: road.name,
            detail: '跨越道路中央双黄实线',
          }
        }
      }
    } else {
      this.centerLineDwell = Math.max(0, this.centerLineDwell - dt * 2)
    }

    // 情况 B：路口前导向实线区（距监控路口 16m ~ 44m 内跨车道实线变道，分道线位于 absOff ≈ 5.2m）
    if (nearestCam.kind === 'intersection' && nearestCamDist >= 16 && nearestCamDist <= 44 && absOff > 1.8 && absOff < 9.0) {
      const laneBand = absOff < 5.2 ? 1 : 2
      const laneKey = Math.sign(offset) * laneBand
      if (this.lastRoadIdForLine === road.id && this.lastRoadLaneSign !== 0 && this.lastRoadLaneSign !== laneKey) {
        const cdKey = `line:approach:${nearestCam.id}`
        const cd = this.cameraCooldown.get(cdKey) ?? 0
        if (s.elapsed >= cd) {
          this.cameraCooldown.set(cdKey, s.elapsed + 12)
          s.impactFlashUntil = s.elapsed + 0.4
          this.penalize(8, `电子眼抓拍 · ${nearestCam.roadName} 导向实线区违规变道！`)
          this.lastCameraTrigger = {
            kind: 'solid_line',
            camera: nearestCam,
            roadName: nearestCam.roadName,
            detail: '路口导向实线区违规变道',
          }
        }
      }
      this.lastRoadIdForLine = road.id
      this.lastRoadLaneSign = laneKey
    } else {
      this.lastRoadIdForLine = road.id
      this.lastRoadLaneSign = 0
    }
  }

  private recordAccident(obs: OBB, zone: AccidentRecord['zone'], impactSpeed: number, severity: AccidentRecord['severity']) {
    const rec: AccidentRecord = {
      id: this.nextAccidentId++,
      time: this.state.elapsed,
      road: this.roadName,
      category: obs.category,
      label: obs.label,
      entityId: obs.id,
      zone,
      impactSpeed,
      severity,
      carrying: this.carrying,
      x: Math.round(this.state.x),
      z: Math.round(this.state.z),
    }
    this.accidents = [rec, ...this.accidents]
    if (obs.category === 'traffic' || obs.category === 'parked_car' || obs.category === 'pedestrian') {
      this.lastCollisionHook = rec
    }
  }
}
