import gzip
import struct

import numpy as np
import pytest

from nn import (MSE, SGD, Adam, Dense, Dropout, LeakyReLU, ReLU, Sequential, Sigmoid,
                SoftmaxCrossEntropy, Tanh, mlp, softmax)
from nn.__main__ import confusion_matrix, main
from nn.data import (batches, make_blobs_digits, make_spirals, one_hot, parse_idx,
                     read_idx, train_test_split)
from nn.gradcheck import check_input_gradient, check_model_gradients


@pytest.fixture
def rng():
    return np.random.default_rng(42)


# ---------------------------------------------------------------- gradients
@pytest.mark.parametrize("layer", [ReLU(), LeakyReLU(0.1), Sigmoid(), Tanh()])
def test_activation_input_gradients(layer, rng):
    x = rng.standard_normal((4, 5))
    x[np.abs(x) < 1e-3] = 0.5  # keep away from ReLU's kink
    assert check_input_gradient(layer, x) < 1e-6


def test_dense_input_gradient(rng):
    assert check_input_gradient(Dense(5, 3, rng=rng), rng.standard_normal((4, 5))) < 1e-6


@pytest.mark.parametrize("act", [Tanh, Sigmoid, ReLU])
def test_full_model_gradcheck_cross_entropy(act, rng):
    model = mlp([6, 5, 4, 3], act, rng=rng)
    x = rng.standard_normal((8, 6))
    y = rng.integers(0, 3, 8)
    errors = check_model_gradients(model, x, y)
    assert max(errors.values()) < 1e-5, errors


def test_full_model_gradcheck_mse(rng):
    model = Sequential([Dense(3, 4, rng=rng), Tanh(), Dense(4, 2, rng=rng)], loss=MSE())
    x, y = rng.standard_normal((5, 3)), rng.standard_normal((5, 2))
    assert max(check_model_gradients(model, x, y).values()) < 1e-6


# ------------------------------------------------------------------- losses
def test_softmax_is_stable_and_normalised():
    p = softmax(np.array([[1000.0, 1000.0, -1000.0]]))
    assert np.allclose(p, [[0.5, 0.5, 0.0]])
    assert np.isfinite(p).all()


def test_cross_entropy_values():
    loss = SoftmaxCrossEntropy()
    # uniform logits over k classes -> loss = ln k
    assert loss.forward(np.zeros((2, 4)), np.array([0, 3])) == pytest.approx(np.log(4))
    # labels and one-hot targets give the same result
    logits = np.array([[2.0, 0.5, -1.0]])
    assert loss.forward(logits, np.array([1])) == pytest.approx(
        loss.forward(logits, one_hot(np.array([1]), 3)))


# --------------------------------------------------------------- optimizers
@pytest.mark.parametrize("opt", [SGD(lr=0.1), SGD(lr=0.05, momentum=0.9), Adam(lr=0.1)])
def test_optimizers_minimise_quadratic(opt):
    # A "layer" holding one parameter; loss = ||w - 3||^2.
    class P:
        params = {"W": np.array([10.0, -4.0])}
        grads = {}
    layer = P()
    for _ in range(500):
        layer.grads["W"] = 2 * (layer.params["W"] - 3.0)
        opt.step([layer])
    assert np.allclose(layer.params["W"], 3.0, atol=1e-2)


def test_weight_decay_shrinks_weights():
    class P:
        params = {"W": np.array([5.0])}
        grads = {"W": np.array([0.0])}
    p = P()
    SGD(lr=0.1, weight_decay=0.5).step([p])
    assert p.params["W"][0] == pytest.approx(5.0 - 0.1 * 0.5 * 5.0)


# ---------------------------------------------------------------- training
def test_learns_xor(rng):
    x = np.array([[0, 0], [0, 1], [1, 0], [1, 1]], dtype=float)
    y = np.array([0, 1, 1, 0])
    model = mlp([2, 8, 2], Tanh, rng=rng)
    model.fit(x, y, Adam(lr=0.05), epochs=300, batch_size=4, rng=rng)
    assert model.accuracy(x, y) == 1.0


def test_learns_spirals(rng):
    x, y = make_spirals(100, 3, rng=rng)
    model = mlp([2, 64, 64, 3], ReLU, rng=rng)
    hist = model.fit(x, y, Adam(lr=0.01), epochs=200, batch_size=32, rng=rng)
    assert hist.loss[-1] < hist.loss[0]
    assert model.accuracy(x, y) > 0.95


