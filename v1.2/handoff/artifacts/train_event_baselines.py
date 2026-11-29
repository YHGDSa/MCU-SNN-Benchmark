import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


class EventData:
    def __init__(self, root, split):
        self.meta = json.loads((root / f"{split}_metadata.json").read_text(encoding="utf-8"))
        self.labels = np.load(root / f"{split}_labels.npy", mmap_mode="r")
        self.counts = np.load(root / f"{split}_counts.npy", mmap_mode="r")
        self.rasters = np.load(root / f"{split}_rasters.npy", mmap_mode="r")
        self.steps = self.meta["steps"]
        self.channels = self.meta["channels"]
        self.classes = self.meta["classes"]
        size = self.meta["samples"]
        if (self.labels.shape != (size,) or self.counts.shape != (size, self.channels)
                or self.rasters.shape != (size, self.steps, (self.channels + 7) // 8)):
            raise ValueError(f"Inconsistent {split} cache")

    def batch(self, indices, temporal):
        if temporal:
            array = np.unpackbits(self.rasters[indices], axis=-1,
                                  count=self.channels, bitorder="little")
            x = torch.from_numpy(array).float()
        else:
            x = torch.from_numpy(self.counts[indices]).float().div_(self.steps)
        return x, torch.from_numpy(self.labels[indices].astype(np.int64))


class EventMLP(nn.Module):
    def __init__(self, channels, width, classes, temporal=False, beta=0.98):
        super().__init__()
        self.hidden = nn.Linear(channels, width)
        self.readout = nn.Linear(width, classes)
        self.temporal = temporal
        self.beta = beta

    def forward(self, x):
        if not self.temporal:
            return self.readout(self.hidden(x).relu()), None

        currents = self.hidden(x).unbind(dim=1)
        membrane = torch.zeros_like(currents[0])
        total = torch.zeros_like(membrane)
        for current in currents:
            membrane = self.beta * membrane + current
            above_threshold = membrane - 1.0
            fired = (above_threshold >= 0).to(membrane.dtype)
            if self.training:
                smooth = 0.5 * above_threshold / (1 + above_threshold.abs())
                total = total + fired + (smooth - smooth.detach())
            else:
                total = total + fired
            membrane = membrane - fired
        rates = total / len(currents)
        return self.readout(rates), rates


def stratified_split(labels, seed):
    rng = np.random.default_rng(seed)
    train, validation = [], []
    for label in np.unique(labels):
        group = rng.permutation(np.flatnonzero(labels == label))
        size = max(1, round(len(group) * 0.1))
        validation.extend(group[:size])
        train.extend(group[size:])
    return rng.permutation(train), rng.permutation(validation)


@torch.inference_mode()
def evaluate(model, data, indices, batch_size):
    model.eval()
    loss, hits, spike_sum = 0.0, 0, 0.0
    for start in range(0, len(indices), batch_size):
        x, y = data.batch(indices[start:start + batch_size], model.temporal)
        logits, rates = model(x)
        if not torch.isfinite(logits).all():
            raise RuntimeError("Model emitted non-finite values")
        loss += F.cross_entropy(logits, y, reduction="sum").item()
        hits += int(logits.argmax(dim=1).eq(y).sum())
        if model.temporal:
            spike_sum += rates.sum().item()
    result = {"loss": loss / len(indices), "accuracy": hits / len(indices),
              "correct": hits, "count": len(indices)}
    if model.temporal:
        result["hidden_spike_rate"] = spike_sum / (len(indices) * model.hidden.out_features)
    return result


def fit(model, data, train, validation, epochs, batch_size, lr, seed, output):
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs, eta_min=lr / 10)
    rng = np.random.default_rng(seed)
    best_key = (-1, float("-inf"))
    history = []
    stage = "SNN" if model.temporal else "ANN"

    for epoch in range(1, epochs + 1):
        model.train()
        ordered = rng.permutation(train)
        loss_sum = 0.0
        for start in range(0, len(ordered), batch_size):
            x, y = data.batch(ordered[start:start + batch_size], model.temporal)
            optimizer.zero_grad(set_to_none=True)
            scores, _ = model(x)
            loss = F.cross_entropy(scores, y)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5.0, error_if_nonfinite=True)
            optimizer.step()
            loss_sum += loss.item() * len(y)
        val = evaluate(model, data, validation, batch_size)
        history.append({"epoch": epoch, "train_loss": loss_sum / len(train), "validation": val})
        key = (val["correct"], -val["loss"])
        if key > best_key:
            best_key, best_epoch = key, epoch
            temporary = output.with_suffix(".tmp")
            torch.save(model.state_dict(), temporary)
            temporary.replace(output)
        schedule.step()
        print(f"{data.meta['dataset']} {stage} epoch {epoch:02d}/{epochs:02d}: "
              f"loss={loss_sum / len(train):.4f}, val={val['accuracy']:.2%}", flush=True)
    model.load_state_dict(torch.load(output, map_location="cpu", weights_only=True))
    restored = evaluate(model, data, validation, batch_size)
    if restored["correct"] != best_key[0]:
        raise RuntimeError("Reloaded checkpoint did not reproduce validation accuracy")
    return {"best_epoch": best_epoch, "validation": restored, "history": history}


