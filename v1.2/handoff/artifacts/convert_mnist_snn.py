import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

from train_mnist_baseline import build_model, evaluate, load_split


STEPS = 25
BATCH_SIZE = 256


def snn_logits(currents, beta, threshold, output_weight, output_bias):
    membrane = torch.zeros_like(currents[0])
    spike_count = torch.zeros_like(membrane)
    for current in currents:
        membrane = beta * membrane + current
        fired = membrane >= threshold
        membrane -= fired * threshold
        spike_count += fired
    rate_estimate = spike_count * (threshold / len(currents))
    return F.linear(rate_estimate, output_weight, output_bias), int(spike_count.sum())


@torch.inference_mode()
def evaluate_snn(weights, images, labels, candidates, seed):
    generator = torch.Generator().manual_seed(seed)
    correct = [0] * len(candidates)
    hidden_spikes = [0] * len(candidates)
    input_spikes = 0
    for x, y in zip(images.split(BATCH_SIZE), labels.split(BATCH_SIZE)):
        raster = torch.rand((STEPS, *x.shape), generator=generator) < x
        input_spikes += int(raster.sum())
        currents = F.linear(raster.float(), weights["0.weight"], weights["0.bias"])
        for i, (beta, threshold) in enumerate(candidates):
            logits, spikes = snn_logits(
                currents, beta, threshold, weights["2.weight"], weights["2.bias"]
            )
            if not torch.isfinite(logits).all():
                raise RuntimeError("SNN produced non-finite logits")
            correct[i] += int(logits.argmax(1).eq(y).sum())
            hidden_spikes[i] += spikes

    return [
        {
            "beta": beta,
            "threshold": threshold,
            "correct": hits,
            "count": len(labels),
            "accuracy": hits / len(labels),
            "mean_input_spikes_per_image": input_spikes / len(labels),
            "input_spike_rate": input_spikes / (STEPS * images.numel()),
            "mean_hidden_spikes_per_image": spikes / len(labels),
            "hidden_spike_rate": spikes / (STEPS * len(labels) * weights["0.weight"].shape[0]),
        }
        for (beta, threshold), hits, spikes in zip(candidates, correct, hidden_spikes)
    ]


def main():
    parser = argparse.ArgumentParser(description="Convert the MNIST ANN into a float SNN prototype.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("baseline_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(4)

    baseline = json.loads((args.baseline_dir / "metrics.json").read_text(encoding="utf-8"))
    dataset_hash = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if dataset_hash != baseline["dataset_sha256"]:
        raise ValueError("MNIST file differs from the dataset used to train the baseline")
    source = args.baseline_dir / "mnist_mlp.pt"
    weights = torch.load(source, map_location="cpu", weights_only=True)
    ann = build_model()
    ann.load_state_dict(weights)

    with np.load(args.dataset, allow_pickle=False) as data:
        x, y = load_split(data, "train")
        x_test, y_test = load_split(data, "test")
    shuffled = torch.randperm(len(y), generator=torch.Generator().manual_seed(baseline["seed"]))
    val_indices, train_indices = shuffled.split(
        [baseline["split_sizes"]["validation"], baseline["split_sizes"]["train"]]
    )
    val_x, val_y = x[val_indices], y[val_indices]
    ann_validation = evaluate(ann, val_x, val_y)
    if ann_validation["correct"] != baseline["best_validation"]["correct"]:
        raise RuntimeError("ANN checkpoint failed the recorded validation check")

    # Calibrate the firing threshold on training images. Validation selects dynamics.
    quantiles = torch.tensor([0.50, 0.75, 0.90, 0.99, 0.999])
    with torch.inference_mode():
        activations = ann[0](x[train_indices[:4096]]).relu()
        thresholds = torch.quantile(activations[activations > 0], quantiles).tolist()
    candidates = [(beta, threshold) for beta in (1.0, 0.98, 0.95) for threshold in thresholds]
    validation_seed, test_seed = 71, 72
    sweep = evaluate_snn(weights, val_x, val_y, candidates, validation_seed)
    best = max(sweep, key=lambda result: (result["correct"], -result["hidden_spike_rate"]))
    for row in sweep:
        print(f"beta={row['beta']:.2f}, threshold={row['threshold']:.3f}, "
              f"validation={row['accuracy']:.2%}, hidden rate={row['hidden_spike_rate']:.2%}")

    args.output_dir.mkdir(parents=True, exist_ok=False)
    checkpoint = args.output_dir / "mnist_snn_float.pt"
    torch.save({
        "weights": weights,
        "beta": best["beta"],
        "threshold": best["threshold"],
        "steps": STEPS,
        "encoder": "Independent Bernoulli draws at pixel intensity",
        "readout": "Linear layer over hidden spike counts scaled by threshold / steps",
    }, checkpoint)
    restored = torch.load(checkpoint, map_location="cpu", weights_only=True)
    selected = [(restored["beta"], restored["threshold"])]
    restored_val, = evaluate_snn(restored["weights"], val_x, val_y, selected, validation_seed)
    if restored_val != best:
        raise RuntimeError("Reloaded SNN failed the validation check")
    snn_test, = evaluate_snn(restored["weights"], x_test, y_test, selected, test_seed)
    ann_test = evaluate(ann, x_test, y_test)
    if ann_test["correct"] != baseline["test"]["correct"]:
        raise RuntimeError("ANN checkpoint failed the recorded test check")
    metrics = {
        "dataset_sha256": dataset_hash,
        "ann_checkpoint_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "steps": STEPS,
        "encoding_batch_size": BATCH_SIZE,
        "encoding_seeds": {"validation": validation_seed, "test": test_seed},
        "calibration_images": 4096,
        "threshold_quantiles_of_positive_activations": quantiles.tolist(),
        "selection": "Highest validation accuracy, then lowest hidden spike rate",
        "ann_validation": ann_validation,
        "ann_test": ann_test,
        "snn_validation": restored_val,
        "snn_test": snn_test,
        "test_accuracy_change_percentage_points": 100 * (snn_test["accuracy"] - ann_test["accuracy"]),
        "validation_sweep": sweep,
    }
    (args.output_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Reloaded SNN beta={best['beta']:.2f}, threshold={best['threshold']:.3f} | "
          f"test accuracy {snn_test['accuracy']:.2%}", flush=True)


if __name__ == "__main__":
    main()
