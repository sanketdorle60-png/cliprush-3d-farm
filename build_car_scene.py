import bpy, math, os, random
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# 1. CYCLES RAYTRACING + FORZA AgX FILM GRADE
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 56
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.025
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.max_bounces = 6
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 6

scene.render.resolution_x = 1080
scene.render.resolution_y = 1920
scene.render.fps = 30
scene.frame_start = 1
scene.frame_end = 120
scene.render.image_settings.file_format = 'PNG'

# High-speed motion blur
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.6

# Forza Horizon AgX tone mapping
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
scene.view_settings.exposure = 0.25

# 2. COMPOSITOR BLOOM, GLARE & LENS VIGNETTE
scene.use_nodes = True
cn = scene.node_tree.nodes
cl = scene.node_tree.links
cn.clear()
rl = cn.new('CompositorNodeRLayers')

glare = cn.new('CompositorNodeGlare')
glare.glare_type = 'FOG_GLOW'
glare.quality = 'HIGH'
glare.threshold = 1.05
glare.mix = -0.25

streaks = cn.new('CompositorNodeGlare')
streaks.glare_type = 'STREAKS'
streaks.quality = 'HIGH'
streaks.streaks = 4
streaks.threshold = 2.2
streaks.mix = -0.65

comp = cn.new('CompositorNodeComposite')
cl.new(rl.outputs['Image'], glare.inputs['Image'])
cl.new(glare.outputs['Image'], streaks.inputs['Image'])
cl.new(streaks.outputs['Image'], comp.inputs['Image'])