@torch.no_grad()
def warm_start(ann, snn, data, train):
    activity = ann.hidden(data.batch(train[:2048], temporal=False)[0]).relu()
    positive = activity[activity > 0]
    threshold = torch.quantile(positive, 0.95).item()
    if threshold <= 0 or not np.isfinite(threshold):
        raise RuntimeError("Calibration produced an invalid activation percentile")
    snn.hidden.weight.copy_(ann.hidden.weight / threshold)
    snn.hidden.bias.copy_(ann.hidden.bias / threshold)
    snn.readout.weight.copy_(ann.readout.weight * threshold)
    snn.readout.bias.copy_(ann.readout.bias)
    return threshold


def main():
    parser = argparse.ArgumentParser(description="Train paired rate ANN and temporal SNN event baselines.")
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ann-epochs", type=int, default=16)
    parser.add_argument("--snn-epochs", type=int, default=6)
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if min(args.ann_epochs, args.snn_epochs, args.width, args.batch_size, args.threads) < 1:
        parser.error("Epochs, width, batch size and threads must be positive")

    start = time.perf_counter()
    seed = 42
    torch.manual_seed(seed)
    torch.set_num_threads(args.threads)
    train_data = EventData(args.cache, "train")
    train, validation = stratified_split(train_data.labels, seed)
    args.output.mkdir(parents=True, exist_ok=False)
    np.savez(args.output / "splits.npz", train=train, validation=validation)

    ann = EventMLP(train_data.channels, args.width, train_data.classes)
    ann_result = fit(ann, train_data, train, validation, args.ann_epochs, args.batch_size,
                     0.003, seed, args.output / "ann.pt")
    (args.output / "ann_validation.json").write_text(
        json.dumps(ann_result, indent=2) + "\n", encoding="utf-8"
    )
    snn = EventMLP(train_data.channels, args.width, train_data.classes, temporal=True)
    scale = warm_start(ann, snn, train_data, train)
    warm_validation = evaluate(snn, train_data, validation, args.batch_size)
    print(f"{train_data.meta['dataset']} SNN before fine-tuning: val={warm_validation['accuracy']:.2%}",
          flush=True)
    snn_result = fit(snn, train_data, train, validation, args.snn_epochs, args.batch_size,
                     0.001, seed + 1, args.output / "snn.pt")
    snn_result["warm_start_validation"] = warm_validation
    snn_result["ann_activation_p95"] = scale

    # Load the test split only after both checkpoints have been selected on validation.
    test = EventData(args.cache, "test")
    for field in ("dataset", "channels", "steps", "classes", "window_seconds"):
        if train_data.meta[field] != test.meta[field]:
            raise ValueError(f"Train and test specifications differ: {field}")
    test_indices = np.arange(len(test.labels))
    ann_result["test"] = evaluate(ann, test, test_indices, args.batch_size)
    snn_result["test"] = evaluate(snn, test, test_indices, args.batch_size)
    result = {
        "data": train_data.meta, "test_data": test.meta, "torch_version": torch.__version__,
        "seed": seed, "train_count": len(train), "validation_count": len(validation),
        "features": train_data.channels, "hidden": args.width, "classes": train_data.classes,
        "ann_input": "Per-channel occupied time bins divided by number of time bins",
        "snn_input": "Binary time-channel raster",
        "snn_beta": snn.beta, "snn_threshold": 1.0, "ann": ann_result, "snn": snn_result,
        "elapsed_seconds": round(time.perf_counter() - start, 2),
    }
    (args.output / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{train_data.meta['dataset']} test: ANN {ann_result['test']['accuracy']:.2%} | "
          f"SNN {snn_result['test']['accuracy']:.2%} | {result['elapsed_seconds']:.1f}s", flush=True)


if __name__ == "__main__":
    main()
