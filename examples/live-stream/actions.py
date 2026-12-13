from rebeca import Context

# Local browser test only. Before building a Benchling release, replace this
# with your own stable HTTPS media origin, without a trailing slash.
MEDIA_ORIGIN = "http://127.0.0.1:8790"


def connect(ctx: Context):
    view = ctx.state.get("view", 0) + 1
    ctx.state["view"] = view
    ctx.state["live_image"] = (
        f"![Synthetic live trace]({MEDIA_ORIGIN}/stream.mjpeg?view={view})\n\n"
        f"[Open preview]({MEDIA_ORIGIN}/) · [Still image]({MEDIA_ORIGIN}/poster.jpg)"
    )
    return {}