# 3. GOLDEN-HOUR SUNSET + ATMOSPHERIC HAZE
world = bpy.data.worlds.new("ForzaWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()

w_out = wn.new('ShaderNodeOutputWorld')
w_bg = wn.new('ShaderNodeBackground')
w_bg.inputs['Strength'].default_value = 1.35

if os.path.exists("env.hdr"):
    tc_w = wn.new('ShaderNodeTexCoord')
    mp_w = wn.new('ShaderNodeMapping')
    mp_w.inputs['Rotation'].default_value = (0, 0, math.radians(150))
    env_t = wn.new('ShaderNodeTexEnvironment')
    env_t.image = bpy.data.images.load(os.path.abspath("env.hdr"))
    wl.new(tc_w.outputs['Generated'], mp_w.inputs['Vector'])
    wl.new(mp_w.outputs['Vector'], env_t.inputs['Vector'])
    wl.new(env_t.outputs['Color'], w_bg.inputs['Color'])
else:
    sky = wn.new('ShaderNodeTexSky')
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(7)
    sky.sun_rotation = math.radians(145)
    wl.new(sky.outputs['Color'], w_bg.inputs['Color'])

wl.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

# Key Golden Rim Sun Light (casts sharp long car shadows across asphalt)
bpy.ops.object.light_add(type='SUN', location=(0, 0, 50))
sun = bpy.context.active_object
sun.data.energy = 4.2
sun.data.color = (1.0, 0.72, 0.42)
sun.data.angle = math.radians(1.5)
sun.rotation_euler = (math.radians(82), math.radians(12), math.radians(145))

# 4. WET-PATCHED PBR ASPHALT HIGHWAY (Dry aggregate + damp mirror puddles)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 500, 0))
road = bpy.context.active_object
road.name = "Highway"
road.scale = (16.0, 1200.0, 1.0)
bpy.ops.object.transform_apply(scale=True)

rmat = bpy.data.materials.new("Forza_Asphalt")
rmat.use_nodes = True
rn = rmat.node_tree.nodes
rlk = rmat.node_tree.links
bsdf = rn["Principled BSDF"]

tc = rn.new('ShaderNodeTexCoord')
n_fine = rn.new('ShaderNodeTexNoise')
n_fine.inputs['Scale'].default_value = 380.0
n_fine.inputs['Detail'].default_value = 15.0
n_fine.inputs['Roughness'].default_value = 0.8

# Macro puddle / dampness mask
n_puddle = rn.new('ShaderNodeTexNoise')
n_puddle.inputs['Scale'].default_value = 5.5
n_puddle.inputs['Detail'].default_value = 6.0

ramp_col = rn.new('ShaderNodeValToRGB')
ramp_col.color_ramp.elements[0].position = 0.35
ramp_col.color_ramp.elements[0].color = (0.010, 0.011, 0.014, 1)  # Wet dark asphalt
ramp_col.color_ramp.elements[1].position = 0.70
ramp_col.color_ramp.elements[1].color = (0.036, 0.038, 0.042, 1)  # Dry asphalt

ramp_rough = rn.new('ShaderNodeValToRGB')
ramp_rough.color_ramp.elements[0].position = 0.38
ramp_rough.color_ramp.elements[0].color = (0.04, 0.04, 0.04, 1)    # Mirror puddle reflection
ramp_rough.color_ramp.elements[1].position = 0.62
ramp_rough.color_ramp.elements[1].color = (0.48, 0.48, 0.48, 1)    # Matte dry road

bump = rn.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.18
bump.inputs['Distance'].default_value = 0.008

rlk.new(tc.outputs['Object'], n_fine.inputs['Vector'])
rlk.new(tc.outputs['Object'], n_puddle.inputs['Vector'])
rlk.new(n_puddle.outputs['Fac'], ramp_col.inputs['Fac'])
rlk.new(n_puddle.outputs['Fac'], ramp_rough.inputs['Fac'])
rlk.new(n_fine.outputs['Fac'], bump.inputs['Height'])
rlk.new(ramp_col.outputs['Color'], bsdf.inputs['Base Color'])
rlk.new(ramp_rough.outputs['Color'], bsdf.inputs['Roughness'])
rlk.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
road.data.materials.append(rmat)

def add_strip(name, loc, scale, color, metallic=0.0, rough=0.4, emit=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    m = bpy.data.materials.new(name + "_Mat")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs['Base Color'].default_value = color
    b.inputs['Metallic'].default_value = metallic
    b.inputs['Roughness'].default_value = rough
    if emit > 0:
        b.inputs['Emission Color'].default_value = color
        b.inputs['Emission Strength'].default_value = emit
    obj.data.materials.append(m)

# Road lines, guardrails & glowing amber highway reflectors (creates intense speed blur)
add_strip("EdgeLine_L", (-6.2, 500, 0.005), (0.18, 1200, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.45)
add_strip("EdgeLine_R", ( 6.2, 500, 0.005), (0.18, 1200, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.45)
add_strip("Guardrail_L", (-7.8, 500, 0.55), (0.14, 1200, 0.38), (0.65, 0.67, 0.70, 1), 0.9, 0.25)
add_strip("Guardrail_R", ( 7.8, 500, 0.55), (0.14, 1200, 0.38), (0.65, 0.67, 0.70, 1), 0.9, 0.25)

for y in range(-20, 950, 10):
    add_strip(f"Dash_{y}", (0.0, y, 0.005), (0.16, 3.6, 0.01), (0.95, 0.65, 0.05, 1), 0.0, 0.4)
for y in range(-20, 950, 16):
    add_strip(f"RefL_{y}", (-7.65, y, 0.62), (0.08, 0.25, 0.14), (1.0, 0.45, 0.05, 1), 0.0, 0.2, emit=6.0)
    add_strip(f"RefR_{y}", ( 7.65, y, 0.62), (0.08, 0.25, 0.14), (1.0, 0.45, 0.05, 1), 0.0, 0.2, emit=6.0)

# 5. BIOME ENVIRONMENT: DESERT ROCKS, SCRUB & HORIZON CANYON MESAS
random.seed(42)
rock_mat = bpy.data.materials.new("CanyonRock")
rock_mat.use_nodes = True
rb = rock_mat.node_tree.nodes["Principled BSDF"]
rb.inputs['Base Color'].default_value = (0.14, 0.09, 0.06, 1)
rb.inputs['Roughness'].default_value = 0.92

# Roadside boulders & scrub silhouettes for foreground speed parallax
for y in range(-10, 420, 14):
    for side in (-1, 1):
        rx = side * random.uniform(11.0, 38.0)
        rz = random.uniform(0.3, 1.8)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1, location=(rx, y + random.uniform(-4, 4), rz * 0.6))
        rock = bpy.context.active_object
        rock.scale = (random.uniform(1.2, 3.8), random.uniform(1.2, 3.8), rz)
        rock.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 3))
        rock.data.materials.append(rock_mat)

# Distant Horizon Mesas / Mountains
for i, (mx, my, mz, sx, sy, sz) in enumerate([
    (-220, 880, 55, 360, 200, 130),
    ( 200, 920, 65, 400, 220, 150),
    ( -30, 1020, 45, 550, 180, 100),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1, location=(mx, my, mz))
    mtn = bpy.context.active_object
    mtn.scale = (sx, sy, sz)
    mtn.data.materials.append(rock_mat)

# Ground Plane
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 500, -0.05))
ground = bpy.context.active_object
ground.scale = (1600, 1600, 1)
gmat = bpy.data.materials.new("DesertFloor")
gmat.use_nodes = True
gmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.11, 0.075, 0.05, 1)
gmat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.94
ground.data.materials.append(gmat)

