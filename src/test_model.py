"""Legacy batch entry point. Import-safe; pytest tests live under tests/."""

import argparse
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src.config import get_settings, project_path
from src.errors import MediaLensError, ValidationError
from src.predict_sentiment import predict_sentiment
from src.preprocess import MAX_BATCH_SIZE, preprocess_custom


def predict_csv(input_path, output_path, text_col="text"):
    input_path, output_path = project_path(input_path), project_path(output_path)
    if not input_path.is_file():
        raise ValidationError(f"Input CSV not found: {input_path}")
    try:
        frame = preprocess_custom(input_path, text_col)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise ValidationError("Could not read the input CSV.") from error
    labels = []
    for offset in range(0, len(frame), MAX_BATCH_SIZE):
        try:
            labels.extend(
                predict_sentiment(frame[text_col].iloc[offset : offset + MAX_BATCH_SIZE].tolist())[
                    "sentiment"
                ].tolist()
            )
        except ValidationError as error:
            raise ValidationError(f"Invalid batch starting at CSV data row {offset + 1}: {error}") from error
    frame["predicted_sentiment"] = labels
    # Validate the entire batch before publishing any output.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_path, index=False)
    return frame


def run_batch(tweets_path=None, news_path=None, output_dir=None):
    settings = get_settings()
    output = project_path(output_dir) if output_dir else settings.output_dir
    explicit = tweets_path is not None or news_path is not None
    jobs = []
    if tweets_path is not None:
        jobs.append((tweets_path, "text", "tweets_with_sentiment.csv"))
    elif not explicit and (settings.data_dir / "tweets/my_collected_tweets.csv").is_file():
        jobs.append(
            (settings.data_dir / "tweets/my_collected_tweets.csv", "text", "tweets_with_sentiment.csv")
        )
    if news_path is not None:
        jobs.append((news_path, "title", "news_with_sentiment.csv"))
    elif not explicit:
        candidates = sorted(
            settings.data_dir.glob("news/*/all_news.csv"),
            key=lambda p: (p.stat().st_mtime_ns, str(p)),
            reverse=True,
        )
        if candidates:
            jobs.append((candidates[0], "title", "news_with_sentiment.csv"))
    if not jobs:
        raise ValidationError("No batch inputs found. Supply --tweets and/or --news CSV paths.")
    return {name: predict_csv(path, output / name, column) for path, column, name in jobs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tweets")
    parser.add_argument("--news")
    parser.add_argument("--output-dir")
    args = parser.parse_args(argv)
    try:
        outputs = run_batch(args.tweets, args.news, args.output_dir)
    except MediaLensError as error:
        parser.exit(1, f"{error}\n")
    for name, frame in outputs.items():
        print(f"Saved {name}: {len(frame)} rows")


if __name__ == "__main__":
    main()
