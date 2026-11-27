import sys
import argparse
from pathlib import Path

from core.db import get_connection
from exporter.context import build_context
from exporter.pdf_doc import export_pdf
from exporter.xlsx_doc import export_xlsx

def main():
    parser = argparse.ArgumentParser(description="Export Safety Cash documents (PDF / XLSX)")
    parser.add_argument("month_id", type=int, help="ID of the month record to export")
    parser.add_argument("--fmt", choices=["pdf", "xlsx"], default="pdf", help="Output format (pdf or xlsx)")
    parser.add_argument("--out", type=str, required=True, help="Output file path")
    parser.add_argument("--parts", type=str, default="cover,gapji,eulji,photos,evidence", help="Comma-separated parts to include")
    parser.add_argument("--db", type=str, default=None, help="Optional database path")

    args = parser.parse_args()

    conn = get_connection(args.db)
    try:
        ctx = build_context(conn, args.month_id)
        parts = [p.strip() for p in args.parts.split(",") if p.strip()]

        if args.fmt == "pdf":
            out_path = export_pdf(ctx, args.out, parts)
        else:
            out_path = export_xlsx(ctx, args.out, parts)

        print(f"Exported {args.fmt.upper()} to: {out_path}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
