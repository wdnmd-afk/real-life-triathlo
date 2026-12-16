'''在 Blender 后台生成 02 号外卖踏板车，原点、单位和枢轴见执行单 08。'''

import json
from math import cos, exp, pi, radians, sin, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


if not bpy.app.background:
    raise RuntimeError('仅在独立的 Blender 后台进程中运行，以免影响已打开的场景')

base = Path(__file__).resolve().parents[2] / '.data/art/gz-scooter-02'
version = 1
while (base / f'v{version:03}').exists():
    version += 1
out = base / f'v{version:03}'
out.mkdir(parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
RADIUS = .23
FRONT, REAR = -.63, .63
SIDES = (-1, 1)


def material(name, color, metallic=0, roughness=.45, glow=0):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    rgba = tuple((int(color[i:i+2], 16) / 255) ** 2.2 for i in (0, 2, 4)) + (1,)
    mat.diffuse_color = rgba
    shader.inputs['Base Color'].default_value = rgba
    shader.inputs['Metallic'].default_value = metallic
    shader.inputs['Roughness'].default_value = roughness
    if glow:
        shader.inputs['Emission Color'].default_value = rgba
        shader.inputs['Emission Strength'].default_value = glow
    return mat


paint = material('Basalt metallic', '39393D', .54, .36)
trim = material('Graphite satin', '202023', .33, .36)
black = material('Moulded plastic', '161619', .08, .46)
rubber = material('Rubber', '1E1D20', 0, .74)
leather = material('Seat vinyl', '282628', .01, .55)
alloy = material('Gunmetal', '535258', .75, .29)
chrome = material('Aluminium', 'BDCAD2', .84, .22)
mirror = material('Mirror', 'A7C1D3', .88, .12)
glass = material('Tinted lens', '091421', .28, .13)
gold = material('Yellow oxford', 'F5BD00', 0, .78)
webbing = material('Woven tape', '181719', 0, .8)
amber = material('Amber reflector', 'E97C09', .23, .31, .1)
red = material('Stop lens', 'FF202C', .14, .23, 1.1)
led = material('Daylight LED', 'D1E5FF', .1, .2, 2.5)
silver = material('Reflective tape', 'C5C3C4', .28, .47)


def link(name, data=None, pos=(0, 0, 0), parent=None):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    ob.parent = parent
    # 制作时统一用整车坐标，文件中使用相对轮心或铰链的局部坐标。
    ob.location = Vector(pos) - (parent.matrix_world.translation if parent else Vector())
    if data is None:
        ob.empty_display_size = .035
        bpy.context.view_layer.update()
    return ob


root = link('Scooter02')
steer = link('Steering', pos=(0, -.448, .91), parent=root)
front = link('FrontWheel', pos=(0, FRONT, RADIUS), parent=steer)
rear = link('RearWheel', pos=(0, REAR, RADIUS), parent=root)
stand = link('Stand', pos=(0,.275,.164),parent=root)
Y = .741
cargo = link('CargoBox', pos=(0,Y,.702), parent=root)
lid = link('Lid', pos=(0,Y+.228,1.037), parent=cargo)


def mesh(name, verts, faces, mat, parent=root, pos=(0, 0, 0), smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.materials.append(mat)
    data.update()
    if smooth:
        for face in data.polygons:
            face.use_smooth = True
    return link(name, data, pos, parent)


def box(name, center, size, mat, radius=0, parent=root, tilt=0, steps=3):
    a, b, c = (d * .5 for d in size)
    verts = [(x, y, z) for z in (-c, c) for x, y in [(-a,-b), (a,-b), (a,b), (-a,b)]]
    ob = mesh(name, verts, [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)], mat, parent, center)
    if radius:
        bevel = ob.modifiers.new('Soft edges', 'BEVEL')
        bevel.width = min(radius, a*.99, b*.99, c*.99)
        bevel.segments = steps
        bevel.harden_normals = True
    ob.rotation_euler.x = tilt
    return ob


def surface(name, rings, mat, parent=root, closed=False):
    n, k = len(rings[0]), len(rings)
    faces = []
    for j in range(k if closed else k-1):
        a, b = j*n, ((j+1) % k)*n
        for i in range(n):
            t = (i+1) % n
            faces.append((a+i, a+t, b+t, b+i))
    if not closed:
        faces.extend([tuple(reversed(range(n))), tuple(range((k-1)*n, k*n))])
    ob = mesh(name, [v for ring in rings for v in ring], faces, mat, parent, smooth=True)
    if not closed:
        for i in (-1, -2):
            ob.data.polygons[i].use_smooth = False
    return ob


def signed(x, p):
    return abs(x)**p * (1 if x >= 0 else -1)


def shell(name, sections, mat, parent=root, power=.72, n=32):
    # 以不同高度的圆角截面控制车壳收腰。
    loop = [(signed(cos(tau*i/n), power), signed(sin(tau*i/n), power)) for i in range(n)]
    return surface(name, [[(a*x, y+b*t, z) for x, t in loop] for z, y, a, b in sections], mat, parent)


def rod(name, p, q, r, mat, parent=root, n=12):
    p, q = Vector(p), Vector(q)
    rot = (q-p).to_track_quat('Z', 'Y')
    ring = [rot @ Vector((r*cos(tau*i/n), r*sin(tau*i/n), 0)) for i in range(n)]
    return surface(name, [[v+c for v in ring] for c in (p,q)], mat, parent)


def tube(name, points, r, mat, parent=root, n=7):
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        tangent = (pts[min(i+1, len(pts)-1)] - pts[max(0, i-1)]).normalized()
        # 传递截面方向，防止在螺旋弹簧和弯管的拐点处扭转。
        u = tangent.orthogonal().normalized() if i == 0 else (u - u.dot(tangent)*tangent).normalized()
        v = tangent.cross(u)
        rings.append([p + r*(cos(tau*j/n)*u + sin(tau*j/n)*v) for j in range(n)])
    return surface(name, rings, mat, parent)


def ring(name, center, radius, thickness, mat, parent, axis='X', count=48, sections=8):
    c = Vector(center)
    rot = Vector((0,0,1)).rotation_difference(Vector((1,0,0) if axis == 'X' else (0,-1,0)))
    loops = []
    for j in range(sections):
        a = tau*j/sections
        d = radius + thickness*cos(a)
        loops.append([c + rot @ Vector((d*cos(tau*i/count), d*sin(tau*i/count), thickness*sin(a))) for i in range(count)])
    return surface(name, loops, mat, parent, True)


def oval(name, center, radii, mat, parent=root, tilt=0, power=.8, n=20):
    # 从圆角截面做皮壳，不使用非均匀物体缩放，消除导出后的轴向偏差。
    rx, ry, rz = radii
    sections = []
    for j in range(1,12):
        a = pi*(j/12-.5)
        sections.append((rz*signed(sin(a),power),0,rx*cos(a)**power,ry*cos(a)**power))
    ob = shell(name,sections,mat,parent,power,n)
    ob.location += Vector(center)
    ob.rotation_euler.x = tilt
    return ob


def wheel(y, pivot, support):
    z = RADIUS

    def axle(x1, x2, radius, mat, parent=pivot):
        rod('Axle', (x1,y,z), (x2,y,z), radius, mat, parent, 36)

    ring('Tyre', (0,y,z), .181, .049, rubber, pivot, count=64, sections=16)
    ring('Cast rim', (0,y,z), .142, .018, trim, pivot, sections=10)
    for s in SIDES:
        ring('Bead', (s*.036,y,z), .151, .004, black, pivot, sections=5)
        ring('Rim cut', (s*.021,y,z), .14, .003, alloy, pivot, sections=6)
        for i in range(32):
            path = []
            for j in range(5):
                a = tau*(i+.25*s)/32 + .005*j*j
                b = .045 + j*.29
                r = .181 + .0486*cos(b)
                path.append((s*.048*sin(b), y+r*cos(a), z+r*sin(a)))
            tube('Chevron tread', path, .00135, black, pivot, 5)
    axle(-.043,.043,.046,trim)
    if pivot == rear:
        axle(-.041,.041,.12,trim)
        for s in SIDES:
            ring('Motor trim', (s*.042,y,z),.102,.003,alloy,pivot,sections=5)
            for i in range(8):
                a = tau*i/8
                rod('Hub screw', (s*.04,y+.086*cos(a),z+.086*sin(a)), (s*.044,y+.086*cos(a),z+.086*sin(a)),.004,chrome,pivot,6)
    else:
        for i in range(5):
            a = tau*i/5 + .26
            for d in SIDES:
                rod('Split spoke', (d*.012,y+.032*cos(a),z+.032*sin(a)), (d*.012,y+.144*cos(a+d*.035),z+.144*sin(a+d*.035)),.011,trim,pivot,8)
        axle(.048,.054,.099,chrome)
        axle(.054,.057,.065,trim)
        for i in range(24):
            a = tau*i/24
            for r in (.079,.091):
                rod('Disc vent',(.054,y+r*cos(a),z+r*sin(a)),(.0546,y+r*cos(a),z+r*sin(a)),.0028,trim,pivot,6)
        box('Caliper', (.059,y+.075,z+.036), (.047,.043,.078), trim, .012, support, -.35)
        for h in (.025,.062):
            rod('Caliper bracket',(.086,y+.004,z+h),(.079,y+.074,z+h),.009,trim,support,8)
            rod('Caliper bolt',(.079,y+.069,z+h),(.088,y+.069,z+h),.006,chrome,support,6)
    axle(-.103,.103,.014,chrome,support)
    for s in SIDES:
        rod('Wheel nut', (s*.093,y,z),(s*.109,y,z),.014,chrome,support,6)
        rod('Axle inset',(s*.109,y,z),(s*.11,y,z),.007,trim,support,8)


wheel(FRONT,front,steer)
wheel(REAR,rear,root)


def mudguard(y, start, end, parent):
    loops = []
    for i in range(25):
        a = radians(start+(end-start)*i/24)
        cross = [(-.071,.224),(-.066,.247),(-.05,.257),(0,.262),(.05,.257),(.066,.247),(.071,.224),(.064,.224),(.048,.246),(0,.251),(-.048,.246),(-.064,.224)]
        loops.append([(x,y+r*sin(a),RADIUS+r*cos(a)) for x,r in cross])
    return surface('Fender', loops, paint, parent)


mudguard(FRONT,-48,76,steer)
mudguard(REAR,-76,98,root)
for s in SIDES:
    x = s*.086
    rod('Fork', (x,FRONT-.004,.208),(x,-.59,.398),.022,trim,steer)
    rod('Fork seal',(x,-.595,.38),(x,-.589,.403),.024,black,steer)
    rod('Stanchion',(x,-.59,.397),(x,-.548,.599),.015,chrome,steer)
    box('Fork reflector', (s*.107,-.611,.313),(.008,.023,.061),amber,.003,steer,-.2)
    box('Swingarm', (x,.425,.246),(.068,.477,.069),trim,.023,tilt=-.073)
    box('Swingarm recess', (s*.12,.461,.242),(.006,.273,.038),black,.003,tilt=-.073)
    rod('Swingarm cap',(x,.63,.23),(s*.132,.63,.23),.032,trim)
    rod('Axle cover',(s*.131,.63,.23),(s*.139,.63,.23),.022,black)
    rod('Shock', (s*.122,.608,.251),(s*.122,.501,.602), .016, trim)
    coil = []
    for i in range(81):
        a = tau*i/10
        coil.append((s*.122+.024*cos(a), .587-.074*i/80+.023*sin(a), .32+.24*i/80+.007*sin(a)))
    tube('Spring',coil,.0055,trim,root,7)
    for y,z in [(.608,.251),(.501,.602)]:
        rod('Shock mount',(x,y,z),(s*.147,y,z),.023,black)
        rod('Bolt',(s*.146,y,z),(s*.15,y,z),.011,alloy,root,6)
rod('Fork crown',(-.099,-.55,.569),(.099,-.55,.569),.031,trim,steer)

# 平踏板与电池舱在轮胎回转包络之外，中央留出上下车的缺口。
shell('Battery tray', [(.125,-.045,.128,.248),(.14,-.049,.155,.275),
      (.205,-.051,.176,.301),(.223,-.051,.174,.303)],trim,power=.32)
shell('Deck edge',[(.199,-.051,.175,.301),(.211,-.051,.18,.305),
      (.229,-.05,.18,.302),(.234,-.05,.171,.3)],paint,power=.3)
shell('Step mat',[(.231,-.052,.171,.296),(.241,-.052,.164,.286)],rubber,power=.32)
for s in SIDES:
    link('Foot.L' if s>0 else 'Foot.R',pos=(s*.108,-.123,.245),parent=root)
    for k in range(13):
        y = -.239+k*.023
        tube('Grip rib',[(s*.033,y,.241),(s*.082,y+.012,.241),(s*.139,y,.241)],.002,trim,root,5)
    rod('Frame rail',(s*.102,.135,.19),(s*.102,.362,.51),.028,trim)
    rod('Footrest pin',(s*.118,.187,.26),(s*.166,.187,.26),.016,chrome)
    box('Folded peg',(s*.162,.242,.282),(.028,.15,.033),alloy,.009,tilt=.61)
    tube('Stand leg',[(s*.073,.275,.164),(s*.087,.275,.117),
         (s*.114,.25,.025),(s*.119,.245,.011)],.011,trim,stand,10)
    box('Stand foot',(s*.119,.248,.006),(.034,.054,.012),black,.005,stand)
rod('Stand pivot',(-.109,.275,.164),(.109,.275,.164),.019,trim,stand)
rod('Pivot mount',(0,.22,.187),(0,.28,.173),.032,trim)
tube('Stand kick',[(.113,.25,.022),(.143,.291,.027),(.153,.39,.018)],.009,trim,stand)
box('Kick tip',(.154,.39,.018),(.035,.058,.014),rubber,.006,stand)

shell('Seat column',[(.15,.183,.115,.08),(.226,.189,.167,.201),
      (.246,.196,.172,.188),(.272,.21,.173,.168),(.327,.212,.17,.152),
      (.41,.218,.155,.158),(.512,.240,.16,.199),(.582,.259,.162,.241),
      (.624,.253,.149,.257),(.648,.249,.124,.241)],trim,power=.51)
shell('Rear cowl',[(.342,.253,.145,.1),(.356,.255,.167,.135),
      (.384,.261,.179,.143),(.475,.284,.189,.163),(.565,.321,.192,.211),
      (.61,.351,.189,.269),(.635,.342,.18,.297),(.652,.314,.159,.285),
      (.666,.287,.132,.228)],paint,power=.51,n=48)
box('Seat release',(0,.018,.574),(.075,.024,.032),black,.01,tilt=.27)
shell('Saddle pan',[(.62,.195,.115,.22),(.631,.203,.155,.252),
      (.658,.226,.169,.272),(.681,.233,.15,.256)],black,power=.55)

# 纵向截面分别控制座面和底边，骑手在凹面最低处，圆角靠背为后箱让位。
seat_profile = [(-.062,.027,.642,.684),(-.055,.068,.636,.713),
    (-.031,.103,.634,.741),(.011,.126,.635,.756),(.046,.136,.636,.759),
    (.11,.147,.64,.755),(.171,.154,.645,.75),(.236,.16,.655,.754),
    (.295,.168,.662,.77),(.353,.17,.669,.789),(.418,.167,.676,.796),
    (.462,.15,.68,.792),(.485,.113,.687,.777),(.494,.064,.697,.755)]
seat_sections = []
for y,w,b,t in seat_profile:
    section = []
    for i in range(36):
        a = tau*i/36
        section.append((w*signed(cos(a),.64),y,(t+b)/2-(t-b)*signed(sin(a),.57)/2))
    seat_sections.append(section)
surface('Saddle',seat_sections,leather)
for k in (4,9):
    tube('Upholstery seam',seat_sections[k][16:]+seat_sections[k][:3],.0013,alloy,n=5)
link('Seat', pos=(0,.17,.75),parent=root)
for s in SIDES:
    tube('Carrier stay',[(s*.142,.399,.596),(s*.17,.453,.612),
         (s*.187,.528,.683),(s*.187,.91,.683)],.012,alloy)
    rod('Rack brace',(s*.111,.51,.583),(s*.183,.784,.68),.012,trim)
    rod('Plate strut',(s*.049,.634,.67),(s*.049,.764,.565),.007,trim)
    rod('Tail stalk',(0,.766,.651),(s*.16,.766,.651),.009,black)
    oval('Rear signal',(s*.165,.766,.651),(.04,.021,.015),trim)
    oval('Rear signal lens',(s*.168,.779,.651),(.029,.012,.011),amber)
box('Tail bezel',(0,.788,.655),(.218,.057,.055),black,.02)
box('Brake lens',(0,.817,.659),(.201,.016,.031),red,.007)
box('Plate',(0,.779,.537),(.183,.009,.093),trim,.004,tilt=.36)

# 前围下部收进踏板，前轮上方再向前探出。主灯不属于转向组。
shell('Leg shield inner',[(.143,-.246,.12,.077),(.185,-.266,.158,.092),
      (.236,-.285,.176,.088),(.267,-.307,.178,.066),(.421,-.362,.174,.065),
      (.536,-.426,.174,.084),(.61,-.458,.169,.102),(.671,-.456,.15,.092),
      (.846,-.411,.145,.09),(.9,-.406,.141,.088),(.932,-.416,.117,.076),
      (.948,-.427,.092,.064)],black,power=.46)
apron = [(.168,-.294,.119,.05),(.2,-.309,.16,.052),(.254,-.323,.174,.05),
         (.408,-.389,.18,.058),(.478,-.432,.182,.078),(.515,-.497,.183,.132),
         (.534,-.528,.184,.159),(.56,-.532,.185,.16),(.594,-.531,.182,.157),
         (.643,-.514,.163,.15),(.702,-.5,.157,.137),(.81,-.464,.151,.126),
         (.895,-.436,.146,.112),(.923,-.432,.135,.095),(.94,-.434,.116,.08),
         (.95,-.44,.081,.057)]
shell('Front apron',apron,paint,power=.61,n=48)
for s in SIDES:
    tube('Panel joint',[(s*w,y,z) for z,y,w,d in apron[2:-1]],.002,trim,n=5)
    rod('Indicator mount',(s*.125,-.598,.587),(s*.169,-.628,.587),.014,trim)
    oval('Indicator shell',(s*.17,-.627,.587),(.044,.025,.019),black)
    oval('Indicator lens',(s*.17,-.644,.587),(.037,.012,.013),alloy)
    oval('Turn signal',(s*.17,-.652,.587),(.024,.006,.0075),amber,n=12)
    for k in range(5):
        box('Air vent',(s*.109,-.482+.014*k,.468-.017*k),(.075,.029,.009),black,.003,tilt=.15,steps=1)
    tube('Brake line',[(s*.075,-.537,.561),(s*.092,-.518,.475),
         (s*.092,-.514,.385),(s*.081,-.546,.284)],.0035,black,steer)

lamp_tilt = -.43
lamp_center = Vector((0,-.654,.695))
lamp_rot = Matrix.Rotation(lamp_tilt,3,'X')


def lamp_point(depth, height=0):
    return lamp_center + lamp_rot @ Vector((0,-depth,height))


rod('Headlight seat',lamp_point(-.059),lamp_point(.004),.086,trim,n=56)
rod('Lens recess',lamp_point(.004),lamp_point(.011),.079,glass,n=56)
for name,depth,r,t,mat in [('Bezel',.005,.081,.006,black),('Chrome lip',.011,.072,.003,chrome),
                           ('Halo',.012,.064,.006,led),('Inner lip',.012,.055,.003,alloy)]:
    bezel = ring(name,(0,0,0),r,t,mat,root,'Y',count=56)
    bezel.rotation_euler.x = lamp_tilt
    bezel.location = lamp_point(depth)
for h in (-.023,.023):
    oval('Reflector',lamp_point(.012,h),(.04,.007,.022),alloy,tilt=lamp_tilt,power=.6)
    oval('Projector',lamp_point(.017,h),(.032,.008,.017),mirror,tilt=lamp_tilt,power=.58)
    box('Lens facet',lamp_point(.025,h),(.034,.002,.006),silver,.0008,tilt=lamp_tilt,steps=1)
box('Lens divider',lamp_point(.017),(.102,.013,.008),black,.003,tilt=lamp_tilt)
rod('Head tube',(0,-.549,.565),(0,-.426,.992),.033,black,steer,24)
rod('Neck collar',(0,-.447,.932),(0,-.434,.969),.049,trim,steer,24)

shell('Instrument housing',[(.963,-.481,.052,.061),(.977,-.484,.082,.071),
      (1.014,-.497,.09,.066),(1.063,-.511,.082,.051),
      (1.078,-.517,.069,.036)],black,steer,power=.45)
box('Instrument visor',(0,-.55,1.033),(.146,.026,.085),glass,.012,steer,.27)
box('Instrument bezel',(0,-.437,1.03),(.149,.024,.091),trim,.011,steer,.66)
box('LCD',(0,-.426,1.039),(.127,.009,.072),glass,.004,steer,.66)

for s in SIDES:
    def handle(x):
        return (s*x, -.484 + .22*x, 1.018 + .024*x)

    tube('Swept bar',[(0,-.431,.969),(s*.058,-.433,.969),(s*.087,-.445,.98),
         (s*.128,-.453,1.012),handle(.15),handle(.346)],.013,trim,steer,12)
    rod('Grip',handle(.224),handle(.344),.018,rubber,steer,20)
    for x in (.225,.235,.332,.341):
        rod('Grip rib',handle(x),handle(x+.003),.019,black,steer,16)
    rod('Bar end',handle(.344),handle(.356),.016,chrome,steer,20)
    rod('Bar end screw',handle(.356),handle(.357),.007,trim,steer,6)
    link('Grip.L' if s>0 else 'Grip.R',pos=handle(.284),parent=steer)
    rod('Control pod',handle(.176),handle(.225),.032,black,steer,16)
    box('Switch',(s*.203,-.411,1.016),(.026,.013,.013),trim,.005,steer)
    box('Brake perch',(s*.182,-.469,1.022),(.053,.058,.029),trim,.009,steer)
    tube('Brake lever',[(s*.182,-.486,1.021),(s*.21,-.508,1.019),
         (s*.252,-.514,1.016),(s*.314,-.501,1.007),(s*.339,-.49,1.002)],.0058,chrome,steer,10)
    oval('Lever end',(s*.339,-.49,1.002),(.009,.009,.009),chrome,steer,n=10)
    tube('Cable',[(s*.176,-.49,1.018),(s*.144,-.51,1.001),
         (s*.107,-.516,.971),(s*.024,-.484,.938)],.004,black,steer)
    tube('Mirror stem',[(s*.174,-.478,1.027),(s*.182,-.483,1.105),
         (s*.188,-.487,1.119),(s*.298,-.489,1.198)],.0054,trim,steer,10)
    rod('Mirror collar',(s*.175,-.478,1.035),(s*.18,-.482,1.077),.011,black,steer)
    rod('Mirror bush',(s*.255,-.489,1.167),(s*.305,-.489,1.203),.011,black,steer)
    for name,dy,w,d,h,mat in [('Mirror case',0,.079,.027,.047,trim),
                             ('Mirror glass',.023,.07,.005,.039,mirror)]:
        ob = oval(name,(s*(.326-dy*.25),-.49+dy,1.215),(w,d,h),mat,steer,power=.62)
        ob.rotation_euler.y = -s*.19
        ob.rotation_euler.z = s*.25

rod('Phone arm',(.121,-.446,1.008),(.119,-.409,1.087),.01,trim,steer)
oval('Cradle joint',(.119,-.409,1.087),(.019,.019,.019),black,steer,n=12)
box('Phone cradle',(.119,-.405,1.105),(.069,.022,.101),black,.01,steer,.58)
box('Cradle grip',(.119,-.395,1.112),(.058,.006,.09),rubber,.002,steer,.58)
for s in SIDES:
    for d in SIDES:
        box('Clamp',(.119+s*.036,-.399-d*.023,1.109+d*.035),(.013,.036,.028),trim,.005,steer,.58)
rod('Clamp knob',(.119,-.376,1.066),(.119,-.363,1.045),.012,black,steer)

# 软质外卖保温箱与后货架外框：保留独立内腔、布面几何褶皱、包边、反光条、侧边织带与提手。
def soft_wall(name, center, u, v, n, u_len, v_len, mat, parent=cargo, seed=0.0, bulge=.0075, crease=.0072, nu=12, nv=9, strap_u=()):
    c, u, v, n = Vector(center), Vector(u).normalized(), Vector(v).normalized(), Vector(n).normalized()
    verts, faces = [], []
    for j in range(nv + 1):
        tv = j / nv
        sv = (tv - .5) * v_len
        for i in range(nu + 1):
            tu = i / nu
            su = (tu - .5) * u_len
            # 四边位移归零，保证布面紧贴黑色包边不漏缝。
            edge = sin(pi * tu) * sin(pi * tv)
            # 模拟牛津布绷紧时的对角软折痕、织带压痕与底部微鼓。
            diag = sin((tu * 2.2 + tv * 1.8 + seed) * pi) * .6 + sin((tu * 3.9 - tv * 2.5 - seed) * pi) * .35
            pinch = exp(-((tu - .26) ** 2 + (tv - .36) ** 2) * 16) * -.55
            belt = sum(exp(-((su - pos) / .028) ** 2) for pos in strap_u) * -.0048
            disp = edge * (bulge * (1.2 - .5 * tv) + crease * (diag + pinch) + belt)
            verts.append(c + su * u + sv * v + disp * n)
    cols = nu + 1
    for j in range(nv):
        for i in range(nu):
            a, b = j * cols + i, (j + 1) * cols + i
            faces.append((a, a + 1, b + 1, b))
    return mesh(name, verts, faces, mat, parent, smooth=True)


def strap_strip(name, points, width, thick, mat, parent=cargo):
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(0, i - 1)]).normalized()
        side = Vector((0, 1, 0)) if abs(t.y) < .7 else Vector((1, 0, 0))
        u = (side - side.dot(t) * t).normalized()
        v = t.cross(u).normalized()
        hw, ht = width * .5, thick * .5
        rings.append([p - hw * u - ht * v, p + hw * u - ht * v, p + hw * u + ht * v, p - hw * u + ht * v])
    return surface(name, rings, mat, parent)


