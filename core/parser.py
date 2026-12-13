"""
Robust QuickBooks Online (QBO) 'Transaction Detail by Tax Code' Report Parser.
Supports CSV and XLSX exports. Handles title headers, section headings (tax codes),
subtotals, footers, and preserves tax code inheritance down to transaction child rows.
"""

import csv
import io
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd


class QBOParserError(Exception):
    """Custom exception for parsing failures."""
    pass


def sanitize_cell_value(val: Any) -> Any:
    """Neutralises potential CSV formula injection (=, +, -, @)."""
    if isinstance(val, str):
        val = val.strip()
        # If it looks like a formula and is not a plain negative number
        if val and val[0] in ("=", "@"):
            return "'" + val
        if val and val[0] in ("+", "-"):
            # Check if it's purely a number e.g. -2500 or -16.18
            try:
                float(val.replace(",", ""))
                return val
            except ValueError:
                return "'" + val
    return val


class QBOReportParser:
    def __init__(self, drop_amounts: bool = False):
        self.drop_amounts = drop_amounts

    def parse_file(self, file_content: bytes, filename: str, client_id: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parses raw bytes from an uploaded CSV or XLSX file.
        Returns:
            transactions: list of parsed transaction dicts
            metadata: summary statistics of the parsed file
        """
        lower_name = filename.lower()
        if lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
            return self._parse_excel(file_content, client_id, filename)
        else:
            return self._parse_csv(file_content, client_id, filename)

    def _parse_csv(self, file_content: bytes, client_id: str, filename: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        # Attempt UTF-8 with BOM fallback / latin-1
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = file_content.decode(enc)
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            raise QBOParserError("Unable to decode CSV file with standard encodings.")

        reader = csv.reader(io.StringIO(text))
        rows = [list(row) for row in reader]
        return self._process_raw_grid(rows, client_id, filename)

    def _parse_excel(self, file_content: bytes, client_id: str, filename: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        try:
            # Read all sheets, take first sheet as grid
            excel_file = io.BytesIO(file_content)
            df = pd.read_excel(excel_file, header=None, dtype=str)
            df = df.fillna("")
            rows = df.values.tolist()
            return self._process_raw_grid(rows, client_id, filename)
        except Exception as e:
            raise QBOParserError(f"Error reading Excel file: {str(e)}")

    def _detect_header_row(self, rows: List[List[str]]) -> Tuple[int, Dict[str, int]]:
        """
        Finds the row containing column headers like 'Transaction date', 'Description', 'Account Name'.
        """
        for row_idx, row in enumerate(rows[:30]):  # Search first 30 rows
            row_lower = [str(c).strip().lower() for c in row]
            
            # Key markers of QBO Transaction Detail header
            has_date = any("date" in c for c in row_lower)
            has_desc = any("description" in c or "memo" in c for c in row_lower)
            has_account = any("account" in c for c in row_lower)

            if has_date and (has_desc or has_account):
                mapping: Dict[str, int] = {}
                for col_idx, col_name in enumerate(row_lower):
                    if not col_name:
                        continue
                    if "date" in col_name and "value" not in col_name and "date" not in mapping:
                        mapping["date"] = col_idx
                    elif "type" in col_name and "type" not in mapping:
                        mapping["type"] = col_idx
                    elif col_name in ("no.", "no", "num", "number") and "no" not in mapping:
                        mapping["no"] = col_idx
                    elif ("name" in col_name or "payee" in col_name) and "account" not in col_name and "name" not in mapping:
                        mapping["name"] = col_idx
                    elif ("description" in col_name or "memo" in col_name) and "description" not in mapping:
                        mapping["description"] = col_idx
                    elif "account" in col_name and "account" not in mapping:
                        mapping["account"] = col_idx
                    elif "tax amount" in col_name and "tax_amount" not in mapping:
                        mapping["tax_amount"] = col_idx
                    elif "taxable" in col_name and "taxable_amount" not in mapping:
                        mapping["taxable_amount"] = col_idx
                    elif ("gross" in col_name or "total" in col_name or "amount" in col_name) and "balance" not in col_name and "amount" not in mapping:
                        mapping["amount"] = col_idx
                    elif ("tax code" in col_name or "gst code" in col_name) and "tax_code" not in mapping:
                        mapping["tax_code"] = col_idx

                return row_idx, mapping

        raise QBOParserError(
            "Could not identify the QuickBooks report header row. "
            "Please ensure the file has columns for Date, Description/Memo, and Account Name."
        )

    def _process_raw_grid(self, rows: List[List[str]], client_id: str, filename: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        header_idx, col_map = self._detect_header_row(rows)

        transactions: List[Dict[str, Any]] = []
        current_tax_code: Optional[str] = None
        tax_codes_seen: set = set()
        
        date_col = col_map.get("date", 1)
        desc_col = col_map.get("description", 5)
        account_col = col_map.get("account", 6)
        name_col = col_map.get("name", 4)
        type_col = col_map.get("type", 2)
        amount_col = col_map.get("amount", 9)
        explicit_tax_col = col_map.get("tax_code", None)

        date_pattern = re.compile(r"^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$")

        for row_idx in range(header_idx + 1, len(rows)):
            row = [str(cell).strip() for cell in rows[row_idx]]
            
            # Skip empty rows
            if not any(row):
                continue

            # First cell content (often Column 0 in QBO)
            first_cell = row[0] if len(row) > 0 else ""
            
            # Check for Total / Subtotal row
            row_text_joined = " ".join(row).lower()
            if "total for" in row_text_joined or row_text_joined.startswith("total"):
                continue

            # Check for report footer / basis row (e.g. "Accrual Basis Wednesday, ...")
            if "accrual basis" in row_text_joined or "cash basis" in row_text_joined:
                continue

            # Check if this row is a Tax Code section header
            # In QBO: Tax code is in column 0 or leftmost column, while date/account/amount columns are empty
            has_date_val = len(row) > date_col and bool(date_pattern.match(row[date_col]))
            
            if not has_date_val and first_cell and not first_cell.lower().startswith("total"):
                # Candidate for Tax Code section header
                # Ensure it's not a misplaced subtotal or page footer
                if len(first_cell) < 60 and not any(w in first_cell.lower() for w in ("report", "pty ltd", "basis", "page")):
                    current_tax_code = first_cell
                    tax_codes_seen.add(current_tax_code)
                    continue

            # If it has a date, it is a transaction row
            if has_date_val:
                raw_date = row[date_col] if len(row) > date_col else ""
                raw_type = row[type_col] if type_col is not None and len(row) > type_col else ""
                raw_name = row[name_col] if name_col is not None and len(row) > name_col else ""
                raw_desc = row[desc_col] if desc_col is not None and len(row) > desc_col else ""
                raw_account = row[account_col] if account_col is not None and len(row) > account_col else ""
                
                # Determine tax code: explicit column or inherited section header
                tax_code = None
                if explicit_tax_col is not None and len(row) > explicit_tax_col and row[explicit_tax_col]:
                    tax_code = row[explicit_tax_col]
                elif current_tax_code:
                    tax_code = current_tax_code
                else:
                    tax_code = "Unassigned"

                # Parse amount
                raw_amount = None
                if not self.drop_amounts and amount_col is not None and len(row) > amount_col:
                    amt_str = row[amount_col].replace("$", "").replace(",", "")
                    try:
                        raw_amount = float(amt_str)
                    except ValueError:
                        raw_amount = None

                # Clean and combine bank text for search
                # Bank transaction descriptions in QBO usually combine Name/Payee + Description/Memo
                combined_desc = f"{raw_name} {raw_desc}".strip() if raw_name else raw_desc

                # Ignore transactions with no description and no account (usually corrupted subtotal line)
                if not combined_desc and not raw_account:
                    continue

                transactions.append({
                    "client_id": client_id,
                    "source_file": filename,
                    "date": sanitize_cell_value(raw_date),
                    "trans_type": sanitize_cell_value(raw_type),
                    "payee": sanitize_cell_value(raw_name),
                    "description": sanitize_cell_value(raw_desc),
                    "combined_text": sanitize_cell_value(combined_desc),
                    "category": sanitize_cell_value(raw_account),
                    "tax_code": sanitize_cell_value(tax_code),
                    "amount": raw_amount if not self.drop_amounts else None,
                    "status": "Reviewed/final",  # Imported completed files are reviewed
                })

        metadata = {
            "client_id": client_id,
            "filename": filename,
            "total_transactions": len(transactions),
            "tax_codes_found": sorted(list(tax_codes_seen)),
            "accounts_found_count": len(set(t["category"] for t in transactions if t["category"])),
        }

        return transactions, metadata
