"""Use -ExecutePythonScript for training. Use -run=pythonscript with existing assets to verify."""
import json
import math
import os
from pathlib import Path
import tempfile
import time
import traceback
import unreal as u

PROJECT = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
SOURCE = "/Game/AnimGenLab/Native"
DEST = "/Game/AnimGenLab/Pilot"
if os.environ.get("ANIMGEN_PILOT_REPLICA") == "1":
    DEST += "Replica"
NAMES = ("ADB_UEFN_Locomotion", "AE_UEFN_Locomotion", "AGC_UEFN_Trajectory")
STEPS = ([2500], [4000, 1200])
ASSETS = u.get_editor_subsystem(u.EditorAssetSubsystem)
TOOLS = u.AssetToolsHelpers.get_asset_tools()


def check(value, message):
    if not value:
        raise RuntimeError(message)


def validate(db, ae, ctrl):
    check(db.get_sequence_num() == 25 and db.get_total_frame_num() == 2662, "Unexpected training data")
    for model in [ae, ctrl]:
        check(model.get_training_settings().get_editor_property("database") == db, "Bad model database")
        check(model.is_valid(), f"Missing trained network in {model.get_name()}")
    settings = ctrl.get_training_settings()
    check(settings.get_editor_property("auto_encoder") == ae, "Wrong autoencoder")
    check(settings.get_editor_property("behavior").get_class().get_name() == "AnimGenBehavior_TrajectoryFollow",
          "Wrong behavior")
    check(ae.get_encoding_size() == 32, "Unexpected encoding")
    u.log(f"PILOT_VALID frames={db.get_total_frame_num()} bones={ae.get_bone_num()} "
          f"latent={ae.get_encoding_size()} controller={ctrl.is_valid()}")


def prepare():
    source = [u.load_asset(f"{SOURCE}/{name}") for name in NAMES]
    check(all(source), "Missing native setup assets")
    db, ae, ctrl = [TOOLS.duplicate_asset(name + "_Pilot", DEST, obj) for name, obj in zip(NAMES, source)]
    check(db and ae and ctrl, "Could not duplicate assets")

    common = dict(database=db, device=u.AnimGenTrainingDevice.CPU, batch_size=32, enable_logging=True,
                  warmup_iterations=100, random_seed=1234, use_compressed_linear_layers=False)
    for model, extra in [
        (ae, dict(encoding_size=32, hidden_unit_num=128, layer_num=2, number_of_iterations=STEPS[0][0])),
        (ctrl, dict(auto_encoder=ae, denoiser_hidden_unit_num=192, denoiser_layer_num=3,
                    LOD0HiddenUnitNum=128, LOD0LayerNum=3, LOD1HiddenUnitNum=96, LOD1LayerNum=2,
                    LOD2HiddenUnitNum=64, LOD2LayerNum=2, denoiser_steps=4,
                    number_of_training_iterations=STEPS[1][0], number_of_distillation_iterations=STEPS[1][1]))
    ]:
        # UE can copy the transient trainer reference from a class default object.
        # Recreate it under the pilot instead of starting a trainer on the wrong owner.
        if model.get_trainer().get_outer() != model:
            cls = model.get_trainer().get_class()
            model.set_editor_property("trainer", u.new_object(cls, outer=model))
        settings = model.get_training_settings()
        check(settings.get_outer() == model, "Bad settings outer")
        for key, value in {**common, **extra}.items():
            settings.set_editor_property(key, value)
    for model in [ae, ctrl]:
        s = model.get_training_settings()
        u.log(f"PILOT_PREPARE obj={model.get_path_name()} owner={model.get_trainer().get_outer()} db={s.get_editor_property('database')}")
        check(model.get_trainer().get_outer() == model, "Bad trainer outer")
        check(s.get_editor_property("database") == db, "Bad database reference")
    return db, ae, ctrl


class Pilot:
    def __init__(self):
        self.assets = prepare()
        self.stage = 0
        self.results = []
        base = PROJECT / "Intermediate" / "AnimGen"
        base.mkdir(exist_ok=True, parents=True)
        self.run = Path(tempfile.mkdtemp(prefix="pilot-", dir=base))
        self.libs = os.pathsep.join(filter(None, [str(PROJECT / "Scripts" / "PilotCPU"),
            str(base / "PilotDeps"), os.environ.get("ANIMGEN_PILOT_LIBS", "")]))

    def start(self):
        self.model = self.assets[1 + self.stage]
        self.trainer = self.model.get_trainer()
        self.samples = [[] for _ in STEPS[self.stage]]
        self.deadline = time.monotonic() + 180
        u.log("PILOT_START " + self.model.get_name())
        # Pass the opt-in hook to the worker, restoring the editor environment immediately.
        env = {"PYTHONPATH": self.libs, "ANIMGEN_PILOT_RUN": str(self.run), "PYTHONDONTWRITEBYTECODE": "1"}
        old = {key: os.getenv(key) for key in env}
        try:
            os.environ.update(env)
            self.trainer.start_training()
        finally:
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        check(self.trainer.is_training(), str(self.trainer.get_error_message()))

    def tick(self, dt):
        try:
            if self.trainer.is_training():
                check(time.monotonic() < self.deadline, "Timed out")
                for i, log in enumerate(self.samples):
                    step = self.trainer.get_iteration(i)
                    loss = self.trainer.get_training_loss(i)
                    if step > 0 and loss > 0 and math.isfinite(loss) and (not log or step >= log[-1][0] + 100):
                        log.append([step, round(loss, 5)])
                return True
            info = json.loads((self.run / (self.model.get_name() + ".json")).read_text())
            check(info["updates"] == STEPS[self.stage], f"Incomplete training: {info}")
            check(self.model.is_valid(), "No updated network")
            check(all(self.samples), "No loss readings")
            info["sampled_training_loss"] = self.samples
            self.results.append(info)
            u.log("PILOT_FINISHED " + json.dumps(info))
            if self.stage == 0:
                self.stage = 1
                self.start()
                return True
            validate(*self.assets)
            for asset in self.assets:
                check(ASSETS.save_loaded_asset(asset, False), asset.get_name())
            result = {"engine": u.SystemLibrary.get_engine_version(), "stages": self.results}
            (self.run / "training.json").write_text(json.dumps(result, indent=2))
            u.log("PILOT_SAVED " + str(self.run))
        except Exception:
            u.log_error(traceback.format_exc())
            if self.trainer.is_training():
                self.trainer.stop_training()
        u.EditorPythonScripting.set_keep_python_script_alive(False)
        return False


def main():
    targets = [f"{DEST}/{name}_Pilot" for name in NAMES]
    flags = [ASSETS.does_asset_exist(p) for p in targets]
    if any(flags):
        check(all(flags), "Existing pilot is incomplete. No assets were overwritten.")
        validate(*(u.load_asset(p) for p in targets))
        u.log("PILOT_REOPENED " + DEST)
        return
    check(os.getenv("ANIMGEN_TRAIN_PILOT") == "1", "Pass ANIMGEN_TRAIN_PILOT=1 to train")
    training = Pilot()
    training.start()
    u.register_ticker_callback(training.tick, 0.05)
    u.EditorPythonScripting.set_keep_python_script_alive(True)


if __name__ == "__main__":
    main()
