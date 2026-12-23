#!/usr/bin/env Rscript
# Test for the "expected time ..." line of the trajectory charts (no network).
# Run:  Rscript scripts/test_transition_text.R
source("R/plots.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }
none <- "time for BEV to rise: can't be estimated reliably yet"
txt <- function(years, swing, v1 = -0.001, v2 = 3, ttm = 0.2)
  transition_text(list(refit_swing = swing, v1 = v1, v2 = v2, ttm_bev_share = ttm), years, "BEV to rise")

ok(txt(11.75, 0.4) == "expected time for BEV to rise: 11 years 9 months", "settled curve: the figure")
ok(txt(11.75, 25) == "expected time for BEV to rise: 11 years 9 months", "25 years is still allowed")
ok(txt(141.25, 14514) == none, "volatile curve: no figure")
ok(txt(8, Inf) == none && txt(8, NA) == none, "re-fits without a crossing: no figure")
ok(txt(-Inf, 0.4) == none && txt(NaN, 0.4) == none, "level never crossed: no figure")

ok(txt(1.97, 3) == "expected time for BEV to rise: 2 years 0 months", "no '1 years 12 months'")

# Curves the gallery calls collapsed: no figure, however stable the re-fits are.
ok(txt(0.5, 0.04, -0.699, -2.55) == none, "falling curve (Bulgaria Buses): no figure")
ok(txt(0.4, 1.28, -1e-6, 24.57, 0.597) == none, "near-vertical curve (Malta Buses): no figure")
ok(txt(0.4, 1.28, -1e-6, 24.57, NA) == none, "near-vertical curve, share unknown: no figure")
ok(grepl("^expected", txt(0.4, 1.28, -1e-6, 24.57, 0.85)), "steep, but the data is past 80 %: the figure")

js <- paste(readLines("assets/fit_core.js", encoding = "UTF-8"), collapse = "\n")
for (k in c("FIT_UNSETTLED_SWING", "FIT_COLLAPSE_SPAN", "FIT_COLLAPSE_OBS")) {
  v <- as.numeric(sub(paste0(".*const ", k, "\\s*=\\s*([0-9.]+);.*"), "\\1", js))
  ok(identical(v, get(k)), paste(k, "is the same as in assets/fit_core.js"))
}

if (fails > 0) quit(status = 1)
cat("transition text: all checks passed\n")
