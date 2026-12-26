"""Source-channel adapters mapping Excel and Manual inputs to canonical ingestion batches."""

from .excel_adapter import adapt_excel_sheets, parse_xlsx_to_sheets
from .manual_adapter import adapt_manual_records

__all__ = ["adapt_excel_sheets", "adapt_manual_records", "parse_xlsx_to_sheets"]

