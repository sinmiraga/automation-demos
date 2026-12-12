import re
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from playwright.sync_api import sync_playwright

URL = "https://www.fastenerfair.com/global/en-gb/exhibitor-list.html#/"

COUNTRIES = [
    "Germany", "Italy", "China", "Taiwan", "United Kingdom", "UK",
    "France", "Spain", "Netherlands", "Poland", "Turkey", "India",
    "USA", "United States", "Switzerland", "Austria", "Belgium",
    "Czech Republic", "Sweden", "Denmark", "South Korea", "Japan"
]


def detect_country(text: str) -> str:
  for country in COUNTRIES:
    if re.search(rf"\b{re.escape(country)}\b", text, flags=re.IGNORECASE):
      return "United Kingdom" if country == "UK" else country
  return "International"


def main():
  rows = []
  with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    page.goto(URL, timeout=60000)
    page.wait_for_timeout(7000)

    for btn_text in ["Accept all cookies", "Accept All", "Accept", "Allow all"]:
      try:
        page.get_by_role("button", name=btn_text).first.click(timeout=1500)
        break
      except Exception:
        pass

    page.wait_for_timeout(3000)

    cards = page.locator("div:has(a[href*='exhibitor-details'])").all()
    seen = set()

    for card in cards:
      if len(rows) >= 20:
        break
      try:
        title_el = card.locator("h2, h3, h4, a[href*='exhibitor-details']").first
        name = title_el.inner_text(timeout=1000).strip()

        # Отсекаем системные блоки, длинные описания и тестовые записи
        if (
            not name
            or name in seen
            or len(name) < 3
            or len(name) > 75
            or "TEST COMPANY" in name.upper()
            or "PLAN YOUR SHOW" in name.upper()
        ):
          continue

        text_block = card.inner_text(timeout=1000)
        lines = [l.strip() for l in text_block.splitlines() if l.strip()]

        desc_candidates = [
            l for l in lines
            if l != name and len(l) > 40 and "Add to Plan" not in l
        ]
        if not desc_candidates:
          continue

        seen.add(name)
        description = desc_candidates[0][:240]
        country = detect_country(text_block)

        website = ""
        for a in card.locator("a[href^='http']").all():
          href = a.get_attribute("href") or ""
          if "fastenerfair.com" not in href and "onetrust" not in href:
            website = href
            break

        email = ""
        mail_el = card.locator("a[href^='mailto:']").first
        if mail_el.count() > 0:
          email = (
              (mail_el.get_attribute("href") or "")
              .replace("mailto:", "")
              .strip()
          )

        rows.append([name, country, website, email, description])
      except Exception:
        continue

    browser.close()

  wb = Workbook()
  ws = wb.active
  ws.title = "Exhibitors Demo"

  headers = [
      "Company Name",
      "Country",
      "Website",
      "Email",
      "Product & Company Description",
  ]
  ws.append(headers)

  header_fill = PatternFill(
      start_color="1F4E78", end_color="1F4E78", fill_type="solid"
  )
  header_font = Font(bold=True, color="FFFFFF")

  for col_idx in range(1, len(headers) + 1):
    cell = ws.cell(row=1, column=col_idx)
    cell.fill = header_fill
    cell.font = header_font
    cell.alignment = Alignment(horizontal="center", vertical="center")

  for r in rows:
    ws.append(r)

  for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
    for cell in row:
      cell.alignment = Alignment(vertical="top", wrap_text=True)

  ws.auto_filter.ref = f"A1:E{ws.max_row}"
  widths = {"A": 34, "B": 18, "C": 32, "D": 26, "E": 58}
  for col, w in widths.items():
    ws.column_dimensions[col].width = w

  wb.save("exhibitors_demo.xlsx")
  print(f"Готово! Чистых компаний собрано: {len(rows)}")


if __name__ == "__main__":
  main()