# MNIST 全测试集桌面精度（2026-11-27）

- 精确整数仿射 `int8(x-128)` 重跑：**9766/10000 = 97.66%**，与冻结 metrics 一致。
- 早先 95.85% 来自用浮点 scale 反量化再取整的 off-by-one，已修正并记录。
- 模型 SHA 与冻结 metrics 一致；input scale 1/255, zero=-128。
