"""Paired held-out comparison. All 120 polyline segments count, including endpoints."""
import argparse
import json
from pathlib import Path
import torch
from motion import AGENT, X, decode, teacher, scenes, load, MEAN

HERE = Path(__file__).resolve().parent


def score(scene, y):
    cx, cy, radius, side = scene.double().T
    x, y = X.double(), y.double()
    dx, dy = x.diff(), y.diff(dim=1)
    vx, vy = cx[:, None] - x[:-1], cy[:, None] - y[:, :-1]
    t = ((vx * dx + vy * dy) / (dx**2 + dy**2)).clamp(0, 1)
    d = torch.hypot(vx - t * dx, vy - t * dy).amin(1) - (radius + AGENT)
    idx = torch.searchsorted(x, cx.contiguous()) - 1
    j = torch.arange(len(y))
    y_cross = y[j, idx] + (cx - x[idx]) * dy[j, idx] / dx[idx]
    correct = side * (y_cross - cy) > 0
    safe = d > 0
    length = torch.hypot(dx, dy).sum(1)
    return dict(n=len(y), safe=int(safe.sum()), side_correct=int(correct.sum()),
                success=int((safe & correct).sum()), success_pct=float((safe & correct).double().mean() * 100),
                mean_length_cm=float(length.mean()), mean_clearance_cm=float(d.mean()),
                p05_clearance_cm=float(d.quantile(.05)), min_clearance_cm=float(d.min()))


def diversity(scene, model):
    """RMS across within-condition sample stds; excludes between-scene differences."""
    seeds = list(range(2026, 2034))

    def rms(draw):
        y = torch.stack([draw(seed) for seed in seeds]).double()
        return float(y.var(dim=0, correction=1).mean().sqrt())

    return dict(seeds=seeds, n_scenes=len(scene),
                rms_std_cm=dict(geometry_planner=0.,
                                stochastic_teacher=rms(lambda seed: decode(teacher(scene, seed))),
                                **{f'ddim{k}': rms(lambda seed: decode(model.sample(scene, k, seed)))
                                   for k in (4, 20, 100)}))


def evaluate(model, demo_path):
    torch.set_num_threads(2)
    scene = scenes(1024, 20261215)
    train = scenes(8192, 43)
    train_y = decode(teacher(train, 44))
    # A single mean route learned from all training examples mirrored to the same side.
    mean_arc = (train[:, 3:] * train_y).mean(0)
    blind = scene.clone()
    blind[:, :3] = MEAN[:3]
    methods = {
        'straight': torch.zeros(len(scene), len(X)),
        'mean_arc': scene[:, 3:] * mean_arc,
        'geometry_planner': decode(teacher(scene)),
        'fixed_geometry_ddim20': decode(model.sample(blind, 20)),
        **{f'ddim{k}': decode(model.sample(scene, k)) for k in (4, 20, 100)}
    }
    scores = {name: score(scene, yy) for name, yy in methods.items()}
    demo = json.loads(demo_path.read_text())
    obstacle = demo['obstacle']
    if demo['agent_radius'] != AGENT:
        raise ValueError('demo uses an incompatible agent radius')
    result = {}
    for name, side in [('left', -1.), ('right', 1.)]:
        xy = torch.tensor(demo['paths'][name])
        assert torch.equal(xy[:, 0], X) and xy[0, 1] == xy[-1, 1] == 0
        geometry = torch.tensor([[obstacle['x'], obstacle['y'], obstacle['radius'], side]])
        result[name] = score(geometry, xy[:, 1][None])
    return dict(test_seed=20261215, noise_seed=2026, train_examples=score(train, train_y),
                methods=scores, demo=result, diversity=diversity(scene, model))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--model', type=Path, default=HERE / 'route.pt')
    p.add_argument('--output', type=Path, default=HERE / 'metrics.json')
    p.add_argument('--demo', type=Path, default=HERE / 'demo.json')
    args = p.parse_args()
    text = json.dumps(evaluate(load(args.model), args.demo), indent=2, allow_nan=False)
    args.output.write_text(text + '\n')
    print(text)
