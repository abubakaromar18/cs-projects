# Neural Network From Scratch

A multilayer perceptron (MLP) library written in pure Python + NumPy: no
PyTorch, no TensorFlow, no autograd. Every forward pass, every gradient and
every optimizer update is written by hand, and the backward passes are
verified against numerical gradients. A command-line trainer fits the network
to the MNIST handwritten-digit dataset.

## Features

- **Layers:** `Dense` (He / Xavier init), `ReLU`, `LeakyReLU`, `Sigmoid`
  (numerically stable), `Tanh`, `Dropout` (inverted dropout)
- **Losses:** fused `SoftmaxCrossEntropy` (stable log-sum-exp), `MSE`
- **Optimizers:** `SGD` with momentum, `Adam` with bias correction, L2 weight decay
- **Model:** `Sequential` with `fit`, `predict`, `accuracy`, `save`/`load` (`.npz`),
  and an `mlp([784, 128, 64, 10], ReLU)` builder
- **Data:** an IDX file parser (the MNIST format), an MNIST downloader,
  shuffled mini-batching, toy datasets (spirals, synthetic MNIST-shaped data)
- **Gradient checking:** central-difference checks for every parameter
- **CLI:** per-epoch metrics and an ASCII confusion matrix

## Layout

```
nn/
  layers.py      forward/backward for each layer type
  losses.py      softmax, cross-entropy, MSE
  optimizers.py  SGD (+momentum), Adam, weight decay
  model.py       Sequential container, training loop, persistence, mlp()
  data.py        IDX parser, MNIST loader, batching, toy datasets
  gradcheck.py   numerical gradient verification
  __main__.py    command-line trainer (python -m nn)
tests/test_nn.py
```

## CS concepts demonstrated

- **Backpropagation** is the chain rule applied in reverse. Each layer maps
  dL/d(output) to dL/d(input) and caches what it needs during the forward pass.
  For `Dense`: `dW = xᵀ·g`, `db = Σ g`, `dx = g·Wᵀ`.
- **Softmax + cross-entropy fusion** reduces the gradient to `(p − y)/N` and
  avoids taking `log(0)`. Subtracting the row max before `exp` prevents overflow.
- **Weight initialisation:** He (`√(2/n_in)`) for ReLU and Xavier
  (`√(2/(n_in+n_out))`) for tanh/sigmoid keep activation variance stable with depth.
- **Optimisation:** mini-batch SGD, momentum as a velocity term, and Adam's
  per-parameter adaptive step sizes with bias-corrected moment estimates.
- **Regularisation:** L2 weight decay (applied to weights, not biases) and
  inverted dropout, which needs no rescaling at inference time.
- **Numerical gradient checking:** `(f(θ+ε) − f(θ−ε)) / 2ε` compared by
  relative error. This is the standard way to verify a hand-written backward pass.
- **Vectorisation:** whole mini-batches go through as matrix products, never
  per-sample Python loops.
- **Binary file formats:** IDX headers are big-endian (magic, type code,
  dimension count, dimension sizes), parsed with `struct` and `np.frombuffer`.

## Build, run, test

Requires Python ≥ 3.10 and NumPy.

```bash
pip install -e '.[dev]'       # or: make install
make test                     # 27 tests: gradient checks, training, IDX parsing, CLI
make demo                     # offline run on synthetic MNIST-shaped data
make train                    # real MNIST: downloads ~11 MB into ./data, then trains
```

CLI options:

```bash
python -m nn --hidden 256 128 --activation relu --optimizer adam --lr 1e-3 \
             --epochs 15 --batch-size 128 --dropout 0.2 --weight-decay 1e-4 \
             --save mnist_mlp.npz
python -m nn --optimizer sgd --lr 0.1 --momentum 0.9 --limit 10000
```

If the download can't reach the mirror, put the four `*-ubyte.gz` MNIST files
in `data/` yourself (or pass `--data-dir`).

## Example output

`make demo` (synthetic data, so the task is easy):

```
Dense(784, 64)
ReLU()
Dense(64, 10)
Total parameters: 50,890
epoch   1/3  loss 0.2252  train 1.0000  test 1.0000  (0.1s)
epoch   2/3  loss 0.0016  train 1.0000  test 1.0000  (0.2s)
...
Confusion matrix (test set):
true\pred   0   1   2   3   4   5   6   7   8   9
        0 117   0   0   0   0   0   0   0   0   0
        ...
```

On real MNIST, a 784-128-64-10 ReLU network trained with Adam for about 10
epochs usually reaches roughly 97–98% test accuracy. The MNIST mirror was not
reachable from the environment where this project was built, so that figure
was not measured here. As a real-data check, the same code reached **98.1%**
test accuracy on scikit-learn's 8×8 digits dataset (64-64-10, Adam, 30 epochs).

Library usage:

```python
import numpy as np
from nn import mlp, ReLU, Adam
from nn.data import make_spirals

x, y = make_spirals(100, k=3)
model = mlp([2, 64, 64, 3], ReLU)
model.fit(x, y, Adam(lr=0.01), epochs=200, batch_size=32)
print(model.accuracy(x, y))   # > 0.95
```

## Tests

`tests/test_nn.py` covers:

- gradient checks for every activation, for `Dense`, and for full models with
  both cross-entropy and MSE losses
- softmax stability and known cross-entropy values (uniform logits → `ln k`)
- each optimizer converging on a quadratic, and the weight-decay update rule
- end-to-end learning: XOR, three-class spirals, sine regression, and
  generalisation on synthetic MNIST-shaped data
- dropout behaviour in training vs. evaluation, and its expectation
- IDX round trips (plain and gzipped) and rejection of malformed files
- batching, save/load round trips with shape checks, the confusion matrix, and the CLI

## Possible extensions

- Batch normalisation and layer normalisation
- Convolution and pooling layers (im2col) for a small CNN on MNIST
- Learning-rate schedules (step decay, cosine) and early stopping
- A minimal reverse-mode autograd engine to replace hand-written backward passes
- Saving the architecture alongside the weights; exporting to ONNX
- Visualising learned first-layer weights as 28×28 images
- Fashion-MNIST or EMNIST through the same IDX loader