# 后货架支撑外框，使软箱底部与织带固定在真实管架上。
hx, hy = .246, .228
z0, z1 = .702, 1.037
zm, bh = (z0 + z1) * .5, z1 - z0
rack_z = .690
for s in SIDES:
    rod('Rack rail', (s * hx, Y - hy + .004, rack_z), (s * hx, Y + hy - .004, rack_z), .0095, trim, root, 10)
    rod('Rack end', (-hx, Y + s * (hy - .004), rack_z), (hx, Y + s * (hy - .004), rack_z), .0095, trim, root, 10)
    rod('Rack strut', (s * .187, Y - .14, .683), (s * hx, Y - .14, rack_z), .008, trim, root, 8)
    rod('Rack strut', (s * .187, Y + .13, .683), (s * hx, Y + .13, rack_z), .008, trim, root, 8)
for ry in (Y - .10, Y + .09):
    rod('Rack cross', (-hx, ry, rack_z), (hx, ry, rack_z), .008, trim, root, 8)
box('Rack plate', (0, Y, .696), (.435, .418, .01), trim, .004, steps=1)

# 软箱底座与隔热内胆（留出真实开口内腔，内壁用哑光金属灰衬托箱内纵深）。
box('Base protector', (0, Y, z0 + .009), (hx * 2 + .004, hy * 2 + .004, .018), black, .006, cargo, steps=2)
box('Liner base', (0, Y, z0 + .022), (hx * 2 - .046, hy * 2 - .048, .016), silver, .005, cargo, steps=1)
for s in SIDES:
    box('Liner side', (s * (hx - .022), Y, zm + .004), (.014, hy * 2 - .044, bh - .028), alloy, .003, cargo, steps=1)
    box('Liner end', (0, Y + s * (hy - .022), zm + .004), (hx * 2 - .044, .014, bh - .028), alloy, .003, cargo, steps=1)
    box('Wall backing side', (s * (hx - .011), Y, zm), (.010, hy * 2 - .016, bh - .014), black, .002, cargo, steps=1)
    box('Wall backing end', (0, Y + s * (hy - .011), zm), (hx * 2 - .016, .010, bh - .014), black, .002, cargo, steps=1)
    box('Top rim side', (s * (hx - .014), Y, z1 - .006), (.030, hy * 2 + .004, .013), black, .003, cargo, steps=1)
    box('Top rim end', (0, Y + s * (hy - .014), z1 - .006), (hx * 2 + .004, .030, .013), black, .003, cargo, steps=1)

