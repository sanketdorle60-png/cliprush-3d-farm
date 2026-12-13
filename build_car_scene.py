import bpy, sys, os, math, random
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
random.seed(42)

# Enable GitHub-cloned rigacar addon
sys.path.insert(0, os.path.abspath("addons"))
try:
    bpy.ops.preferences.addon_enable(module="rigacar")
    HAS_RIGACAR = True
    print("✅ rigacar enabled")
except Exception as e:
    HAS_RIGACAR = False
    print("rigacar fallback:", e)

# 1. CYCLES + AgX FILM GRADE
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 48
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'

scene.render.resolution_x = 1080
scene.render.resolution_y = 1920
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = 120
scene.render.image_settings.file_format = 'PNG'
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.45

scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = -0.05

# 2. SUBTLE BLOOM + ATMOSPHERIC MIST COMPOSITOR
scene.use_nodes = True
scene.view_layers[0].use_pass_mist = True
scene.world = bpy.data.worlds.new("FH6_World")
scene.world.mist_settings.start = 40.0
scene.world.mist_settings.depth = 650.0
scene.world.mist_settings.falloff = 'QUADRATIC'

cn = scene.node_tree.nodes
cl = scene.node_tree.links
cn.clear()
rl = cn.new('CompositorNodeRLayers')

mist_mix = cn.new('CompositorNodeMixRGB')
mist_mix.blend_type = 'MIX'
mist_mix.inputs[2].default_value = (0.68, 0.72, 0.76, 1.0)

glare = cn.new('CompositorNodeGlare')
glare.glare_type = 'FOG_GLOW'
glare.quality = 'HIGH'
glare.threshold = 2.4
glare.mix = -0.65

comp = cn.new('CompositorNodeComposite')
cl.new(rl.outputs['Mist'], mist_mix.inputs['Fac'])
cl.new(rl.outputs['Image'], mist_mix.inputs[1])
cl.new(mist_mix.outputs['Image'], glare.inputs['Image'])
cl.new(glare.outputs['Image'], comp.inputs['Image'])

# 3. POLY HAVEN GOLDEN-MIST HDRI SKY
world = scene.world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()

w_out = wn.new('ShaderNodeOutputWorld')
w_bg = wn.new('ShaderNodeBackground')
w_bg.inputs['Strength'].default_value = 1.1

if os.path.exists("env.hdr"):
    tc_w = wn.new('ShaderNodeTexCoord')
    mp_w = wn.new('ShaderNodeMapping')
    mp_w.inputs['Rotation'].default_value = (0, 0, math.radians(125))
    env_t = wn.new('ShaderNodeTexEnvironment')
    env_t.image = bpy.data.images.load(os.path.abspath("env.hdr"))
    wl.new(tc_w.outputs['Generated'], mp_w.inputs['Vector'])
    wl.new(mp_w.outputs['Vector'], env_t.inputs['Vector'])
    wl.new(env_t.outputs['Color'], w_bg.inputs['Color'])
else:
    sky = wn.new('ShaderNodeTexSky')
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(12)
    sky.sun_rotation = math.radians(135)
    wl.new(sky.outputs['Color'], w_bg.inputs['Color'])

wl.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

bpy.ops.object.light_add(type='SUN', location=(0, 0, 50))
sun = bpy.context.active_object
sun.data.energy = 2.4
sun.data.color = (1.0, 0.88, 0.76)
sun.data.angle = math.radians(5.0)
sun.rotation_euler = (math.radians(68), math.radians(15), math.radians(130))

# 4. CURVED S-BEND ASPHALT ROAD WITH REAL POLY HAVEN 2K PBR TEXTURES
def road_x(y):
    return 14.0 * math.sin(y * 0.011)

bpy.ops.mesh.primitive_grid_add(x_subdivisions=16, y_subdivisions=340, size=1, location=(0, 245, 0))
road = bpy.context.active_object
road.name = "MountainRoad"
road.scale = (11.5, 550.0, 1.0)
bpy.ops.object.transform_apply(scale=True)
for v in road.data.vertices:
    v.co.x += road_x(v.co.y)

rmat = bpy.data.materials.new("PolyHaven_Asphalt")
rmat.use_nodes = True
rn = rmat.node_tree.nodes
rlk = rmat.node_tree.links
bsdf = rn["Principled BSDF"]

tc = rn.new('ShaderNodeTexCoord')
mp = rn.new('ShaderNodeMapping')
mp.inputs['Scale'].default_value = (4.0, 180.0, 1.0)
rlk.new(tc.outputs['Generated'], mp.inputs['Vector'])

if os.path.exists("assets/asphalt/diff.jpg"):
    t_diff = rn.new('ShaderNodeTexImage')
    t_diff.image = bpy.data.images.load(os.path.abspath("assets/asphalt/diff.jpg"))
    rlk.new(mp.outputs['Vector'], t_diff.inputs['Vector'])
    rlk.new(t_diff.outputs['Color'], bsdf.inputs['Base Color'])

