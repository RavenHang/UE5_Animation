"""Reproduce report diagnostics and figure data from the checkpoint and metrics.json."""
import argparse
import json
from pathlib import Path
import torch
from motion import X, AGENT, load, decode, teacher, scenes, MEAN
from evaluate import score

HERE = Path(__file__).resolve().parent


def clearance(scene, y):
    """Compute each polyline's signed minimum clearance via vector projection."""
    xy = torch.stack((X.double().expand_as(y), y.double()), dim=2)
    delta = scene[:, :2].double()[:, None, :] - xy[:, :-1]
    segments = xy.diff(dim=1)
    u = ((segments * delta).sum(2) / segments.square().sum(2)).clamp(0, 1)
    d = (delta - segments * u[:, :, None]).norm(dim=-1).amin(1)
    return d - AGENT - scene[:, 2]


def analyze(weights, metrics):
    model = load(weights)
    ref = json.loads(metrics.read_text())
    test = scenes(1024, ref['test_seed'])
    blind = test.clone()
    blind[:, :3] = MEAN[:3]
    trajectories = {'ddim20': decode(model.sample(test, 20, ref['noise_seed'])),
                    'fixed_geometry_ddim20': decode(model.sample(blind, 20, ref['noise_seed']))}
    payload = {'x': X.tolist(), 'bins': []}
    for key, y in trajectories.items():
        summary = score(test, y)
        assert summary == ref['methods'][key], 'Run evaluate.py with the same checkpoint first'
        d = clearance(test, y)
        assert abs(float(d.mean()) - summary['mean_clearance_cm']) < 1e-8
        payload[key] = d.sort().values.tolist()

    d = clearance(test, trajectories['fixed_geometry_ddim20'])
    side = test[:, 3] * test[:, 1]
    print('Signed obstacle offset / cases / failures with fixed geometry')
    for start in range(-60, 60, 20):
        mask = (side >= start) & (side < start + 20)
        n = int(mask.sum())
        failed = int((d[mask] <= 0).sum())
        print(f'[{start:3d}, {start + 20:3d})    {n}    {failed}')
        payload['bins'].append([start, n, failed])
    idx = int(d.argmin())
    worst = {'scene': test[idx].tolist(), 'index': idx}
    print('Smallest fixed-geometry clearance at scene', idx, worst['scene'])
    for key, y in trajectories.items():
        worst[key] = y[idx].tolist()
        worst[key + '_cm'] = float(clearance(test, y)[idx])
        print(key, worst[key + '_cm'], 'cm')
    payload['worst'] = worst
    base = torch.tensor([[400., 0., 65., 1.]])
    payload['diversity'] = {
        str(k): [decode(model.sample(base, k, seed))[0].tolist() for seed in range(2026, 2034)]
        for k in (4, 20, 100)
    }
    payload['trainpaths'] = decode(teacher(base.expand(10, -1), 44)).tolist()
    return payload


if __name__ == '__main__':
    torch.set_num_threads(2)
    p = argparse.ArgumentParser()
    p.add_argument('--model', type=Path, default=HERE / 'route.pt')
    p.add_argument('--metrics', type=Path, default=HERE / 'metrics.json')
    p.add_argument('--output', type=Path, help='Save plot coordinates and subgroup counts as JSON')
    args = p.parse_args()
    data = analyze(args.model, args.metrics)
    if args.output:
        args.output.write_text(json.dumps(data, allow_nan=False) + '\n')
