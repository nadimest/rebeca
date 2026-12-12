"""Example for explicit isolated execution, with a non-default scientific dependency."""

import numpy as np

from rebeca import Context


def increment(ctx: Context):
    count = int(np.add(ctx.state.get("count", 0), 1))
    ctx.state["count"] = count
    print(f"NumPy {np.__version__}")
    return ctx.update(status=f"Count: {count}")
