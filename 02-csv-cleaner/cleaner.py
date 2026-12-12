"""Merge leads_part1.csv and leads_part2.csv, clean them, write clean_leads.xlsx."""

from pathlib import Path
import re

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent
INPUTS = [BASE_DIR / "leads_part1.csv", BASE_DIR / "leads_part2.csv"]
OUTPUT = BASE_DIR / "clean_leads.xlsx"

COLUMNS = ["Company", "Contact Name", "Email", "Phone", "Country", "Revenue"]
EMPTY_TOKENS = {"", "n/a", "na", "none", "null", "-", "--"}

# Keys are lowercase, dots removed. Values are the display form.
COUNTRY_MAP = {
    "usa": "United States",
    "us": "United States",
    "united states": "United States",
    "united states of america": "United States",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "great britain": "United Kingdom",
    "uae": "UAE",
    "united arab emirates": "UAE",
}


def collapse_space(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def is_blank(value) -> bool:
    return collapse_space(value).lower() in EMPTY_TOKENS


def tidy_name(value) -> str:
    """Collapse spaces. Title-case only all-upper or all-lower text."""
    text = collapse_space(value)
    if not text or is_blank(text):
        return ""
    letters = re.sub(r"[^A-Za-z]", "", text)
    if letters and (letters.isupper() or letters.islower()):
        return text.title()
    return text


def normalize_email(value) -> str:
    text = collapse_space(value).lower()
    if text in EMPTY_TOKENS or "@" not in text:
        return ""
    return text


def normalize_phone(value) -> str:
    text = collapse_space(value)
    if text.lower() in EMPTY_TOKENS:
        return ""
    digits = re.sub(r"\D", "", text)
    if not digits:
        return ""
    if text.startswith("+"):
        return "+" + digits
    return digits


def normalize_country(value) -> str:
    text = collapse_space(value)
    if not text or is_blank(text):
        return ""
    key = text.lower().replace(".", "")
    if key in COUNTRY_MAP:
        return COUNTRY_MAP[key]
    return text.title()


def normalize_revenue(value):
    text = collapse_space(value)
    if text.lower() in EMPTY_TOKENS:
        return pd.NA
    text = re.sub(r"[A-Za-z$£€¥₹]", "", text).strip()
    if not text:
        return pd.NA
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if re.fullmatch(r"\d{1,3}(,\d{3})+", text):
            text = text.replace(",", "")
        else:
            text = text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return pd.NA


def load_inputs() -> pd.DataFrame:
    frames = []
    for path in INPUTS:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        missing = [column for column in COLUMNS if column not in frame.columns]
        if missing:
            raise SystemExit(f"{path.name}: missing columns {missing}")
        frames.append(frame[COLUMNS])
    return pd.concat(frames, ignore_index=True)


def dedupe(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep the first row. Match on email, phone, or company + contact."""
    seen_email = set()
    seen_phone = set()
    seen_person = set()
    keep_index = []

    for index, row in frame.iterrows():
        email = row["Email"]
        phone = row["Phone"]
        company = collapse_space(row["Company"]).casefold()
        contact = collapse_space(row["Contact Name"]).casefold()
        person = (company, contact) if company and contact else None

        duplicate = (
            (email and email in seen_email)
            or (phone and phone in seen_phone)
            or (person is not None and person in seen_person)
        )
        if duplicate:
            continue

        if email:
            seen_email.add(email)
        if phone:
            seen_phone.add(phone)
        if person is not None:
            seen_person.add(person)
        keep_index.append(index)

    return frame.loc[keep_index].reset_index(drop=True)


def write_excel(frame: pd.DataFrame, path: Path) -> None:
    export = frame.copy()
    export["Revenue"] = export["Revenue"].astype("Float64")
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        export.to_excel(writer, index=False, sheet_name="Leads")
        sheet = writer.sheets["Leads"]
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column in sheet.columns:
            letter = get_column_letter(column[0].column)
            width = max(len(str(cell.value)) if cell.value is not None else 0 for cell in column)
            sheet.column_dimensions[letter].width = min(max(width + 2, 12), 40)
        revenue_col = COLUMNS.index("Revenue") + 1
        for cell in sheet.iter_cols(min_col=revenue_col, max_col=revenue_col, min_row=2):
            for item in cell:
                if item.value is not None:
                    item.number_format = "#,##0.00"


def main() -> None:
    raw = load_inputs()
    total = len(raw)

    filled = raw.apply(lambda column: column.map(lambda value: "" if is_blank(value) else value))
    empty_mask = filled.apply(lambda row: all(is_blank(value) for value in row), axis=1)
    removed_empty = int(empty_mask.sum())
    working = filled.loc[~empty_mask].copy()

    working["Email"] = working["Email"].map(normalize_email)
    working["Phone"] = working["Phone"].map(normalize_phone)
    no_contact = (working["Email"] == "") & (working["Phone"] == "")
    removed_no_contact = int(no_contact.sum())
    working = working.loc[~no_contact].copy()

    working["Company"] = working["Company"].map(tidy_name)
    working["Contact Name"] = working["Contact Name"].map(tidy_name)
    working["Country"] = working["Country"].map(normalize_country)
    working["Revenue"] = working["Revenue"].map(normalize_revenue)

    before_dedupe = len(working)
    clean = dedupe(working)
    removed_dupes = before_dedupe - len(clean)
    removed = total - len(clean)

    write_excel(clean, OUTPUT)

    print(f"Всего строк: {total}")
    print(
        "Удалено: "
        f"{removed} (пустые: {removed_empty}, без email и телефона: {removed_no_contact}, "
        f"дубликаты: {removed_dupes})"
    )
    print(f"Чистых лидов: {len(clean)}")
    print(f"Файл: {OUTPUT.name}")


if __name__ == "__main__":
    main()
