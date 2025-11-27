"""
Design Time: Metadata Generator for CSV tables.
Creates rich metadata including summaries, insights, sample rows, and sample questions.
"""
import json
import pandas as pd
from pathlib import Path
from typing import Dict, Any, List
from dataclasses import dataclass, asdict
from config import DATA_DIR, METADATA_DIR, TABLES


@dataclass
class ColumnInfo:
    name: str
    dtype: str
    non_null_count: int
    unique_count: int
    sample_values: List[Any]
    is_key: bool = False


@dataclass
class TableMetadata:
    table_name: str
    description: str
    row_count: int
    column_count: int
    columns: List[ColumnInfo]
    primary_key: List[str]
    foreign_keys: Dict[str, str]
    sample_rows: List[Dict]
    insights: List[str]
    sample_questions: List[str]
    relationships: List[str]


# Table relationship definitions
TABLE_RELATIONSHIPS = {
    "account_dim": {
        "description": "Dimension table for healthcare accounts (hospitals, clinics)",
        "primary_key": ["account_id"],
        "foreign_keys": {"territory_id": "territory_dim.territory_id"},
        "related_facts": ["fact_payor_mix", "fact_ln_metrics", "fact_rep_activity"]
    },
    "date_dim": {
        "description": "Calendar dimension table for time-based analysis",
        "primary_key": ["date_id"],
        "foreign_keys": {},
        "related_facts": ["fact_rx", "fact_payor_mix", "fact_rep_activity"]
    },
    "hcp_dim": {
        "description": "Dimension table for Healthcare Professionals (doctors/HCPs)",
        "primary_key": ["hcp_id"],
        "foreign_keys": {"territory_id": "territory_dim.territory_id"},
        "related_facts": ["fact_rx", "fact_ln_metrics", "fact_rep_activity"]
    },
    "rep_dim": {
        "description": "Dimension table for Sales Representatives",
        "primary_key": ["rep_id"],
        "foreign_keys": {},
        "related_facts": ["fact_rep_activity"]
    },
    "territory_dim": {
        "description": "Geographic territory hierarchy dimension",
        "primary_key": ["territory_id"],
        "foreign_keys": {"parent_territory_id": "territory_dim.territory_id"},
        "related_facts": []
    },
    "fact_rx": {
        "description": "Prescription (Rx) fact table - TRx (total) and NRx (new) prescriptions by HCP",
        "primary_key": ["hcp_id", "date_id", "brand_code"],
        "foreign_keys": {
            "hcp_id": "hcp_dim.hcp_id",
            "date_id": "date_dim.date_id"
        },
        "related_facts": []
    },
    "fact_payor_mix": {
        "description": "Payor mix percentages by account - Commercial, Medicare, Medicaid, Other",
        "primary_key": ["account_id", "date_id", "payor_type"],
        "foreign_keys": {
            "account_id": "account_dim.account_id",
            "date_id": "date_dim.date_id"
        },
        "related_facts": []
    },
    "fact_ln_metrics": {
        "description": "Patient count and market share metrics by entity (HCP or Account) per quarter",
        "primary_key": ["entity_type", "entity_id", "quarter_id"],
        "foreign_keys": {},
        "related_facts": []
    },
    "fact_rep_activity": {
        "description": "Sales rep activities - calls, meetings with HCPs at accounts",
        "primary_key": ["activity_id"],
        "foreign_keys": {
            "rep_id": "rep_dim.rep_id",
            "hcp_id": "hcp_dim.hcp_id",
            "account_id": "account_dim.account_id",
            "date_id": "date_dim.date_id"
        },
        "related_facts": []
    }
}


def analyze_column(df: pd.DataFrame, col: str) -> ColumnInfo:
    """Analyze a single column and extract metadata."""
    dtype = str(df[col].dtype)
    non_null = df[col].notna().sum()
    unique = df[col].nunique()
    
    # Get sample values (up to 5 unique)
    samples = df[col].dropna().unique()[:5].tolist()
    
    # Check if it looks like a key
    is_key = col.endswith('_id') or col == 'id'
    
    return ColumnInfo(
        name=col,
        dtype=dtype,
        non_null_count=int(non_null),
        unique_count=int(unique),
        sample_values=samples,
        is_key=is_key
    )


