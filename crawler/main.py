"""Start the Steam crawler from the project root."""
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from crawler.collection.research_pipeline import main


if __name__ == "__main__":
    main()