# 四面亮黄色牛津布软壁，带自然几何褶皱与侧边织带压痕。
soft_wall('Bag front', (0, Y - hy, zm), (1, 0, 0), (0, 0, 1), (0, -1, 0), hx * 2 - .01, bh - .016, gold, cargo, .35)
soft_wall('Bag rear', (0, Y + hy, zm), (-1, 0, 0), (0, 0, 1), (0, 1, 0), hx * 2 - .01, bh - .016, gold, cargo, 1.15)
soft_wall('Bag left', (hx, Y, zm), (0, 1, 0), (0, 0, 1), (1, 0, 0), hy * 2 - .01, bh - .016, gold, cargo, 2.05, strap_u=(-.132, .128))
soft_wall('Bag right', (-hx, Y, zm), (0, -1, 0), (0, 0, 1), (-1, 0, 0), hy * 2 - .01, bh - .016, gold, cargo, 2.75, strap_u=(-.128, .132))

# 四角与上下边缘黑色包边滚条，以及拉链轨与拉头。
for sx in SIDES:
    for sy in SIDES:
        rod('Corner piping', (sx * (hx + .001), Y + sy * (hy + .001), z0 + .006),
            (sx * (hx + .001), Y + sy * (hy + .001), z1), .0105, black, cargo, 8)
