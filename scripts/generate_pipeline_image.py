from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "figures" / "end_to_end_pipeline.png"


def font(size, bold=False):
    base = Path("C:/Windows/Fonts")
    candidates = [
        base / ("arialbd.ttf" if bold else "arial.ttf"),
        base / ("segoeuib.ttf" if bold else "segoeui.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


TITLE = font(56, True)
SUBTITLE = font(27)
SECTION = font(30, True)
BOX_TITLE = font(28, True)
BOX_TEXT = font(22)
SMALL = font(19)


def wrap_text(draw, text, fnt, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textbbox((0, 0), trial, font=fnt)[2] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def rounded_box(draw, xy, fill, outline, width=3, radius=28):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_card(draw, xy, title, body, accent, icon=None):
    x1, y1, x2, y2 = xy
    rounded_box(draw, xy, "#FFFFFF", "#C9D5E3", 3)
    draw.rounded_rectangle((x1, y1, x2, y1 + 22), radius=28, fill=accent)
    draw.rectangle((x1, y1 + 12, x2, y1 + 22), fill=accent)
    tx = x1 + 34
    if icon:
        draw.text((x1 + 28, y1 + 44), icon, font=font(34, True), fill=accent)
        tx = x1 + 78
    draw.text((tx, y1 + 42), title, font=BOX_TITLE, fill="#163A5F")
    lines = wrap_text(draw, body, BOX_TEXT, x2 - tx - 30)
    y = y1 + 84
    for line in lines[:4]:
        draw.text((tx, y), line, font=BOX_TEXT, fill="#263238")
        y += 30


def arrow(draw, start, end, color="#315D82", width=8):
    draw.line((start, end), fill=color, width=width)
    x1, y1 = start
    x2, y2 = end
    if abs(x2 - x1) >= abs(y2 - y1):
        direction = 1 if x2 > x1 else -1
        pts = [(x2, y2), (x2 - direction * 28, y2 - 16), (x2 - direction * 28, y2 + 16)]
    else:
        direction = 1 if y2 > y1 else -1
        pts = [(x2, y2), (x2 - 16, y2 - direction * 28), (x2 + 16, y2 - direction * 28)]
    draw.polygon(pts, fill=color)


def label(draw, xy, text, fill="#4B5C6B"):
    x, y = xy
    for line in wrap_text(draw, text, SMALL, 260):
        draw.text((x, y), line, font=SMALL, fill=fill)
        y += 24


def callout(draw, xy, text, outline="#C9D5E3", fill="#FFFFFF", text_fill="#263238", max_lines=3):
    x1, y1, x2, y2 = xy
    rounded_box(draw, xy, fill, outline, 3, 20)
    y = y1 + 16
    for line in wrap_text(draw, text, SMALL, x2 - x1 - 44)[:max_lines]:
        draw.text((x1 + 22, y), line, font=SMALL, fill=text_fill)
        y += 25


def main():
    W, H = 2400, 1450
    img = Image.new("RGB", (W, H), "#F5F8FC")
    draw = ImageDraw.Draw(img)

    # Header
    draw.rectangle((0, 0, W, 170), fill="#143B5D")
    draw.text((110, 48), "End-to-End Sentiment Analysis Pipeline", font=TITLE, fill="#FFFFFF")
    draw.text(
        (112, 112),
        "Media headlines + public tweets -> preprocessing -> TF-IDF model -> evaluation -> Streamlit insights",
        font=SUBTITLE,
        fill="#DCEAF6",
    )

    # Swimlanes
    draw.rounded_rectangle((70, 220, 2330, 680), radius=34, fill="#EAF3FA", outline="#B7C9DA", width=3)
    draw.rounded_rectangle((70, 730, 2330, 1210), radius=34, fill="#EDF8F1", outline="#B8D9C3", width=3)
    draw.text((110, 238), "A. Offline Training and Evaluation", font=SECTION, fill="#143B5D")
    draw.text((110, 748), "B. Live News/Tweet Inference Workflow", font=SECTION, fill="#1D5933")

    blue = "#2D78A8"
    green = "#3F9B62"
    amber = "#E4A83B"
    purple = "#7864B8"

    # Top training row
    cards_top = [
        ((120, 315, 450, 545), "Training Data", "Sentiment140 CSV with 1.6M raw tweets and target labels.", blue, "1"),
        ((520, 315, 850, 545), "Preprocessing", "Remove URLs, mentions, symbols; lowercase and normalize whitespace.", blue, "2"),
        ((920, 315, 1250, 545), "EDA Checks", "Validate class balance, tweet lengths, and frequent vocabulary.", blue, "3"),
        ((1320, 315, 1650, 545), "Feature Matrix", "Convert clean text into TF-IDF unigrams, bigrams, and trigrams.", blue, "4"),
        ((1720, 315, 2050, 545), "Model Training", "Fit LinearSVC classifier using balanced class weights.", blue, "5"),
    ]
    for card in cards_top:
        draw_card(draw, *card)
    for x in [450, 850, 1250, 1650]:
        arrow(draw, (x + 20, 430), (x + 50, 430))

    eval_box = (930, 585, 1405, 665)
    callout(draw, eval_box, "Evaluation metrics: precision, recall, F1-score, support, and validation accuracy (~76.38%).")
    arrow(draw, (1810, 545), (1405, 625))

    artifact_box = (1540, 585, 2235, 665)
    callout(draw, artifact_box, "Saved artifacts: sentiment_model.pkl, tfidf_vectorizer.pkl, and model_report.csv.")
    arrow(draw, (2050, 430), (2150, 585))

    # Bottom inference row
    cards_bottom = [
        ((120, 825, 450, 1055), "News Scraping", "Fetch Times of India headlines by category and remove duplicates.", green, "6"),
        ((520, 825, 850, 1055), "Topic Query", "Convert selected headline into key search terms for Twitter/X.", green, "7"),
        ((920, 825, 1250, 1055), "Tweet Fetching", "Collect recent English tweets related to the selected headline.", green, "8"),
        ((1320, 825, 1650, 1055), "Prediction", "Clean tweets, transform with saved TF-IDF, predict sentiment.", green, "9"),
        ((1720, 825, 2050, 1055), "Dashboard", "Display example tweets and public opinion distribution in Streamlit.", green, "10"),
    ]
    for card in cards_bottom:
        draw_card(draw, *card)
    for x in [450, 850, 1250, 1650]:
        arrow(draw, (x + 20, 940), (x + 50, 940), color="#2E7446")

    # Artifact connection from training to inference
    arrow(draw, (1885, 655), (1485, 825), color=purple, width=7)
    label(draw, (1545, 705), "Saved model and vectorizer feed the live prediction step.", fill="#5B4C91")

    # Outputs section
    draw.rounded_rectangle((70, 1260, 2330, 1390), radius=30, fill="#FFF7E8", outline="#E5BE65", width=3)
    draw.text((110, 1285), "Final Outputs", font=SECTION, fill="#8A5C06")
    outputs = [
        "model_report.csv",
        "tweets_with_sentiment.csv",
        "news_with_sentiment.csv",
        "media_vs_public_sentiment.png",
        "Streamlit sentiment chart",
        "project methodology report",
    ]
    x = 390
    for item in outputs:
        rounded_box(draw, (x, 1284, x + 275, 1356), "#FFFFFF", "#E5BE65", 2, 18)
        lines = wrap_text(draw, item, SMALL, 225)
        yy = 1302
        for line in lines:
            draw.text((x + 22, yy), line, font=SMALL, fill="#604100")
            yy += 22
        x += 300

    # Footer note
    draw.text(
        (110, 1408),
        "Methodology emphasis: consistent preprocessing at training and inference, transparent TF-IDF features, reproducible validation, and artifact-based deployment.",
        font=SMALL,
        fill="#596875",
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, quality=95)
    print(OUT)


if __name__ == "__main__":
    main()
