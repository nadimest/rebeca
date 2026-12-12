"""Synthetic review only. This example never contacts instruments or lab systems."""


def summarize(ctx):
    plate = ctx.parameters["plate"]
    ctx.state["valid"] = bool(plate and plate.strip())
    ctx.state["computed_summary"] = (
        f"{ctx.parameters['operation']}: {plate or 'No plate'} (simulation)"
    )
    ctx.state["reviews"] = ctx.state.get("reviews", 0) + 1
    return {}
