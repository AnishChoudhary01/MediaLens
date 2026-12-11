from pathlib import Path
from datetime import date

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "project_methodology_report.docx"
ASSETS = ROOT / "outputs" / "report_assets"
METRICS = ROOT / "outputs" / "metrics" / "model_report.csv"


BLUE = "1F4E79"
LIGHT_BLUE = "D9EAF7"
PALE = "F7FBFF"
GRAY = "6B7280"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_text(cell, text, bold=False, color=None, size=9):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(text))
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def add_table(doc, title, columns, rows, widths=None, break_before=False):
    if break_before:
        doc.add_page_break()
    caption = doc.add_paragraph()
    caption.paragraph_format.space_before = Pt(8)
    caption.paragraph_format.space_after = Pt(3)
    caption.paragraph_format.keep_with_next = True
    r = caption.add_run(title)
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(BLUE)

    table = doc.add_table(rows=1, cols=len(columns))
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    for i, col in enumerate(columns):
        set_cell_text(hdr[i], col, bold=True, color="FFFFFF", size=8.5)
        set_cell_shading(hdr[i], BLUE)
        if widths:
            hdr[i].width = widths[i]
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            set_cell_text(cells[i], val, size=8.5)
            if widths:
                cells[i].width = widths[i]
            if i == 0:
                set_cell_shading(cells[i], PALE)
    doc.add_paragraph()
    return table


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    for run in p.runs:
        run.font.color.rgb = RGBColor.from_string(BLUE if level == 1 else "2F5F8F")
    return p


def add_body(doc, text):
    p = doc.add_paragraph(text)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.08
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        p.add_run(f"- {item}")


def add_figure(doc, image_path, caption, width=5.9):
    image_path = Path(image_path)
    if not image_path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(str(image_path), width=Inches(width))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    run = cap.add_run(caption)
    run.italic = True
    run.font.size = Pt(8.5)
    run.font.color.rgb = RGBColor.from_string(GRAY)


def configure_document(doc):
    section = doc.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.72)
    section.right_margin = Inches(0.72)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Aptos"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Aptos")
    normal.font.size = Pt(9.5)

    for name, size in [("Title", 23), ("Heading 1", 16), ("Heading 2", 12), ("Heading 3", 10.5)]:
        style = styles[name]
        style.font.name = "Aptos Display" if name == "Title" else "Aptos"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), style.font.name)
        style.font.size = Pt(size)
        style.font.bold = True


