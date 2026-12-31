# 143 · Movie Recommender

A collaborative-filtering movie recommender in Python + NumPy. It learns a
latent "taste space" from nothing but a sparse table of user → movie ratings,
then predicts unseen ratings, recommends films, and finds look-alike films.
Two training algorithms are implemented from scratch for the same model:
**stochastic gradient descent (Funk SVD)** and **alternating least squares (ALS)**.

## Key CS concepts

- **Matrix factorisation.** The ratings matrix R (users × items, mostly empty)
  is approximated as `r̂_ui = μ + b_u + b_i + p_u · q_i`, where `p_u, q_i ∈ ℝᵏ`
  are learned latent vectors and `b_u, b_i` are user/item biases.
- **Regularised least squares.** Training minimises
  `Σ (r_ui − r̂_ui)² + λ(‖P‖² + ‖Q‖² + ‖b‖²)` over *observed* cells only;
  λ controls overfitting.
- **SGD** (`FunkSVD`): one gradient step per rating, shuffled each epoch.
- **ALS** (`ALS`): fix Q and each user's `[p_u, b_u]` becomes a small ridge
  regression solved exactly with `np.linalg.solve`; then swap roles. Each half
  step can only lower the objective, so training error decreases monotonically
  (asserted in the tests).
- **Baselines.** Global mean and a regularised bias model. A factorisation
  that can't beat these isn't learning anything.
- **Sparse COO storage** and CSR-style grouping (`np.argsort` + `bincount`)
  instead of a dense matrix.
- **Evaluation methodology.** A per-user holdout split (no cold-start users in
  test), RMSE/MAE for rating accuracy, and precision@k, recall@k and NDCG@k
  for ranking, with already-seen items excluded from recommendations.
- **Top-N selection** in O(n) with `argpartition`, and **cosine similarity**
  between item vectors for "more like this".

## Layout

```
src/movierec/
  data.py       Ratings container, CSV loader, train/test split, synthetic generator
  models.py     GlobalMean, BiasBaseline, FunkSVD (SGD), ALS
  metrics.py    RMSE, MAE, precision/recall@k, NDCG@k, evaluate()
  recommend.py  top-N recommendations, similar items
  cli.py        `movierec evaluate | recommend | similar`
data/           small synthetic MovieLens-style sample (movies.csv, ratings.csv)
scripts/make_sample.py   regenerates the sample
tests/          pytest suite (29 tests)
```

The bundled data is **synthetic**: 40 invented titles in four genres
(sci-fi, romance, horror, animation) and 80 simulated users with hidden genre
tastes. Genres are never shown to the model, which makes it a good check that
the learned factors find real structure. Real
[MovieLens](https://grouplens.org/datasets/movielens/) `ratings.csv` /
`movies.csv` files work unchanged via `--ratings` / `--movies`.

## Build, run, test

```bash
python3 -m pip install -e ".[dev]"     # or: pip install numpy pytest
make test                              # python3 -m pytest
make evaluate                          # compare all four models
movierec recommend --user 7 -n 5
movierec similar --movie "Cloud Bakery"
```

Without installing, run as `PYTHONPATH=src python3 -m movierec ...`.

Options: `--model {mean,bias,sgd,als,all}`, `--factors K`, `--epochs N`,
`--reg λ`, `--seed S`, and for `evaluate`, `--test-fraction` and `-k`.

## Example output

```
$ movierec --model all evaluate
80 users, 40 items, 1085 ratings (density 33.9%); train=873 test=212
model     RMSE     MAE     P@5     R@5    NDCG
----------------------------------------------
mean    1.1379  0.9306  0.1015  0.2910  0.2348
bias    1.0912  0.8488  0.0985  0.2711  0.2159
sgd     1.0795  0.8227  0.1254  0.3657  0.2619
als     0.9222  0.6937  0.1761  0.5124  0.3896

$ movierec similar --movie "Cloud Bakery"
Films most similar to Cloud Bakery (cosine of latent factors):
  +0.845  The Tiny Knight
  +0.702  Clockwork Fox
  +0.670  Marble Kingdom
  +0.637  Paper Boats
  +0.612  Sea of Crayons
```

Every neighbour of the animated *Cloud Bakery* is another animated film,
though the model never saw a genre label.

## Tests

`pytest` covers data loading and splitting, each model (including that ALS
and SGD beat the baselines on held-out data, that ALS recovers the hidden
low-rank matrix on unobserved cells with correlation > 0.85, and that ALS
training error never increases), the metrics, recommendation filtering, genre
clustering on the sample data, and the CLI.

## Possible extensions

- Implicit-feedback ALS (Hu, Koren & Volinsky 2008) for clicks/views instead of stars.
- Vectorised or Numba-compiled SGD, and parallel ALS solves.
- Cold-start handling: fold in a new user from a few ratings without retraining.
- Hyperparameter search over k and λ with cross-validation.
- Hybrid model that adds genre/content features (e.g. SVD++ or factorisation machines).
- Load the MovieLens 100K/1M datasets and compare against published RMSEs.
