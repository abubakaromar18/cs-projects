"""movierec: collaborative filtering with matrix factorisation."""

from .data import Ratings, load_csv, synthetic, train_test_split
from .metrics import evaluate, mae, ndcg_at_k, precision_recall_at_k, rmse
from .models import ALS, BiasBaseline, FunkSVD, GlobalMean, make_model
from .recommend import recommend, similar_items

__all__ = [
    "Ratings", "load_csv", "synthetic", "train_test_split",
    "evaluate", "mae", "ndcg_at_k", "precision_recall_at_k", "rmse",
    "ALS", "BiasBaseline", "FunkSVD", "GlobalMean", "make_model",
    "recommend", "similar_items",
]
__version__ = "1.0.0"
