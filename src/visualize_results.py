"""Offline binary comparison plot; safe to import independently of the UI."""

import argparse
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib.pyplot as plt
import pandas as pd

from src.config import get_settings, project_path
from src.errors import MediaLensError, ValidationError


def visualize_results(output_dir=None):
    output = project_path(output_dir) if output_dir else get_settings().output_dir
    try:
        tweets = pd.read_csv(output / "tweets_with_sentiment.csv")
        news = pd.read_csv(output / "news_with_sentiment.csv")
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise ValidationError(
            "Run batch prediction on both tweets and news before generating the comparison plot."
        ) from error
    labels = ["Positive", "Negative"]
    values = []
    for frame in [news, tweets]:
        if "predicted_sentiment" not in frame:
            raise ValidationError("Prediction CSV is missing predicted_sentiment.")
        if not frame["predicted_sentiment"].map(lambda value: isinstance(value, str)).all():
            raise ValidationError("Prediction CSV contains missing or non-string labels.")
        sentiments = frame["predicted_sentiment"].str.capitalize()
        if not sentiments.isin(labels).all():
            raise ValidationError("Prediction CSV must contain binary Positive/Negative labels only.")
        counts = sentiments.value_counts(normalize=True)
        values.append([counts.get(label, 0) for label in labels])
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar([-0.15, 0.85], values[0], width=0.3, label="Media (News)")
    ax.bar([0.15, 1.15], values[1], width=0.3, label="Public (Tweets)")
    ax.set_xticks([0, 1], labels)
    ax.set_ylabel("Proportion")
    ax.set_title("Media vs Public Sentiment Comparison")
    ax.legend()
    fig.tight_layout()
    path = output / "plots/media_vs_public_sentiment.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir")
    args = parser.parse_args(argv)
    try:
        print(visualize_results(args.output_dir))
    except MediaLensError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
