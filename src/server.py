"""
Interactive RAG Server
Shows all steps, reasoning, and results for natural language queries.
"""
import json
import sys
import time
from typing import List, Dict, Any, Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.markdown import Markdown
from rich.syntax import Syntax
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.tree import Tree
from rich.live import Live
from rich.layout import Layout
from rich import box

from config import OPENAI_API_KEY, MODEL_NAME, METADATA_DIR
from database import Database, load_csv_to_sqlite
from query_agent import QueryAgent, SimpleQueryAgent, QueryPlan, ExecutionResult, QueryStep

console = Console()


class InteractiveRAGServer:
    """Interactive server for querying pharma sales data with full visibility."""
    
    def __init__(self):
        self.db = Database()
        self.agent = None
        self.metadata = None
        self._ensure_setup()
    
    def _ensure_setup(self):
        """Ensure database and metadata are ready."""
        from pathlib import Path
        from config import DB_PATH
        
        if not DB_PATH.exists():
            console.print("[yellow]Setting up database...[/yellow]")
            load_csv_to_sqlite()
        
        # Load metadata
        metadata_path = METADATA_DIR / "schema_metadata.json"
        if metadata_path.exists():
            with open(metadata_path) as f:
                self.metadata = json.load(f)
        else:
            console.print("[yellow]Generating metadata...[/yellow]")
            from metadata_generator import generate_all_metadata
            self.metadata = generate_all_metadata()
        
        # Initialize agent
        if OPENAI_API_KEY:
            self.agent = QueryAgent(self.db)
            console.print("[green]✓ OpenAI agent initialized[/green]")
        else:
            console.print("[yellow]⚠ No OPENAI_API_KEY found. Using simple mode.[/yellow]")
            console.print("[dim]Set OPENAI_API_KEY in .env for full agent capabilities[/dim]")
    
    def show_welcome(self):
        """Display welcome banner."""
        banner = """
╔═══════════════════════════════════════════════════════════════════╗
║                                                                   ║
║   🏥  PHARMA SALES RAG PIPELINE  🏥                               ║
║                                                                   ║
║   Query pharmaceutical sales data using natural language          ║
║   See reasoning, SQL steps, and results in real-time              ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
        """
        console.print(Panel(banner, style="bold blue", box=box.DOUBLE))
        
        # Show available data summary
        self._show_data_summary()
        
        # Show commands
        console.print("\n[bold]Commands:[/bold]")
        console.print("  • Type your question in natural language")
        console.print("  • [cyan]samples[/cyan] - Show sample questions")
        console.print("  • [cyan]schema[/cyan] - Show database schema")
        console.print("  • [cyan]tables[/cyan] - List all tables")
        console.print("  • [cyan]sql <query>[/cyan] - Execute raw SQL")
        console.print("  • [cyan]exit[/cyan] - Quit the server")
        console.print()
    
    def _show_data_summary(self):
        """Show summary of available data."""
        table = Table(title="📊 Available Data", box=box.ROUNDED)
        table.add_column("Table", style="cyan")
        table.add_column("Type", style="green")
        table.add_column("Rows", justify="right")
        table.add_column("Description")
        
        if self.metadata:
            dim_tables = self.metadata.get("dimension_tables", [])
            fact_tables = self.metadata.get("fact_tables", [])
            
            for table_name, table_meta in self.metadata.get("tables", {}).items():
                ttype = "Dimension" if table_name in dim_tables else "Fact"
                table.add_row(
                    table_name,
                    ttype,
                    str(table_meta.get("row_count", "?")),
                    table_meta.get("description", "")[:50] + "..."
                )
        
        console.print(table)
    
    def show_samples(self):
        """Show sample questions."""
        console.print("\n[bold cyan]📝 Sample Questions[/bold cyan]\n")
        
        # Single table questions
        console.print("[bold]Single Table Queries:[/bold]")
        single_questions = [
            "How many HCPs are in each specialty?",
            "What accounts are in San Francisco?",
            "List all Tier A doctors",
            "Which reps are in Territory 2?",
            "Show the top 5 accounts by patient count"
        ]
        for i, q in enumerate(single_questions, 1):
            console.print(f"  {i}. {q}")
        
        # Multi-table questions
        console.print("\n[bold]Multi-Table Queries (require joins):[/bold]")
        multi_questions = [
            "What is the total prescription volume by specialty?",
            "Which territory has the highest market share?",
            "Compare rep activity count with HCP prescription volume",
            "List doctors with high patient count but low rep engagement",
            "Which Tier A doctors have the most prescriptions?"
        ]
        for i, q in enumerate(multi_questions, 1):
            console.print(f"  {i}. {q}")
        
        console.print()
    
    def show_schema(self):
        """Show database schema with relationships."""
        console.print("\n[bold cyan]🗄️ Database Schema[/bold cyan]\n")
        
        if self.metadata:
            for table_name, table_meta in self.metadata.get("tables", {}).items():
                tree = Tree(f"[bold cyan]{table_name}[/bold cyan] - {table_meta.get('description', '')}")
                
                # Columns
                cols_branch = tree.add("[yellow]Columns[/yellow]")
                for col in table_meta.get("columns", [])[:6]:
                    col_str = f"{col['name']} ({col['dtype']})"
                    if col.get('is_key'):
                        col_str += " 🔑"
                    cols_branch.add(col_str)
                if len(table_meta.get("columns", [])) > 6:
                    cols_branch.add("...")
                
                # Relationships
                rels = table_meta.get("relationships", [])
                if rels:
                    rel_branch = tree.add("[green]Relationships[/green]")
                    for rel in rels[:4]:
                        rel_branch.add(rel)
                
                console.print(tree)
                console.print()
    
    def show_tables(self):
        """List all tables with row counts."""
        console.print("\n[bold cyan]📋 Tables[/bold cyan]\n")
        
        with self.db:
            for table_name in self.db.get_all_table_names():
                count = self.db.get_row_count(table_name)
                console.print(f"  • [cyan]{table_name}[/cyan]: {count:,} rows")
        console.print()
    
    def execute_raw_sql(self, sql: str):
        """Execute raw SQL and display results."""
        console.print(f"\n[bold]Executing SQL:[/bold]")
        console.print(Syntax(sql, "sql", theme="monokai", line_numbers=False))
        
        try:
            with self.db:
                start = time.time()
                results = self.db.execute(sql)
                elapsed = time.time() - start
            
            self._display_results(results, elapsed)
        except Exception as e:
            console.print(f"\n[red]❌ Error: {e}[/red]")
    
    def _display_results(self, results: List[Dict], elapsed: float = None):
        """Display query results in a formatted table."""
        if not results:
            console.print("\n[yellow]No results found.[/yellow]")
            return
        
        table = Table(box=box.ROUNDED, show_header=True, header_style="bold magenta")
        
        # Add columns
        for col in results[0].keys():
            table.add_column(str(col))
        
        # Add rows (limit to 20)
        for row in results[:20]:
            table.add_row(*[str(v)[:50] if v is not None else "NULL" for v in row.values()])
        
        if len(results) > 20:
            table.add_row(*["..." for _ in results[0]])
        
        console.print(table)
        
        # Show stats
        stats = f"[dim]Rows: {len(results)}"
        if elapsed:
            stats += f" | Time: {elapsed:.3f}s"
        stats += "[/dim]"
        console.print(stats)
    
    def process_query(self, question: str):
        """Process a natural language query with full step visibility."""
        console.print(f"\n{'='*70}")
        console.print(Panel(f"[bold white]{question}[/bold white]", title="❓ Query", box=box.ROUNDED))
        
        if not self.agent:
            console.print("[yellow]⚠ OpenAI API key not set. Using demo mode with predefined queries.[/yellow]")
            console.print("[dim]Set OPENAI_API_KEY in .env for full natural language querying.[/dim]\n")
            self._demo_mode(question)
            return
        
        try:
            # Step 1: Planning
            console.print("\n[bold cyan]🧠 STEP 1: Query Planning[/bold cyan]")
            console.print("[dim]Analyzing question and creating execution plan...[/dim]\n")
            
            with console.status("[bold green]Planning query..."):
                plan = self.agent.plan_query(question)
            
            # Show reasoning
            console.print(Panel(
                plan.reasoning,
                title="💭 Reasoning",
                border_style="blue",
                box=box.ROUNDED
            ))
            
            # Show plan steps
            console.print(f"\n[bold]Execution Plan ({len(plan.steps)} steps):[/bold]")
            for step in plan.steps:
                step_icon = "🔍" if step.step_type.value == "query" else "🔗" if step.step_type.value == "join" else "📊"
                deps = f" (depends on step {step.depends_on})" if step.depends_on else ""
                console.print(f"  {step_icon} Step {step.step_number}: {step.description}{deps}")
            
            # Step 2: Execution
            console.print(f"\n[bold cyan]⚡ STEP 2: Executing Plan[/bold cyan]\n")
            
            results = {}
            for step in plan.steps:
                console.print(f"[bold yellow]━━━ Step {step.step_number}: {step.description} ━━━[/bold yellow]")
                
                # Show SQL
                console.print(Syntax(step.sql, "sql", theme="monokai", line_numbers=False, word_wrap=True))
                
                # Execute
                with console.status(f"[green]Executing step {step.step_number}..."):
                    start = time.time()
                    result = self.agent.execute_step(step, results)
                    elapsed = time.time() - start
                
                results[step.step_number] = result
                
                if result.success:
                    console.print(f"[green]✓ Success[/green] - {result.row_count} rows ({elapsed:.3f}s)")
                    if result.data and len(result.data) <= 5:
                        self._display_results(result.data)
                    elif result.data:
                        console.print(f"[dim]Showing first 3 of {len(result.data)} rows:[/dim]")
                        self._display_results(result.data[:3])
                else:
                    console.print(f"[red]✗ Error: {result.error}[/red]")
                
                console.print()
            
            # Step 3: Final Answer
            console.print(f"[bold cyan]📋 STEP 3: Final Result[/bold cyan]\n")
            
            final_result = results.get(plan.final_answer_step)
            if final_result and final_result.success:
                console.print(f"[bold]Result from Step {plan.final_answer_step}:[/bold]")
                self._display_results(final_result.data)
                
                # Generate natural language answer
                if self.agent.client:
                    console.print(f"\n[bold cyan]💬 Natural Language Answer[/bold cyan]")
                    answer = self._generate_answer(question, plan, final_result)
                    console.print(Panel(answer, border_style="green", box=box.ROUNDED))
            else:
                console.print("[red]No final result available.[/red]")
            
            console.print(f"\n{'='*70}\n")
            
        except Exception as e:
            console.print(f"\n[red]❌ Error: {e}[/red]")
            import traceback
            console.print(f"[dim]{traceback.format_exc()}[/dim]")
    
    def _demo_mode(self, question: str):
        """Demo mode when no API key - uses keyword matching to find relevant queries."""
        question_lower = question.lower()
        
        # Predefined queries based on keywords
        demo_queries = {
            ("specialty", "hcp", "doctor"): (
                "HCPs by specialty",
                "SELECT specialty, COUNT(*) as count FROM hcp_dim GROUP BY specialty ORDER BY count DESC"
            ),
            ("prescription", "top", "prescriber"): (
                "Top prescribers",
                """SELECT h.full_name, h.specialty, SUM(r.trx_cnt) as total_trx
                   FROM fact_rx r JOIN hcp_dim h ON r.hcp_id = h.hcp_id
                   GROUP BY r.hcp_id ORDER BY total_trx DESC LIMIT 10"""
            ),
            ("territory", "prescription", "volume"): (
                "Prescription volume by territory",
                """SELECT t.name, SUM(r.trx_cnt) as total_trx
                   FROM fact_rx r 
                   JOIN hcp_dim h ON r.hcp_id = h.hcp_id
                   JOIN territory_dim t ON h.territory_id = t.territory_id
                   GROUP BY t.territory_id ORDER BY total_trx DESC"""
            ),
            ("medicare", "account", "payor"): (
                "Medicare percentage by account",
                """SELECT a.name, p.pct_of_volume as medicare_pct
                   FROM fact_payor_mix p JOIN account_dim a ON p.account_id = a.account_id
                   WHERE p.payor_type = 'Medicare' ORDER BY medicare_pct DESC LIMIT 10"""
            ),
            ("tier", "a", "doctor"): (
                "Tier A doctors",
                "SELECT full_name, specialty, territory_id FROM hcp_dim WHERE tier = 'A'"
            ),
            ("rep", "activity", "call"): (
                "Rep activity summary",
                """SELECT r.first_name || ' ' || r.last_name as rep_name,
                          COUNT(*) as total_activities,
                          SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END) as completed
                   FROM fact_rep_activity a JOIN rep_dim r ON a.rep_id = r.rep_id
                   GROUP BY a.rep_id ORDER BY total_activities DESC"""
            ),
            ("market", "share"): (
                "Top market share",
                """SELECT h.full_name, m.quarter_id, m.est_market_share, m.ln_patient_cnt
                   FROM fact_ln_metrics m JOIN hcp_dim h ON m.entity_id = h.hcp_id
                   WHERE m.entity_type = 'H'
                   ORDER BY m.est_market_share DESC LIMIT 10"""
            ),
            ("account", "hospital", "clinic"): (
                "Accounts by type",
                "SELECT account_type, COUNT(*) as count, GROUP_CONCAT(name) as names FROM account_dim GROUP BY account_type"
            ),
        }
        
        # Find matching query
        matched_query = None
        for keywords, (desc, sql) in demo_queries.items():
            if any(kw in question_lower for kw in keywords):
                matched_query = (desc, sql)
                break
        
        if not matched_query:
            # Default query
            matched_query = (
                "General overview",
                """SELECT 'HCPs' as entity, COUNT(*) as count FROM hcp_dim
                   UNION SELECT 'Accounts', COUNT(*) FROM account_dim
                   UNION SELECT 'Prescriptions', SUM(trx_cnt) FROM fact_rx
                   UNION SELECT 'Activities', COUNT(*) FROM fact_rep_activity"""
            )
        
        desc, sql = matched_query
        
        # Show demo execution
        console.print(f"[bold cyan]🧠 STEP 1: Query Planning (Demo Mode)[/bold cyan]")
        console.print(Panel(
            f"Matched your question to: [bold]{desc}[/bold]\n\n"
            "[dim]In full mode, the agent would analyze your question and create a custom execution plan.[/dim]",
            title="💭 Reasoning",
            border_style="blue",
            box=box.ROUNDED
        ))
        
        console.print(f"\n[bold cyan]⚡ STEP 2: Executing Query[/bold cyan]\n")
        console.print(Syntax(sql, "sql", theme="monokai", line_numbers=False, word_wrap=True))
        
        try:
            with self.db:
                start = time.time()
                results = self.db.execute(sql)
                elapsed = time.time() - start
            
            console.print(f"\n[green]✓ Success[/green] - {len(results)} rows ({elapsed:.3f}s)")
            
            console.print(f"\n[bold cyan]📋 STEP 3: Final Result[/bold cyan]")
            self._display_results(results)
            
        except Exception as e:
            console.print(f"[red]❌ Error: {e}[/red]")
        
        console.print(f"\n{'='*70}\n")

    def _generate_answer(self, question: str, plan: QueryPlan, result: ExecutionResult) -> str:
        """Generate natural language answer from results."""
        from openai import OpenAI
        
        client = OpenAI(api_key=OPENAI_API_KEY)
        
        result_sample = result.data[:20] if len(result.data) > 20 else result.data
        
        prompt = f"""Based on this SQL query result, provide a clear, concise answer.

Question: {question}
Results ({result.row_count} rows): {json.dumps(result_sample, default=str)}

Provide a helpful answer (2-4 sentences) that:
1. Directly answers the question
2. Highlights key findings with specific numbers
3. Is easy to understand
"""
        
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "You are a data analyst explaining query results clearly."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3
        )
        
        return response.choices[0].message.content
    
    def run(self):
        """Main server loop."""
        self.show_welcome()
        
        while True:
            try:
                user_input = console.input("\n[bold green]Query>[/bold green] ").strip()
                
                if not user_input:
                    continue
                
                # Handle commands
                cmd = user_input.lower()
                
                if cmd == 'exit' or cmd == 'quit':
                    console.print("\n[blue]👋 Goodbye![/blue]\n")
                    break
                
                elif cmd == 'samples':
                    self.show_samples()
                
                elif cmd == 'schema':
                    self.show_schema()
                
                elif cmd == 'tables':
                    self.show_tables()
                
                elif cmd.startswith('sql '):
                    sql = user_input[4:].strip()
                    self.execute_raw_sql(sql)
                
                elif cmd == 'help':
                    self.show_welcome()
                
                else:
                    # Process as natural language query
                    self.process_query(user_input)
                
            except KeyboardInterrupt:
                console.print("\n\n[blue]👋 Goodbye![/blue]\n")
                break
            except EOFError:
                break
            except Exception as e:
                console.print(f"\n[red]Error: {e}[/red]")


def main():
    """Entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Interactive RAG Server")
    parser.add_argument("--setup", action="store_true", help="Force setup/reload")
    args = parser.parse_args()
    
    if args.setup:
        console.print("[yellow]Forcing database reload...[/yellow]")
        load_csv_to_sqlite(force_reload=True)
        from metadata_generator import generate_all_metadata
        generate_all_metadata()
    
    server = InteractiveRAGServer()
    server.run()


if __name__ == "__main__":
    main()

