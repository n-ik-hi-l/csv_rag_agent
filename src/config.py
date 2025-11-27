"""Configuration settings for the RAG pipeline."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Paths
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
METADATA_DIR = PROJECT_ROOT / "metadata"
DB_PATH = PROJECT_ROOT / "pharma_data.db"

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini")

# Table configurations
TABLES = [
    "account_dim",
    "date_dim", 
    "fact_ln_metrics",
    "fact_payor_mix",
    "fact_rx",
    "fact_rep_activity",
    "hcp_dim",
    "rep_dim",
    "territory_dim"
]

