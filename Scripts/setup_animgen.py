"""Create or verify the UE 5.9 AnimGen training assets, without starting a trainer."""

import unreal as ue


DEST = "/Game/AnimGenLab/Native"
SOURCE = "/Game/Characters/UEFN_Mannequin"
FPS = 30
LOOKAHEAD_SECONDS = 1.0
NUM_SAMPLES = 4


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def locomotion_paths():
    yield f"{SOURCE}/Animations/Idle/M_Neutral_Stand_Idle_Loop"
    for gait in ("Walk", "Run"):
        prefix = f"{SOURCE}/Animations/{gait}/M_Neutral_{gait}"
        for direction in ("F", "FL", "FR", "LL", "RR", "B", "BL", "BR"):
            yield f"{prefix}_Loop_{direction}"
        for action in ("Start", "Stop"):
            for foot in ("Lfoot", "Rfoot"):
                yield f"{prefix}_{action}_F_{foot}"


def load_checked(path, cls):
    obj = ue.load_asset(path)
    require(isinstance(obj, cls), f"Missing or incompatible {cls.__name__} at {path}. Check Git LFS.")
    return obj


def main():
    ue.log(f"ANIMGEN_SETUP engine={ue.SystemLibrary.get_engine_version()}")
    skeleton = load_checked(f"{SOURCE}/Meshes/SK_UEFN_Mannequin", ue.Skeleton)
    clips = [load_checked(path, ue.AnimSequence) for path in locomotion_paths()]
    for clip in clips:
        require(clip.get_editor_property("skeleton") == skeleton, f"Different skeleton on {clip.get_name()}")
        require(clip.get_editor_property("additive_anim_type").value == 0,
                f"Additive animation is unsupported: {clip.get_name()}")

    tools = ue.AssetToolsHelpers.get_asset_tools()
    assets = ue.get_editor_subsystem(ue.EditorAssetSubsystem)
    pending = []

    def training_asset(name, cls):
        path = f"{DEST}/{name}"
        if assets.does_asset_exist(path):
            return load_checked(path, cls)
        factory = getattr(ue, cls.__name__ + "EditorFactory")()
        obj = tools.create_asset(name, DEST, cls, factory)
        require(obj is not None and obj.get_path_name() == f"{path}.{name}", f"Could not create {path}")
        pending.append(obj)
        return obj

    db = training_asset("ADB_UEFN_Locomotion", ue.AnimDatabase)
    if db in pending:
        db.set_editor_property("skeleton", skeleton)  # Changing skeleton clears entries.
        db.set_editor_property("frame_rate", ue.FrameRate(FPS, 1))
        db.set_editor_property("entries", clips)
    rate = db.get_frame_rate()
    require(db.get_skeleton() == skeleton and (rate.numerator, rate.denominator) == (FPS, 1),
            "Unexpected skeleton or frame rate. Existing assets were left untouched.")
    require(db.get_sequence_num() == len(clips) and list(db.get_editor_property("entries")) == clips,
            "Database does not match the selected clips. Existing assets were left untouched.")
    # Native TrajectoryFollow trims the lookahead before the controller samples nine-frame windows.
    lengths = [db.get_sequence_frame_num(i) for i in range(len(clips))]
    require(min(lengths) >= round(LOOKAHEAD_SECONDS * FPS) + 9, "Clip too short for control windows")
    require(db.get_bone_num() > 0 and db.get_total_frame_num() == sum(lengths), "Invalid database")

    encoder = training_asset("AE_UEFN_Locomotion", ue.AnimGenAutoEncoder)
    enc_settings = encoder.get_training_settings()
    if encoder in pending:
        enc_settings.set_editor_property("database", db)
    require(enc_settings.get_editor_property("database") == db, "Encoder database mismatch")

    controller = training_asset("AGC_UEFN_Trajectory", ue.AnimGenController)
    settings = controller.get_training_settings()
    behavior_cls = ue.load_class(None, "/Script/AnimGen.AnimGenBehavior_TrajectoryFollow")
    require(behavior_cls is not None, "Missing native Trajectory Follow behavior")
    if controller in pending:
        settings.set_editor_property("database", db)
        settings.set_editor_property("auto_encoder", encoder)
        behavior = ue.new_object(behavior_cls, outer=settings)
        behavior.set_editor_property("trajectory_future_time", LOOKAHEAD_SECONDS)
        behavior.set_editor_property("trajectory_past_time", 0.0)
        behavior.set_editor_property("trajectory_sample_num", NUM_SAMPLES)
        settings.set_editor_property("behavior", behavior)
    behavior = settings.get_editor_property("behavior")
    require(settings.get_editor_property("database") == db and
            settings.get_editor_property("auto_encoder") == encoder, "Controller input mismatch")
    require(behavior and behavior.get_class() == behavior_cls and
            behavior.get_editor_property("trajectory_sample_num") == NUM_SAMPLES and
            behavior.get_editor_property("trajectory_past_time") == 0.0 and
            behavior.get_editor_property("trajectory_future_time") == LOOKAHEAD_SECONDS,
            "Controller behavior mismatch")

    # Never resave a source clip, an existing training asset or unrelated dirty packages.
    for obj in pending:
        require(assets.save_loaded_asset(obj, False), f"Could not save {obj.get_path_name()}")
    ue.log(f"ANIMGEN_SETUP_OK created={len(pending)} reused={3-len(pending)} "
           f"clips={len(clips)} frames={sum(lengths)} seconds={db.get_total_duration():.3f} "
           f"fps={FPS} bones={db.get_bone_num()} behavior={behavior.get_class().get_name()} "
           f"lookahead={LOOKAHEAD_SECONDS} samples={NUM_SAMPLES} training_started=False")


if __name__ == "__main__":
    main()