for s in SIDES:
    rod('Bottom piping side', (s * (hx + .001), Y - hy, z0 + .007), (s * (hx + .001), Y + hy, z0 + .007), .009, black, cargo, 8)
    rod('Bottom piping end', (-hx, Y + s * (hy + .001), z0 + .007), (hx, Y + s * (hy + .001), z0 + .007), .009, black, cargo, 8)
    box('Collar band side', (s * (hx + .002), Y, z1 - .012), (.012, hy * 2 + .008, .026), black, .003, cargo, steps=1)
    box('Collar band end', (0, Y + s * (hy + .002), z1 - .012), (hx * 2 + .008, .012, .026), black, .003, cargo, steps=1)
    # 侧边拉链齿线与前角拉链头。
    box('Zipper side', (s * (hx + .005), Y, z1 - .004), (.007, hy * 2 - .016, .009), trim, .002, cargo, steps=1)
    box('Zipper slider', (s * (hx + .009), Y - hy + .044, z1 - .005), (.010, .015, .013), alloy, .002, cargo, steps=1)
    rod('Zipper pull', (s * (hx + .012), Y - hy + .044, z1 - .011), (s * (hx + .013), Y - hy + .048, z1 - .044), .004, black, cargo, 6)
box('Zipper front', (0, Y - hy - .005, z1 - .004), (hx * 2 - .016, .007, .009), trim, .002, cargo, steps=1)

