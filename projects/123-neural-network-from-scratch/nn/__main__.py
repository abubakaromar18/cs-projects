"""Command-line trainer: ``python -m nn [options]``.

Trains an MLP on MNIST (downloaded on first run) or, with ``--synthetic``, on
offline MNIST-shaped synthetic data. Prints per-epoch loss/accuracy, an ASCII
confusion matrix, and optionally saves the weights.
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from . import SGD, Adam, LeakyReLU, ReLU, Sigmoid, Tanh, mlp
from .data import load_mnist, make_blobs_digits, train_test_split

ACTIVATIONS = {"relu": ReLU, "leaky_relu": LeakyReLU, "tanh": Tanh, "sigmoid": Sigmoid}


def confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray, k: int) -> np.ndarray:
    cm = np.zeros((k, k), dtype=int)
    np.add.at(cm, (y_true, y_pred), 1)
    return cm


def format_confusion(cm: np.ndarray) -> str:
    k = len(cm)
    w = max(4, len(str(cm.max())) + 1)
    head = "true\\pred" + "".join(f"{j:>{w}}" for j in range(k))
    rows = [f"{i:>9}" + "".join(f"{v:>{w}}" for v in cm[i]) for i in range(k)]
    return "\n".join([head, *rows])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Train an MLP on MNIST from scratch.")
    p.add_argument("--hidden", type=int, nargs="+", default=[128, 64])
    p.add_argument("--activation", choices=ACTIVATIONS, default="relu")
    p.add_argument("--optimizer", choices=["sgd", "adam"], default="adam")
    p.add_argument("--lr", type=float, default=None, help="default: 1e-3 adam, 0.1 sgd")
    p.add_argument("--momentum", type=float, default=0.9)
    p.add_argument("--weight-decay", type=float, default=0.0)
    p.add_argument("--dropout", type=float, default=0.0)
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--limit", type=int, default=None, help="use only N training images")
    p.add_argument("--data-dir", default="data")
    p.add_argument("--synthetic", action="store_true", help="use offline synthetic data")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--save", default=None, help="save weights to this .npz path")
    args = p.parse_args(argv)

    rng = np.random.default_rng(args.seed)
    if args.synthetic:
        x, y = make_blobs_digits(6000, rng=rng)
        x_train, y_train, x_test, y_test = train_test_split(x, y, 0.2, rng=rng)
    else:
        x_train, y_train, x_test, y_test = load_mnist(args.data_dir)
    if args.limit:
        x_train, y_train = x_train[:args.limit], y_train[:args.limit]

    model = mlp([x_train.shape[1], *args.hidden, 10], ACTIVATIONS[args.activation],
                dropout=args.dropout, rng=rng)
    print(model.summary())
    if args.optimizer == "adam":
        opt = Adam(lr=args.lr or 1e-3, weight_decay=args.weight_decay)
    else:
        opt = SGD(lr=args.lr or 0.1, momentum=args.momentum, weight_decay=args.weight_decay)

    start = time.perf_counter()

    def report(epoch, hist):
        print(f"epoch {epoch + 1:>3}/{args.epochs}  loss {hist.loss[-1]:.4f}  "
              f"train {hist.train_acc[-1]:.4f}  test {hist.val_acc[-1]:.4f}  "
              f"({time.perf_counter() - start:.1f}s)")

    model.fit(x_train, y_train, opt, epochs=args.epochs, batch_size=args.batch_size,
              validation=(x_test, y_test), rng=rng, on_epoch=report)

    print("\nConfusion matrix (test set):")
    print(format_confusion(confusion_matrix(y_test, model.predict(x_test), 10)))
    if args.save:
        model.save(args.save)
        print(f"saved weights to {args.save}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
