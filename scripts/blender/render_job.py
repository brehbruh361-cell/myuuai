import bpy, sys, json, math
from mathutils import Vector
args=sys.argv[sys.argv.index("--")+1:]
job=json.load(open(args[0],encoding="utf-8"))
scene=bpy.context.scene
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
scene.render.engine="BLENDER_EEVEE_NEXT"
scene.render.resolution_x=720; scene.render.resolution_y=1280; scene.render.resolution_percentage=100
scene.render.fps=24
duration=max(3,min(120,int(job.get("duration",10))))
scene.frame_end=duration*24
scene.render.image_settings.file_format="FFMPEG"
scene.render.ffmpeg.format="MPEG4"; scene.render.ffmpeg.codec="H264"
scene.render.filepath=job["output"]
scene.world.color=(0.025,0.025,0.04)
def mat(name,color,metal=0):
 m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.metallic=metal; m.roughness=.3; return m
blue=mat("Electric blue",(0.02,.18,.8),.45); gold=mat("Warm gold",(.95,.42,.04),.25); dark=mat("Deep background",(.012,.018,.04))
bpy.ops.mesh.primitive_plane_add(size=30, location=(0,0,-1.4)); bpy.context.object.data.materials.append(dark)
for i in range(5):
 x=(i-2)*1.15
 bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=.48, location=(x,0,0))
 ob=bpy.context.object; ob.name="Animated subject "+str(i); ob.data.materials.append(blue if i%2==0 else gold)
 ob.location.z=-.2+i*.22
 ob.keyframe_insert(data_path="location",frame=1)
 ob.location.z+=.8+(i%2)*.4; ob.location.x+=.5
 ob.keyframe_insert(data_path="location",frame=scene.frame_end//2)
 ob.location.z=-.2+i*.22; ob.location.x=x
 ob.keyframe_insert(data_path="location",frame=scene.frame_end)
 ob.rotation_euler=(0,0,0); ob.keyframe_insert(data_path="rotation_euler",frame=1)
 ob.rotation_euler=(math.pi*2,math.pi,math.pi*2); ob.keyframe_insert(data_path="rotation_euler",frame=scene.frame_end)
for frame in scene.frame_set.__doc__ or []: pass
bpy.ops.object.light_add(type="AREA", location=(2,-5,7)); bpy.context.object.data.energy=1500
bpy.ops.object.camera_add(location=(0,-11,2))
cam=bpy.context.object; cam.data.lens=48; cam.rotation_euler=(Vector((0,0,0))-cam.location).to_track_quat("-Z","Y").to_euler()
scene.camera=cam
cam.location.x=-1.0; cam.keyframe_insert(data_path="location",frame=1)
cam.location.x=1.0; cam.keyframe_insert(data_path="location",frame=scene.frame_end)
scene.render.image_settings.color_mode="RGB"
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=job["output"]+".blend")
bpy.ops.render.render(animation=True)