def build_report():
    doc = Document()
    configure_document(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(40)
    title.paragraph_format.space_after = Pt(8)
    r = title.add_run("Media vs Public Sentiment Analysis")
    r.bold = True
    r.font.size = Pt(24)
    r.font.color.rgb = RGBColor.from_string(BLUE)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.paragraph_format.space_after = Pt(24)
    sr = sub.add_run("Project Report with Detailed Methodology, Tables, and Notebook Figures")
    sr.font.size = Pt(12)
    sr.font.color.rgb = RGBColor.from_string(GRAY)

    meta = [
        ("Project directory", str(ROOT)),
        ("Primary objective", "Classify public reaction to news topics using tweet sentiment analysis."),
        ("Report generated", date.today().strftime("%d %B %Y")),
        ("Key implementation", "TF-IDF text features with a LinearSVC production classifier."),
    ]
    add_table(doc, "Report Metadata", ["Field", "Value"], meta, [Inches(1.7), Inches(5.0)])

    add_heading(doc, "1. Executive Summary", 1)
    add_body(
        doc,
        "This project builds a sentiment analysis workflow for comparing how media topics are presented with how the public reacts online. "
        "The system trains a supervised tweet sentiment model, scrapes current Times of India headlines, fetches related tweets, predicts sentiment, "
        "and displays the public opinion distribution in a Streamlit application."
    )
    add_body(
        doc,
        "The methodology is centered on a reproducible machine-learning pipeline: dataset ingestion, text normalization, label encoding, "
        "stratified train-validation splitting, TF-IDF vectorization, supervised classification, metric reporting, artifact persistence, and deployment through an app."
    )

    add_heading(doc, "2. Project Architecture", 1)
    add_table(
        doc,
        "Table 1. Main Project Components",
        ["Component", "Path", "Purpose"],
        [
            ("Preprocessing", "src/preprocess.py", "Cleans raw text and prepares Kaggle/custom CSV data for modeling."),
            ("Model training", "src/train_model.py", "Trains the production TF-IDF + LinearSVC sentiment classifier."),
            ("Batch testing", "src/test_model.py", "Runs saved model on collected tweets and news headlines."),
            ("Prediction API", "src/predict_sentiment.py", "Loads model artifacts and returns human-readable labels for app input."),
            ("Visualization", "src/visualize_results.py", "Creates media-vs-public sentiment comparison plots from prediction CSVs."),
            ("News scraping", "src/fetch_news.py", "Scrapes headline/title/link data from Times of India category pages."),
            ("Tweet fetching", "src/fetch_tweets.py", "Builds a topic query from a headline and fetches related recent tweets."),
            ("Application", "app/streamlit_app.py", "Interactive Streamlit interface for headline selection, tweet fetching, prediction, and plotting."),
            ("EDA notebook", "notebooks/01_EDA_and_Model_Kaggle.ipynb", "Explores dataset balance, tweet lengths, common words, and baseline model behavior."),
            ("News notebook", "notebooks/bda.ipynb", "Experiments with Times of India scraping, timestamp parsing, and state/city filtering."),
        ],
        [Inches(1.25), Inches(1.75), Inches(3.7)],
    )

    add_table(
        doc,
        "Table 2. End-to-End Pipeline",
        ["Stage", "Input", "Process", "Output"],
        [
            ("1. Data ingestion", "Sentiment140 CSV", "Read 1.6M tweets with target, ids, date, flag, user, and text fields.", "Raw labeled DataFrame."),
            ("2. Text cleaning", "Raw tweet text", "Remove URLs, mentions, hash marks, non-letters, repeated whitespace; lowercase and strip.", "clean_text column."),
            ("3. Label mapping", "Target values 0/2/4", "Map negative=0, neutral=1, positive=2. In the available dataset, only negative and positive are present.", "Numeric labels."),
            ("4. Sampling and split", "Clean labeled data", "Sample 400,000 rows in production training and split 80/20 with stratification.", "Train and validation sets."),
            ("5. Feature extraction", "Clean text", "Transform text into sparse TF-IDF features using word n-grams.", "TF-IDF matrix."),
            ("6. Model fitting", "TF-IDF train matrix", "Train LinearSVC with class balancing.", "sentiment_model.pkl."),
            ("7. Evaluation", "Validation set", "Predict validation labels and compute precision, recall, F1-score, support, and accuracy.", "model_report.csv."),
            ("8. Deployment", "Saved model/vectorizer", "Streamlit loads artifacts, fetches tweets for a headline, predicts sentiment, and plots counts.", "Interactive app output."),
        ],
        [Inches(1.0), Inches(1.35), Inches(3.15), Inches(1.45)],
        break_before=True,
    )

    add_heading(doc, "3. Dataset and Label Design", 1)
    add_body(
        doc,
        "The main training data is the Sentiment140 tweet dataset stored as data/training.1600000.processed.noemoticon.csv. "
        "The EDA notebook confirms a dataset shape of 1,600,000 rows and 7 columns before derived preprocessing fields are added."
    )
    add_table(
        doc,
        "Table 3. Raw Dataset Schema",
        ["Column", "Meaning", "Use in this project"],
        [
            ("target", "Original sentiment code.", "Mapped to machine-learning labels."),
            ("ids", "Tweet identifier.", "Not used for training."),
            ("date", "Tweet timestamp.", "Available metadata; not used by the classifier."),
            ("flag", "Query flag from dataset.", "Not used for training."),
            ("user", "Tweet author/user field.", "Excluded to avoid user-specific leakage."),
            ("text", "Original tweet text.", "Primary input text for cleaning and modeling."),
            ("sentiment", "Derived category.", "negative, neutral, positive label name."),
            ("clean_text", "Derived cleaned text.", "Final feature input for TF-IDF."),
        ],
        [Inches(1.25), Inches(2.35), Inches(3.05)],
    )
    add_table(
        doc,
        "Table 4. Label Mapping",
        ["Original target", "Derived class", "Numeric label", "Observed in notebook data"],
        [
            ("0", "negative", "0", "Yes"),
            ("2", "neutral", "1", "No in the loaded Sentiment140 file"),
            ("4", "positive", "2", "Yes"),
        ],
        [Inches(1.3), Inches(1.45), Inches(1.25), Inches(2.65)],
    )
    add_figure(
        doc,
        ASSETS / "01_EDA_and_Model_Kaggle_cell05_fig01.png",
        "Figure 1. Notebook class distribution: the available training data is balanced between negative and positive tweets.",
    )

    add_heading(doc, "4. Detailed Methodology", 1)
    add_heading(doc, "4.1 Text Preprocessing", 2)
    add_body(
        doc,
        "Preprocessing is deliberately simple and consistent across training and inference. The same clean_text function is used before fitting and before prediction, which reduces training-serving skew."
    )
    add_table(
        doc,
        "Table 5. Text Cleaning Rules",
        ["Step", "Rule", "Reason"],
        [
            ("URL removal", "Remove substrings matching http\\S+.", "Links usually add little sentiment value and create sparse tokens."),
            ("Mention removal", "Remove @username tokens.", "Prevents user handles from becoming model features."),
            ("Hashtag normalization", "Remove only the # symbol.", "Keeps the hashtag word while removing platform syntax."),
            ("Alphabetic filtering", "Replace non A-Z/a-z characters with spaces.", "Removes punctuation, digits, and noisy symbols."),
            ("Whitespace normalization", "Collapse repeated whitespace.", "Produces stable token boundaries."),
            ("Lowercasing", "Convert all text to lowercase.", "Merges case variants into the same feature."),
        ],
        [Inches(1.35), Inches(2.5), Inches(2.8)],
    )

    add_heading(doc, "4.2 Exploratory Analysis", 2)
    add_body(
        doc,
        "EDA checks whether the dataset is usable before training. The notebook validates class balance, tweet length distribution, and frequent vocabulary for the available sentiment classes."
    )
    add_table(
        doc,
        "Table 6. EDA Summary Statistics",
        ["Measure", "Value"],
        [
            ("Raw rows", "1,600,000"),
            ("Raw columns", "7"),
            ("Negative proportion", "0.50"),
            ("Positive proportion", "0.50"),
            ("Neutral examples observed", "0"),
            ("Tweet length mean", "74.10 characters"),
            ("Tweet length median", "69 characters"),
            ("Tweet length standard deviation", "36.46 characters"),
            ("Tweet length minimum / maximum", "6 / 803 characters"),
        ],
        [Inches(2.65), Inches(3.4)],
        break_before=True,
    )
    add_figure(
        doc,
        ASSETS / "01_EDA_and_Model_Kaggle_cell06_fig02.png",
        "Figure 2. Tweet length distribution from the EDA notebook.",
    )
    add_figure(
        doc,
        ASSETS / "01_EDA_and_Model_Kaggle_cell07_fig03.png",
        "Figure 3. Word cloud for positive tweets generated in the notebook.",
    )
    add_figure(
        doc,
        ASSETS / "01_EDA_and_Model_Kaggle_cell07_fig04.png",
        "Figure 4. Word cloud for negative tweets generated in the notebook.",
    )

    add_heading(doc, "4.3 Feature Engineering", 2)
    add_body(
        doc,
        "The project uses TF-IDF rather than raw word counts. TF-IDF downweights very common words and emphasizes terms that are more informative within a document. "
        "The production training script extends the notebook baseline by using a larger sample, more features, trigrams, sublinear term frequency scaling, and rare-token filtering."
    )
    add_table(
        doc,
        "Table 7. TF-IDF Configuration Comparison",
        ["Setting", "Notebook baseline", "Production training script"],
        [
            ("Sample size", "100,000 tweets", "400,000 tweets"),
            ("Train/validation split", "80,000 / 20,000", "320,000 / 80,000"),
            ("max_features", "20,000", "50,000"),
            ("stop_words", "english", "english"),
            ("ngram_range", "(1, 2)", "(1, 3)"),
            ("sublinear_tf", "Default false", "True"),
            ("min_df", "Default", "2"),
            ("Validation matrix shape", "(80,000, 20,000) for training", "(320,000, 50,000) expected for training"),
        ],
        [Inches(2.0), Inches(2.25), Inches(2.45)],
        break_before=True,
    )

    add_heading(doc, "4.4 Model Training", 2)
    add_body(
        doc,
        "The notebook uses Logistic Regression as a baseline. The production script uses LinearSVC, a linear support-vector classifier that is commonly effective for sparse high-dimensional text features."
    )
    add_table(
        doc,
        "Table 8. Model Training Design",
        ["Design choice", "Implementation", "Rationale"],
        [
            ("Classifier", "LinearSVC", "Works well with sparse TF-IDF vectors and large text vocabularies."),
            ("Class weighting", "class_weight='balanced'", "Compensates for class imbalance if future data is not perfectly balanced."),
            ("Validation strategy", "Stratified 80/20 split", "Maintains class proportions across training and validation."),
            ("Random state", "42", "Makes sampling and splitting reproducible."),
            ("Persisted artifacts", "joblib model and vectorizer", "Allows the app and test scripts to reuse exactly the trained transformation/model."),
        ],
        [Inches(1.6), Inches(2.0), Inches(3.1)],
    )

    add_heading(doc, "4.5 Evaluation", 2)
    add_body(
        doc,
        "Evaluation uses precision, recall, F1-score, support, and validation accuracy. The saved production report shows approximately 76.38% validation accuracy on 80,000 validation samples."
    )
    if METRICS.exists():
        metrics = pd.read_csv(METRICS, index_col=0).reset_index().rename(columns={"index": "class"})
        rows = []
        for _, row in metrics.iterrows():
            rows.append(
                (
                    row["class"],
                    f"{row['precision']:.3f}" if pd.notna(row.get("precision")) else "",
                    f"{row['recall']:.3f}" if pd.notna(row.get("recall")) else "",
                    f"{row['f1-score']:.3f}" if pd.notna(row.get("f1-score")) else "",
                    f"{row['support']:.0f}" if pd.notna(row.get("support")) else "",
                    f"{row['validation_accuracy']:.3f}" if pd.notna(row.get("validation_accuracy")) else "",
                )
            )
        add_table(
            doc,
            "Table 9. Saved Production Model Metrics",
            ["Class/avg", "Precision", "Recall", "F1-score", "Support", "Val. accuracy"],
            rows,
            [Inches(1.3), Inches(1.05), Inches(1.0), Inches(1.0), Inches(1.0), Inches(1.25)],
        )
    add_figure(
        doc,
        ASSETS / "01_EDA_and_Model_Kaggle_cell12_fig05.png",
        "Figure 5. Confusion matrix from the notebook baseline model.",
    )

    add_heading(doc, "4.6 Inference and Application Workflow", 2)
    add_body(
        doc,
        "At inference time, the saved model and vectorizer are loaded once. Incoming text is cleaned with the same preprocessing function, transformed with the saved TF-IDF vectorizer, and classified by the saved model."
    )
    add_table(
        doc,
        "Table 10. Runtime Prediction Workflow",
        ["Step", "Runtime action", "File/function"],
        [
            ("1", "Load outputs/model/sentiment_model.pkl.", "src/predict_sentiment.py"),
            ("2", "Load outputs/model/tfidf_vectorizer.pkl.", "src/predict_sentiment.py"),
            ("3", "Clean new tweet text.", "clean_text in src/preprocess.py"),
            ("4", "Vectorize cleaned tweet text.", "vectorizer.transform"),
            ("5", "Predict class ids.", "model.predict"),
            ("6", "Map ids to user-facing labels.", "Disagree, Neutral, Agree"),
        ],
        [Inches(0.6), Inches(3.6), Inches(2.35)],
    )

    add_heading(doc, "5. News and Tweet Collection Methodology", 1)
    add_body(
        doc,
        "The app begins with media content. Times of India category pages provide candidate headlines, and a selected headline is converted into a Twitter query by removing punctuation, filtering short/common words, and joining the strongest topic words with OR."
    )
    add_table(
        doc,
        "Table 11. News Scraping Methodology",
        ["Aspect", "Current approach"],
        [
            ("Source", "Times of India category pages."),
            ("Categories", "india, world, business, sports, entertainment, tech."),
            ("Extraction", "Find anchor tags with text and TOI article links, then remove duplicates."),
            ("Output fields", "title and link."),
            ("Notebook extension", "bda.ipynb explores timestamp parsing, state/city filtering, and recent-article filtering."),
        ],
        [Inches(1.9), Inches(4.7)],
        break_before=True,
    )
    add_table(
        doc,
        "Table 12. News Notebook Scraping Results",
        ["Notebook result", "Value"],
        [
            ("Initial TOI articles found", "484"),
            ("Articles after later parsing scope", "219"),
            ("Parsed timestamps", "100"),
            ("Articles from last 24 hours", "55"),
            ("State/city filter tested", "Haryana, including Chandigarh/Gurgaon/Faridabad/Rohtak keywords"),
            ("Final displayed state-filtered articles", "10"),
        ],
        [Inches(2.4), Inches(4.15)],
    )
    add_table(
        doc,
        "Table 13. Tweet Fetching Methodology",
        ["Step", "Description"],
        [
            ("Query construction", "Remove punctuation, lowercase words, drop short words and stopwords, then join up to eight topic words with OR."),
            ("Twitter API client", "Uses Tweepy Client with a bearer token."),
            ("Search constraint", "English tweets and retweets excluded."),
            ("Count limit", "Capped at 100 tweets per request."),
            ("Returned data", "DataFrame with a text column."),
        ],
        [Inches(1.8), Inches(4.75)],
    )

    doc.add_page_break()
    add_heading(doc, "6. Generated and Saved Artifacts", 1)
    add_table(
        doc,
        "Table 14. Project Artifacts",
        ["Artifact", "Location", "Purpose"],
        [
            ("Training dataset", "data/training.1600000.processed.noemoticon.csv", "Raw supervised tweet sentiment data."),
            ("Model", "outputs/model/sentiment_model.pkl", "Saved LinearSVC classifier."),
            ("Vectorizer", "outputs/model/tfidf_vectorizer.pkl", "Saved TF-IDF vocabulary and transformation."),
            ("Metrics report", "outputs/metrics/model_report.csv", "Validation precision, recall, F1, support, and accuracy."),
            ("Tweet predictions", "outputs/tweets_with_sentiment.csv", "Batch output from test_model.py when tweet CSV is present."),
            ("News predictions", "outputs/news_with_sentiment.csv", "Batch output from test_model.py when news CSV is present."),
            ("Comparison plot", "outputs/plots/media_vs_public_sentiment.png", "Generated by visualize_results.py when prediction CSVs are present."),
            ("Streamlit app", "app/streamlit_app.py", "Interactive user-facing analysis dashboard."),
        ],
        [Inches(1.55), Inches(2.75), Inches(2.35)],
    )

    add_heading(doc, "7. Limitations and Improvement Scope", 1)
    add_bullets(
        doc,
        [
            "The loaded Sentiment140 data contains negative and positive labels only; neutral support exists in code but is not represented in the observed training data.",
            "The user-facing app maps negative/positive model outputs to Disagree/Agree, which is useful for opinion framing but should be explained carefully because the model is trained on sentiment rather than factual agreement.",
            "Twitter/X access depends on a bearer token and API availability; the token should be moved from source code into an environment variable before sharing.",
            "Times of India scraping relies on page structure and may need maintenance if selectors or URL patterns change.",
            "A stronger future model could use transformer embeddings or a fine-tuned language model, but the current TF-IDF + LinearSVC approach is transparent, fast, and reproducible.",
        ],
    )

    add_heading(doc, "8. Conclusion", 1)
    add_body(
        doc,
        "The project demonstrates a complete applied NLP pipeline: collect or load text, clean it, engineer features, train a classifier, evaluate it, persist artifacts, and expose predictions through an interactive application. "
        "The methodology is strongest as a baseline sentiment system and can be extended by adding true neutral examples, strengthening data collection reliability, and clarifying the distinction between sentiment and agreement."
    )

    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    build_report()
