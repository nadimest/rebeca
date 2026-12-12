from datetime import datetime


def calculate(ctx):
    measured = datetime.fromisoformat(
        ctx.records["record"]["fields"]["Time of measurement"].replace("Z", "+00:00")
    )
    started = datetime.fromisoformat(ctx.input("start").replace("Z", "+00:00"))
    if started.tzinfo is None or measured.tzinfo is None:
        raise ValueError("Both timestamps must include a timezone")
    hours = (measured - started).total_seconds() / 3600
    if hours < 0:
        raise ValueError("Measurement must follow cultivation start")
    ctx.state["cultivation_hours"] = hours
    return ctx.update(status=f"Calculated cultivation time: {hours:g} h.")
