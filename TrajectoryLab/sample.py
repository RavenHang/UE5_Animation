"""Write left/right routes for the UE Sequencer importer."""
import argparse
import json
from pathlib import Path
import torch
from motion import X, AGENT, FPS, decode, load
from evaluate import score

HERE = Path(__file__).resolve().parent


def generate(args):
    torch.set_num_threads(2)
    scene = torch.tensor([[args.x, args.y, args.radius, s] for s in (-1., 1.)])
    model = load(args.model)
    y = decode(model.sample(scene, args.steps, args.seed))
    checked = score(scene, y)
    if checked['success'] != len(y):
        raise ValueError(f'Route verification failed, output left untouched: {checked}')
    paths = {label: torch.stack((X, yi), 1).tolist() for label, yi in zip(('left', 'right'), y)}
    data = dict(fps=FPS, obstacle=dict(x=args.x, y=args.y, radius=args.radius),
                agent_radius=AGENT, paths=paths)
    args.output.write_text(json.dumps(data, allow_nan=False) + '\n')
    print(args.output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--x', type=float, default=400.)
    parser.add_argument('--y', type=float, default=0.)
    parser.add_argument('--radius', type=float, default=65.)
    parser.add_argument('--steps', type=int, default=20)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--model', type=Path, default=HERE / 'route.pt')
    parser.add_argument('--output', type=Path, default=HERE / 'demo.json')
    args = parser.parse_args()
    if not (310 <= args.x <= 490 and -60 <= args.y <= 60 and 45 <= args.radius <= 85):
        parser.error('outside training range: x in [310,490], y in [-60,60], radius in [45,85]')
    generate(args)
