import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn


def build_model():
    return nn.Sequential(nn.Linear(784, 128), nn.ReLU(), nn.Linear(128, 10))


def load_split(data, split):
    images = torch.from_numpy(data[f"x_{split}"]).flatten(1).float().div_(255)
    labels = torch.from_numpy(data[f"y_{split}"]).long()
    return images, labels


@torch.inference_mode()
def evaluate(model, images, labels):
    model.eval()
    loss_sum = 0.0
    correct = 0
    for x, y in zip(images.split(512), labels.split(512)):
        logits = model(x)
        loss_sum += nn.functional.cross_entropy(logits, y, reduction="sum").item()
        correct += logits.argmax(dim=1).eq(y).sum().item()
    return {"loss": loss_sum / len(labels), "accuracy": correct / len(labels),
            "correct": correct, "count": len(labels)}


def main():
    parser = argparse.ArgumentParser(description="Train the CIE6053 MNIST ReLU MLP baseline.")
    parser.add_argument("dataset", type=Path, help="MNIST NPZ with x_train/y_train/x_test/y_test")
    parser.add_argument("output_dir", type=Path, help="New directory for the checkpoint and metrics")
    parser.add_argument("--epochs", type=int, default=15)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error("--epochs must be positive")

    started_at = time.perf_counter()
    seed = 42
    batch_size = 128
    learning_rate = 0.001
    torch.manual_seed(seed)
    torch.set_num_threads(4)
    split_rng = torch.Generator().manual_seed(seed)
    batch_rng = torch.Generator().manual_seed(seed + 1)
    with np.load(args.dataset, allow_pickle=False) as data:
        x, y = load_split(data, "train")
        x_test, y_test = load_split(data, "test")
    indices = torch.randperm(len(y), generator=split_rng)
    validation_count = len(y) // 10
    val_indices, train_indices = indices.split([validation_count, len(y) - validation_count])
    x_val, y_val = x[val_indices], y[val_indices]
    x_train, y_train = x[train_indices], y[train_indices]

    model = build_model()
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    checkpoint_path = args.output_dir / "mnist_mlp.pt"
    history = []
    best_key = (-1.0, float("-inf"))
    best_epoch = 0

    for epoch in range(1, args.epochs + 1):
        model.train()
        loss_sum = 0.0
        correct = 0
        for batch in torch.randperm(len(y_train), generator=batch_rng).split(batch_size):
            optimizer.zero_grad(set_to_none=True)
            logits = model(x_train[batch])
            labels = y_train[batch]
            loss = nn.functional.cross_entropy(logits, labels)
            loss.backward()
            optimizer.step()
            loss_sum += loss.item() * len(batch)
            correct += logits.detach().argmax(dim=1).eq(labels).sum().item()

        validation = evaluate(model, x_val, y_val)
        history.append({
            "epoch": epoch,
            "train_loss": loss_sum / len(y_train),
            "train_accuracy": correct / len(y_train),
            "validation": validation,
        })
        candidate_key = (validation["accuracy"], -validation["loss"])
        if candidate_key > best_key:
            best_epoch = epoch
            best_key = candidate_key
            temporary_path = checkpoint_path.with_suffix(".tmp")
            torch.save(model.state_dict(), temporary_path)
            temporary_path.replace(checkpoint_path)
        print(f"Epoch {epoch:02d} | train loss {loss_sum / len(y_train):.4f} | "
              f"validation accuracy {validation['accuracy']:.2%}", flush=True)

    restored = build_model()
    restored.load_state_dict(torch.load(checkpoint_path, map_location="cpu", weights_only=True))
    restored_validation = evaluate(restored, x_val, y_val)
    if restored_validation != history[best_epoch - 1]["validation"]:
        raise RuntimeError("Reloaded checkpoint returned different validation metrics")
    test = evaluate(restored, x_test, y_test)
    metrics = {
        "model": "784 -> 128 ReLU -> 10 logits",
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "preprocessing": "Flatten 28 x 28 pixels in row-major order and divide by 255",
        "seed": seed,
        "device": "cpu",
        "torch_version": torch.__version__,
        "optimizer": "Adam",
        "learning_rate": learning_rate,
        "batch_size": batch_size,
        "split_sizes": {"train": len(y_train), "validation": len(y_val), "test": len(y_test)},
        "checkpoint_selection": "Highest validation accuracy, then lowest validation loss",
        "best_epoch": best_epoch,
        "best_validation": restored_validation,
        "test": test,
        "elapsed_seconds": round(time.perf_counter() - started_at, 2),
        "epochs": history,
    }
    (args.output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Reloaded epoch {best_epoch} | test accuracy {test['accuracy']:.2%} | "
          f"elapsed {metrics['elapsed_seconds']:.2f}s", flush=True)


if __name__ == "__main__":
    main()
