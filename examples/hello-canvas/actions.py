from rebeca import Context


def greet(ctx: Context):
    ctx.state["clicks"] = ctx.state.get("clicks", 0) + 1
    return ctx.update(status=f"Hello from REBeCA! Click {ctx.state['clicks']}.")
