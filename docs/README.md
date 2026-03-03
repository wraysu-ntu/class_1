# Taiwan Weather Stations - Coordinate System Analysis

Interactive map comparing TWD67 and WGS84 coordinate systems for 336 CWA weather stations.

## Map Features

- 🔴 **Red circles**: TWD67 original coordinates (~850m offset from true position)
- 🔵 **Blue squares**: WGS84 API reference coordinates
- 🟢 **Green triangles**: TWD67 after Helmert 7-parameter conversion (~194m offset)

## Statistics

| Metric | Original TWD67 | After Conversion | Improvement |
|--------|---------------|------------------|-------------|
| Mean Offset | 850.12 m | 194.24 m | 77.2% |
| Median | 850.76 m | 193.07 m | - |
| Std Dev | 12.98 m | 20.04 m | - |
| Stations | 336 | 336 | - |

## How to Use

1. **Layer Control**: Use the top-right layer button to toggle different coordinate systems
2. **Click Markers**: Click any marker to see detailed information including:
   - Station name and ID
   - Three coordinate systems (TWD67, WGS84, Converted)
   - Distance offsets and improvement percentage
3. **Measure Tool**: Use the measure button to calculate distances between points

## Data Source

- **API**: Central Weather Administration (CWA) O-A0003-001
- **Analysis Date**: March 3, 2026
- **Helmert Parameters**: Taiwan TWD67 → WGS84 7-parameter transformation

## Key Finding

The ~850m systematic offset demonstrates that TWD67 and WGS84 are fundamentally different datums. Simple coordinate substitution causes significant location errors. Proper datum transformation (Helmert 7-parameter) reduces error by 77%, but ~194m residual error remains due to regional geoid variations.

---

[View Full Analysis Report](../ANALYSIS_REPORT.md)
