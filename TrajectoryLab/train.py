"""Train the conditional DDPM denoiser on synthetic XY route plans."""
import argparse
import json
from pathlib import Path
import torch
import torch.nn.functional as F
from motion import Denoiser, STEPS, alpha, scenes, teacher


def train(args):
    torch.set_num_threads(2)
    torch.manual_seed(args.seed)
    scene = scenes(8192, args.seed + 1)
    coeffs = teacher(scene, args.seed + 2)
    model = Denoiser()
    model.std.copy_(coeffs.std(0))
    clean = coeffs / model.std
    optimizer = torch.optim.AdamW(model.parameters(), lr=.002, weight_decay=.01)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.updates, eta_min=.00005)
    history, loss_sum = [], 0.
    batch = 256
    for i in range(1, args.updates + 1):
        idx = torch.randint(len(scene), (batch,))
        x0 = clean[idx]
        t = torch.randint(1, STEPS + 1, (batch, 1))
        a = alpha(t)
        z = a.sqrt() * x0 + (1. - a).sqrt() * torch.randn_like(x0)
        loss = F.mse_loss(model(z, scene[idx], t), x0)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        sched.step()
        loss_sum += loss.item()
        if i % 250 == 0 or i == args.updates:
            count = i - (history[-1]['iteration'] if history else 0)
            history.append(dict(iteration=i, mean_mse=loss_sum / count))
            print(history[-1], flush=True)
            loss_sum = 0.
    args.output.mkdir(parents=True, exist_ok=True)
    meta = dict(seed=args.seed, n_train=len(scene), batch=batch, updates=args.updates,
                parameters=sum(p.numel() for p in model.parameters()),
                torch=str(torch.__version__), device='cpu')
    torch.save(dict(meta=meta, state_dict=model.state_dict()), args.output / 'route.pt')
    (args.output / 'training.json').write_text(json.dumps(dict(**meta, log=history), indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--updates', type=int, default=6000)
    p.add_argument('--output', type=Path, default=Path(__file__).resolve().parent)
    train(p.parse_args())