# 前后面高可见度银色反光条（紧贴箱壁上沿）。
for sy in SIDES:
    y_ref = Y + sy * (hy + .0045)
    box('Reflector trim', (0, y_ref - sy * .001, .964), (hx * 2 - .022, .004, .052), black, .0015, cargo, steps=1)
    box('Reflector strip', (0, y_ref, .964), (hx * 2 - .024, .004, .044), silver, .0015, cargo, steps=1)

# 左右侧面双条竖向黑织带、插扣与横向侧提手，底端绕过货架边杆固定。
for s in SIDES:
    for dy in (-.132, .128):
        strap_strip('Side strap', [
            (s * (hx - .012), Y + dy, rack_z - .009),
            (s * (hx + .006), Y + dy, rack_z + .004),
            (s * (hx + .007), Y + dy, z0 + .026),
            (s * (hx + .009), Y + dy, zm),
            (s * (hx + .007), Y + dy, z1 - .028),
            (s * (hx - .002), Y + dy, z1 - .016),
        ], .034, .0065, webbing, cargo)
        for bz in (.775, .958):
            box('Strap buckle', (s * (hx + .011), Y + dy, bz), (.012, .042, .036), black, .003, cargo, steps=1)
            box('Buckle bar', (s * (hx + .015), Y + dy, bz), (.005, .034, .008), trim, .0015, cargo, steps=1)
    # 侧边横向织带提手，中间自然向外拱起。
    strap_strip('Side handle', [
        (s * (hx + .009), Y - .132, .855),
        (s * (hx + .021), Y - .085, .850),
        (s * (hx + .027), Y - .002, .847),
        (s * (hx + .021), Y + .082, .850),
        (s * (hx + .009), Y + .128, .855),
    ], .028, .006, webbing, cargo)
    box('Side grip pad', (s * (hx + .028), Y - .002, .847), (.012, .095, .032), black, .005, cargo, steps=2)

