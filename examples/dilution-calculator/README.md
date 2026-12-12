# Dilution calculator

A working, dependency-free starter: stock concentration and target concentration in **mM**, final volume in **µL**, and an actual stock/diluent recipe. Uses C1 V1 = C2 V2 and assumes additive volumes. It does not convert concentration units, model mixing chemistry, control instruments or read/write Benchling records.

Try 10 mM stock → 2 mM target in 100 µL: **20 µL stock + 80 µL diluent**. A target above stock shows a correctable input error. Non-numeric, non-finite and non-positive inputs are rejected. Volumes below 1 µL get a working-range reminder; displayed results use six significant digits.

From the Rebeca checkout:

```sh
uv run rebeca check examples/dilution-calculator/rebeca.yaml
uv run rebeca simulate examples/dilution-calculator/rebeca.yaml --events examples/dilution-calculator/events.json
uv run rebeca dev examples/dilution-calculator/rebeca.yaml
```

`check` never executes actions. `simulate` and `dev` explicitly run this trusted local example; no Benchling or Modal account is required. The simulation calculates 20/80 µL, rejects an impossible dilution, then calculates 10/90 µL. The development command prints its browser address. It is separate from the workspace's static preview.

In the workspace choose **New project → Dilution calculator · working example**. `ci-events.json` supplies the same journey with numerical assertions for the isolated Build & test path. Builds/tests require configured Modal compute and explicit admission; creating or previewing a project does not run it.

To make it yours, ask your assistant to change the low-volume reminder from 1 µL to 2 µL, preserve the units and calculation, and add a test for a 1.5 µL stock transfer. Validate and run the changed example before publishing. Do not change the units merely by relabeling one field.

Local checks do not establish live Benchling compatibility for this starter. Follow the [first-tool guide](../../docs/first-tool.md) for the separate connection and deployment steps.
