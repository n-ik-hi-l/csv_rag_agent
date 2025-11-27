"""
Runtime: Agent-based Query Planner and Executor.
Plans and executes multi-step SQL queries based on natural language input.
"""
import json
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from openai import OpenAI
from database import Database
from config import OPENAI_API_KEY, MODEL_NAME


class StepType(Enum):
    QUERY = "query"
    FILTER = "filter"
    JOIN = "join"
    AGGREGATE = "aggregate"
    COMPARE = "compare"


@dataclass
class QueryStep:
    """A single step in the query execution plan."""
    step_number: int
    description: str
    sql: str
    depends_on: List[int]  # Step numbers this depends on
    step_type: StepType
    
    def to_dict(self) -> Dict:
        return {
            "step_number": self.step_number,
            "description": self.description,
            "sql": self.sql,
            "depends_on": self.depends_on,
            "step_type": self.step_type.value
        }


@dataclass
class ExecutionResult:
    """Result of executing a query step."""
    step_number: int
    success: bool
    data: List[Dict]
    row_count: int
    error: Optional[str] = None
    columns: List[str] = None


@dataclass
class QueryPlan:
    """Complete execution plan for a natural language query."""
    original_query: str
    reasoning: str
    steps: List[QueryStep]
    final_answer_step: int
    
    def to_dict(self) -> Dict:
        return {
            "original_query": self.original_query,
            "reasoning": self.reasoning,
            "steps": [s.to_dict() for s in self.steps],
            "final_answer_step": self.final_answer_step
        }


class QueryAgent:
    """Agent that plans and executes natural language queries against the database."""
    
    def __init__(self, db: Database = None):
        self.db = db or Database()
        self.client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
        self._schema_context = None
        self._metadata_context = None
    
    def _get_schema_context(self) -> str:
        """Get database schema for context."""
        if self._schema_context:
            return self._schema_context
        
        schema_parts = []
        with self.db:
            for table_name in self.db.get_all_table_names():
                schema = self.db.get_table_schema(table_name)
                cols = [f"{c['name']} ({c['type']})" for c in schema]
                schema_parts.append(f"Table: {table_name}\n  Columns: {', '.join(cols)}")
        
        self._schema_context = "\n\n".join(schema_parts)
        return self._schema_context
    
    def _get_metadata_context(self) -> str:
        """Load metadata context for better query planning."""
        if self._metadata_context:
            return self._metadata_context
        
        try:
            from config import METADATA_DIR
            metadata_path = METADATA_DIR / "schema_metadata.json"
            if metadata_path.exists():
                with open(metadata_path) as f:
                    metadata = json.load(f)
                
                context_parts = []
                for table_name, table_meta in metadata.get("tables", {}).items():
                    desc = table_meta.get("description", "")
                    insights = table_meta.get("insights", [])
                    relationships = table_meta.get("relationships", [])
                    
                    part = f"Table: {table_name}\n"
                    part += f"  Description: {desc}\n"
                    if insights:
                        part += f"  Insights: {'; '.join(insights[:3])}\n"
                    if relationships:
                        part += f"  Relationships: {', '.join(relationships)}\n"
                    context_parts.append(part)
                
                self._metadata_context = "\n".join(context_parts)
            else:
                self._metadata_context = ""
        except Exception as e:
            self._metadata_context = ""
        
        return self._metadata_context
    
    def plan_query(self, natural_query: str) -> QueryPlan:
        """Create an execution plan for a natural language query."""
        if not self.client:
            raise ValueError("OpenAI client not initialized. Set OPENAI_API_KEY.")
        
        schema = self._get_schema_context()
        metadata = self._get_metadata_context()
        
        system_prompt = """You are a SQL query planner for a pharmaceutical sales database.
Your job is to break down natural language questions into executable SQL steps.

DATABASE SCHEMA:
{schema}

METADATA & RELATIONSHIPS:
{metadata}

IMPORTANT NOTES:
- entity_type in fact_ln_metrics: 'H' = HCP (doctor), 'A' = Account
- date_id format: YYYYMMDD (integer)
- quarter_id format: 'YYYYQN' (e.g., '2024Q4')
- HCP IDs: 1000000001-1000000030 (Territory 1), 2000000001-2000000030 (Territory 2), 3000000001-3000000030 (Territory 3)
- Account IDs: 1000-1023
- Brand: GAZYVA
- CRITICAL: Doctor names in hcp_dim.full_name include "Dr " prefix (e.g., "Dr Cameron Garcia", "Dr Blake Garcia")
  When searching by name, use LIKE with wildcards: WHERE full_name LIKE '%Cameron Garcia%'
  OR include the "Dr " prefix: WHERE full_name = 'Dr Cameron Garcia'
- Rep names in rep_dim are split into first_name and last_name columns

When planning:
1. Identify which tables are needed
2. Determine if joins are required
3. Break complex queries into logical steps
4. Use CTEs or subqueries when helpful
5. Consider aggregations and groupings

Respond with a JSON object:
{{
    "reasoning": "Explain your thought process",
    "steps": [
        {{
            "step_number": 1,
            "description": "What this step does",
            "sql": "SELECT ... FROM ...",
            "depends_on": [],
            "step_type": "query|filter|join|aggregate|compare"
        }}
    ],
    "final_answer_step": <step number that provides the final answer>
}}
""".format(schema=schema, metadata=metadata)
        
        response = self.client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Plan SQL queries for: {natural_query}"}
            ],
            response_format={"type": "json_object"},
            temperature=0
        )
        
        result = json.loads(response.choices[0].message.content)
        
        steps = []
        for step_data in result["steps"]:
            steps.append(QueryStep(
                step_number=step_data["step_number"],
                description=step_data["description"],
                sql=step_data["sql"],
                depends_on=step_data.get("depends_on", []),
                step_type=StepType(step_data.get("step_type", "query"))
            ))
        
        return QueryPlan(
            original_query=natural_query,
            reasoning=result["reasoning"],
            steps=steps,
            final_answer_step=result["final_answer_step"]
        )
    
    def execute_step(self, step: QueryStep, previous_results: Dict[int, ExecutionResult] = None) -> ExecutionResult:
        """Execute a single query step."""
        try:
            with self.db:
                columns, rows = self.db.execute_raw(step.sql)
                data = [dict(zip(columns, row)) for row in rows]
                
                return ExecutionResult(
                    step_number=step.step_number,
                    success=True,
                    data=data,
                    row_count=len(data),
                    columns=columns
                )
        except Exception as e:
            return ExecutionResult(
                step_number=step.step_number,
                success=False,
                data=[],
                row_count=0,
                error=str(e)
            )
    
    def execute_plan(self, plan: QueryPlan, verbose: bool = True) -> Dict[int, ExecutionResult]:
        """Execute all steps in a query plan."""
        results = {}
        
        if verbose:
            print(f"\n🔍 Query: {plan.original_query}")
            print(f"📝 Reasoning: {plan.reasoning}")
            print(f"📊 Steps: {len(plan.steps)}")
            print("-" * 50)
        
        for step in plan.steps:
            if verbose:
                print(f"\n[Step {step.step_number}] {step.description}")
                print(f"SQL: {step.sql[:200]}..." if len(step.sql) > 200 else f"SQL: {step.sql}")
            
            result = self.execute_step(step, results)
            results[step.step_number] = result
            
            if verbose:
                if result.success:
                    print(f"✅ Success: {result.row_count} rows returned")
                    if result.data and len(result.data) <= 5:
                        for row in result.data:
                            print(f"   {row}")
                    elif result.data:
                        print(f"   First 3 rows: {result.data[:3]}")
                else:
                    print(f"❌ Error: {result.error}")
        
        return results
    
    def query(self, natural_query: str, verbose: bool = True) -> Tuple[QueryPlan, Dict[int, ExecutionResult]]:
        """Complete query workflow: plan and execute."""
        plan = self.plan_query(natural_query)
        results = self.execute_plan(plan, verbose)
        return plan, results
    
    def get_final_answer(self, plan: QueryPlan, results: Dict[int, ExecutionResult]) -> ExecutionResult:
        """Get the final answer from executed results."""
        return results.get(plan.final_answer_step)
    
    def direct_sql(self, sql: str) -> List[Dict]:
        """Execute a direct SQL query (for testing/debugging)."""
        with self.db:
            return self.db.execute(sql)


