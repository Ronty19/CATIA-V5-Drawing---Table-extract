"""
extract_catia_tables.py
-----------------------
Extract all tables from every view of every sheet in the active
CATIA V5 drawing and return the data as Python-native structures.

Requirements
------------
    pip install pycatia

CATIA V5 must be running on the same Windows machine.

Output formats available
------------------------
    - list of dicts  (default, returned by extract_all_tables())
    - CSV files      (via save_tables_to_csv())
    - Excel file     (via save_tables_to_excel(), needs openpyxl)
    - printed grid   (via print_table())
"""

import csv
import os
from typing import Optional

# ── pycatia imports ──────────────────────────────────────────────────────────
from pycatia import catia
from pycatia.drafting_interfaces.drawing_document import DrawingDocument
from pycatia.drafting_interfaces.drawing_table import DrawingTable


# ─────────────────────────────────────────────────────────────────────────────
# Core extraction helpers
# ─────────────────────────────────────────────────────────────────────────────

def table_to_list(table: DrawingTable) -> list[list[str]]:
    """
    Read every cell of a DrawingTable and return a 2-D list of strings.

        result[row_index][col_index]   (both 0-based)

    Uses get_cell_string() which returns the raw text content of a cell.
    Empty / numeric cells come back as empty strings or numeric strings.
    """
    n_rows = table.number_of_rows
    n_cols = table.number_of_columns

    grid: list[list[str]] = []
    for r in range(1, n_rows + 1):          # CATIA is 1-based
        row: list[str] = []
        for c in range(1, n_cols + 1):
            try:
                value = table.get_cell_string(r, c)
            except Exception:
                value = ""                   # merged / empty cells can raise
            row.append(value.strip())
        grid.append(row)

    return grid


def table_metadata(table: DrawingTable) -> dict:
    """Return position, size, and dimension info for one table."""
    return {
        "name":       table.name,
        "rows":       table.number_of_rows,
        "columns":    table.number_of_columns,
        "x_mm":       table.x,
        "y_mm":       table.y,
        "angle_rad":  table.angle,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Main extraction function
# ─────────────────────────────────────────────────────────────────────────────

def extract_all_tables(
    sheet_index: Optional[int] = None,
    view_index:  Optional[int] = None,
) -> list[dict]:
    """
    Connect to the active CATIA drawing and extract all tables.

    Parameters
    ----------
    sheet_index : int or None
        1-based.  If given, only that sheet is processed.
    view_index  : int or None
        1-based.  If given, only that view inside each selected sheet
        is processed.  View 1 is always the background (title-block) view.

    Returns
    -------
    List of dicts, one per table found:
        {
            "sheet_index" : int,
            "sheet_name"  : str,
            "view_index"  : int,
            "view_name"   : str,
            "table_index" : int,   # 1-based within the view
            "meta"        : dict,  # name, rows, columns, x_mm, y_mm, angle
            "data"        : list[list[str]],  # 2-D grid, 0-based
        }
    """
    caa         = catia()
    application = caa.application
    active_doc  = application.active_document
    drawing_doc = DrawingDocument(active_doc.com_object)
    sheets      = drawing_doc.sheets

    results: list[dict] = []

    sheet_range = (
        range(sheet_index, sheet_index + 1)
        if sheet_index is not None
        else range(1, sheets.count + 1)
    )

    for si in sheet_range:
        sheet      = sheets.item(si)
        sheet_name = sheet.name
        views      = sheet.views

        view_range = (
            range(view_index, view_index + 1)
            if view_index is not None
            else range(1, views.count + 1)
        )

        for vi in view_range:
            view      = views.item(vi)
            view_name = view.name

            # Must activate the view before accessing its contents
            view.activate()

            tables = view.tables

            if tables.count == 0:
                continue

            for ti in range(1, tables.count + 1):
                table = tables.item(ti)

                results.append({
                    "sheet_index": si,
                    "sheet_name":  sheet_name,
                    "view_index":  vi,
                    "view_name":   view_name,
                    "table_index": ti,
                    "meta":        table_metadata(table),
                    "data":        table_to_list(table),
                })

    return results


# ─────────────────────────────────────────────────────────────────────────────
# Display helper
# ─────────────────────────────────────────────────────────────────────────────

def print_table(grid: list[list[str]], title: str = "") -> None:
    """Pretty-print a 2-D grid to the console."""
    if title:
        print(f"\n{'─' * 60}")
        print(f"  {title}")
        print(f"{'─' * 60}")

    if not grid:
        print("  (empty table)")
        return

    # Calculate column widths
    n_cols   = max(len(row) for row in grid)
    col_w    = [0] * n_cols
    for row in grid:
        for c, cell in enumerate(row):
            col_w[c] = max(col_w[c], len(cell))

    sep = "+" + "+".join("-" * (w + 2) for w in col_w) + "+"
    print(sep)
    for r, row in enumerate(grid):
        cells = " | ".join(
            (row[c] if c < len(row) else "").ljust(col_w[c])
            for c in range(n_cols)
        )
        print(f"| {cells} |")
        if r == 0:          # header separator after first row
            print(sep)
    print(sep)


# ─────────────────────────────────────────────────────────────────────────────
# Export helpers
# ─────────────────────────────────────────────────────────────────────────────

def save_tables_to_csv(
    tables:     list[dict],
    output_dir: str = ".",
    delimiter:  str = ";",
) -> list[str]:
    """
    Save each extracted table as a separate CSV file.

    File naming:  sheet{si}_view{vi}_table{ti}_{table_name}.csv

    Returns a list of written file paths.
    """
    os.makedirs(output_dir, exist_ok=True)
    written: list[str] = []

    for entry in tables:
        safe_name = entry["meta"]["name"].replace(" ", "_").replace("/", "-")
        filename  = (
            f"sheet{entry['sheet_index']}_"
            f"view{entry['view_index']}_"
            f"table{entry['table_index']}_"
            f"{safe_name}.csv"
        )
        filepath = os.path.join(output_dir, filename)

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, delimiter=delimiter)
            writer.writerows(entry["data"])

        written.append(filepath)
        print(f"  Saved → {filepath}")

    return written


