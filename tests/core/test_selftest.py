from importlib.util import find_spec

import numpy as np
import pytest

from palimpsest import selftest


@pytest.mark.skipif(any(find_spec(m) is None for m in ("torch", "einops", "vit_pytorch")),
                    reason="needs the neural group: uv sync --group neural")
def test_selftest_runs_the_neural_worker_with_the_tiny_model(tmp_cache, capsys):
    assert selftest.run(pack_dir=None) == 0
    assert "neural ok" in capsys.readouterr().out


def test_selftest_reports_failure_when_the_pack_is_unusable(tmp_cache, tmp_path, capsys):
    pack = tmp_path / "pack"
    pack.mkdir()
    (pack / "torch.py").write_text("raise ImportError('broken pack')\n")
    assert selftest.run(pack_dir=pack) == 1
    assert "neural pack" in capsys.readouterr().out
