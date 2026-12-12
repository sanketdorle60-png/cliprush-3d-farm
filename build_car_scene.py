import bpy, math, os
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# 1. CYCLES RAYTRACING + FORZA COLOR MANAGEMENT (AgX)
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 48
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.03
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

# True camera motion blur for high-speed asphalt & wheel streak
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.5

# Forza-style AgX filmic tone mapping
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = 0.15

# 2. COMPOSITOR BLOOM / GLARE (Sunlight & Paint Specular Pop)
scene.use_nodes = True
c_nodes = scene.node_tree.nodes
c_links = scene.node_tree.links
c_nodes.clear()
rl = c_nodes.new('CompositorNodeRLayers')
glare = c_nodes.new('CompositorNodeGlare')
glare.glare_type = 'FOG_GLOW'
glare.quality = 'HIGH'
glare.threshold = 1.2
glare.mix = -0.35
comp = c_nodes.new('CompositorNodeComposite')
c_links.new(rl.outputs['Image'], glare.inputs['Image'])
c_links.new(glare.outputs['Image'], comp.inputs['Image'])

# 3. GOLDEN-HOUR HDRI ENVIRONMENT (With Nishita Sky Fallback)
world = bpy.data.worlds.new("ForzaWorld")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()

w_out = wn.new('ShaderNodeOutputWorld')
w_bg = wn.new('ShaderNodeBackground')
w_bg.inputs['Strength'].default_value = 1.15

if os.path.exists("env.hdr"):
    tex_coord = wn.new('ShaderNodeTexCoord')
    mapping = wn.new('ShaderNodeMapping')
    mapping.inputs['Rotation'].default_value = (0, 0, math.radians(110))
    env_tex = wn.new('ShaderNodeTexEnvironment')
    env_tex.image = bpy.data.images.load(os.path.abspath("env.hdr"))
    wl.new(tex_coord.outputs['Generated'], mapping.inputs['Vector'])
    wl.new(mapping.outputs['Vector'], env_tex.inputs['Vector'])
    wl.new(env_tex.outputs['Color'], w_bg.inputs['Color'])
else:
    sky = wn.new('ShaderNodeTexSky')
    sky.sky_type = 'NISHITA'
    sky.sun_elevation = math.radians(14)
    sky.sun_rotation = math.radians(65)
    wl.new(sky.outputs['Color'], w_bg.inputs['Color'])

wl.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

# 4. PROCEDURAL PBR ASPHALT HIGHWAY (Micro-grain bump + specular wear)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 120, 0))
road = bpy.context.active_object
road.name = "Highway"
road.scale = (14.0, 320.0, 1.0)
bpy.ops.object.transform_apply(scale=True)

rmat = bpy.data.materials.new("PBR_Asphalt")
rmat.use_nodes = True
rn = rmat.node_tree.nodes
rlk = rmat.node_tree.links
bsdf = rn["Principled BSDF"]

tc = rn.new('ShaderNodeTexCoord')
# Fine aggregate grain
n_fine = rn.new('ShaderNodeTexNoise')
n_fine.inputs['Scale'].default_value = 180.0
n_fine.inputs['Detail'].default_value = 12.0
n_fine.inputs['Roughness'].default_value = 0.75

# Macro tire-wear / gloss patches
n_wear = rn.new('ShaderNodeTexNoise')
n_wear.inputs['Scale'].default_value = 8.0
n_wear.inputs['Detail'].default_value = 4.0

ramp_col = rn.new('ShaderNodeValToRGB')
ramp_col.color_ramp.elements[0].position = 0.3
ramp_col.color_ramp.elements[0].color = (0.018, 0.019, 0.022, 1)
ramp_col.color_ramp.elements[1].position = 0.75
ramp_col.color_ramp.elements[1].color = (0.045, 0.046, 0.050, 1)

ramp_rough = rn.new('ShaderNodeValToRGB')
ramp_rough.color_ramp.elements[0].position = 0.35
ramp_rough.color_ramp.elements[0].color = (0.22, 0.22, 0.22, 1)  # Sunlit sheen
ramp_rough.color_ramp.elements[1].position = 0.75
ramp_rough.color_ramp.elements[1].color = (0.58, 0.58, 0.58, 1)  # Matte gravel

bump = rn.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = 0.25
bump.inputs['Distance'].default_value = 0.015

rlk.new(tc.outputs['Object'], n_fine.inputs['Vector'])
rlk.new(tc.outputs['Object'], n_wear.inputs['Vector'])
rlk.new(n_fine.outputs['Fac'], ramp_col.inputs['Fac'])
rlk.new(n_wear.outputs['Fac'], ramp_rough.inputs['Fac'])
rlk.new(n_fine.outputs['Fac'], bump.inputs['Height'])
rlk.new(ramp_col.outputs['Color'], bsdf.inputs['Base Color'])
rlk.new(ramp_rough.outputs['Color'], bsdf.inputs['Roughness'])
rlk.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
road.data.materials.append(rmat)

