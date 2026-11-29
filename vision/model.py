"""Small CNN that reads one cell: blank / 0 / 1 / 2 / 3.

    python -m vision.model train            # ~1 min on GPU, writes vision/cellnet.pt
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from vision.synth import CLASSES, heldout_fonts, make_cell_dataset, training_fonts

MODEL_PATH = Path(__file__).with_name("cellnet.pt")


class CellNet(nn.Module):
    def __init__(self, n_classes: int = len(CLASSES)):
        super().__init__()

        def block(cin, cout):
            return nn.Sequential(nn.Conv2d(cin, cout, 3, padding=1), nn.BatchNorm2d(cout), nn.ReLU(),
                                 nn.MaxPool2d(2))

        self.features = nn.Sequential(block(1, 32), block(32, 64), block(64, 128))  # 32 -> 4
        self.head = nn.Sequential(nn.Flatten(), nn.Dropout(0.3), nn.Linear(128 * 4 * 4, 128),
                                  nn.ReLU(), nn.Linear(128, n_classes))

    def forward(self, x):
        return self.head(self.features(x))


def device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def train(out: Path = MODEL_PATH, n_per_class: int = 6000, epochs: int = 8, seed: int = 0,
          verbose: bool = True) -> dict:
    torch.manual_seed(seed)
    dev = device()
    t0 = time.perf_counter()
    X, y = make_cell_dataset(n_per_class, training_fonts(), seed)
    Xv, yv = make_cell_dataset(400, heldout_fonts(), seed + 1)  # unseen fonts
    if verbose:
        print(f"rendered {len(X):,} train / {len(Xv):,} held-out-font cells "
              f"in {time.perf_counter() - t0:.0f}s, device={dev}")

    model = CellNet().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-3, total_steps=epochs * (len(X) // 128 + 1))
    Xt, yt = torch.from_numpy(X), torch.from_numpy(y)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.05)
    history = []
    for epoch in range(epochs):
        model.train()
        perm = torch.randperm(len(Xt))
        total = 0.0
        for i in range(0, len(perm), 128):
            idx = perm[i:i + 128]
            xb, yb = Xt[idx].to(dev), yt[idx].to(dev)
            if torch.rand(1).item() < 0.5:  # random thickness change
                xb = torch.nn.functional.max_pool2d(xb, 3, 1, 1) if torch.rand(1).item() < 0.5 \
                    else -torch.nn.functional.max_pool2d(-xb, 3, 1, 1)
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            opt.step()
            sched.step()
            total += loss.item() * len(idx)
        acc = accuracy(model, Xv, yv)
        history.append({"epoch": epoch + 1, "loss": total / len(Xt), "heldout_acc": acc})
        if verbose:
            print(f"epoch {epoch + 1}: loss {total / len(Xt):.4f}  held-out-font acc {acc:.4f}")

    torch.save(model.state_dict(), out)
    return {"history": history, "heldout_acc": history[-1]["heldout_acc"],
            "seconds": time.perf_counter() - t0, "path": str(out)}


def load(path: Path = MODEL_PATH) -> CellNet:
    if not Path(path).exists():
        raise FileNotFoundError(f"{path} not found: run  python -m vision.model train")
    model = CellNet()
    model.load_state_dict(torch.load(path, map_location="cpu"))
    return model.to(device()).eval()


@torch.no_grad()
def predict_proba(model: CellNet, cells: np.ndarray) -> np.ndarray:
    """cells [N,1,32,32] -> probabilities [N, 5]"""
    model.eval()
    x = torch.from_numpy(np.ascontiguousarray(cells, dtype=np.float32)).to(next(model.parameters()).device)
    return torch.softmax(model(x), dim=1).cpu().numpy()


def accuracy(model: CellNet, X: np.ndarray, y: np.ndarray) -> float:
    return float((predict_proba(model, X).argmax(1) == y).mean())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["train"])
    ap.add_argument("--per-class", type=int, default=6000)
    ap.add_argument("--epochs", type=int, default=8)
    args = ap.parse_args()
    res = train(n_per_class=args.per_class, epochs=args.epochs)
    print(f"saved {res['path']}  held-out-font accuracy {res['heldout_acc']:.4f}  ({res['seconds']:.0f}s)")


if __name__ == "__main__":
    main()
