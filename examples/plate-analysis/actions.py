from rebeca import Context
import asyncio


async def analyse(ctx: Context):
    if not ctx.input("plate") or not ctx.input("analysis"):
        raise ValueError("Choose a plate and analysis first.")
    return ctx.submit("run_analysis", message="Analysis queued.")


async def run_analysis(ctx: Context):
    await asyncio.sleep(1)
    if ctx.input("analysis") == "Simulate failure":
        raise ValueError("Simulated analysis service unavailable")
    print("Completed simulated analysis; no external API called.")
    return ctx.update(
        status=f"Simulated {ctx.input('analysis')} completed for {ctx.input('plate')}."
    )