def test_regression_with_mse(rng):
    x = rng.uniform(-np.pi, np.pi, (256, 1))
    y = np.sin(x)
    model = Sequential([Dense(1, 32, init="xavier", rng=rng), Tanh(),
                        Dense(32, 1, init="xavier", rng=rng)], loss=MSE())
    hist = model.fit(x, y, Adam(lr=0.01), epochs=300, batch_size=32, rng=rng)
    assert hist.loss[-1] < 0.01


def test_synthetic_mnist_shaped_generalises(rng):
    x, y = make_blobs_digits(1500, rng=rng)
    xtr, ytr, xte, yte = train_test_split(x, y, 0.2, rng=rng)
    model = mlp([784, 64, 10], ReLU, dropout=0.2, rng=rng)
    hist = model.fit(xtr, ytr, SGD(lr=0.1, momentum=0.9), epochs=5,
                     batch_size=64, validation=(xte, yte), rng=rng)
    assert hist.val_acc[-1] > 0.95


# ----------------------------------------------------------------- dropout
def test_dropout_train_vs_eval(rng):
    d = Dropout(0.5, rng=rng)
    x = np.ones((1000, 50))
    assert np.array_equal(d.forward(x, training=False), x)
    out = d.forward(x, training=True)
    assert set(np.unique(out)) <= {0.0, 2.0}
    assert abs(out.mean() - 1.0) < 0.05  # inverted dropout preserves expectation
    g = d.backward(np.ones_like(x))
    assert np.array_equal(g, out)


def test_dropout_rejects_bad_p():
    with pytest.raises(ValueError):
        Dropout(1.0)


# -------------------------------------------------------------------- data
def _idx_bytes(arr: np.ndarray) -> bytes:
    return bytes([0, 0, 0x08, arr.ndim]) + struct.pack(f">{arr.ndim}I", *arr.shape) \
        + arr.astype(np.uint8).tobytes()


def test_parse_idx_roundtrip(tmp_path):
    arr = np.arange(2 * 3 * 4, dtype=np.uint8).reshape(2, 3, 4)
    assert np.array_equal(parse_idx(_idx_bytes(arr)), arr)
    path = tmp_path / "x-idx3-ubyte.gz"
    with gzip.open(path, "wb") as f:
        f.write(_idx_bytes(arr))
    assert np.array_equal(read_idx(str(path)), arr)


def test_parse_idx_rejects_garbage():
    with pytest.raises(ValueError):
        parse_idx(b"\x01\x02\x08\x01")
    with pytest.raises(ValueError):
        parse_idx(bytes([0, 0, 0x08, 1]) + struct.pack(">I", 10) + b"abc")


def test_batches_cover_all_samples(rng):
    x = np.arange(10).reshape(10, 1)
    y = np.arange(10)
    seen = np.concatenate([yb for _, yb in batches(x, y, 3, rng=rng)])
    assert sorted(seen) == list(range(10))
    sizes = [len(xb) for xb, _ in batches(x, y, 3, shuffle=False)]
    assert sizes == [3, 3, 3, 1]


# ----------------------------------------------------- persistence and CLI
def test_save_load_roundtrip(tmp_path, rng):
    a = mlp([4, 8, 3], ReLU, rng=rng)
    b = mlp([4, 8, 3], ReLU, rng=np.random.default_rng(7))
    x = rng.standard_normal((5, 4))
    path = str(tmp_path / "w.npz")
    a.save(path)
    b.load(path)
    assert np.allclose(a.forward(x), b.forward(x))
    with pytest.raises(ValueError):
        mlp([4, 9, 3], ReLU).load(path)


def test_confusion_matrix():
    cm = confusion_matrix(np.array([0, 1, 1, 2]), np.array([0, 1, 2, 2]), 3)
    assert cm.tolist() == [[1, 0, 0], [0, 1, 1], [0, 0, 1]]


def test_cli_synthetic_run(capsys, tmp_path):
    rc = main(["--synthetic", "--epochs", "2", "--hidden", "32", "--limit", "2000",
               "--save", str(tmp_path / "m.npz")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "epoch   2/2" in out and "Confusion matrix" in out
    assert (tmp_path / "m.npz").exists()
