import * as THREE from 'three'
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js'
import { findNodeByName } from './assetRegistry'
import type { LoadedSceneTemplate } from './assetRegistry'

// 姿态全部在车体局部空间求解。记录静止时的骨骼轴向，避免转弯累积旋转误差。
const point = (node: THREE.Object3D) => node.getWorldPosition(new THREE.Vector3())
const orientation = (node: THREE.Object3D) => node.getWorldQuaternion(new THREE.Quaternion())

// 这两款手模只有腕骨，指尖沿小臂方向伸展。按 char_common.py 的掌长把四指弯到
// 握把内侧。只在挂载时复制皮肤几何体，不修改注册表中的 A 姿势或每帧重算顶点。
function curlFingers(mesh: THREE.SkinnedMesh, female: boolean) {
  const geometry = mesh.geometry.clone()
  const pos = geometry.getAttribute('position')
  const vertex = new THREE.Vector3()
  const scale = female ? 0.86 : 0.96
  const radius = 0.029 * scale
  // 顶点保存在绑定姿态，不能从已经前倾的上半身取手腕世界坐标。
  const bindPosition = (node: THREE.Object3D) => {
    const index = mesh.skeleton.bones.indexOf(node as THREE.Bone)
    return new THREE.Vector3().setFromMatrixPosition(mesh.skeleton.boneInverses[index].clone().invert())
  }
  for (const sign of [-1, 1]) {
    const hand = findNodeByName(mesh.skeleton.bones[0], sign > 0 ? 'Hand.R' : 'Hand.L')!
    const wrist = bindPosition(hand)
    const axis = wrist.clone().sub(bindPosition(hand.parent!)).normalize()
    const inward = new THREE.Vector3(axis.y, -axis.x, 0).normalize().multiplyScalar(sign)
    for (let i = 0; i < pos.count; i++) {
      vertex.fromBufferAttribute(pos, i).sub(wrist)
      if (vertex.lengthSq() > 0.18 ** 2) continue
      const length = vertex.dot(axis) - 0.078 * scale
      if (length <= 0) continue
      const arc = length / radius
      vertex.addScaledVector(axis, Math.sin(arc) * radius - length)
        .addScaledVector(inward, (1 - Math.cos(arc)) * radius * 0.78).add(wrist)
      pos.setXYZ(i, vertex.x, vertex.y, vertex.z)
    }
  }
  geometry.computeVertexNormals()
  mesh.geometry = geometry
}

function limb(upper: THREE.Object3D, lower: THREE.Object3D, end: THREE.Object3D, pole: THREE.Vector3) {
  const origin = point(upper)
  const first = point(lower).sub(origin)
  const second = point(end).sub(point(lower))
  const a = first.length(), b = second.length()
  first.normalize()
  second.normalize()
  const parentInv = orientation(upper.parent!).invert()
  const upperRest = orientation(upper), lowerRest = orientation(lower), endRest = orientation(end)
  const axis = new THREE.Vector3(), bend = new THREE.Vector3(), dir = new THREE.Vector3()
  const q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion()

  return (target: THREE.Vector3, rotation?: THREE.Quaternion) => {
    // 余弦定理求肘/膝的弯曲平面。急转时允许手臂伸直到极限，避免关节反折。
    axis.subVectors(target, origin)
    const distance = THREE.MathUtils.clamp(axis.length(), Math.abs(a - b) + 0.001, a + b - 0.001)
    axis.normalize()
    const along = (distance * distance + a * a - b * b) / (2 * distance)
    bend.copy(pole).addScaledVector(axis, -pole.dot(axis)).normalize()
      .multiplyScalar(Math.sqrt(Math.max(0, a * a - along * along)))
    dir.copy(bend).addScaledVector(axis, along).normalize()
    q1.setFromUnitVectors(first, dir).multiply(upperRest)
    dir.copy(axis).multiplyScalar(distance - along).sub(bend).normalize()
    q2.setFromUnitVectors(second, dir).multiply(lowerRest)
    upper.quaternion.copy(parentInv).multiply(q1)
    lower.quaternion.copy(q1).invert().multiply(q2)
    end.quaternion.copy(q2).invert().multiply(rotation ?? endRest)
  }
}

