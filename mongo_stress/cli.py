from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table
from rich import box
from . import __version__
from .runner import WORKLOADS, run_workload

app = typer.Typer(name="mongo-stress", help="MongoDB load benchmark CLI — PyMongo-native workloads, no external tools.", add_completion=False)
console = Console()

@app.command()
def run(
    workload: str = typer.Argument(help=f"Workload: {', '.join(WORKLOADS)}"),
    uri: str = typer.Option("mongodb://localhost:27017", "--uri", "-u", envvar="MONGO_URI"),
    clients: int = typer.Option(10, "--clients", "-c"),
    duration: int = typer.Option(60, "--duration", "-T"),
    db_name: str = typer.Option("stress", "--db"),
    coll_name: str = typer.Option("bench", "--collection"),
    output_file: Optional[Path] = typer.Option(None, "--output", "-o"),
    output_format: str = typer.Option("text", "--format", "-f"),
) -> None:
    """Run a named workload against MongoDB."""
    if workload not in WORKLOADS:
        console.print(f"[red]Unknown workload. Available: {', '.join(WORKLOADS)}[/]"); raise typer.Exit(1)

    if output_format == "text":
        console.print(f"[bold]mongo-stress[/] {__version__}  workload=[cyan]{workload}[/]  clients={clients}  duration={duration}s")
        console.print(f"  Target: {uri}  db={db_name}  collection={coll_name}\n")
        console.print("[dim]Seeding collection if needed...[/]")

    try:
        result = run_workload(workload, uri, clients, duration, db_name, coll_name)
    except Exception as exc:
        console.print(f"[red]Run failed:[/] {exc}"); raise typer.Exit(1)

    if output_format == "json":
        console.print(json.dumps(result.to_dict(), indent=2))
    else:
        t = Table(title=f"Results — {result.workload}", box=box.ROUNDED)
        t.add_column("Metric", style="bold"); t.add_column("Value", justify="right")
        t.add_row("Ops/sec", f"[bold green]{result.ops_per_sec:,.1f}[/]")
        t.add_row("Total ops", f"{result.ops:,}")
        t.add_row("Errors", f"[red]{result.errors}[/]" if result.errors else "0")
        t.add_row("Latency avg", f"{result.latency_avg_ms:.2f} ms")
        t.add_row("Latency p95", f"{result.latency_p95_ms:.2f} ms")
        t.add_row("Latency p99", f"{result.latency_p99_ms:.2f} ms")
        t.add_row("Clients", str(result.clients)); t.add_row("Duration", f"{result.duration_secs}s")
        console.print(t)

    if output_file:
        output_file.write_text(json.dumps(result.to_dict(), indent=2))
        console.print(f"\n[dim]Results saved to {output_file}[/]")

@app.command()
def compare(file_a: Path = typer.Argument(), file_b: Path = typer.Argument()) -> None:
    """Compare two mongo-stress JSON result files."""
    a = json.loads(file_a.read_text()); b = json.loads(file_b.read_text())
    t = Table(title="Comparison", box=box.ROUNDED)
    t.add_column("Metric"); t.add_column(file_a.name, justify="right"); t.add_column(file_b.name, justify="right"); t.add_column("Δ", justify="right")
    for key, label, hib in [("ops_per_sec","Ops/sec",True),("latency_avg_ms","Latency avg",False),
                              ("latency_p95_ms","Latency p95",False),("latency_p99_ms","Latency p99",False),
                              ("ops","Total ops",True),("errors","Errors",False)]:
        av, bv = a.get(key,0) or 0, b.get(key,0) or 0
        if av and bv:
            delta = round(((bv-av)/av)*100, 1)
            better = (delta > 0 and hib) or (delta < 0 and not hib)
            c = "green" if better else "red"
            ds = f"[{c}]{'+' if delta>0 else ''}{delta}%[/{c}]"
        else: ds = "—"
        t.add_row(label, str(av), str(bv), ds)
    console.print(t)

@app.callback(invoke_without_command=True)
def main(ctx: typer.Context, version: bool = typer.Option(False, "--version")) -> None:
    if version:
        console.print(f"mongo-stress {__version__}"); raise typer.Exit()
    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())
