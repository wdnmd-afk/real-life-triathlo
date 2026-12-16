/**
 * 羊城落日主视觉电影级实时氛围引擎（Canvas 2D）。
 * 与 hero-gz-sunset.png 共享同一镜头变换容器，所有光源与原图地标/车灯像素级对齐：
 * 广州塔霓虹流光呼吸、九号电动车环形灯微芒、网约车红尾灯湿润倒影、猎德大桥车流光点、江面微光与晚风浮尘。
 */

interface DustParticle {
  x: number
  y: number
  vx: number
  vy: number
  r: number
  alpha: number
  phase: number
  color: string
}

interface ShimmerGlint {
  u: number
  v: number
  w: number
  speed: number
  phase: number
  color: string
}

interface BridgeCarDot {
  t: number
  speed: number
  dir: 1 | -1
  color: string
}

export class HomeAtmosphere {
  private readonly ctx: CanvasRenderingContext2D | null
  private readonly dust: DustParticle[] = []
  private readonly glints: ShimmerGlint[] = []
  private readonly bridgeDots: BridgeCarDot[] = []
  private rafId = 0
  private lastTs = 0
  private elapsed = 0
  private disposed = false

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly reducedMotion = false,
  ) {
    this.ctx = canvas.getContext('2d')
    this.initParticles()
    this.resize()
    this.rafId = requestAnimationFrame(this.loop)
  }

  resize() {
    if (this.disposed) return
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const w = Math.max(1, this.canvas.clientWidth)
    const h = Math.max(1, this.canvas.clientHeight)
    const pw = Math.round(w * dpr)
    const ph = Math.round(h * dpr)
    if (this.canvas.width !== pw || this.canvas.height !== ph) {
      this.canvas.width = pw
      this.canvas.height = ph
    }
  }

  dispose() {
    this.disposed = true
    cancelAnimationFrame(this.rafId)
  }

  private initParticles() {
    // 1. 晚风微尘（暖金 / 粉紫 / 冰青）
    const colors = ['255, 206, 132', '244, 114, 182', '103, 232, 249']
    for (let i = 0; i < 48; i++) {
      this.dust.push({
        x: Math.random(),
        y: Math.random(),
        vx: (Math.random() - 0.35) * 0.008,
        vy: -0.003 - Math.random() * 0.006,
        r: 0.9 + Math.random() * 1.9,
        alpha: 0.14 + Math.random() * 0.32,
        phase: Math.random() * Math.PI * 2,
        color: colors[i % colors.length],
      })
    }

    // 2. 珠江水面 & 潮湿路面霓虹倒影细微水波闪片
    const glintSpecs: [number, number, number, string][] = [
      // 落日水上与路面暖金倒影
      [0.33, 0.57, 0.032, '255, 168, 76'],
      [0.34, 0.65, 0.028, '255, 154, 68'],
      [0.35, 0.74, 0.036, '255, 180, 92'],
      [0.32, 0.82, 0.03, '255, 145, 62'],
      // 广州塔冰青与洋红水面倒影
      [0.502, 0.58, 0.025, '72, 229, 255'],
      [0.505, 0.69, 0.024, '232, 121, 249'],
      [0.508, 0.80, 0.028, '72, 229, 255'],
      [0.512, 0.88, 0.022, '244, 114, 182'],
      // 白色网约车红尾灯潮湿地面倒影
      [0.90, 0.76, 0.034, '255, 56, 92'],
      [0.89, 0.84, 0.04, '255, 42, 85'],
      [0.84, 0.79, 0.026, '255, 96, 120'],
      // 猎德大桥下方暖金江面反光
      [0.74, 0.55, 0.028, '255, 200, 115'],
      [0.82, 0.54, 0.024, '255, 188, 98'],
    ]
    glintSpecs.forEach(([u, v, w, color], idx) => {
      this.glints.push({
        u,
        v,
        w,
        speed: 1.4 + (idx % 4) * 0.45,
        phase: idx * 1.1,
        color,
      })
    })

    // 3. 猎德大桥桥面流动车灯光点
    for (let i = 0; i < 12; i++) {
      const dir: 1 | -1 = i % 2 === 0 ? 1 : -1
      this.bridgeDots.push({
        t: i / 12,
        speed: 0.032 + (i % 3) * 0.01,
        dir,
        color: dir === 1 ? '255, 236, 179' : '255, 86, 118',
      })
    }
  }

  private drawGlow(ctx: CanvasRenderingContext2D, cx: number, cy: number, radius: number, rgb: string, alpha: number) {
    const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, radius)
    grad.addColorStop(0, `rgba(${rgb}, ${alpha})`)
    grad.addColorStop(0.45, `rgba(${rgb}, ${alpha * 0.36})`)
    grad.addColorStop(1, `rgba(${rgb}, 0)`)
    ctx.fillStyle = grad
    ctx.beginPath()
    ctx.arc(cx, cy, radius, 0, Math.PI * 2)
    ctx.fill()
  }

  private readonly loop = (ts: number) => {
    if (this.disposed) return
    this.rafId = requestAnimationFrame(this.loop)
    if (document.hidden || !this.ctx) {
      this.lastTs = ts
      return
    }
    const dt = this.lastTs ? Math.min(0.05, (ts - this.lastTs) / 1000) : 0.016
    this.lastTs = ts
    if (!this.reducedMotion) this.elapsed += dt

    const ctx = this.ctx
    const w = this.canvas.width
    const h = this.canvas.height
    ctx.clearRect(0, 0, w, h)
    ctx.save()
    ctx.globalCompositeOperation = 'lighter'

    const t = this.elapsed
    const breathe = 0.5 + 0.5 * Math.sin(t * 1.35)
    const fastPulse = 0.5 + 0.5 * Math.sin(t * 3.2)

    // 1. 落日余晖大气微光呼吸（对齐原图太阳位置）
    this.drawGlow(ctx, w * 0.334, h * 0.492, w * 0.14, '255, 146, 62', 0.13 + breathe * 0.06)

    // 2. 广州塔“小蛮腰”流光呼吸与塔顶航空信标
    this.drawGlow(ctx, w * 0.503, h * 0.185, w * 0.055, '232, 92, 238', 0.12 + (1 - breathe) * 0.08)
    this.drawGlow(ctx, w * 0.503, h * 0.345, w * 0.052, '72, 229, 255', 0.14 + breathe * 0.09)
    this.drawGlow(ctx, w * 0.503, h * 0.032, w * 0.015, '255, 76, 128', 0.25 + fastPulse * 0.55)

    // 3. 九号电动车环形 LED 前灯微芒（精准对齐 0.605, 0.625）
    this.drawGlow(ctx, w * 0.605, h * 0.625, w * 0.042, '218, 245, 255', 0.16 + breathe * 0.08)
    this.drawGlow(ctx, w * 0.605, h * 0.625, w * 0.014, '255, 255, 255', 0.22 + breathe * 0.1)

    // 4. 白色网约 SUV 贯穿红尾灯与地面红光呼吸（对齐 0.916, 0.585）
    this.drawGlow(ctx, w * 0.916, h * 0.585, w * 0.052, '255, 48, 86', 0.16 + (1 - breathe) * 0.08)
    this.drawGlow(ctx, w * 0.895, h * 0.785, w * 0.075, '255, 42, 82', 0.1 + breathe * 0.07)

    // 5. 猎德大桥桥面流动车灯（沿桥面缓坡线性插值）
    for (const dot of this.bridgeDots) {
      if (!this.reducedMotion) {
        dot.t = (dot.t + dot.dir * dot.speed * dt + 1) % 1
      }
      const bx = w * (0.615 + dot.t * 0.375)
      const by = h * (0.514 - dot.t * 0.068)
      const glowW = Math.max(3, w * 0.0055)
      const glowH = Math.max(1.4, h * 0.0024)
      ctx.fillStyle = `rgba(${dot.color}, 0.62)`
      ctx.fillRect(bx - glowW / 2, by - glowH / 2, glowW, glowH)
      this.drawGlow(ctx, bx, by, w * 0.012, dot.color, 0.18)
    }

    // 6. 水面与湿润路面细微横向波光闪片
    for (const g of this.glints) {
      const wave = 0.5 + 0.5 * Math.sin(t * g.speed + g.phase)
      const gx = w * (g.u + Math.sin(t * 0.7 + g.phase) * 0.004)
      const gy = h * g.v
      const gw = w * g.w * (0.75 + wave * 0.5)
      const gh = Math.max(1.5, h * 0.0032)
      const grad = ctx.createLinearGradient(gx - gw, gy, gx + gw, gy)
      grad.addColorStop(0, `rgba(${g.color}, 0)`)
      grad.addColorStop(0.5, `rgba(${g.color}, ${0.14 + wave * 0.24})`)
      grad.addColorStop(1, `rgba(${g.color}, 0)`)
      ctx.fillStyle = grad
      ctx.fillRect(gx - gw, gy - gh / 2, gw * 2, gh)
    }

    // 7. 柔和漂浮晚风微尘
    for (const p of this.dust) {
      if (!this.reducedMotion) {
        p.x = (p.x + p.vx * dt + 1) % 1
        p.y = (p.y + p.vy * dt + 1) % 1
      }
      const shimmer = 0.45 + 0.55 * Math.sin(t * 1.8 + p.phase)
      ctx.fillStyle = `rgba(${p.color}, ${(p.alpha * shimmer).toFixed(3)})`
      ctx.beginPath()
      ctx.arc(p.x * w, p.y * h, p.r, 0, Math.PI * 2)
      ctx.fill()
    }

    ctx.restore()
  }
}