export function createDriverRig(template: LoadedSceneTemplate, controls: THREE.Object3D, scooter: boolean) {
  const root = cloneSkinned(template.scene)
  const bone = (name: string) => {
    const node = findNodeByName(root, name)
    if (!node) throw new Error(`角色缺少骨骼 ${name}`)
    return node
  }
  // 车把和踏板的 L 是 +X，角色骨架的 L 是 -X。统一按车体坐标选同侧挂点。
  const anchor = (name: string) => {
    const node = findNodeByName(controls, name)
    if (!node) throw new Error(`载具缺少挂点 ${name}`)
    return controls.worldToLocal(point(node))
  }
  const hips = bone('Hips')
  const seat = scooter ? anchor('Seat').add(new THREE.Vector3(0, 0.085, 0.06)) : new THREE.Vector3(0.38, 0.72, 0.125)
  root.position.subVectors(seat, point(hips))
  const lean = scooter ? 0.37 : 0.10
  bone('Spine').rotateX(lean)
  bone('Neck').rotateX(-lean)
  root.updateMatrixWorld(true)

  const socket = bone('HelmetSocket')
  // Blender 的装备挂点继承了骨骼坐标系，先还原到车体朝向，再安装头盔。
  socket.quaternion.copy(orientation(socket.parent!)).invert()
  const steering = scooter ? findNodeByName(controls, 'Steering') : controls
  if (!steering) throw new Error('电动车缺少转向枢轴')
  if (!scooter) steering.parent!.updateMatrix()
  const wheelCenter = scooter ? anchor('Steering') : steering.position.clone().applyMatrix4(steering.parent!.matrix)
  const wheelTilt = scooter ? new THREE.Quaternion() : steering.parent!.quaternion.clone()
  const arms = [-1, 1].map(sign => {
    const side = sign < 0 ? 'L' : 'R'
    const socketSide = sign < 0 ? 'R' : 'L'
    const foot = bone(`Foot.${side}`)
    const ankle = scooter
      ? anchor(`Foot.${socketSide}`).add(new THREE.Vector3(0, point(foot).y - root.position.y, -0.06))
      : new THREE.Vector3(0.38 + sign * 0.135, 0.29, 0.74)
    limb(bone(`UpperLeg.${side}`), bone(`LowerLeg.${side}`), foot, new THREE.Vector3(sign * 0.12, 0.7, 1))(ankle)
    const hand = bone(`Hand.${side}`)
    // 汽车模式放低手肘极向量，自然贴合方向盘两侧 9:30 / 2:30 位置，避免僵直手臂突兀横穿第一人称画面
    const elbowPole = scooter ? new THREE.Vector3(sign * 0.48, -1, -0.2) : new THREE.Vector3(sign * 0.52, -1.35, -0.45)
    const solve = limb(bone(`UpperArm.${side}`), bone(`LowerArm.${side}`), hand, elbowPole)
    const grip = scooter ? findNodeByName(steering, `Grip.${socketSide}`) : null
    if (scooter && !grip) throw new Error('电动车缺少握把挂点')
    // v005 方向盘轮缘半径 0.168m，手掌自然轻搭 9 点半与 2 点半轮缘。
    const palm = grip ? grip.position.clone() : new THREE.Vector3(sign * 0.162, -0.018, 0)
    const wrist = new THREE.Vector3(), rotation = new THREE.Quaternion()
    const handRest = orientation(hand)
    const handAxis = point(hand).sub(point(hand.parent!)).normalize()
    const handPose = new THREE.Quaternion().setFromUnitVectors(handAxis, new THREE.Vector3(0, scooter ? 0 : 0.24, 1).normalize()).multiply(handRest)
    if (scooter) handPose.premultiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), sign * Math.PI / 2))
    palm.add(new THREE.Vector3(scooter ? 0 : sign * 0.032, scooter ? 0.026 : -0.02, -0.073))
    return (turn: THREE.Quaternion) => {
      wrist.copy(palm).applyQuaternion(turn).add(wheelCenter)
      solve(wrist, rotation.multiplyQuaternions(turn, handPose))
    }
  })

  // 两款角色都是一个皮肤分多个材质。复用同一套骨矩阵，避免按材质更新几十次骨纹理。
  const parts: { mesh: THREE.SkinnedMesh; arms: boolean; upper: boolean }[] = []
  let skeleton: THREE.Skeleton | undefined
  root.traverse(mesh => {
    if (!(mesh instanceof THREE.SkinnedMesh)) return
    skeleton ??= mesh.skeleton
    mesh.skeleton = skeleton
    mesh.frustumCulled = false
    const name = (Array.isArray(mesh.material) ? mesh.material[0] : mesh.material).name
    if (name === 'MaleBodySkin' || name === 'FemaleBodySkin') curlFingers(mesh, name === 'FemaleBodySkin')
    // GLB 按材质拆件，第一人称不渲染头发、脸、下肢与背后的衣物。
    const arms = /BodySkin|Jacket/.test(name)
    parts.push({ mesh, arms, upper: !/Cargo|Shoe/.test(name) })
  })
  if (!skeleton) throw new Error('角色缺少蒙皮')
  const turn = new THREE.Quaternion()
  let lastAngle = Infinity
  let lastFirst: boolean | undefined
  return {
    root, socket,
    update(first: boolean, angle: number) {
      if (first !== lastFirst) {
        for (const part of parts) part.mesh.visible = first ? part.arms : scooter || part.upper
        socket.visible = !first
        lastFirst = first
      }
      if (Math.abs(angle - lastAngle) < 0.001) return
      lastAngle = angle
      turn.copy(wheelTilt).multiply(steering.quaternion)
      for (const pose of arms) pose(turn)
    },
    dispose() { skeleton?.dispose() },
  }
}
