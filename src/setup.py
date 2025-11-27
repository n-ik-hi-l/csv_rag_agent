#!/usr/bin/env python3
"""
Setup Script - Creates database from CSV files and generates metadata.
Run this once before using the RAG server.

Usage:
    python src/setup.py           # Normal setup
    python src/setup.py --force   # Force recreate everything
"""
import sys
import argparse
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich import box

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from config import DATA_DIR, DB_PATH, METADATA_DIR, TABLES

console = Console()


def setup_database(force: bool = False):
    """Load CSV files into SQLite database."""
    from database import load_csv_to_sqlite
    
    if DB_PATH.exists() and not force:
        console.print(f"[yellow]Database already exists at {DB_PATH}[/yellow]")
        console.print("[dim]Use --force to recreate[/dim]")
        return False
    
    console.print("\n[bold cyan]📦 Creating Database[/bold cyan]")
    console.print(f"[dim]Source: {DATA_DIR}[/dim]")
    console.print(f"[dim]Target: {DB_PATH}[/dim]\n")
    
    load_csv_to_sqlite(force_reload=force)
    return True


def setup_metadata(force: bool = False):
    """Generate metadata for all tables."""
    from metadata_generator import generate_all_metadata
    
    schema_file = METADATA_DIR / "schema_metadata.json"
    
    if schema_file.exists() and not force:
        console.print(f"\n[yellow]Metadata already exists at {METADATA_DIR}[/yellow]")
        console.print("[dim]Use --force to regenerate[/dim]")
        return False
    
    console.print("\n[bold cyan]📝 Generating Metadata[/bold cyan]")
    console.print(f"[dim]Target: {METADATA_DIR}[/dim]\n")
    
    metadata = generate_all_metadata()
    
    # Show summary
    console.print("\n[bold green]Metadata Summary:[/bold green]")
    for table_name, table_meta in metadata.get("tables", {}).items():
        insights = table_meta.get("insights", [])
        console.print(f"  • [cyan]{table_name}[/cyan]: {table_meta.get('row_count', 0)} rows, {len(insights)} insights")
    
    return True


def verify_setup():
    """Verify the setup is complete."""
    console.print("\n[bold cyan]✅ Verification[/bold cyan]\n")
    
    issues = []
    
    # Check database
    if DB_PATH.exists():
        import sqlite3
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        conn.close()
        console.print(f"  ✓ Database: {len(tables)} tables")
    else:
        issues.append("Database not found")
        console.print("  ✗ Database: [red]Not found[/red]")
    
    # Check metadata
    schema_file = METADATA_DIR / "schema_metadata.json"
    if schema_file.exists():
        import json
        with open(schema_file) as f:
            metadata = json.load(f)
        table_count = len(metadata.get("tables", {}))
        console.print(f"  ✓ Metadata: {table_count} table definitions")
    else:
        issues.append("Metadata not found")
        console.print("  ✗ Metadata: [red]Not found[/red]")
    
    # Check CSV files
    csv_count = len(list(DATA_DIR.glob("*.csv")))
    console.print(f"  ✓ CSV files: {csv_count} files in data/")
    
    return len(issues) == 0


def main():
    parser = argparse.ArgumentParser(
        description="Setup database and metadata for RAG pipeline"
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force recreate database and metadata"
    )
    parser.add_argument(
        "--db-only",
        action="store_true",
        help="Only create database"
    )
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Only generate metadata"
    )
    args = parser.parse_args()
    
    # Banner
    console.print(Panel.fit(
        "[bold blue]🏥 Pharma Sales RAG Pipeline - Setup[/bold blue]\n"
        "Creates SQLite database and generates table metadata",
        box=box.DOUBLE
    ))
    
    # Check data folder
    if not DATA_DIR.exists():
        console.print(f"\n[red]Error: Data folder not found at {DATA_DIR}[/red]")
        sys.exit(1)
    
    csv_files = list(DATA_DIR.glob("*.csv"))
    if not csv_files:
        console.print(f"\n[red]Error: No CSV files found in {DATA_DIR}[/red]")
        sys.exit(1)
    
    console.print(f"\n[green]Found {len(csv_files)} CSV files:[/green]")
    for f in csv_files:
        console.print(f"  • {f.name}")
    
    # Run setup
    try:
        if args.db_only:
            setup_database(args.force)
        elif args.metadata_only:
            setup_metadata(args.force)
        else:
            setup_database(args.force)
            setup_metadata(args.force)
        
        # Verify
        if verify_setup():
            console.print(Panel.fit(
                "[bold green]✅ Setup Complete![/bold green]\n\n"
                "Run the server:\n"
                "  [cyan]python src/server.py[/cyan]\n\n"
                "Or test queries:\n"
                "  [cyan]python src/test_queries.py[/cyan]",
                box=box.ROUNDED
            ))
        else:
            console.print("\n[yellow]Setup completed with warnings. Check above.[/yellow]")
            
    except Exception as e:
        console.print(f"\n[red]Setup failed: {e}[/red]")
        import traceback
        console.print(f"[dim]{traceback.format_exc()}[/dim]")
        sys.exit(1)


if __name__ == "__main__":
    main()