def generate_insights(df: pd.DataFrame, table_name: str) -> List[str]:
    """Generate analytical insights about the table."""
    insights = []
    
    if table_name == "account_dim":
        type_dist = df['account_type'].value_counts().to_dict()
        insights.append(f"Account type distribution: {type_dist}")
        territory_counts = df['territory_id'].value_counts().to_dict()
        insights.append(f"Accounts per territory: {territory_counts}")
        
    elif table_name == "hcp_dim":
        specialty_dist = df['specialty'].value_counts().to_dict()
        insights.append(f"Specialty distribution: {specialty_dist}")
        tier_dist = df['tier'].value_counts().to_dict()
        insights.append(f"Tier distribution: {tier_dist}")
        insights.append(f"Total HCPs across {df['territory_id'].nunique()} territories")
        # Add name format note
        sample_names = df['full_name'].head(3).tolist()
        insights.append(f"Name format includes 'Dr ' prefix, e.g.: {sample_names}")
        
    elif table_name == "rep_dim":
        insights.append(f"Total of {len(df)} sales reps")
        regions = df['region'].unique().tolist()
        insights.append(f"Covering regions: {regions}")
        
    elif table_name == "fact_rx":
        insights.append(f"Total prescriptions tracked: {df['trx_cnt'].sum():,}")
        insights.append(f"New prescriptions (NRx): {df['nrx_cnt'].sum():,}")
        brands = df['brand_code'].unique().tolist()
        insights.append(f"Brand(s): {brands}")
        date_range = f"{df['date_id'].min()} to {df['date_id'].max()}"
        insights.append(f"Date range: {date_range}")
        
    elif table_name == "fact_payor_mix":
        payor_types = df['payor_type'].unique().tolist()
        insights.append(f"Payor types tracked: {payor_types}")
        avg_by_payor = df.groupby('payor_type')['pct_of_volume'].mean().to_dict()
        insights.append(f"Average volume % by payor: {avg_by_payor}")
        
    elif table_name == "fact_ln_metrics":
        entity_types = df['entity_type'].value_counts().to_dict()
        insights.append(f"Entity types: H=HCP, A=Account - Counts: {entity_types}")
        quarters = sorted(df['quarter_id'].unique().tolist())
        insights.append(f"Quarters covered: {quarters}")
        insights.append(f"Avg patient count: {df['ln_patient_cnt'].mean():.1f}")
        insights.append(f"Market share range: {df['est_market_share'].min():.1f}% - {df['est_market_share'].max():.1f}%")
        
    elif table_name == "fact_rep_activity":
        activity_types = df['activity_type'].value_counts().to_dict()
        insights.append(f"Activity types: {activity_types}")
        status_dist = df['status'].value_counts().to_dict()
        insights.append(f"Status distribution: {status_dist}")
        insights.append(f"Average activity duration: {df['duration_min'].mean():.1f} minutes")
        
    elif table_name == "date_dim":
        years = df['year'].unique().tolist()
        insights.append(f"Years covered: {years}")
        quarters = df['quarter'].unique().tolist()
        insights.append(f"Quarters: {quarters}")
        
    elif table_name == "territory_dim":
        geo_types = df['geo_type'].unique().tolist()
        insights.append(f"Geographic types: {geo_types}")
        
    return insights


def generate_sample_questions(table_name: str) -> List[str]:
    """Generate sample natural language questions for each table."""
    questions = {
        "account_dim": [
            "What are all the hospitals in San Francisco?",
            "How many accounts are in each territory?",
            "List all clinics with their addresses",
            "Which territory has the most hospitals?"
        ],
        "date_dim": [
            "What dates are in Q4 2024?",
            "How many weekdays are in September 2025?",
            "List all Mondays in January 2025"
        ],
        "hcp_dim": [
            "Who are the Tier A doctors in Territory 1?",
            "List all Rheumatology specialists",
            "How many doctors are in each specialty?",
            "Which HCPs are Tier A in Nephrology?"
        ],
        "rep_dim": [
            "Who are the sales reps covering Territory 2?",
            "List all sales representatives and their regions"
        ],
        "territory_dim": [
            "What are the different territory types?",
            "Which territories are State Clusters?"
        ],
        "fact_rx": [
            "What are the total prescriptions for Dr Blake Garcia?",
            "Which HCP has the highest TRx in 2025?",
            "Show monthly prescription trends for Territory 1",
            "Compare NRx vs TRx ratio by month",
            "Who are the top 5 prescribers in Q4 2024?"
        ],
        "fact_payor_mix": [
            "What is the Medicare percentage for Mountain Hospital?",
            "Which accounts have the highest Commercial payer mix?",
            "How has the payor mix changed for account 1000 over time?",
            "Compare Medicaid percentage across all accounts"
        ],
        "fact_ln_metrics": [
            "Which HCPs have the highest market share?",
            "What is the average patient count per account in 2025Q1?",
            "Compare market share trends between Q4 2024 and Q1 2025",
            "List top 10 entities by patient count",
            "Which accounts have market share above 25%?"
        ],
        "fact_rep_activity": [
            "How many calls did Rep 1 complete in October 2024?",
            "What is the completion rate for lunch meetings?",
            "Which HCPs had the most activities in 2024?",
            "Average meeting duration by activity type",
            "Which reps have the highest cancellation rate?"
        ]
    }
    return questions.get(table_name, [])


