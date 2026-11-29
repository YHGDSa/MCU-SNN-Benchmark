import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def write_metrics(path, values):
    path.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")


def export_snn(args):
    import torch
    from torch.nn import functional as F
    from export_mnist_snn_int8 import integer_state, infer_integer, quantize, verify_bounds, verify_c, write_header
    from train_event_baselines import EventData, EventMLP

    torch.set_num_threads(4)
    snn_path = args.output / "snn"
    snn_path.mkdir(parents=True, exist_ok=False)
    metrics = json.loads((args.training / "metrics.json").read_text(encoding="utf-8"))
    data = EventData(args.cache, "test")
    if metrics["test_data"] != data.meta:
        raise ValueError("Test cache differs from training run metadata")
    weights = torch.load(args.training / "snn.pt", map_location="cpu", weights_only=True)
    model = EventMLP(data.channels, metrics["hidden"], data.classes, temporal=True, beta=metrics["snn_beta"])
    model.load_state_dict(weights)
    model.eval()
    parameters, scales = quantize({
        "weights": {"0.weight": weights["hidden.weight"], "0.bias": weights["hidden.bias"],
                    "2.weight": weights["readout.weight"], "2.bias": weights["readout.bias"]},
        "steps": data.steps, "threshold": metrics["snn_threshold"], "beta": metrics["snn_beta"],
    })
    bounds = verify_bounds(parameters)
    write_header(snn_path / "mnist_snn_int8_weights.h", parameters)
    np.savez_compressed(snn_path / "model.npz", **parameters)
    hw, hb, ow, ob = [torch.from_numpy(parameters[key]).float() for key in
                      ("hidden_weight", "hidden_bias", "output_weight", "output_bias")]
    float_correct = int8_correct = agreement = 0
    with torch.inference_mode():
        for indices in np.array_split(np.arange(len(data.labels)), (len(data.labels) + 127) // 128):
            x, y = data.batch(indices, temporal=True)
            fp = model(x)[0].argmax(1)
            # verify_bounds proves every partial sum in these float32 linear calls is exact.
            current = F.linear(x.transpose(0, 1).contiguous(), hw, hb).numpy().astype(np.int64)
            trace, membrane = integer_state(current, parameters)
            scores = F.linear(torch.from_numpy(trace.sum(axis=0, dtype=np.int32)).float(), ow, ob)
            qp = scores.argmax(1)
            if indices[0] == 0:
                sample = x[:64].numpy().transpose(1, 0, 2).astype(np.uint8)
                exact = infer_integer(sample, parameters)
                np.testing.assert_array_equal(exact[0], scores[:64])
                np.testing.assert_array_equal(exact[1], trace[:, :64])
                np.testing.assert_array_equal(exact[2], membrane[:64])
                verify_c(args.compiler, snn_path.resolve(), args.work.resolve(), sample, exact,
                         engines=("mnist_snn_int8_infer", "mnist_snn_int8_sparse"))
            float_correct += int(fp.eq(y).sum())
            int8_correct += int(qp.eq(y).sum())
            agreement += int(fp.eq(qp).sum())
    if float_correct != metrics["snn"]["test"]["correct"]:
        raise RuntimeError("Float SNN baseline mismatch")
    report = {"test_count": len(data.labels), "float_correct": float_correct, "int8_correct": int8_correct,
              "prediction_agreement": agreement / len(data.labels), "host_c_exact_rasters": 64,
              "scales": scales, "verified_abs_bounds": bounds, "beta_q15": parameters["beta_q15"],
              "threshold": parameters["threshold"], "steps": data.steps, "channels": data.channels}
    write_metrics(snn_path / "metrics.json", report)
    print(f"SNN {data.meta['dataset']}: float {float_correct}, INT8 {int8_correct}/{len(data.labels)}", flush=True)

    ann = torch.load(args.training / "ann.pt", map_location="cpu", weights_only=True)
    with np.load(args.training / "splits.npz", allow_pickle=False) as splits:
        calibration = np.load(args.cache / "train_counts.npy", mmap_mode="r")[splits["train"][:512]]
    np.savez(args.work / f"{data.meta['dataset']}_ann_transfer.npz",
             **{key: tensor.numpy() for key, tensor in ann.items()},
             calibration=calibration, steps=data.steps, float_correct=metrics["ann"]["test"]["correct"])


def export_ann(args):
    import tensorflow as tf

    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    with np.load(args.transfer, allow_pickle=False) as archive:
        src = dict(archive)
    width, features = src["hidden.weight"].shape
    classes = src["readout.weight"].shape[0]
    steps = int(src["steps"])
    runner = tf.keras.Sequential([tf.keras.Input(shape=(features,)),
                                  tf.keras.layers.Dense(width, activation="relu"),
                                  tf.keras.layers.Dense(classes)])
    runner.set_weights([src["hidden.weight"].T, src["hidden.bias"],
                        src["readout.weight"].T, src["readout.bias"]])
    test_counts = np.load(args.cache / "test_counts.npy", mmap_mode="r")
    labels = np.load(args.cache / "test_labels.npy")
    calibration = src["calibration"].astype(np.float32) / steps

    def representative():
        for row in calibration:
            yield [row[None]]

    converter = tf.lite.TFLiteConverter.from_keras_model(runner)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    artifact = converter.convert()
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "model.tflite").write_bytes(artifact)
    interpreter = tf.lite.Interpreter(model_content=artifact, num_threads=1)
    interpreter.allocate_tensors()
    input_spec, = interpreter.get_input_details()
    output_spec, = interpreter.get_output_details()
    dtypes = sorted({item["dtype"].__name__ for item in interpreter.get_tensor_details()})
    if set(dtypes) != {"int32", "int8"} or input_spec["dtype"] != np.int8 or output_spec["dtype"] != np.int8:
        raise RuntimeError("Expected fully integer model with signed int8 input and output")
    scale, zero = input_spec["quantization"]
    input_lut = np.clip(np.rint(np.arange(steps + 1, dtype=np.float32) / steps / scale) + zero,
                        -128, 127).astype(np.int8)
    predictions = np.empty(len(labels), dtype=np.int64)
    for i, row in enumerate(test_counts):
        interpreter.set_tensor(input_spec["index"], input_lut[row][None])
        interpreter.invoke()
        predictions[i] = interpreter.get_tensor(output_spec["index"])[0].argmax()
    correct = int(np.count_nonzero(labels == predictions))
    report = {"test_count": len(labels), "float_correct": int(src["float_correct"]), "int8_correct": correct,
              "input_scale": scale, "input_zero": zero, "input_lut": input_lut.tolist(),
              "output_quantization": list(output_spec["quantization"]), "calibration_samples": len(calibration),
              "tflite_sha256": hashlib.sha256(artifact).hexdigest()}
    write_metrics(args.output / "metrics.json", report)
    print(f"ANN {args.cache.name}: float {report['float_correct']}, INT8 {correct}/{len(labels)}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="stage", required=True)
    for name in ("snn", "ann"):
        stage = sub.add_parser(name)
        stage.add_argument("cache", type=Path)
        stage.add_argument("output", type=Path)
    sub.choices["snn"].add_argument("training", type=Path)
    sub.choices["snn"].add_argument("work", type=Path)
    sub.choices["snn"].add_argument("--compiler", default="gcc")
    sub.choices["ann"].add_argument("transfer", type=Path)
    args = parser.parse_args()
    (export_snn if args.stage == "snn" else export_ann)(args)


if __name__ == "__main__":
    main()
