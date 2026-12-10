# Data (not included)

The code needs two files in this folder:

| File | What it is |
|---|---|
| `deliveries.xlsx` | The 261 weekly orders (order id, store zip, cube, day, straight-truck flag) and the store locations |
| `distances.xlsx` | Road miles between every pair of zip codes |

They are course material for IE 7200 (Northeastern, Fall 2026), so they are not in this public repo. They come with the course, and they are in the `Data/` folder of our submitted zip. Copy them here unchanged; the code only reads them.

The code finds them at `Code/../Data`. To use another folder, pass `--data PATH` to `run.py`.
