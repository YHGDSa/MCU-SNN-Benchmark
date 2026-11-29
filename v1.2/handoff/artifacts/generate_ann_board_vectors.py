import argparse
import json
from pathlib import Path

import numpy as np
import tensorflow as tf


def initializer(rows):
    return "{\n" + ",\n".join(
        "    {" + ", ".join(map(str, row.tolist())) + "}" for row in rows
    ) + "\n}"


def main():
    parser = argparse.ArgumentParser(description="Generate firmware vectors from the INT8 TFLite ANN.")
    parser.add_argument("model", type=Path)
    parser.add_argument("images", type=Path, help="Array of unsigned MNIST pixels in .npy format")
    parser.add_argument("output", type=Path)
    parser.add_argument("--event-metrics", type=Path)
    args = parser.parse_args()
    images = np.load(args.images, allow_pickle=False)
    runner = tf.lite.Interpreter(model_path=str(args.model), num_threads=1)
    runner.allocate_tensors()
    input_spec, = runner.get_input_details()
    output_spec, = runner.get_output_details()
    scale, offset = input_spec["quantization"]
    if input_spec["dtype"] != np.int8 or output_spec["dtype"] != np.int8:
        raise ValueError("Expected INT8 input and output")
    if args.event_metrics:
        settings = json.loads(args.event_metrics.read_text(encoding="utf-8"))
        if (settings["input_scale"], settings["input_zero"]) != (scale, offset):
            raise ValueError("TFLite model and quantization metadata do not match")
        inputs = np.asarray(settings["input_lut"], dtype=np.int8)[images]
    else:
        values = np.arange(256, dtype=np.float32) / np.float32(255)
        np.testing.assert_array_equal(np.rint(values / scale) + offset, np.arange(-128, 128))
        inputs = (images.astype(np.int16) - 128).astype(np.int8)
    outputs = []
    for row in inputs:
        runner.set_tensor(input_spec["index"], row[None])
        runner.invoke()
        outputs.append(runner.get_tensor(output_spec["index"])[0])
    args.output.write_text(
        f"#include <stdint.h>\n#define ANN_GOLDEN_COUNT {len(inputs)}\n"
        f"static const int8_t ann_inputs[][{inputs.shape[1]}] = {initializer(inputs)};\n"
        f"static const int8_t ann_outputs[][{outputs[0].shape[0]}] = {initializer(outputs)};\n",
        encoding="ascii",
    )
    print(json.dumps([row.astype(int).tolist() for row in outputs]))


if __name__ == "__main__":
    main()