def save_tables_to_excel(
    tables:    list[dict],
    filepath:  str = "catia_tables.xlsx",
) -> str:
    """
    Save all extracted tables into one Excel workbook.
    Each table gets its own worksheet.

    Requires:  pip install openpyxl
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        raise ImportError("Run:  pip install openpyxl")

    wb = openpyxl.Workbook()
    wb.remove(wb.active)                     # remove the default blank sheet

    for entry in tables:
        # Sheet tab label (max 31 chars, no special chars)
        tab = (
            f"S{entry['sheet_index']}"
            f"V{entry['view_index']}"
            f"T{entry['table_index']}"
        )
        ws = wb.create_sheet(title=tab)

        # Metadata header rows
        ws.append([f"Sheet: {entry['sheet_name']}   View: {entry['view_name']}"])
        ws.append([
            f"Table: {entry['meta']['name']}",
            f"{entry['meta']['rows']} rows × {entry['meta']['columns']} cols",
            f"Position: ({entry['meta']['x_mm']:.1f}, {entry['meta']['y_mm']:.1f}) mm",
        ])
        ws.append([])                        # blank spacer

        # Table data
        header_fill = PatternFill("solid", fgColor="D9E1F2")
        for r_idx, row in enumerate(entry["data"]):
            ws.append(row)
            if r_idx == 0:                   # style header row
                for cell in ws[ws.max_row]:
                    cell.font      = Font(bold=True)
                    cell.fill      = header_fill
                    cell.alignment = Alignment(horizontal="center")

    wb.save(filepath)
    print(f"\nExcel workbook saved → {filepath}")
    return filepath


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":

    print("Connecting to CATIA V5 …")
    tables = extract_all_tables()       # all sheets, all views

    if not tables:
        print("No tables found in the active drawing.")
    else:
        print(f"\nFound {len(tables)} table(s):\n")

        for entry in tables:
            title = (
                f"Sheet [{entry['sheet_index']}] '{entry['sheet_name']}'  |  "
                f"View [{entry['view_index']}] '{entry['view_name']}'  |  "
                f"Table [{entry['table_index']}] '{entry['meta']['name']}'"
            )
            print_table(entry["data"], title=title)

        # ── Optional exports ──────────────────────────────────────────────
        # Uncomment the lines you need:

        # 1) CSV (one file per table)
        save_tables_to_csv(tables, output_dir=r"D:\CATIA\PyXCATIA\20260622\catia_export\csv")

        # 2) Excel (one sheet per table)
        # save_tables_to_excel(tables, filepath=r"D:\CATIA\PyXCATIA\20260622\catia_export\tables.xlsx")

        # 3) Work with the raw data directly
        first = tables[0]["data"]
        print(f"\nFirst table, first row: {first[0]}")
        print(f"Cell (row=1, col=2):    {first[0][1] if len(first[0]) > 1 else 'n/a'}")