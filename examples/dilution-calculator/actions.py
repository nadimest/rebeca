"""Single-stock dilution using C1 V1 = C2 V2; no external services."""

import math


def calculate(ctx):
    # Clear previous results before validating a new request.
    ctx.state.update(valid=False, stock_ul=None, diluent_ul=None, result="")
    labels = {
        "stock": "Stock concentration",
        "target": "Target concentration",
        "volume": "Final volume",
    }
    values = {}
    for key, label in labels.items():
        try:
            value = float(ctx.input(key))
        except (TypeError, ValueError):
            ctx.state["error"] = f"{label}: enter a positive number (use a decimal point)."
            return {}
        if not math.isfinite(value) or value <= 0:
            ctx.state["error"] = f"{label}: enter a finite number greater than zero."
            return {}
        values[key] = value
    if values["target"] > values["stock"]:
        ctx.state["error"] = (
            "Target concentration exceeds the stock. Dilution cannot increase concentration."
        )
        return {}
    stock_ul = (values["target"] / values["stock"]) * values["volume"]
    if stock_ul == 0:
        ctx.state["error"] = (
            "These values are outside the calculator's numeric range. Use less extreme values."
        )
        return {}
    diluent_ul = values["volume"] - stock_ul
    result = (
        f"Stock: {stock_ul:.6g} µL\n\n"
        f"Diluent: {diluent_ul:.6g} µL\n\n"
        f"Final volume: {values['volume']:.6g} µL at {values['target']:.6g} mM.\n\n"
        "Calculated using C1 × V1 = C2 × V2. Displayed values use 6 significant digits."
    )
    if stock_ul < 1:
        result += "\n\nStock volume is below 1 µL. Consider an intermediate dilution and check your pipette's working range."
    if diluent_ul == 0:
        result += "\n\nTarget equals stock concentration; no diluent is required."
    ctx.state.update(valid=True, error="", stock_ul=stock_ul, diluent_ul=diluent_ul, result=result)
    return {}
