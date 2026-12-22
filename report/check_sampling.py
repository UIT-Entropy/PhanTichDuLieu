"""In bảng đối chiếu độc lập, không huấn luyện lại mô hình."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from steam_analysis.config import DEFAULT_DATA
from steam_analysis.data import load_games
from steam_analysis.audit.sampling import compare_samples


if __name__ == "__main__":
    print(compare_samples(load_games(DEFAULT_DATA)).to_string(index=False))