def generate_cross_table_questions() -> List[str]:
    """Generate questions that require joining multiple tables."""
    return [
        "What is the total prescription volume by specialty?",
        "Which territory has the highest average market share?",
        "Compare rep activity frequency vs prescription volume for each HCP",
        "What is the relationship between payor mix and patient counts?",
        "Which Tier A doctors have declining prescription trends?",
        "What accounts have high Medicare mix but low market share?",
        "Which reps are meeting with the highest-prescribing doctors?",
        "How does activity count correlate with prescription growth by territory?",
        "List HCPs with high patient count but low rep engagement",
        "Compare prescription trends for HCPs visited frequently vs rarely"
    ]


def generate_table_metadata(table_name: str) -> TableMetadata:
    """Generate complete metadata for a table."""
    csv_path = DATA_DIR / f"{table_name}.csv"
    df = pd.read_csv(csv_path)
    
    # Get relationship info
    rel_info = TABLE_RELATIONSHIPS[table_name]
    
    # Analyze columns
    columns = [analyze_column(df, col) for col in df.columns]
    
    # Get sample rows
    sample_rows = df.head(5).to_dict(orient='records')
    
    # Generate insights
    insights = generate_insights(df, table_name)
    
    # Get sample questions
    sample_questions = generate_sample_questions(table_name)
    
    # Build relationships description
    relationships = []
    for fk_col, ref in rel_info["foreign_keys"].items():
        relationships.append(f"{fk_col} -> {ref}")
    if "related_facts" in rel_info:
        for fact in rel_info["related_facts"]:
            relationships.append(f"Referenced by: {fact}")
    
    return TableMetadata(
        table_name=table_name,
        description=rel_info["description"],
        row_count=len(df),
        column_count=len(df.columns),
        columns=[asdict(c) for c in columns],
        primary_key=rel_info["primary_key"],
        foreign_keys=rel_info["foreign_keys"],
        sample_rows=sample_rows,
        insights=insights,
        sample_questions=sample_questions,
        relationships=relationships
    )


def generate_all_metadata() -> Dict[str, Any]:
    """Generate metadata for all tables and save to JSON."""
    METADATA_DIR.mkdir(exist_ok=True)
    
    all_metadata = {
        "schema_name": "pharma_sales",
        "description": "Pharmaceutical/Biotech Sales Data Warehouse - Star Schema",
        "tables": {},
        "cross_table_questions": generate_cross_table_questions(),
        "dimension_tables": ["account_dim", "date_dim", "hcp_dim", "rep_dim", "territory_dim"],
        "fact_tables": ["fact_rx", "fact_payor_mix", "fact_ln_metrics", "fact_rep_activity"]
    }
    
    for table_name in TABLES:
        print(f"Generating metadata for {table_name}...")
        metadata = generate_table_metadata(table_name)
        all_metadata["tables"][table_name] = asdict(metadata)
        
        # Also save individual table metadata
        with open(METADATA_DIR / f"{table_name}_metadata.json", 'w') as f:
            json.dump(asdict(metadata), f, indent=2, default=str)
    
    # Save combined metadata
    with open(METADATA_DIR / "schema_metadata.json", 'w') as f:
        json.dump(all_metadata, f, indent=2, default=str)
    
    print(f"\nMetadata saved to {METADATA_DIR}/")
    return all_metadata


if __name__ == "__main__":
    metadata = generate_all_metadata()
    print("\n=== Schema Summary ===")
    print(f"Total tables: {len(metadata['tables'])}")
    print(f"Dimension tables: {metadata['dimension_tables']}")
    print(f"Fact tables: {metadata['fact_tables']}")

