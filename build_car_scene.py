import bpy, sys, os, math
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Enable GitHub-cloned rigacar addon from ./addons/rigacar
sys.path.insert(0, os.path.abspath("addons"))
try:
    bpy.ops.preferences.addon_enable(module="rigacar")
    HAS_RIGACAR = True
except Exception as e:
    print("Rigacar info:", e)
    HAS_RIGACAR = False

# 1. CYCLES + AgX COLOR GRADE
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
scene.render.motion_blur_shutter = 0.55

scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Punchy'
scene.view_settings.exposure = 0.15

# 2. SUBTLE BLOOM COMPOSITOR
scene.use_nodes = True
cn = scene.node_tree.nodes
cl = scene.node_tree.links
cn.clear()
rl = cn.new('CompositorNodeRLayers')
glare = cn.new('CompositorNodeGlare')
glare.glare_type = 'FOG_GLOW'
glare.quality = 'HIGH'
glare.threshold = 1.8
glare.mix = -0.55
comp = cn.new('CompositorNodeComposite')
cl.new(rl.outputs['Image'], glare.inputs['Image'])
cl.new(glare.outputs['Image'], comp.inputs['Image'])

# 3. POLY HAVEN GOLDEN-HOUR SKY + RIM SUN
world = bpy.data.worlds.new("ForzaWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()

w_out = wn.new('ShaderNodeOutputWorld')
w_bg = wn.new('ShaderNodeBackground')
w_bg.inputs['Strength'].default_value = 1.2

if os.path.exists("env.hdr"):
    tc_w = wn.new('ShaderNodeTexCoord')
    mp_w = wn.new('ShaderNodeMapping')
    mp_w.inputs['Rotation'].default_value = (0, 0, math.radians(155))
    env_t = wn.new('ShaderNodeTexEnvironment')
    env_t.image = bpy.data.images.load(os.path.abspath("env.hdr"))
    wl.new(tc_w.outputs['Generated'], mp_w.inputs['Vector'])
    wl.new(mp_w.outputs['Vector'], env_t.inputs['Vector'])
    wl.new(env_t.outputs['Color'], w_bg.inputs['Color'])
else:
    sky = wn.new('ShaderNodeTexSky')
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(6)
    sky.sun_rotation = math.radians(150)
    wl.new(sky.outputs['Color'], w_bg.inputs['Color'])

wl.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

bpy.ops.object.light_add(type='SUN', location=(0, 0, 50))
sun = bpy.context.active_object
sun.data.energy = 3.8
sun.data.color = (1.0, 0.70, 0.40)
sun.data.angle = math.radians(1.2)
sun.rotation_euler = (math.radians(83), math.radians(10), math.radians(155))

# 4. PBR DAMP ASPHALT HIGHWAY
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
n_fine.inputs['Scale'].default_value = 450.0
n_fine.inputs['Detail'].default_value = 15.0
n_puddle = rn.new('ShaderNodeTexNoise')
n_puddle.inputs['Scale'].default_value = 4.0
n_puddle.inputs['Detail'].default_value = 5.0

ramp_col = rn.new('ShaderNodeValToRGB')
ramp_col.color_ramp.elements[0].position = 0.35
ramp_col.color_ramp.elements[0].color = (0.012, 0.013, 0.016, 1)
ramp_col.color_ramp.elements[1].position = 0.72
ramp_col.color_ramp.elements[1].color = (0.032, 0.034, 0.038, 1)

ramp_rough = rn.new('ShaderNodeValToRGB')
ramp_rough.color_ramp.elements[0].position = 0.36
ramp_rough.color_ramp.elements[0].color = (0.08, 0.08, 0.08, 1)
ramp_rough.color_ramp.elements[1].position = 0.65
ramp_rough.color_ramp.elements[1].color = (0.46, 0.46, 0.46, 1)

bump = rn.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.16
bump.inputs['Distance'].default_value = 0.006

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

add_strip("EdgeLine_L", (-6.2, 500, 0.005), (0.18, 1200, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.45)
add_strip("EdgeLine_R", ( 6.2, 500, 0.005), (0.18, 1200, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.45)
add_strip("Guardrail_L", (-7.8, 500, 0.55), (0.14, 1200, 0.38), (0.65, 0.67, 0.70, 1), 0.9, 0.25)
add_strip("Guardrail_R", ( 7.8, 500, 0.55), (0.14, 1200, 0.38), (0.65, 0.67, 0.70, 1), 0.9, 0.25)

for y in range(-20, 950, 10):
    add_strip(f"Dash_{y}", (0.0, y, 0.005), (0.16, 3.6, 0.01), (0.95, 0.65, 0.05, 1), 0.0, 0.4)
for y in range(-20, 950, 16):
    add_strip(f"RefL_{y}", (-7.65, y, 0.62), (0.08, 0.25, 0.14), (1.0, 0.45, 0.05, 1), 0.0, 0.2, emit=4.0)
    add_strip(f"RefR_{y}", ( 7.65, y, 0.62), (0.08, 0.25, 0.14), (1.0, 0.45, 0.05, 1), 0.0, 0.2, emit=4.0)

# 5. SMOOTH PROCEDURAL DISPLACED CANYON TERRAIN (Native Blender 4.3)
bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=1, location=(0, 520, -0.15))
terrain = bpy.context.active_object
terrain.name = "DesertTerrain"
terrain.scale = (1400, 1400, 1)
bpy.ops.object.transform_apply(scale=True)

vg = terrain.vertex_groups.new(name="MountainMask")
for v in terrain.data.vertices:
    dist_x = max(0.0, abs(v.co.x) - 14.0) / 220.0
    dist_y = max(0.0, v.co.y - 680.0) / 280.0
    w = min(1.0, max(dist_x, dist_y))
    if w > 0.001:
        vg.add([v.index], w * w, 'REPLACE')

tex = bpy.data.textures.new("RidgeTex", type='CLOUDS')
tex.noise_scale = 85.0
tex.noise_depth = 5
disp = terrain.modifiers.new(name="Mountains", type='DISPLACE')
disp.texture = tex
disp.strength = 145.0
disp.mid_level = 0.15
disp.vertex_group = "MountainMask"

bpy.ops.object.shade_smooth()
tmat = bpy.data.materials.new("CanyonMat")
tmat.use_nodes = True
tb = tmat.node_tree.nodes["Principled BSDF"]
tb.inputs['Base Color'].default_value = (0.11, 0.075, 0.048, 1)
tb.inputs['Roughness'].default_value = 0.94
terrain.data.materials.append(tmat)

# 6. IMPORT CAR & ALIGN ALONG +Y HIGHWAY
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
            chassis_pivot.rotation_euler = (0, 0, math.radians(-90))
        bpy.context.view_layer.update()

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_v = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
        max_v = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
        cx = (min_v.x + max_v.x) / 2.0
        cy = (min_v.y + max_v.y) / 2.0
        chassis_pivot.location = (-cx, -cy, -min_v.z)
        bpy.context.view_layer.update()

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        car_min_y = min(c.y for c in coords)
        car_max_y = max(c.y for c in coords)
        car_max_z = max(c.z for c in coords)

        for sx in (-0.72, 0.72):
            bpy.ops.object.light_add(type='SPOT', location=(sx, car_max_y + 0.05, car_max_z * 0.48))
            hl = bpy.context.active_object
            hl.parent = car_root
            hl.data.energy = 1200
            hl.data.color = (0.85, 0.93, 1.0)
            hl.data.spot_size = math.radians(50)
            hl.rotation_euler = (math.radians(-85), 0, 0)

        bpy.ops.object.light_add(type='AREA', location=(0.0, car_min_y - 0.08, car_max_z * 0.52))
        tail_glow = bpy.context.active_object
        tail_glow.parent = car_root
        tail_glow.data.energy = 16
        tail_glow.data.color = (1.0, 0.02, 0.01)
        tail_glow.data.size = 1.5
        tail_glow.rotation_euler = (math.radians(88), 0, 0)

# 7. HIGHWAY TRAJECTORY + OVERTAKE
car_root.location = (2.6, 0.0, 0.0)
car_root.keyframe_insert(data_path="location", frame=1)
car_root.location = (2.4, 42.0, 0.0)
car_root.keyframe_insert(data_path="location", frame=35)
car_root.location = (-2.3, 115.0, 0.0)
car_root.keyframe_insert(data_path="location", frame=80)
car_root.location = (-2.5, 185.0, 0.0)
car_root.keyframe_insert(data_path="location", frame=120)

car_root.rotation_euler = (0, 0, 0)
car_root.keyframe_insert(data_path="rotation_euler", frame=30)
car_root.rotation_euler = (0, 0, math.radians(4.2))
car_root.keyframe_insert(data_path="rotation_euler", frame=55)
car_root.rotation_euler = (0, 0, 0)
car_root.keyframe_insert(data_path="rotation_euler", frame=82)

# 8. REAR-3/4 HERO CHASE CAMERA
cam_target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(cam_target)
cam_target.parent = car_root
cam_target.location = (0.0, 0.6, 0.68)

bpy.ops.object.camera_add(location=(4.3, -4.6, 0.72))
cam = bpy.context.active_object
scene.camera = cam
cam.data.lens = 58
cam.data.dof.use_dof = True
cam.data.dof.focus_object = cam_target
cam.data.dof.aperture_fstop = 6.3

track = cam.constraints.new(type='TRACK_TO')
track.target = cam_target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

cam.location = (4.3, -4.6, 0.72)
cam.keyframe_insert(data_path="location", frame=1)
cam.location = (3.8, 37.0, 0.66)
cam.keyframe_insert(data_path="location", frame=35)
cam.location = (-0.5, 109.8, 0.64)
cam.keyframe_insert(data_path="location", frame=80)
cam.location = (-1.0, 179.8, 0.74)
cam.keyframe_insert(data_path="location", frame=120)

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
print("✅ Saved Forza scene.blend successfully")
