"""Conditional diffusion of seven lateral B-spline coefficients. All distances in cm."""
import math
import torch
from torch import nn

FPS, STEPS, AGENT = 30, 100, 35.
X = torch.linspace(0., 800., 4 * FPS + 1)


def spline_basis():
    # 11 coefficients. Clamping first/last two to zero fixes y and its endpoint slopes.
    u = (X / 800.)[:, None]
    knots = torch.cat((torch.zeros(3), torch.linspace(0, 1, 9), torch.ones(3)))
    b = ((knots[:-1] <= u) & (u < knots[1:])).float()
    for k in (1, 2, 3):
        n = len(b[0]) - 1
        def ratio(i):
            return (u - knots[i:n + i]) / (knots[i+k:n+i+k] - knots[i:n + i]).clamp_min(1e-8)
        b = ratio(0) * b[:, :-1] + (1 - ratio(1)) * b[:, 1:]
    # u=1 maps to the fixed last control point, hence a zero row for the free ones.
    return b[:, 2:-2].contiguous()


BASIS = spline_basis()
MEAN = torch.tensor([400., 0., 65., 0.])
SCALE = torch.tensor([90., 60., 20., 1.])


def scenes(n, seed):
    gen = torch.Generator().manual_seed(seed)
    v = 2 * torch.rand((n, 4), generator=gen) - 1
    v[:, 3] = torch.where(v[:, 3] < 0, -1., 1.)
    return MEAN + v * SCALE


def teacher(scene, seed=None):
    """Construct synthetic routes. seed=None is the deterministic geometric planner."""
    cx, cy, r, side = scene.T[:, :, None]
    if seed is None:
        offset, width, margin = 0., 187.5, 37.5
    else:
        gen = torch.Generator().manual_seed(seed)
        a, b, c = torch.rand((3, len(scene), 1), generator=gen)
        offset, width, margin = (a - .5) * 60, 160 + 55*b, 22 + 31*c
    at = torch.arange(100., 800., 100.)
    kernel = torch.exp(-.5 * ((at - cx - offset) / width).square())
    # Smallest amplitude putting all sampled points on the requested side of the
    # expanded circle. Segment clearance is evaluated independently after decoding.
    h2 = (r + AGENT + margin).square() - (X - cx).square()
    bound = torch.where(h2 >= 0, side * cy + h2.clamp_min(0).sqrt(), 0.)
    amplitude = (bound / (kernel @ BASIS.T).clamp_min(1e-6)).amax(1, keepdim=True)
    return side * amplitude * kernel


def decode(coeffs):
    return coeffs @ BASIS.T


def alpha(t):
    # The cumulative cosine schedule has an exact pure-noise endpoint.
    return (math.pi / 2 * t / STEPS).cos().square().masked_fill(t == STEPS, 0.)


class Denoiser(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(7 + 4 + 8, 128), nn.SiLU(),
                                 nn.Linear(128, 128), nn.SiLU(),
                                 nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 7))
        self.register_buffer('std', torch.ones(7))
        self.register_buffer('freq', math.pi * torch.tensor([1., 2., 4., 8.]) / STEPS)

    def forward(self, z, scene, t):
        phase = t * self.freq
        x = torch.cat((z, (scene - MEAN) / SCALE, phase.sin(), phase.cos()), dim=-1)
        return self.net(x)

    @torch.no_grad()
    def sample(self, scene, steps=20, seed=2026):
        """Deterministic DDIM given an initial Gaussian noise draw (eta=0)."""
        if not 1 <= steps <= STEPS:
            raise ValueError('steps must be between 1 and 100')
        z = torch.randn((len(scene), 7), generator=torch.Generator().manual_seed(seed))
        grid = torch.linspace(STEPS, 0, steps + 1).round()
        for t, s in zip(grid, grid[1:]):
            a, b = alpha(t), alpha(s)
            x0 = self(z, scene, t.expand(len(scene), 1))
            eps = (z - a.sqrt() * x0) / (1. - a).sqrt()
            z = b.sqrt() * x0 + (1. - b).sqrt() * eps
        return z * self.std


def load(path):
    checkpoint = torch.load(path, map_location='cpu', weights_only=True)
    model = Denoiser()
    model.load_state_dict(checkpoint['state_dict'])
    return model.eval()
