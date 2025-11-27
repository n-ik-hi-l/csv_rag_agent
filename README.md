# Pharma Sales RAG Pipeline

A RAG pipeline for querying pharmaceutical sales data using natural language.

---

## 📋 How It Works

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           DESIGN TIME (Setup)                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌──────────────┐      ┌──────────────┐      ┌──────────────────────┐     │
│   │  CSV Files   │ ──── │  setup.py    │ ──── │  SQLite Database     │     │
│   │  (data/)     │      │              │      │  (pharma_data.db)    │     │
│   └──────────────┘      │              │      └──────────────────────┘     │
│                         │              │                                    │
│                         │              │      ┌──────────────────────┐     │
│                         │              │ ──── │  Metadata (JSON)     │     │
│                         └──────────────┘      │  - Table summaries   │     │
│                                               │  - Insights          │     │
│                                               │  - Relationships     │     │
│                                               └──────────────────────┘     │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                           RUNTIME (Query)                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌──────────────┐      ┌──────────────┐      ┌──────────────────────┐     │
│   │  User Query  │ ──── │  Query Agent │ ──── │  Query Planning      │     │
│   │  (Natural    │      │  (LLM)       │      │  - Analyze question  │     │
│   │   Language)  │      │              │      │  - Identify tables   │     │
│   └──────────────┘      └──────────────┘      │  - Create SQL steps  │     │
│                                               └──────────┬───────────┘     │
│                                                          │                  │
│                                                          ▼                  │
│   ┌──────────────┐      ┌──────────────┐      ┌──────────────────────┐     │
│   │  Natural     │ ◀─── │  LLM         │ ◀─── │  Execute SQL         │     │
│   │  Language    │      │  Summarizer  │      │  - Step 1: Query A   │     │
│   │  Answer      │      │              │      │  - Step 2: Query B   │     │
│   └──────────────┘      └──────────────┘      │  - Step N: Final     │     │
│                                               └──────────────────────┘     │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Steps to Run

### Step 1: Create `.env` file and add OpenAI API Key
```bash
echo "OPENAI_API_KEY=sk-your-api-key-here" > .env
echo "MODEL_NAME=gpt-4o-mini" >> .env
```

### Step 2: Place CSV files inside `data/` folder
```
data/
├── account_dim.csv
├── date_dim.csv
├── fact_ln_metrics.csv
├── fact_payor_mix.csv
├── fact_rep_activity.csv
├── fact_rx.csv
├── hcp_dim.csv
├── rep_dim.csv
└── territory_dim.csv
```

### Step 3: Create virtual environment and install dependencies
```bash
python3 -m venv venv
source venv/bin/activate
pip install pandas openai sqlalchemy python-dotenv pydantic rich
```

### Step 4: Run setup script (creates database + metadata)
```bash
python src/setup.py
```

### Step 5: Run the server
```bash
python src/server.py
```

### Step 6: Start querying!
```
Query> How many HCPs are in each specialty?
Query> Who are the top prescribers?
Query> Tell me schedule of Dr Cameron Garcia
```