# 6. IMPORT CAR & SEPARATE CHASSIS (FOR SUSPENSION PHYSICS) FROM WHEELS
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
        car_root.scale = (scale_f, scale_f, scale_f)
        if dims.x > dims.y:
            car_root.rotation_euler = (0, 0, math.radians(90))
        bpy.context.view_layer.update()

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_z = min(c.z for c in coords)
        cx = (min(c.x for c in coords) + max(c.x for c in coords)) / 2
        cy = (min(c.y for c in coords) + max(c.y for c in coords)) / 2
        car_root.location = (-cx, -cy, -min_z)

        # Spin wheels at high highway RPM
        for o in meshes:
            name_l = o.name.lower()
            if any(k in name_l for k in ("wheel", "tire", "tyre", "rim")):
                try:
                    o.rotation_mode = 'XYZ'
                    o.keyframe_insert(data_path="rotation_euler", frame=1)
                    o.rotation_euler.x += math.radians(360 * 48)
                    o.keyframe_insert(data_path="rotation_euler", frame=120)
                except Exception:
                    pass

# Headlight beams & red LED taillight glow
bpy.ops.object.light_add(type='SPOT', location=(-0.75, 2.35, 0.72))
hl_l = bpy.context.active_object
hl_l.parent = chassis_pivot
hl_l.data.energy = 1800
hl_l.data.color = (0.85, 0.93, 1.0)
hl_l.data.spot_size = math.radians(55)
hl_l.rotation_euler = (math.radians(-84), 0, 0)

bpy.ops.object.light_add(type='SPOT', location=(0.75, 2.35, 0.72))
hl_r = bpy.context.active_object
hl_r.parent = chassis_pivot
hl_r.data.energy = 1800
hl_r.data.color = (0.85, 0.93, 1.0)
hl_r.data.spot_size = math.radians(55)
hl_r.rotation_euler = (math.radians(-84), 0, 0)

bpy.ops.object.light_add(type='AREA', location=(0, -2.5, 0.78))
tail_glow = bpy.context.active_object
tail_glow.parent = chassis_pivot
tail_glow.data.energy = 35
tail_glow.data.color = (1.0, 0.02, 0.01)
tail_glow.data.size = 1.7
tail_glow.rotation_euler = (math.radians(82), 0, 0)

# 7. FORZA VEHICLE PHYSICS: ACCELERATION + LANE SWEEP + SUSPENSION PITCH & ROLL
start_x, start_y, start_z = car_root.location