# 独立箱盖（挂在 Lid 后侧铰链上，绕 X 向后开启）。
lid_top = 1.086
box('Lid collar', (0, Y, z1 + .008), (hx * 2 + .008, hy * 2 + .008, .016), black, .005, lid, steps=2)
box('Lid body', (0, Y, z1 + .031), (hx * 2 + .002, hy * 2 + .002, .036), gold, .011, lid, steps=3)
soft_wall('Lid crown', (0, Y, lid_top), (1, 0, 0), (0, 1, 0), (0, 0, 1), hx * 2 - .016, hy * 2 - .016, gold, lid, .7, bulge=.0055, crease=.0025, nu=8, nv=8)
box('Thermal pad', (0, Y, z1 + .004), (hx * 2 - .054, hy * 2 - .054, .010), chrome, .003, lid, steps=1)
box('Lid hinge', (0, Y + hy + .004, z1 + .003), (hx * 2 - .06, .014, .024), black, .004, lid, steps=1)
for s in SIDES:
    rod('Lid piping side', (s * (hx + .001), Y - hy, lid_top - .002), (s * (hx + .001), Y + hy, lid_top - .002), .0085, black, lid, 8)
    rod('Lid piping end', (-hx, Y + s * (hy + .001), lid_top - .002), (hx, Y + s * (hy + .001), lid_top - .002), .0085, black, lid, 8)
    box('Top handle pad', (s * .108, Y - .018, lid_top + .004), (.038, .036, .008), black, .003, lid, steps=1)