if os.path.exists("assets/asphalt/rough.jpg"):
    t_rough = rn.new('ShaderNodeTexImage')
    t_rough.image = bpy.data.images.load(os.path.abspath("assets/asphalt/rough.jpg"))
    t_rough.image.colorspace_settings.name = 'Non-Color'
    # Mix damp sheen with real asphalt roughness
    m_rough = rn.new('ShaderNodeMath')
    m_rough.operation = 'MULTIPLY'
    m_rough.inputs[1].default_value = 0.55
    rlk.new(mp.outputs['Vector'], t_rough.inputs['Vector'])
    rlk.new(t_rough.outputs['Color'], m_rough.inputs[0])
    rlk.new(m_rough.outputs['Value'], bsdf.inputs['Roughness'])

if os.path.exists("assets/asphalt/norm.jpg"):
    t_norm = rn.new('ShaderNodeTexImage')
    t_norm.image = bpy.data.images.load(os.path.abspath("assets/asphalt/norm.jpg"))
    t_norm.image.colorspace_settings.name = 'Non-Color'
    nmap = rn.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = 0.85
    rlk.new(mp.outputs['Vector'], t_norm.inputs['Vector'])
    rlk.new(t_norm.outputs['Color'], nmap.inputs['Color'])
    rlk.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

road.data.materials.append(rmat)

# 5. LAKESIDE WATER + FORESTED HILLSIDE + INSTANCED POLY HAVEN 3D BOULDERS & FOLIAGE
bpy.ops.mesh.primitive_plane_add(size=1, location=(-220, 320, -0.35))
lake = bpy.context.active_object
lake.name = "MountainLake"
lake.scale = (450, 900, 1)
wmat = bpy.data.materials.new("LakeWater")
wmat.use_nodes = True
wb = wmat.node_tree.nodes["Principled BSDF"]
wb.inputs['Base Color'].default_value = (0.025, 0.038, 0.045, 1)
wb.inputs['Roughness'].default_value = 0.06
lake.data.materials.append(wmat)

bpy.ops.mesh.primitive_grid_add(x_subdivisions=160, y_subdivisions=160, size=1, location=(0, 380, -0.25))
terrain = bpy.context.active_object
terrain.name = "JapanHighlands"
terrain.scale = (1200, 1200, 1)
bpy.ops.object.transform_apply(scale=True)

for v in terrain.data.vertices:
    rx = road_x(v.co.y)
    dx_right = max(0.0, (v.co.x - rx) - 7.5)
    ridge = min(1.0, dx_right / 160.0) ** 1.4 * 95.0
    fuji_dist = math.hypot(v.co.x + 110.0, v.co.y - 620.0)
    fuji = max(0.0, 1.0 - fuji_dist / 260.0) ** 1.6 * 165.0
    v.co.z += ridge + fuji

tex = bpy.data.textures.new("HillNoise", type='CLOUDS')
tex.noise_scale = 38.0
tex.noise_depth = 5
disp = terrain.modifiers.new(name="HillDetail", type='DISPLACE')
disp.texture = tex
disp.strength = 22.0
disp.mid_level = 0.3

bpy.ops.object.shade_smooth()
tmat = bpy.data.materials.new("ForestMossMat")
tmat.use_nodes = True
tb = tmat.node_tree.nodes["Principled BSDF"]
tb.inputs['Base Color'].default_value = (0.035, 0.052, 0.028, 1)
tb.inputs['Roughness'].default_value = 0.92
terrain.data.materials.append(tmat)

# Import master Poly Haven boulder & shrub meshes for linked instancing
def import_master_mesh(gltf_path):
    if not os.path.exists(gltf_path):
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=gltf_path)
    meshes = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    if not meshes:
        return None
    master = meshes[0]
    master.location = (0, 0, -500)
    return master

rock_master = import_master_mesh("assets/rock/model.gltf")
shrub_master = import_master_mesh("assets/shrub/model.gltf")

gmat = bpy.data.materials.new("SteelRail")
gmat.use_nodes = True
gmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.55, 0.57, 0.60, 1)
gmat.node_tree.nodes["Principled BSDF"].inputs['Metallic'].default_value = 0.85
gmat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.32

