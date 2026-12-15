"""Opt-in instrumentation for only the two AnimGen pilot trainer processes."""
import os
import sys
from pathlib import Path


def instrument():
    import atexit
    import json
    from collections import Counter
    import torch
    from torch.optim.optimizer import register_optimizer_step_post_hook

    # UE writes UTF-16 for non-ASCII project paths, while the worker
    # uses Python's default UTF-8 encoding to read the generated JSON.
    config = json.loads(Path(sys.argv[1]).read_bytes())
    if config["Device"] != "CPU" or not config["TaskName"].endswith("_Pilot"):
        return
    utf8 = Path(os.environ["ANIMGEN_PILOT_RUN"]) / Path(sys.argv[1]).name
    utf8.write_text(json.dumps(config), encoding="utf-8")
    sys.argv[1] = str(utf8)
    # The UE 5.9 trainer requests page-locked memory even on CPU. On Apple
    # Silicon torch 2.11 tries to put this storage on MPS and raises an error.
    # Keep the CPU tensor in its original storage. Do not patch engine files.
    if sys.platform == "darwin":
        torch.Tensor.pin_memory = lambda self, *a, **kw: self

    updates = Counter()
    def count(optimizer, args, kwargs):
        updates[id(optimizer)] += 1
    register_optimizer_step_post_hook(count)

    def record():
        info = {"name": config["TaskName"], "torch": str(torch.__version__),
                "device": config["Device"], "updates": list(updates.values())}
        outfile = Path(os.environ["ANIMGEN_PILOT_RUN"]) / (info["name"] + ".json")
        outfile.write_text(json.dumps(info), encoding="utf-8")
    atexit.register(record)


if (os.environ.get("ANIMGEN_PILOT_RUN") and len(sys.argv) == 2
        and Path(sys.argv[0]).name in {"train_autoencoder.py", "train_controller.py"}):
    instrument()
