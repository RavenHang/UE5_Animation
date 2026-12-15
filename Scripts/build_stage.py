"""Build a new UE5.9 stage and Level Sequence from a validated TrajectoryLab JSON.
Run in a fresh Unreal Python commandlet. Refuse to replace saved assets.
"""
import json
import math
import os
import re
from pathlib import Path
import unreal as u

BASE = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
SOURCE = Path(os.environ.get("ROUTE_JSON", BASE / "TrajectoryLab" / "demo.json"))
TAG = os.environ.get("STAGE_TAG", "")
if not re.fullmatch(r"[a-zA-Z0-9_]*", TAG):
    raise ValueError("Use only ASCII letters, digits and underscores for STAGE_TAG")
FOLDER = "/Game/AnimGenLab" + ("/" + TAG if TAG else "")
MAP = FOLDER + "/Stage"
SEQ = FOLDER + "/LS_Detour"
V = u.Vector
R = u.Rotator
MANNY = "/MoverExamples/Characters/Mannequins/"
MAT = "/Game/Levels/LevelPrototyping/Materials/MI_"
N = 121


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def read_routes():
    data = json.loads(SOURCE.read_text())
    obs = data["obstacle"]
    cx, cy, radius = (float(obs[k]) for k in ("x", "y", "radius"))
    check(310 <= cx <= 490 and -60 <= cy <= 60 and 45 <= radius <= 85,
          "Obstacle outside training range")
    check(data["fps"] == 30 and data["agent_radius"] == 35, "Expected 30 fps and 35 cm")
    for key, side in (("left", -1), ("right", 1)):
        pts = data["paths"][key]
        check(len(pts) == N and pts[0] == [0, 0] and pts[-1] == [800, 0], "Endpoint mismatch")
        for i, ((x,y), (x2,y2)) in enumerate(zip(pts, pts[1:])):
            check(abs(x-800*i/(N-1)) < .001 and abs(y) < 300, "Invalid waypoint")
            dx, dy = x2-x, y2-y
            check(dx > 0, "X must increase")
            t = max(0, min(1, ((cx-x)*dx+(cy-y)*dy)/(dx*dx+dy*dy)))
            check(math.hypot(x+dx*t-cx, y+dy*t-cy) > radius+35, "Insufficient clearance")
            if x <= cx <= x2:
                check(side*(y+dy*(cx-x)/dx-cy)>0, "Wrong side")
    return data


def load(path):
    o = u.load_asset(path)
    check(o is not None, "Missing asset " + path)
    return o