tube('Top handle strap', [
    (-.108, Y - .018, lid_top + .005),
    (-.102, Y - .018, lid_top + .031),
    (-.076, Y - .018, lid_top + .037),
    (.076, Y - .018, lid_top + .037),
    (.102, Y - .018, lid_top + .031),
    (.108, Y - .018, lid_top + .005),
], .0085, webbing, lid, 8)
box('Top handle grip', (0, Y - .018, lid_top + .037), (.132, .024, .022), black, .008, lid, steps=2)


def frame(camera, direction, aim, width=None, lens=None):
    camera.location = Vector(aim) + Vector(direction)
    camera.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler()
    if lens is not None:
        camera.data.type = 'PERSP'
        camera.data.lens = lens
    else:
        camera.data.type = 'ORTHO'
        camera.data.ortho_scale = width


def studio():
    studio_group = bpy.data.collections.new('Studio')
    scene.collection.children.link(studio_group)

    def add(name, data, pos=(0, 0, 0)):
        ob = bpy.data.objects.new(name, data)
        studio_group.objects.link(ob)
        ob.location = pos
        return ob

    world = bpy.data.worlds.new('Sky')
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get('Background')
    # 使用柔和浅灰棚拍背景，避免低机位与正侧视图出现深色地平线割裂。
    bg.inputs['Color'].default_value = (.64, .65, .67, 1)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1152
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    floor = bpy.data.meshes.new('Backdrop')
    floor.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
    floor.materials.append(material('Backdrop', 'D6D8DC', 0, .86))
    floor_ob = add('Backdrop', floor)
    floor_ob.is_shadow_catcher = True
    for name, pos, energy, size, color in [
        ('Softbox', (2.6, -2.8, 3.6), 460, 3.8, (1, .98, .95)),
        ('Fill', (-2.4, -2.2, 2.4), 240, 3.2, (.94, .96, 1)),
        ('Rim', (-2.0, 2.2, 2.8), 440, 2.6, (.92, .96, 1)),
    ]:
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.energy, lamp.size, lamp.color = energy, size, color
        ob = add(name, lamp, pos)
        ob.rotation_euler = (Vector((0, .06, .62)) - ob.location).to_track_quat('-Z', 'Y').to_euler()
    camera = add('Camera', bpy.data.cameras.new('Camera'))
    # 主图沿用参考图低机位左前透视，突出车头圆灯、外露弯把、中撑与无字软箱。
    frame(camera, (2.35, -2.55, .42), (0, .09, .62), lens=58)
    scene.camera = camera
    return camera


