"""Data utilities: an IDX (MNIST) file parser, a downloader, batching, and
small synthetic datasets for tests and demos."""

from __future__ import annotations

import gzip
import os
import struct
import urllib.request
from typing import Iterator

import numpy as np

MNIST_MIRROR = "https://storage.googleapis.com/cvdf-datasets/mnist/"
MNIST_FILES = {
    "train_images": "train-images-idx3-ubyte.gz",
    "train_labels": "train-labels-idx1-ubyte.gz",
    "test_images": "t10k-images-idx3-ubyte.gz",
    "test_labels": "t10k-labels-idx1-ubyte.gz",
}

# IDX type codes -> numpy dtypes (big-endian on disk).
_IDX_DTYPES = {0x08: ">u1", 0x09: ">i1", 0x0B: ">i2", 0x0C: ">i4",
               0x0D: ">f4", 0x0E: ">f8"}


def parse_idx(raw: bytes) -> np.ndarray:
    """Parse an IDX file.

    Layout: two zero bytes, a type code, the number of dimensions, then one
    big-endian uint32 per dimension, then the data in row-major order.
    """
    if len(raw) < 4 or raw[0] != 0 or raw[1] != 0:
        raise ValueError("not an IDX file (bad magic)")
    dtype_code, ndim = raw[2], raw[3]
    if dtype_code not in _IDX_DTYPES:
        raise ValueError(f"unknown IDX type code 0x{dtype_code:02x}")
    header_end = 4 + 4 * ndim
    shape = struct.unpack(f">{ndim}I", raw[4:header_end])
    dtype = np.dtype(_IDX_DTYPES[dtype_code])
    expected = int(np.prod(shape)) * dtype.itemsize
    if len(raw) - header_end != expected:
        raise ValueError(f"IDX payload is {len(raw) - header_end} bytes, expected {expected}")
    return np.frombuffer(raw, dtype=dtype, offset=header_end).reshape(shape)


def read_idx(path: str) -> np.ndarray:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as f:
        return parse_idx(f.read())


def load_mnist(data_dir: str = "data", download: bool = True):
    """Return ``(x_train, y_train, x_test, y_test)``; images flattened to 784
    floats in [0, 1], labels as int64. Downloads files if missing."""
    os.makedirs(data_dir, exist_ok=True)
    arrays = {}
    for key, fname in MNIST_FILES.items():
        path = os.path.join(data_dir, fname)
        if not os.path.exists(path):
            if not download:
                raise FileNotFoundError(path)
            print(f"downloading {fname} ...")
            urllib.request.urlretrieve(MNIST_MIRROR + fname, path)
        arrays[key] = read_idx(path)
    prep = lambda a: a.reshape(len(a), -1).astype(np.float64) / 255.0
    return (prep(arrays["train_images"]), arrays["train_labels"].astype(np.int64),
            prep(arrays["test_images"]), arrays["test_labels"].astype(np.int64))


def one_hot(labels: np.ndarray, k: int) -> np.ndarray:
    return np.eye(k)[labels]


def batches(x: np.ndarray, y: np.ndarray, batch_size: int, shuffle: bool = True,
            rng: np.random.Generator | None = None) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield mini-batches, reshuffled each call (i.e. each epoch)."""
    idx = np.arange(len(x))
    if shuffle:
        (rng if rng is not None else np.random.default_rng()).shuffle(idx)
    for start in range(0, len(x), batch_size):
        sel = idx[start:start + batch_size]
        yield x[sel], y[sel]


def train_test_split(x, y, test_frac: float = 0.2, rng=None):
    rng = rng if rng is not None else np.random.default_rng()
    idx = rng.permutation(len(x))
    cut = int(len(x) * (1 - test_frac))
    return x[idx[:cut]], y[idx[:cut]], x[idx[cut:]], y[idx[cut:]]


def make_spirals(n_per_class: int = 100, k: int = 3, noise: float = 0.2,
                 rng: np.random.Generator | None = None):
    """The classic interleaved-spirals toy problem; not linearly separable."""
    rng = rng if rng is not None else np.random.default_rng()
    xs, ys = [], []
    for c in range(k):
        r = np.linspace(0.0, 1.0, n_per_class)
        t = np.linspace(c * 4, (c + 1) * 4, n_per_class) + rng.standard_normal(n_per_class) * noise
        xs.append(np.c_[r * np.sin(t), r * np.cos(t)])
        ys.append(np.full(n_per_class, c))
    return np.vstack(xs), np.concatenate(ys)


def make_blobs_digits(n: int = 2000, rng: np.random.Generator | None = None):
    """Synthetic 'MNIST-shaped' data (784 features, 10 classes): each class is a
    noisy random 28x28 template. Lets the full pipeline run offline."""
    rng = rng if rng is not None else np.random.default_rng()
    templates = (rng.random((10, 784)) > 0.8).astype(np.float64)
    y = rng.integers(0, 10, n)
    x = np.clip(templates[y] + rng.normal(0, 0.35, (n, 784)), 0, 1)
    return x, y