def build():
    data = read_routes()
    eal = u.EditorAssetLibrary
    check(not any(eal.does_asset_exist(x) for x in (MAP, SEQ)),
          "Stage or sequence exists. Use a new STAGE_TAG to keep your edits.")
    tools = u.AssetToolsHelpers.get_asset_tools()
    mesh = load(MANNY + "Meshes/SKM_Manny_Simple")
    walk = load(MANNY + "Animations/Manny/MM_Walk_InPlace")
    check(mesh.get_editor_property("skeleton")==walk.get_editor_property("skeleton"), "Wrong skeleton")
    shapes = {k:load("/Engine/BasicShapes/"+k) for k in ("Cylinder", "Cube")}
    colors = {k:load(MAT+k) for k in ("Grid_Gray","Solid_Red","Solid_Blue","Solid_White")}
    world = u.EditorLoadingAndSavingUtils.new_blank_map(False)
    check(world, "Could not make blank map")
    actors = u.get_editor_subsystem(u.EditorActorSubsystem)

    def spawn(cls, title, xyz, rot=R()):
        obj = actors.spawn_actor_from_class(cls,V(*xyz),rot)
        check(obj, title)
        obj.set_actor_label(title)
        return obj

    def prop(name, shape, color, pos, scale):
        actor = spawn(u.StaticMeshActor,name,pos)
        comp = actor.static_mesh_component
        comp.set_static_mesh(shapes[shape])
        comp.set_material(0,colors[color])
        actor.set_actor_scale3d(V(*scale))
        if name.startswith("Route"):
            actor.set_actor_enable_collision(False)
            comp.set_cast_shadow(False)
        return actor

    prop("Ground","Cube","Grid_Gray",(400,0,-10),(40,40,.2))
    obs = data["obstacle"]
    r = obs["radius"] / 50.
    prop("Obstacle","Cylinder","Solid_Red",(obs["x"],obs["y"],55),(r,r,1.1))
    for side, color in (("left","Solid_White"),("right","Solid_Blue")):
        for i, (x,y) in enumerate(data["paths"][side]):
            if i < 5 or i > N-6 or i%3: continue
            prop(f"Route_{side}_{i:03}", "Cylinder", color, (x,y,.35),(.085,.085,.007))
    for i in (0,800):
        prop(f"Route_end_{i}", "Cylinder", "Solid_White", (i,0,.25), (.65,.65,.005))
    for name, yaw, pitch, intensity in [("Key", -36, -48, 5.),("Fill", 142, -64, 2.5)]:
        light = spawn(u.DirectionalLight, name, (350,200,600), R(pitch=pitch,yaw=yaw))
        lc = light.get_component_by_class(u.DirectionalLightComponent)
        lc.set_mobility(u.ComponentMobility.MOVABLE)
        lc.set_intensity(intensity)
        if name == "Fill":
            lc.set_editor_property("cast_shadows", False)
    camera_pos = V(665,845,1090)
    view = u.MathLibrary.find_look_at_rotation(camera_pos,V(400,0,41))
    cam = spawn(u.CineCameraActor, "Overview", (665,845,1090), view)
    cine = cam.get_cine_camera_component()
    focus = cine.get_editor_property("focus_settings")
    focus.set_editor_property("focus_method", u.CameraFocusMethod.DISABLE)
    cine.set_editor_property("focus_settings", focus)
    cine.set_editor_property("current_focal_length", 30.)
    spawn(u.PlayerStart, "Observer", (1550,1300,120))
    actor = spawn(u.SkeletalMeshActor,"Walker",(0,0,1),R(yaw=-90))
    comp = actor.skeletal_mesh_component
    comp.set_skeletal_mesh_asset(mesh)
    comp.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE)
    comp.set_animation(walk)
    comp.set_position(0.,False)
    world.get_world_settings().set_editor_property('default_game_mode',u.GameModeBase)
    check(u.EditorLoadingAndSavingUtils.save_map(world, MAP),"Stage save failed")
    seq = tools.create_asset("LS_Detour",FOLDER,u.LevelSequence,u.LevelSequenceFactoryNew())
    check(seq,"Sequence create failed")
    seq.set_display_rate(u.FrameRate(30,1))
    seq.set_playback_start(0)
    seq.set_playback_end(N*2)
    bind = seq.add_possessable(actor)
    move = bind.add_track(u.MovieScene3DTransformTrack)
    anim = bind.add_track(u.MovieSceneSkeletalAnimationTrack)
    for ix,side in enumerate(("left","right")):
        points = data["paths"][side]
        start = ix*N
        transform = move.add_section()
        transform.set_range(start,start+N)
        channels = transform.get_all_channels()
        for t,(x,y) in enumerate(points):
            a,b = points[max(t-1,0)], points[min(t+1,N-1)]
            yaw = math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))-90
            for c,val in zip((channels[0],channels[1],channels[5]),(x,y,yaw)):
                c.add_key(u.FrameNumber(start+t), float(val), interpolation=u.MovieSceneKeyInterpolation.LINEAR)
        for j,val in {2:1.,3:0.,4:0.,6:1.,7:1.,8:1.}.items():
            channels[j].set_default(val)
        section = anim.add_section()
        section.set_range(start,start+N)
        settings = section.params
        settings.animation = walk
        section.params = settings
    cb = seq.add_possessable(cam)
    cut = seq.add_track(u.MovieSceneCameraCutTrack).add_section()
    cut.set_range(0,2*N)
    bid = u.MovieSceneObjectBindingID()
    bid.set_editor_property('guid',cb.get_id())
    cut.set_camera_binding_id(bid)
    check(eal.save_loaded_asset(seq,False), "Sequence save failed")
    player = spawn(u.LevelSequenceActor, "Detour playback", (0,0,0))
    player.set_sequence(seq)
    play = player.get_editor_property("playback_settings")
    play.set_editor_property("auto_play",True)
    play.set_editor_property("loop_count",u.MovieSceneSequenceLoopCount(value=-1))
    player.set_editor_property("playback_settings",play)
    check(u.EditorLoadingAndSavingUtils.save_map(world,MAP),"Stage resave failed")
    u.log(f"DETOUR_BUILT map={MAP} sequence={SEQ} shots=2 samples={N} rate=30")


if __name__ == '__main__':
    build()
