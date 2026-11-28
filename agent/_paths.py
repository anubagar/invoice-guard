"""Makes the sibling folders importable (extract/, cnn/, rag/, mcp_servers/). Import this first."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for sub in ("agent", "extract", "cnn", "rag", "mcp_servers"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.append(p)
