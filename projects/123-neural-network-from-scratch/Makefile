PY ?= python3

.PHONY: install test train demo clean

install:
	$(PY) -m pip install -e '.[dev]'

test:
	$(PY) -m pytest -q

train:          ## full MNIST run (downloads ~11 MB into data/)
	$(PY) -m nn --epochs 10 --hidden 128 64 --save mnist_mlp.npz

demo:           ## offline run on synthetic MNIST-shaped data
	$(PY) -m nn --synthetic --epochs 5

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ *.egg-info *.npz
