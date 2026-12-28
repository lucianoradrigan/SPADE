# S-34: the simulated points of the PMSM page were missing with an NVIDIA card

Command: `PYTHONPATH=src:. python experiments/gui_pmsm_points.py --url <SPADE>` (Chrome, 1920 × 960, a new page in each try). Data: `s34_pmsm_points.json`.

| Tries without the points | With the NVIDIA card (OpenGL back end) | Drawn by the processor |
|---|---|---|
| Before (`go.Scattergl`) | 5 of 6 | 0 of 6 |
| After (`go.Scatter`) | 0 of 6 | 0 of 6 |

- The page draws 3,600 points for each strategy. Only the picture was affected: the data were in the plot in every try.
- It was the only plot of the GUI with Plotly's WebGL traces. `tests/test_s34_no_webgl_plots.py` keeps it so.
- One computer and one browser were measured. The computer was busy with other work, so the times in the JSON are not a performance result.
