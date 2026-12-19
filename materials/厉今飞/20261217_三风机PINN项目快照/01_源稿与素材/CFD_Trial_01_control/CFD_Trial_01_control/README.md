# 三机代理模型联调包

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
