import argparse
import importlib
import json
import math
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
OUTPUTS = ("P1_est_W", "P2_est_W", "P3_est_W", "Ueff1_m_s", "Ueff2_m_s", "Ueff3_m_s")
STAGE = "supervised_pipeline_trial_no_RANS_physics_loss"

README = """# 三机代理模型联调包

来源为 CFD_Trial_01 的一次试训练。`model.keras` 和 `normalization.json` 来自同一个运行目录，`run_info.json` 记录模型的工况和风速范围，`test_predictions.csv` 提供复核数值。

在已安装 TensorFlow 2.16.1 和 tf-keras 2.16.0 的 Python 环境中，进入解压目录运行：

```bat
python cfd_control.py predict --wind-speed 8.5
```

从控制程序持续调用时，在循环开始前加载一次模型：

```python
from cfd_control import CFDTrialModel

surrogate = CFDTrialModel()
p1, p2, p3, u1, u2, u3 = surrogate.predict(8.5)
p_total = p1 + p2 + p3
```

`predict` 接收一个来流风速，单位 m/s。返回顺序为 `P1_est_W, P2_est_W, P3_est_W, Ueff1_m_s, Ueff2_m_s, Ueff3_m_s`。前三项是 `推力 × 盘面轴向速度` 得到的临时功率估算，单位 W。后三项为盘面有效风速，单位 m/s。

本轮对应三台固定串列机组。来流风速范围为 7–10 m/s，风向和三台偏航、桨距均为 0，入口湍流强度为 10%，转速随给定风速按原算例规律变化。接控制程序时把来流风速作为外部工况。这版用于检查模型读取、六项输出及单位，优化偏航、桨距或转速需要对应变量独立变化的训练数据。

调用 8.5 m/s 后，可以对照 `test_predictions.csv` 的 `neural_network` 行和 `prediction` 列，检查结果与原运行一致。Python 的模型文件加载接口和命令行调用进行相同的归一化和单位还原。
"""


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_run_info(folder):
    info = read_json(folder / "run_info.json")
    if info.get("stage") != STAGE:
        raise ValueError("Choose the output folder of a completed CFD_Trial_01 run.")
    return info


class CFDTrialModel:
    def __init__(self, folder=ROOT):
        import numpy as np

        folder = Path(folder)
        info = read_run_info(folder)
        scaling = read_json(folder / "normalization.json")
        if tuple(scaling["outputs"]) != OUTPUTS:
            raise ValueError("The normalization file uses an unexpected output order.")
        self.wind_min, self.wind_max = map(float, info["supported_wind_range_m_s"])
        self.x_mean = float(scaling["x_mean"])
        self.x_std = float(scaling["x_std"])
        self.y_mean = np.asarray(scaling["y_mean"], dtype=np.float64)
        self.y_std = np.asarray(scaling["y_std"], dtype=np.float64)
        if not math.isfinite(self.x_std) or self.x_std <= 0:
            raise ValueError("The input normalization scale must be positive and finite.")
        if self.y_mean.shape != (6,) or self.y_std.shape != (6,):
            raise ValueError("The output normalization file must contain six values per field.")
        if info["keras_backend"] == "tf_keras":
            keras = importlib.import_module("tf_keras")
        elif info["keras_backend"] == "tensorflow.keras":
            keras = importlib.import_module("tensorflow").keras
        else:
            raise ValueError("The saved model uses an unsupported Keras backend.")
        self.model = keras.models.load_model(str(folder / "model.keras"), compile=False)
        if self.model.input_shape != (None, 1) or self.model.output_shape != (None, 6):
            raise ValueError("The model must have one wind-speed input and six outputs.")
        self.np = np

    def predict(self, inlet_wind_speed_m_s):
        speed = float(inlet_wind_speed_m_s)
        if not math.isfinite(speed) or not self.wind_min <= speed <= self.wind_max:
            raise ValueError(f"Inlet wind speed must be within {self.wind_min:g}–{self.wind_max:g} m/s.")
        scaled_speed = (speed - self.x_mean) / self.x_std
        model_input = self.np.array([[scaled_speed]], dtype=self.np.float32)
        scaled_outputs = self.model(model_input, training=False).numpy()[0]
        values = scaled_outputs * self.y_std + self.y_mean
        if not self.np.isfinite(values).all():
            raise ValueError("The model returned a non-finite prediction.")
        return tuple(map(float, values))


def pack(run_dir, output):
    run_dir = run_dir.resolve()
    info = read_run_info(run_dir)
    info.pop("dataset_path", None)
    info["source_run"] = run_dir.name
    file_names = ("model.keras", "normalization.json", "test_predictions.csv")
    files = {name: (run_dir / name).read_bytes() for name in file_names}
    files["run_info.json"] = json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8")
    files["cfd_control.py"] = Path(__file__).read_bytes()
    files["README.md"] = README.encode("utf-8")
    output = output or (ROOT / f"CFD_Trial_01_control_{run_dir.name}.zip")
    output = output.resolve()
    archive = ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=6)
    try:
        with archive:
            for name, data in files.items():
                archive.writestr(f"CFD_Trial_01_control/{name}", data)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description="Pack or call the CFD_Trial_01 wind-speed surrogate.")
    commands = parser.add_subparsers(dest="command", required=True)
    pack_parser = commands.add_parser("pack", help="Create an integration ZIP from a completed run.")
    pack_parser.add_argument("--run-dir", type=Path, required=True)
    pack_parser.add_argument("--output", type=Path)
    predict_parser = commands.add_parser("predict", help="Predict six values at one inlet wind speed.")
    predict_parser.add_argument("--wind-speed", type=float, required=True)
    predict_parser.add_argument("--run-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            print(f"ZIP ready: {pack(args.run_dir, args.output)}")
        else:
            model = CFDTrialModel(args.run_dir)
            values = model.predict(args.wind_speed)
            print(json.dumps(dict(zip(OUTPUTS, values)), indent=2))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
