import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def extract(args):
    import torch

    metrics = json.loads((args.baseline / "metrics.json").read_text(encoding="utf-8"))
    split = metrics["split_sizes"]
    generator = torch.Generator().manual_seed(metrics["seed"])
    shuffled = torch.randperm(split["train"] + split["validation"], generator=generator)
    calibration_indices = shuffled[split["validation"]:split["validation"] + 512]
    checkpoint = args.baseline / "mnist_mlp.pt"
    weights = torch.load(checkpoint, map_location="cpu", weights_only=True)
    np.savez(
        args.transfer, hidden_weight=weights["0.weight"].numpy(), hidden_bias=weights["0.bias"].numpy(),
        output_weight=weights["2.weight"].numpy(), output_bias=weights["2.bias"].numpy(),
        calibration_indices=calibration_indices.numpy(), dataset_sha256=metrics["dataset_sha256"],
        ann_checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
        float_correct=metrics["test"]["correct"],
    )


def convert(args):
    import tensorflow as tf

    tf.config.threading.set_intra_op_parallelism_threads(4)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    with np.load(args.transfer, allow_pickle=False) as archive:
        source = dict(archive)
    dataset_hash = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if dataset_hash != source["dataset_sha256"].item():
        raise ValueError("MNIST does not match the ANN training dataset")
    with np.load(args.dataset, allow_pickle=False) as dataset:
        calibration = dataset["x_train"][source["calibration_indices"]].reshape(-1, 784)
        test = dataset["x_test"].reshape(-1, 784)
        labels = dataset["y_test"]
    calibration = calibration.astype(np.float32) / np.float32(255)
    x_test = test.astype(np.float32) / np.float32(255)

    model = tf.keras.Sequential([
        tf.keras.Input(shape=(784,), name="pixels"),
        tf.keras.layers.Dense(128, activation="relu", name="hidden"),
        tf.keras.layers.Dense(10, name="logits"),
    ])
    model.set_weights([source["hidden_weight"].T, source["hidden_bias"],
                       source["output_weight"].T, source["output_bias"]])
    float_logits = model.predict(x_test, batch_size=512, verbose=0)
    float_predictions = float_logits.argmax(axis=1)
    float_correct = int(np.count_nonzero(float_predictions == labels))
    if float_correct != source["float_correct"].item():
        raise RuntimeError("The converted Keras model does not reproduce the ANN checkpoint")

    def representative_dataset():
        for sample in calibration:
            yield [sample[None]]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    artifact = converter.convert()

    args.output.mkdir(parents=True, exist_ok=False)
    artifact_path = args.output / "mnist_ann_int8.tflite"
    artifact_path.write_bytes(artifact)
    interpreter = tf.lite.Interpreter(model_path=str(artifact_path), num_threads=1)
    interpreter.allocate_tensors()
    details = interpreter.get_tensor_details()
    tensor_types = sorted({tensor["dtype"].__name__ for tensor in details})
    if set(tensor_types) != {"int8", "int32"}:
        raise RuntimeError(f"Expected exclusively INT8 and INT32 tensors, found {tensor_types}")
    input_details, = interpreter.get_input_details()
    output_details, = interpreter.get_output_details()
    if any(tensor["dtype"] != np.int8 for tensor in (input_details, output_details)):
        raise RuntimeError("TFLite input and output must both be signed INT8")
    input_scale, input_zero = input_details["quantization"]
    output_scale, output_zero = output_details["quantization"]
    pixel_values = np.arange(256, dtype=np.float32) / np.float32(255)
    pixels_to_int8 = np.clip(np.rint(pixel_values / input_scale) + input_zero, -128, 127).astype(np.int8)

    logits = np.empty((len(test), 10), dtype=np.int8)
    for i, image in enumerate(test):
        interpreter.set_tensor(input_details["index"], pixels_to_int8[image][None])
        interpreter.invoke()
        logits[i] = interpreter.get_tensor(output_details["index"])[0]
    predictions = logits.argmax(axis=1)
    correct = int(np.count_nonzero(predictions == labels))
    metrics = {
        "architecture": "784 -> 128 ReLU -> 10 logits",
        "dataset_sha256": dataset_hash,
        "ann_checkpoint_sha256": source["ann_checkpoint_sha256"].item(),
        "tensorflow_version": tf.__version__,
        "calibration_count": len(calibration),
        "calibration_source": "First 512 images of the original training split in its shuffled order",
        "tensor_types": tensor_types,
        "input": {"shape": [1, 784], "dtype": "int8", "scale": input_scale, "zero_point": input_zero},
        "output": {"shape": [1, 10], "dtype": "int8", "scale": output_scale, "zero_point": output_zero},
        "test_count": len(labels), "float_correct": float_correct, "int8_correct": correct,
        "float_accuracy": float_correct / len(labels), "int8_accuracy": correct / len(labels),
        "prediction_agreement": float(np.mean(predictions == float_predictions)),
        "int8_tied_max_count": int(np.count_nonzero((logits == logits.max(axis=1, keepdims=True)).sum(1) > 1)),
        "tflite_bytes": len(artifact),
        "tflite_sha256": hashlib.sha256(artifact).hexdigest(),
    }
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Float {float_correct}/{len(labels)} | INT8 {correct}/{len(labels)} | {len(artifact)} bytes")


def main():
    parser = argparse.ArgumentParser(description="Export the trained CIE6053 ANN to a fully INT8 TFLite model.")
    stages = parser.add_subparsers(dest="stage", required=True)
    extract_args = stages.add_parser("extract", help="Run in the PyTorch environment")
    extract_args.add_argument("baseline", type=Path)
    extract_args.add_argument("transfer", type=Path)
    convert_args = stages.add_parser("convert", help="Run in the TensorFlow environment")
    convert_args.add_argument("transfer", type=Path)
    convert_args.add_argument("dataset", type=Path)
    convert_args.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.stage == "extract":
        extract(args)
    else:
        convert(args)


if __name__ == "__main__":
    main()
