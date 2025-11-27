"""
Database setup and management for the RAG pipeline.
Loads CSV data into SQLite for efficient querying.
"""
import sqlite3
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional
from config import DATA_DIR, DB_PATH, TABLES


class Database:
    """SQLite database wrapper for pharma sales data."""
    
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.conn = None
    
    def connect(self):
        """Establish database connection."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        return self.conn
    
    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
    
    def __enter__(self):
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    def execute(self, query: str, params: tuple = ()) -> List[Dict]:
        """Execute a query and return results as list of dicts."""
        if not self.conn:
            self.connect()
        
        cursor = self.conn.execute(query, params)
        columns = [description[0] for description in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
        
        return [dict(zip(columns, row)) for row in rows]
    
    def execute_raw(self, query: str, params: tuple = ()) -> tuple:
        """Execute query and return raw cursor results with column names."""
        if not self.conn:
            self.connect()
        
        cursor = self.conn.execute(query, params)
        columns = [description[0] for description in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
        
        return columns, rows
    
    def get_table_schema(self, table_name: str) -> List[Dict]:
        """Get schema info for a table."""
        query = f"PRAGMA table_info({table_name})"
        return self.execute(query)
    
    def get_all_table_names(self) -> List[str]:
        """Get all table names in the database."""
        query = "SELECT name FROM sqlite_master WHERE type='table'"
        results = self.execute(query)
        return [r['name'] for r in results]
    
    def get_table_sample(self, table_name: str, limit: int = 5) -> List[Dict]:
        """Get sample rows from a table."""
        query = f"SELECT * FROM {table_name} LIMIT ?"
        return self.execute(query, (limit,))
    
    def get_row_count(self, table_name: str) -> int:
        """Get row count for a table."""
        query = f"SELECT COUNT(*) as cnt FROM {table_name}"
        result = self.execute(query)
        return result[0]['cnt'] if result else 0


def load_csv_to_sqlite(force_reload: bool = False):
    """Load all CSV files into SQLite database."""
    if DB_PATH.exists() and not force_reload:
        print(f"Database already exists at {DB_PATH}")
        print("Use force_reload=True to recreate")
        return
    
    print(f"Creating database at {DB_PATH}")
    
    conn = sqlite3.connect(DB_PATH)
    
    for table_name in TABLES:
        csv_path = DATA_DIR / f"{table_name}.csv"
        if not csv_path.exists():
            print(f"Warning: {csv_path} not found, skipping")
            continue
        
        print(f"Loading {table_name}...")
        df = pd.read_csv(csv_path)
        
        # Clean column names (remove spaces, lowercase)
        df.columns = [col.strip().lower().replace(' ', '_') for col in df.columns]
        
        # Write to SQLite
        df.to_sql(table_name, conn, if_exists='replace', index=False)
        print(f"  -> {len(df)} rows loaded")
    
    # Create indexes for better query performance
    print("\nCreating indexes...")
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_account_territory ON account_dim(territory_id)",
        "CREATE INDEX IF NOT EXISTS idx_hcp_territory ON hcp_dim(territory_id)",
        "CREATE INDEX IF NOT EXISTS idx_hcp_specialty ON hcp_dim(specialty)",
        "CREATE INDEX IF NOT EXISTS idx_hcp_tier ON hcp_dim(tier)",
        "CREATE INDEX IF NOT EXISTS idx_rx_hcp ON fact_rx(hcp_id)",
        "CREATE INDEX IF NOT EXISTS idx_rx_date ON fact_rx(date_id)",
        "CREATE INDEX IF NOT EXISTS idx_rx_brand ON fact_rx(brand_code)",
        "CREATE INDEX IF NOT EXISTS idx_payor_account ON fact_payor_mix(account_id)",
        "CREATE INDEX IF NOT EXISTS idx_payor_date ON fact_payor_mix(date_id)",
        "CREATE INDEX IF NOT EXISTS idx_ln_entity ON fact_ln_metrics(entity_type, entity_id)",
        "CREATE INDEX IF NOT EXISTS idx_ln_quarter ON fact_ln_metrics(quarter_id)",
        "CREATE INDEX IF NOT EXISTS idx_activity_rep ON fact_rep_activity(rep_id)",
        "CREATE INDEX IF NOT EXISTS idx_activity_hcp ON fact_rep_activity(hcp_id)",
        "CREATE INDEX IF NOT EXISTS idx_activity_account ON fact_rep_activity(account_id)",
        "CREATE INDEX IF NOT EXISTS idx_activity_date ON fact_rep_activity(date_id)",
    ]
    
    for idx_sql in indexes:
        try:
            conn.execute(idx_sql)
        except Exception as e:
            print(f"  Warning: {e}")
    
    conn.commit()
    conn.close()
    
    print(f"\nDatabase created successfully at {DB_PATH}")


def get_schema_ddl() -> str:
    """Get CREATE TABLE statements for all tables."""
    ddl_statements = []
    
    with Database() as db:
        for table_name in db.get_all_table_names():
            schema = db.get_table_schema(table_name)
            columns = []
            for col in schema:
                col_def = f"  {col['name']} {col['type']}"
                if col['notnull']:
                    col_def += " NOT NULL"
                if col['pk']:
                    col_def += " PRIMARY KEY"
                columns.append(col_def)
            
            ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(columns) + "\n);"
            ddl_statements.append(ddl)
    
    return "\n\n".join(ddl_statements)


if __name__ == "__main__":
    import sys
    
    force = "--force" in sys.argv
    load_csv_to_sqlite(force_reload=force)
    
    # Print schema
    print("\n=== Database Schema ===\n")
    print(get_schema_ddl())
    
    # Print sample data
    print("\n=== Sample Data ===")
    with Database() as db:
        for table in TABLES[:3]:  # Just first 3 for brevity
            print(f"\n{table}:")
            samples = db.get_table_sample(table, 2)
            for row in samples:
                print(f"  {row}")

