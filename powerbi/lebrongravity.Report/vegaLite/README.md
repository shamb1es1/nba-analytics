# Vega-Lite specifications

These files are the readable source specifications for the four Deneb report
pages. Edit the applicable JSON file, then synchronize the changes into the
Power BI report definitions from the repository root:

```powershell
python powerbi/lebrongravity.Report/vegaLite/sync_specs.py
```

Power BI stores Deneb specifications as escaped strings inside each
`visual.json`. The synchronization script validates the source JSON, preserves
its indentation, escapes it for the Power BI expression, and updates the
corresponding visual.