# Forward acceleration (180m in 4s) + aggressive high-speed lane overtake
car_root.location = (start_x + 2.6, start_y, start_z)
car_root.keyframe_insert(data_path="location", frame=1)

car_root.location = (start_x + 2.4, start_y + 42.0, start_z)
car_root.keyframe_insert(data_path="location", frame=35)

car_root.location = (start_x - 2.3, start_y + 115.0, start_z)
car_root.keyframe_insert(data_path="location", frame=80)

car_root.location = (start_x - 2.5, start_y + 185.0, start_z)
car_root.keyframe_insert(data_path="location", frame=120)

# Yaw angle matching lane change
car_root.rotation_euler = (0, 0, 0)
car_root.keyframe_insert(data_path="rotation_euler", frame=30)
car_root.rotation_euler = (0, 0, math.radians(4.5))
car_root.keyframe_insert(data_path="rotation_euler", frame=55)
car_root.rotation_euler = (0, 0, 0)
car_root.keyframe_insert(data_path="rotation_euler", frame=82)

# Suspension pitch (rear squat on throttle) & body roll during overtake
chassis_pivot.rotation_euler = (math.radians(1.6), 0, 0)   # Squat under hard throttle
chassis_pivot.keyframe_insert(data_path="rotation_euler", frame=1)
chassis_pivot.rotation_euler = (math.radians(0.8), math.radians(-2.4), 0)  # Lean into left overtake
chassis_pivot.keyframe_insert(data_path="rotation_euler", frame=55)
chassis_pivot.rotation_euler = (math.radians(1.1), math.radians(0.6), 0)   # Settle back
chassis_pivot.keyframe_insert(data_path="rotation_euler", frame=85)
chassis_pivot.rotation_euler = (math.radians(1.4), 0, 0)
chassis_pivot.keyframe_insert(data_path="rotation_euler", frame=120)

# Road bump micro-vibration on chassis Z
chassis_pivot.location = (0, 0, 0)
chassis_pivot.keyframe_insert(data_path="location", frame=1)
if chassis_pivot.animation_data and chassis_pivot.animation_data.action:
    for fc in chassis_pivot.animation_data.action.fcurves:
        if fc.data_path == "location" and fc.array_index == 2:
            mod = fc.modifiers.new(type='NOISE')
            mod.scale = 2.2
            mod.strength = 0.018

# 8. FORZA DYNAMIC CHASE CAMERA (62mm telephoto + handheld road shake)
cam_target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(cam_target)
cam_target.parent = chassis_pivot
cam_target.location = (0.0, 0.4, 0.65)

bpy.ops.object.camera_add(location=(4.1, -3.7, 0.64))
cam = bpy.context.active_object
scene.camera = cam
cam.data.lens = 62
cam.data.dof.use_dof = True
cam.data.dof.focus_object = cam_target
cam.data.dof.aperture_fstop = 6.3

track = cam.constraints.new(type='TRACK_TO')
track.target = cam_target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

# Camera lags slightly behind the lane overtake for cinematic G-force feel
cam.location = (4.1, -3.7, 0.64)
cam.keyframe_insert(data_path="location", frame=1)
cam.location = (3.6, 37.8, 0.58)
cam.keyframe_insert(data_path="location", frame=35)
cam.location = (-0.6, 110.2, 0.56)
cam.keyframe_insert(data_path="location", frame=80)
cam.location = (-1.1, 180.5, 0.66)
cam.keyframe_insert(data_path="location", frame=120)

# Subtle high-speed camera shake
if cam.animation_data and cam.animation_data.action:
    for fc in cam.animation_data.action.fcurves:
        if fc.data_path == "location" and fc.array_index == 2:
            mod = fc.modifiers.new(type='NOISE')
            mod.scale = 1.8
            mod.strength = 0.022

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
print("✅ Saved 99% Forza Horizon scene.blend")
