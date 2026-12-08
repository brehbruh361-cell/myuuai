import bpy, math, os
from mathutils import Vector

# MyuuAI Blender 3D demo - procedural stylized character walk cycle
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 65
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 120
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.filepath = os.path.join(os.path.expanduser("~"), "MYUU_RENDER", "myuuai_3d_demo.mp4")
os.makedirs(os.path.dirname(scene.render.filepath), exist_ok=True)

def mat(name, color, metallic=0.0, roughness=0.55):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Metallic"].default_value = metallic
    bs.inputs["Roughness"].default_value = roughness
    return m

skin = mat("Warm skin", (0.78, 0.48, 0.32))
hair = mat("Dark hair", (0.025, 0.035, 0.06))
jacket = mat("Indigo jacket", (0.055, 0.12, 0.32))
shirt = mat("Light shirt", (0.8, 0.82, 0.86))
pants = mat("Charcoal pants", (0.045, 0.055, 0.09))
shoe = mat("Shoes", (0.015, 0.02, 0.03))
eye = mat("Eyes", (0.012, 0.012, 0.018))
gold = mat("Gold trim", (0.85, 0.52, 0.12), 0.55)

def uv(name, loc, scale, material, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    bpy.ops.object.shade_smooth()
    o.data.materials.append(material)
    if parent:
        o.parent = parent
        o.location = loc
    return o

def cyl_between(name, a, b, radius, material, parent=None):
    mid = (Vector(a) + Vector(b)) / 2
    direction = Vector(b) - Vector(a)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=direction.length, location=mid)
    o = bpy.context.object
    o.name = name
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = direction.to_track_quat("Z", "Y")
    o.data.materials.append(material)
    bevel = o.modifiers.new("Soft edges", "BEVEL")
    bevel.width = 0.08
    bevel.segments = 3
    o.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    if parent:
        o.parent = parent
    return o

# Ground and backdrop
floor_mat = mat("Midnight blue floor", (0.018, 0.035, 0.075))
bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,0))
floor = bpy.context.object
floor.name = "Studio floor"
floor.data.materials.append(floor_mat)

# Character root and torso
root = bpy.data.objects.new("MYUU_CHARACTER_ROOT", None)
scene.collection.objects.link(root)
torso = uv("Jacket torso", (0,0,2.25), (0.58,0.34,0.78), jacket, root)
uv("Shirt front", (0,-0.285,2.28), (0.24,0.07,0.57), shirt, root)
uv("Neck", (0,0,3.08), (0.19,0.18,0.2), skin, root)
uv("Head", (0,-0.015,3.62), (0.48,0.42,0.58), skin, root)
uv("Hair cap", (0,0.015,3.98), (0.5,0.43,0.31), hair, root)
uv("Hair fringe", (0,-0.37,3.82), (0.42,0.16,0.2), hair, root)
for x in (-0.17, 0.17):
    uv("Eye", (x,-0.414,3.68), (0.045,0.025,0.07), eye, root)
uv("Smile", (0,-0.424,3.43), (0.10,0.018,0.025), hair, root)

# Shoulder/arm pivot empties; child geometry rotates as a unit
for side, x in (("L",-0.62),("R",0.62)):
    pivot = bpy.data.objects.new("Arm_"+side+"_PIVOT", None)
    scene.collection.objects.link(pivot)
    pivot.parent = root
    pivot.location = (x,0,2.78)
    upper = cyl_between("Jacket sleeve "+side, (0,0,0), (0,-0.02,-0.62), 0.19, jacket, pivot)
    fore = cyl_between("Forearm "+side, (0,-0.02,-0.62), (0,-0.08,-1.08), 0.13, skin, pivot)
    uv("Hand "+side, (0,-0.08,-1.12), (0.14,0.13,0.15), skin, pivot)
    pivot["side"] = side
    for frame, angle in ((1,-0.48 if side=="L" else 0.48),(16,0.48 if side=="L" else -0.48),(31,-0.48 if side=="L" else 0.48),(46,0.48 if side=="L" else -0.48),(61,-0.48 if side=="L" else 0.48)):
        pivot.rotation_euler[0] = angle
        pivot.keyframe_insert(data_path="rotation_euler", frame=frame)

# Leg pivots
for side, x in (("L",-0.25),("R",0.25)):
    pivot = bpy.data.objects.new("Leg_"+side+"_PIVOT", None)
    scene.collection.objects.link(pivot)
    pivot.parent = root
    pivot.location = (x,0,1.72)
    cyl_between("Pants leg "+side, (0,0,0), (0,0,-0.85), 0.22, pants, pivot)
    cyl_between("Shoe "+side, (0,-0.02,-0.88), (0,-0.34,-0.88), 0.17, shoe, pivot)
    for frame, angle in ((1,-0.38 if side=="L" else 0.38),(16,0.38 if side=="L" else -0.38),(31,-0.38 if side=="L" else 0.38),(46,0.38 if side=="L" else -0.38),(61,-0.38 if side=="L" else 0.38)):
        pivot.rotation_euler[0] = angle
        pivot.keyframe_insert(data_path="rotation_euler", frame=frame)

# Walk bob
for frame, z in ((1,0),(8,0.09),(16,0),(24,0.09),(31,0),(39,0.09),(46,0),(54,0.09),(61,0)):
    root.location.z = z
    root.keyframe_insert(data_path="location", frame=frame)
# Loop animation
if scene.animation_data and scene.animation_data.action:
    for fc in scene.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
        mod = fc.modifiers.new("CYCLES")
        
# Camera
bpy.ops.object.camera_add(location=(0,-10,3.0))
cam = bpy.context.object
cam.name = "MYUU_CAMERA"
cam.rotation_euler = (Vector((0,0,2.05)) - cam.location).to_track_quat("-Z","Y").to_euler()
cam.data.lens = 52
scene.camera = cam

# Lighting
def area(name, loc, energy, size, color, target=(0,0,2)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    l = bpy.context.object
    l.name = name
    l.data.energy = energy
    l.data.shape = "DISK"
    l.data.size = size
    l.data.color = color
    l.rotation_euler = (Vector(target)-l.location).to_track_quat("-Z","Y").to_euler()
area("Key softbox", (4,-5,7), 850, 5, (0.72,0.84,1.0))
area("Warm fill", (-4,-3,4), 500, 4, (1.0,0.62,0.36))
area("Blue rim", (1,3,5), 1100, 3, (0.22,0.48,1.0))

scene.world.color = (0.025,0.025,0.04)
scene.view_settings.view_transform = "AgX"
scene.frame_set(1)
scene.render.image_settings.color_mode = "RGB"
scene.render.resolution_percentage = 65
bpy.ops.render.render(animation=True)
print("MYUUAI 3D DEMO SELESAI:", scene.render.filepath)
