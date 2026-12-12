"""Parse the first catalog page of books.toscrape.com into an Excel file."""

from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

CATALOG_URL = "https://books.toscrape.com/"
OUTPUT_FILE = "books_catalog.xlsx"
HEADERS = ["Title", "Price", "Availability", "Rating", "URL"]

RATING_MAP = {
    "One": 1,
    "Two": 2,
    "Three": 3,
    "Four": 4,
    "Five": 5,
}


def fetch_catalog(url: str) -> str:
    response = requests.get(
        url,
        headers={"User-Agent": "books-catalog-scraper/1.0"},
        timeout=30,
    )
    response.raise_for_status()
    # The catalog is UTF-8; without an explicit charset requests falls back
    # to ISO-8859-1 and turns "£" into "Â£".
    response.encoding = "utf-8"
    return response.text


def parse_books(html: str, page_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    books = []

    for article in soup.select("article.product_pod"):
        link = article.select_one("h3 a")
        price = article.select_one("p.price_color")
        availability = article.select_one("p.availability")
        rating = article.select_one("p.star-rating")

        if not link or not price or not availability or not rating:
            continue

        rating_word = next(
            (word for word in rating.get("class", []) if word in RATING_MAP),
            None,
        )
        if rating_word is None:
            continue

        books.append(
            {
                "Title": link.get("title", "").strip(),
                "Price": price.get_text(strip=True),
                "Availability": availability.get_text(strip=True),
                "Rating": RATING_MAP[rating_word],
                "URL": urljoin(page_url, link.get("href", "")),
            }
        )

    return books


def autosize_columns(worksheet) -> None:
    for column_cells in worksheet.columns:
        letter = get_column_letter(column_cells[0].column)
        longest = max(len(str(cell.value or "")) for cell in column_cells)
        worksheet.column_dimensions[letter].width = min(longest + 2, 80)


def save_workbook(books: list[dict], path: str) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Catalog"

    header_font = Font(bold=True)
    for column, name in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=column, value=name)
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row, book in enumerate(books, start=2):
        for column, name in enumerate(HEADERS, start=1):
            cell = sheet.cell(row=row, column=column, value=book[name])
            if name == "Rating":
                cell.alignment = Alignment(horizontal="center")

    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "A2"
    autosize_columns(sheet)
    workbook.save(path)


def main() -> None:
    html = fetch_catalog(CATALOG_URL)
    books = parse_books(html, CATALOG_URL)
    if not books:
        raise SystemExit("No books found on the catalog page.")
    save_workbook(books, OUTPUT_FILE)
    print(f"Saved {len(books)} books to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
