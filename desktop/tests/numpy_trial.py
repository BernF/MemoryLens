"""Run with the private Windows trial interpreter before freezing."""
import numpy as np

assert np.longdouble().itemsize == 8
assert np.fft.fft([1, 2]).tolist() == [3 + 0j, -1 + 0j]
assert np.linalg.svd(np.eye(2))[1].tolist() == [1., 1.]
for dtype in ["int8", "int32", "int64", "uint64", "float16", "float32", "float64"]:
    values = np.array([1, 2, 3], dtype=dtype)
    assert np.minmax(values) == (1, 3)
    assert (values > 1).tolist() == [False, True, True]
    assert np.dot(values, values) == 14
