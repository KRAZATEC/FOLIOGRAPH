import numpy as np

from foliograph.demo import sculpture
from foliograph.mesh_study import shape
from foliograph.similarity import describe, distance, nearest
from foliograph.store import Vault


def test_reindex_and_transform():
    x, t = shape(3, 40, 12)
    a = describe(x, t)
    q = np.arange(len(x))[::-1]
    b = describe(x[q][:, [2, 0, 1]] * 4 + [5, -1, 2], q[t[:, ::-1]])
    assert distance(a, b) < 0.0001
    assert distance(a, describe(*shape(7, 40, 12))) > 0.01
    assert describe([[0, 0, 0]] * 3, [0, 1, 2]) is None


def test_candidates_do_not_add_parents(tmp_path):
    with Vault(tmp_path) as v:
        a = v.add(sculpture(3, 0.02, [1, 0, 0]), "first.glb")
        b = v.add(sculpture(3, 0.02, [0, 1, 0]), "similar.glb")
        result = nearest(v, a)
        assert result["candidate_only"] and result["results"][0]["version"] == b
        assert result["results"][0]["distance"] == 0
        assert v.get(b)[0]["inputs"] == []


def test_overlay():
    from foliograph.similarity import align

    def preview(points, faces):
        return {"positions": points.ravel().tolist(), "indices": faces.ravel().tolist()}

    x, t = shape(1, 30, 12)
    a = preview(x, t)
    assert align(a, preview(x[:, [2, 0, 1]] * 2 + 4, t))["rms"] == 0
    assert align(a, preview(x, t[::-1])) is None
    assert align(a, preview(x * [-1, 1, 1], t)) is None