class SimpleQueryAgent:
    """Simpler agent for single-step SQL generation (no multi-step planning)."""
    
    def __init__(self, db: Database = None):
        self.db = db or Database()
        self.client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None
    
    def _get_schema(self) -> str:
        schema_parts = []
        with self.db:
            for table_name in self.db.get_all_table_names():
                schema = self.db.get_table_schema(table_name)
                cols = [f"{c['name']} ({c['type']})" for c in schema]
                schema_parts.append(f"{table_name}: {', '.join(cols)}")
        return "\n".join(schema_parts)
    
    def text_to_sql(self, question: str) -> str:
        """Convert natural language to SQL."""
        if not self.client:
            raise ValueError("OpenAI client not initialized. Set OPENAI_API_KEY.")
        
        system_prompt = f"""You are a SQL expert. Convert natural language to SQLite queries.

DATABASE SCHEMA:
{self._get_schema()}

IMPORTANT:
- entity_type: 'H' = HCP, 'A' = Account
- date_id: YYYYMMDD format (integer)
- quarter_id: 'YYYYQN' format (e.g., '2024Q4')
- Only return the SQL query, no explanation.
"""
        
        response = self.client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question}
            ],
            temperature=0
        )
        
        sql = response.choices[0].message.content.strip()
        # Clean up markdown code blocks if present
        sql = re.sub(r'^```sql\s*', '', sql)
        sql = re.sub(r'\s*```$', '', sql)
        return sql
    
    def query(self, question: str, verbose: bool = True) -> Tuple[str, List[Dict]]:
        """Convert question to SQL and execute."""
        sql = self.text_to_sql(question)
        
        if verbose:
            print(f"\n🔍 Question: {question}")
            print(f"📝 SQL: {sql}")
        
        with self.db:
            results = self.db.execute(sql)
        
        if verbose:
            print(f"✅ Results: {len(results)} rows")
            if results and len(results) <= 10:
                for row in results:
                    print(f"   {row}")
            elif results:
                print(f"   First 5: {results[:5]}")
        
        return sql, results


if __name__ == "__main__":
    from database import load_csv_to_sqlite
    
    # Ensure database exists
    load_csv_to_sqlite()
    
    # Test simple agent
    print("=" * 60)
    print("Testing Simple Query Agent")
    print("=" * 60)
    
    agent = SimpleQueryAgent()
    
    questions = [
        "How many HCPs are in each territory?",
        "What are the top 5 HCPs by total prescriptions in 2024?",
        "Which accounts have the highest Medicare percentage?"
    ]
    
    for q in questions:
        try:
            agent.query(q)
        except Exception as e:
            print(f"Error: {e}")
        print()