# Highway Painted Lane Markings & Metallic Guardrails
def add_strip(name, loc, scale, color, metallic=0.0, rough=0.4):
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
    obj.data.materials.append(m)

# Solid white edge lines + dashed yellow center line + chrome guardrails
add_strip("EdgeLine_L", (-5.5, 120, 0.005), (0.16, 320, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.5)
add_strip("EdgeLine_R", ( 5.5, 120, 0.005), (0.16, 320, 0.01), (0.85, 0.85, 0.82, 1), 0.0, 0.5)
add_strip("Guardrail_L", (-7.2, 120, 0.55), (0.12, 320, 0.35), (0.65, 0.67, 0.70, 1), 0.9, 0.28)
add_strip("Guardrail_R", ( 7.2, 120, 0.55), (0.12, 320, 0.35), (0.65, 0.67, 0.70, 1), 0.9, 0.28)

for y in range(-20, 260, 10):
    add_strip(f"Dash_{y}", (0.0, y, 0.005), (0.15, 3.5, 0.01), (0.95, 0.65, 0.05, 1), 0.0, 0.45)

# Desert/Canyon Shoulder Ground
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 120, -0.05))
ground = bpy.context.active_object
ground.scale = (400, 400, 1)
gmat = bpy.data.materials.new("Shoulder")
gmat.use_nodes = True
gmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.18, 0.13, 0.09, 1)
gmat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.92
ground.data.materials.append(gmat)

# 5. IMPORT, AUTO-SCALE & RIG CAR (.glb)
car_root = bpy.data.objects.new("CarRoot", None)
scene.collection.objects.link(car_root)

car_file = "car.glb" if os.path.exists("car.glb") else ("car_model/scene.gltf" if os.path.exists("car_model/scene.gltf") else None)
if car_file:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=car_file)
    imported = [o for o in bpy.data.objects if o not in before]
    for o in imported:
        if o.parent is None:
            o.parent = car_root

    # Normalize scale to 4.6m length, face +Y, rest tires cleanly on Z=0
    bpy.context.view_layer.update()
    meshes = [o for o in imported if o.type == 'MESH']
    if meshes:
        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_v = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
        max_v = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
        dims = max_v - min_v
        scale_f = 4.6 / max(dims.x, dims.y, 0.01)
        car_root.scale = (scale_f, scale_f, scale_f)
        if dims.x > dims.y:
            car_root.rotation_euler = (0, 0, math.radians(90))
        bpy.context.view_layer.update()

        coords = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
        min_z = min(c.z for c in coords)
        cx = (min(c.x for c in coords) + max(c.x for c in coords)) / 2
        cy = (min(c.y for c in coords) + max(c.y for c in coords)) / 2
        car_root.location = (-cx, -cy, -min_z)

        # Auto-spin any wheel/tire meshes
        for o in meshes:
            name_l = o.name.lower()
            if any(k in name_l for k in ("wheel", "tire", "tyre", "rim")):
                try:
                    o.rotation_mode = 'XYZ'
                    o.keyframe_insert(data_path="rotation_euler", frame=1)
                    o.rotation_euler.x += math.radians(360 * 35)
                    o.keyframe_insert(data_path="rotation_euler", frame=120)
                except Exception:
                    pass
else:
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 1))
    bpy.context.active_object.parent = car_root

# Animate Car at ~135 km/h (150m in 4 seconds)
start_x, start_y, start_z = car_root.location
car_root.location = (start_x + 2.4, start_y, start_z)
car_root.keyframe_insert(data_path="location", frame=1)
car_root.location = (start_x + 2.4, start_y + 150.0, start_z)
car_root.keyframe_insert(data_path="location", frame=120)

# Linear interpolation so speed is constant (no sluggish start/stop)
if car_root.animation_data and car_root.animation_data.action:
    for fc in car_root.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'

# 6. FORZA LOW-ANGLE ROLLING CAMERA (With Shallow Depth of Field)
cam_target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(cam_target)
cam_target.parent = car_root
cam_target.location = (0, 0.5, 0.75)

bpy.ops.object.camera_add(location=(5.4, -4.8, 0.95))
cam = bpy.context.active_object
scene.camera = cam
cam.data.lens = 38
cam.data.dof.use_dof = True
cam.data.dof.focus_object = cam_target
cam.data.dof.aperture_fstop = 2.8

track = cam.constraints.new(type='TRACK_TO')
track.target = cam_target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'

# Sweeping chase-to-front-quarter rolling motion
cam.location = (5.4, -4.8, 0.95)
cam.keyframe_insert(data_path="location", frame=1)
cam.location = (4.8, 72.0, 0.72)
cam.keyframe_insert(data_path="location", frame=60)
cam.location = (4.3, 154.5, 0.85)
cam.keyframe_insert(data_path="location", frame=120)

bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath="scene.blend")
print("✅ Saved Forza-grade scene.blend")