for y in range(-10, 320, 6):
    rx = road_x(y)
    # Lakeside guardrail posts
    bpy.ops.mesh.primitive_cube_add(size=1, location=(rx - 5.9, y, 0.42))
    post = bpy.context.active_object
    post.scale = (0.12, 0.12, 0.84)
    post.data.materials.append(gmat)

    # Scatter instanced CC0 Poly Haven rocks & foliage along right shoulder
    if rock_master and y % 12 == 0:
        r_inst = rock_master.copy()
        r_inst.data = rock_master.data
        tx = rx + random.uniform(7.2, 13.5)
        tz = max(0.0, (tx - rx - 7.5) * 0.42)
        s = random.uniform(1.4, 2.8)
        r_inst.location = (tx, y, tz - 0.2)
        r_inst.rotation_euler = (0, 0, random.uniform(0, 6.28))
        r_inst.scale = (s, s, s)
        scene.collection.objects.link(r_inst)

    if shrub_master and y % 6 == 0:
        f_inst = shrub_master.copy()
        f_inst.data = shrub_master.data
        tx = rx + random.uniform(6.4, 15.0)
        tz = max(0.0, (tx - rx - 7.5) * 0.42)
        s = random.uniform(2.2, 4.2)
        f_inst.location = (tx, y, tz)
        f_inst.rotation_euler = (0, 0, random.uniform(0, 6.28))
        f_inst.scale = (s, s, s)
        scene.collection.objects.link(f_inst)

# 6. IMPORT CAR, ALIGN FORWARD (+Y), AND APPLY RIGACAR IF WHEEL NAMES MATCH
car_root = bpy.data.objects.new("CarRoot", None)
scene.collection.objects.link(car_root)

chassis_pivot = bpy.data.objects.new("ChassisPivot", None)
scene.collection.objects.link(chassis_pivot)
chassis_pivot.parent = car_root

car_file = "car.glb" if os.path.exists("car.glb") else ("car_model/scene.gltf" if os.path.exists("car_model/scene.gltf") else None)
if car_file:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=car_file)
    imported = [o for o in bpy.data.objects if o not in before]
    for o in imported:
        if o.parent is None:
            o.parent = chassis_pivot

    bpy.context.view_layer.update()
    meshes = [o for o in imported if o.type == 'MESH']
    if meshes:
        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_v = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
        max_v = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
        dims = max_v - min_v

        scale_f = 4.9 / max(dims.x, dims.y, 0.01)
        chassis_pivot.scale = (scale_f, scale_f, scale_f)
        if dims.x > dims.y:
            chassis_pivot.rotation_euler = (0, 0, math.radians(90))
        else:
            chassis_pivot.rotation_euler = (0, 0, math.radians(180))
        bpy.context.view_layer.update()

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_v = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
        max_v = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
        cx = (min_v.x + max_v.x) / 2.0
        cy = (min_v.y + max_v.y) / 2.0
        chassis_pivot.location = (-cx, -cy, -min_v.z)
        bpy.context.view_layer.update()

        # Attempt rigacar deformation rig generation if standard wheel naming exists
        if HAS_RIGACAR:
            try:
                bpy.ops.object.select_all(action='DESELECT')
                for o in meshes:
                    o.select_set(True)
                bpy.context.view_layer.objects.active = meshes[0]
                bpy.ops.rigacar.generate()
                print("✅ Rigacar armature generated")
            except Exception as e:
                print("Rigacar skipped on non-standard mesh hierarchy:", e)

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        car_min_y = min(c.y for c in coords)
        car_max_z = max(c.z for c in coords)

        bpy.ops.object.light_add(type='AREA', location=(0.0, car_min_y - 0.12, car_max_z * 0.50))
        tail_glow = bpy.context.active_object
        tail_glow.parent = car_root
        tail_glow.data.energy = 8.0
        tail_glow.data.color = (1.0, 0.02, 0.01)
        tail_glow.data.size = 1.4
        tail_glow.rotation_euler = (math.radians(88), 0, 0)

# 7. CAR FOLLOWS CURVED MOUNTAIN PASS + LOW REAR-3/4 CHASE CAMERA
cam_target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(cam_target)
cam_target.parent = car_root
cam_target.location = (-0.2, 0.8, 0.72)

bpy.ops.object.camera_add(location=(2.8, -5.8, 1.05))
cam = bpy.context.active_object
scene.camera = cam
cam.data.lens = 45
cam.data.dof.use_dof = True
cam.data.dof.focus_object = cam_target
cam.data.dof.aperture_fstop = 5.6

track = cam.constraints.new(type='TRACK_TO')
track.target = cam_target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

for f in range(1, 121, 5):
    t = (f - 1) / 119.0
    cy = t * 145.0
    cx = road_x(cy) + 1.4
    dx = road_x(cy + 1.0) - road_x(cy)
    yaw = -math.atan2(dx, 1.0)

    car_root.location = (cx, cy, 0.0)
    car_root.rotation_euler = (0, 0, yaw)
    car_root.keyframe_insert(data_path="location", frame=f)
    car_root.keyframe_insert(data_path="rotation_euler", frame=f)

    cam.location = (cx + 2.2 + 0.35 * math.sin(t * 3.0), cy - 6.2, 1.02 + 0.04 * math.sin(f * 0.35))
    cam.keyframe_insert(data_path="location", frame=f)

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
print("✅ Saved Poly Haven + Rigacar Forza scene.blend")
