"""Validate saved map bindings and every trajectory key against the input JSON."""
import math
import sys
from pathlib import Path
import unreal as u

sys.path.insert(0, str(Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())) / "Scripts"))
from build_stage import read_routes, MAP, SEQ, N, MANNY, check, load


def verify():
    data = read_routes()
    world = u.EditorLoadingAndSavingUtils.load_map(MAP)
    check(world, "Could not load map")
    seq = load(SEQ)
    actors = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
    player, = [a for a in actors if isinstance(a,u.LevelSequenceActor)]
    check(player.get_sequence()==seq, "Wrong auto-play asset")
    playback = player.get_editor_property('playback_settings')
    check(playback.get_editor_property('auto_play') and
          playback.get_editor_property('loop_count').get_editor_property('value')==-1,'No auto-loop')
    walker, = [a for a in actors if a.get_actor_label()=='Walker']
    check(walker.skeletal_mesh_component.get_editor_property('skeletal_mesh_asset') ==
          load(MANNY+'Meshes/SKM_Manny_Simple'), 'Wrong mesh')
    obstacle, = [a for a in actors if a.get_actor_label()=='Obstacle']
    obs = data['obstacle']
    loc = obstacle.get_actor_location()
    check(abs(obs['x']-loc.x)+abs(obs['y']-loc.y)+abs(obs['radius']-50*obstacle.get_actor_scale3d().x)<.001,
          'Stage / model disagreement')
    check(seq.get_display_rate().numerator==30 and seq.get_display_rate().denominator==1,'Bad FPS')
    check(seq.get_playback_start()==0 and seq.get_playback_end()==2*N,'Unexpected length')
    tracks = [t for b in seq.get_bindings() for t in b.get_tracks()]
    moves, = [t for t in tracks if isinstance(t,u.MovieScene3DTransformTrack)]
    anim, = [t for t in tracks if isinstance(t,u.MovieSceneSkeletalAnimationTrack)]
    cut, = [t for t in seq.get_tracks() if isinstance(t,u.MovieSceneCameraCutTrack)]
    check(len(cut.get_sections())==1 and cut.get_sections()[0].get_end_frame()==N*2,'Camera range')
    def sections(track):
        ss = sorted(track.get_sections(),key=lambda s:s.get_start_frame())
        check([(s.get_start_frame(),s.get_end_frame()) for s in ss]==[(0,N),(N,2*N)],'Section range')
        return ss
    for s in sections(anim):
        check(s.params.animation==load(MANNY+'Animations/Manny/MM_Walk_InPlace'),'Wrong walk clip')
    errors = []
    for section, side in zip(sections(moves),('left','right')):
        channels = section.get_all_channels()
        points = data['paths'][side]
        for j in (0,1,5):
            keys = channels[j].get_keys()
            check(len(keys)==N,'Missing keys')
            for t,k in enumerate(keys):
                check(k.get_time().frame_number.value==section.get_start_frame()+t,'Key timing')
                check(k.get_interpolation_mode()==u.RichCurveInterpMode.RCIM_LINEAR,'Unexpected interpolation')
                a,b = points[max(t-1,0)],points[min(t+1,N-1)]
                expected = points[t][j] if j<2 else math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))-90
                errors.append(abs(expected-k.get_value()))
    check(max(errors)<.001,'Key mismatch')
    u.log(f"DETOUR_VERIFIED engine={u.SystemLibrary.get_engine_version()} samples={N*2} "
          f"keys={len(errors)} max_abs_error={max(errors):.9g} autoplay=loop fps=30")


if __name__=='__main__':
    verify()