# 将摄影棚排除在交付网格之外。源文件保留倒角和全部可编辑小件。
parts = list(scene.objects)
camera = studio()
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active
            view.region_3d.view_location = (0, .09, .62)
            view.region_3d.view_distance = 2.8
            view.region_3d.view_rotation = camera.rotation_euler.to_quaternion()
            view.overlay.show_overlays = False
            view.shading.color_type = 'MATERIAL'
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=str(out / 'scooter-02.blend'))


def select(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for ob in objects:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


# 只在导出副本合批，不能跨运动枢轴合并，也不能吞掉空的手脚挂点。
select([ob for ob in parts if ob.type in {'MESH', 'FONT'}])
bpy.ops.object.convert(target='MESH')
bpy.context.view_layer.update()
pivots = [root, steer, front, rear, stand, cargo, lid]
for pivot in pivots:
    pieces = [ob for ob in pivot.children if ob.type == 'MESH']
    for ob in pieces:
        ob.data.transform(ob.matrix_basis)
        ob.matrix_basis = Matrix.Identity(4)
    select(pieces)
    bpy.context.view_layer.update()
    bpy.ops.object.join()
    bpy.context.object.name = pivot.name + '_Mesh'

glb = out / 'scooter-02.glb'
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB', use_selection=True,
                          export_yup=True, export_animations=False, export_apply=True)

# 生成符合 docs/blender-agent-guide.md 性能红线（<= 25,000 面）的运行时轻量化版本 scooter-02-near.glb，
# 完整保留全部 7 个运动枢轴、材质与骑手挂点。
near_glb = out / 'scooter-02-near.glb'
for ob in list(root.children_recursive):
    if ob.type != 'MESH':
        continue
    ob.data.calc_loop_triangles()
    tri_count = len(ob.data.loop_triangles)
    if tri_count > 1200:
        mod = ob.modifiers.new('RuntimeDecimate', 'DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = 0.34
        mod.use_collapse_triangulate = True
        select([ob])
        bpy.ops.object.modifier_apply(modifier=mod.name)
bpy.context.view_layer.update()
select([root, *root.children_recursive])
bpy.ops.export_scene.gltf(filepath=str(near_glb), export_format='GLB', use_selection=True,
                          export_yup=True, export_animations=False, export_apply=True)

# 校验运行时轻量化版本指标并产出核对预览图。
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(near_glb))
bpy.context.view_layer.update()
near_meshes = [ob for ob in scene.objects if ob.type == 'MESH']
for ob in near_meshes:
    ob.data.calc_loop_triangles()
near_points = [ob.matrix_world @ v.co for ob in near_meshes for v in ob.data.vertices]
near_lo_z = min(p[2] for p in near_points)
near_tris = sum(len(ob.data.loop_triangles) for ob in near_meshes)
near_pivots = sorted(ob.name for ob in scene.objects if ob.type == 'EMPTY')
camera_near = studio()
scene.render.filepath = str(out / 'near-front.png')
bpy.ops.render.render(write_still=True)

# 使用实际导出件出图，避免误把源场景的效果当成 GLB 的效果。
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=str(glb))
bpy.context.view_layer.update()
objects = list(scene.objects)
meshes = [ob for ob in objects if ob.type == 'MESH']
for ob in meshes:
    ob.data.calc_loop_triangles()
points = [ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices]
lo = [min(p[i] for p in points) for i in range(3)]
hi = [max(p[i] for p in points) for i in range(3)]
report = {
    'blender': bpy.app.version_string,
    'glb_bytes': glb.stat().st_size,
    'triangles': sum(len(ob.data.loop_triangles) for ob in meshes),
    'near_glb_bytes': near_glb.stat().st_size,
    'near_triangles': near_tris,
    'near_lowest_z_m': round(near_lo_z, 5),
    'near_pivots': near_pivots,
    'meshes': len(meshes),
    'materials': sorted({m.name for ob in meshes for m in ob.data.materials if m}),
    'width_length_height_m': [round(b - a, 4) for a, b in zip(lo, hi)],
    'lowest_z_m': round(lo[2], 5),
    'pivots_blender_world_m': {ob.name: {'parent': ob.parent.name if ob.parent else None,
        'xyz': [round(v, 5) for v in ob.matrix_world.translation]} for ob in objects if ob.type == 'EMPTY'},
}
(out / 'asset.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print('Scooter output:', out, flush=True)
camera = studio()


def render(name):
    scene.render.filepath = str(out / (name + '.png'))
    bpy.ops.render.render(write_still=True)


render('front')
frame(camera, (4, 0, .06), (0, .08, .62), width=2.24)
render('side')
# 导入器使用四元数，直接写欧拉角不会改变预览姿态。仅修改重导入的副本。
for name, axis, angle in [('Lid', (1, 0, 0), -106), ('Steering', (0, 0, 1), 16)]:
    pivot = scene.objects[name]
    pivot.rotation_mode = 'QUATERNION'
    pivot.rotation_quaternion = Quaternion(axis, radians(angle))
    print(name, 'preview angle:', angle, flush=True)
bpy.context.view_layer.update()
frame(camera, (-3.6, .85, 2.75), (0, .14, .76), width=2.66)
render('rear-open')
