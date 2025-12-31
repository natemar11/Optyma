import typer
import sys
from pathlib import Path
from rich.console import Console
from optyma.main import load_user_script

app = typer.Typer()
console = Console()

@app.command()
def check(file_path: str):
    """
    Analyzes an optimization model for structural errors.
    """
    path = Path(file_path).resolve()
    if not path.exists():
        console.print(f"[red]Error: File {file_path} not found.[/red]")
        sys.exit(1)

    console.print(f"[bold green]Analyzing {file_path}...[/bold green]")
    
    try:
        # Load the script and get the adapter
        adapter = load_user_script(path)
        
        # Convert to IR
        ir = adapter.get_ir()
        
        # Print Summary
        console.print(f"\n[bold]Model Name:[/bold] {ir.name}")
        console.print(f"[bold]Variables:[/bold] {len(ir.variables)}")
        console.print(f"[bold]Constraints:[/bold] {len(ir.constraints)}")
        
        # (Linter logic will go here next week)

    except Exception as e:
        console.print(f"[red]Failed to analyze model:[/red] {e}")
        # Print full traceback for dev debugging
        import traceback
        console.print(traceback.format_exc())
        sys.exit(1)

if __name__ == "__main__":
    app()