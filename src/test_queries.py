"""
Test script to verify the RAG pipeline setup.
Runs direct SQL queries without requiring OpenAI API key.
"""
from database import Database
from rich.console import Console
from rich.table import Table

console = Console()


def test_direct_queries():
    """Test various SQL queries against the database."""
    
    db = Database()
    
    queries = [
        ("Top 5 prescribers by total TRx in 2024", """
            SELECT h.full_name, h.specialty, h.tier, SUM(r.trx_cnt) as total_trx
            FROM fact_rx r
            JOIN hcp_dim h ON r.hcp_id = h.hcp_id
            WHERE r.date_id >= 20240101 AND r.date_id < 20250101
            GROUP BY r.hcp_id, h.full_name, h.specialty, h.tier
            ORDER BY total_trx DESC
            LIMIT 5
        """),
        
        ("HCPs per specialty", """
            SELECT specialty, COUNT(*) as count
            FROM hcp_dim
            GROUP BY specialty
            ORDER BY count DESC
        """),
        
        ("Accounts with highest Medicare percentage (Oct 2024)", """
            SELECT a.name, a.account_type, p.pct_of_volume as medicare_pct
            FROM fact_payor_mix p
            JOIN account_dim a ON p.account_id = a.account_id
            WHERE p.payor_type = 'Medicare' AND p.date_id = 20241001
            ORDER BY medicare_pct DESC
            LIMIT 5
        """),
        
        ("Rep activity summary by type", """
            SELECT activity_type, status, COUNT(*) as count
            FROM fact_rep_activity
            GROUP BY activity_type, status
            ORDER BY activity_type, status
        """),
        
        ("Territory with highest prescription volume", """
            SELECT t.name as territory, SUM(r.trx_cnt) as total_trx
            FROM fact_rx r
            JOIN hcp_dim h ON r.hcp_id = h.hcp_id
            JOIN territory_dim t ON h.territory_id = t.territory_id
            GROUP BY t.territory_id, t.name
            ORDER BY total_trx DESC
        """),
        
        ("HCPs with highest market share in 2025Q1", """
            SELECT h.full_name, h.specialty, m.est_market_share, m.ln_patient_cnt
            FROM fact_ln_metrics m
            JOIN hcp_dim h ON m.entity_id = h.hcp_id
            WHERE m.entity_type = 'H' AND m.quarter_id = '2025Q1'
            ORDER BY m.est_market_share DESC
            LIMIT 5
        """),
        
        ("Multi-table join: Rep activities with high-prescribing HCPs", """
            WITH high_prescribers AS (
                SELECT hcp_id, SUM(trx_cnt) as total_trx
                FROM fact_rx
                GROUP BY hcp_id
                HAVING total_trx > 200
            )
            SELECT r.first_name || ' ' || r.last_name as rep_name,
                   h.full_name as hcp_name,
                   hp.total_trx,
                   COUNT(a.activity_id) as activity_count
            FROM fact_rep_activity a
            JOIN rep_dim r ON a.rep_id = r.rep_id
            JOIN hcp_dim h ON a.hcp_id = h.hcp_id
            JOIN high_prescribers hp ON a.hcp_id = hp.hcp_id
            GROUP BY r.rep_id, h.hcp_id, r.first_name, r.last_name, h.full_name, hp.total_trx
            ORDER BY hp.total_trx DESC
            LIMIT 10
        """)
    ]
    
    with db:
        for title, sql in queries:
            console.print(f"\n[bold cyan]📊 {title}[/bold cyan]")
            console.print(f"[dim]{sql.strip()[:150]}...[/dim]\n" if len(sql) > 150 else f"[dim]{sql.strip()}[/dim]\n")
            
            try:
                results = db.execute(sql)
                
                if results:
                    table = Table(show_header=True, header_style="bold magenta")
                    for col in results[0].keys():
                        table.add_column(str(col))
                    
                    for row in results[:10]:
                        table.add_row(*[str(v) for v in row.values()])
                    
                    console.print(table)
                    console.print(f"[green]✅ {len(results)} rows returned[/green]")
                else:
                    console.print("[yellow]No results[/yellow]")
                    
            except Exception as e:
                console.print(f"[red]❌ Error: {e}[/red]")


if __name__ == "__main__":
    console.print("\n[bold blue]🧪 Testing RAG Pipeline Queries[/bold blue]")
    console.print("=" * 60)
    test_direct_queries()
    console.print("\n[bold green]✅ All tests completed![/bold green]")

