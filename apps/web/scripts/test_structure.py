from pathlib import Path

import pytest


SRC = Path(__file__).resolve().parents[1] / "src"


@pytest.mark.parametrize("layer", ["views", "features", "entities"])
def test_slices_expose_index_ts(layer):
    invalid = [
        folder.name for folder in sorted((SRC / layer).iterdir())
        if folder.is_dir() and (not (folder / "index.ts").is_file() or (folder / "index.tsx").exists())
    ]
    assert not invalid, f"{layer}의 공개 진입점은 index.ts여야 합니다. {invalid}"
