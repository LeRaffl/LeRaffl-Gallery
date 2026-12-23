#!/usr/bin/env Rscript
# Test for the "expected time ..." line of the trajectory charts (no network).
# Run:  Rscript scripts/test_transition_text.R
source("R/plots.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }
none <- "time for BEV to rise: can't be estimated reliably yet"
txt <- function(years, swing) transition_text(list(refit_swing = swing), years, "BEV to rise")

ok(txt(11.75, 0.4) == "expected time for BEV to rise: 11 years 9 months", "settled curve: the figure")
ok(txt(11.75, 25) == "expected time for BEV to rise: 11 years 9 months", "25 years is still allowed")
ok(txt(141.25, 14514) == none, "volatile curve: no figure")
ok(txt(8, Inf) == none && txt(8, NA) == none, "re-fits without a crossing: no figure")
ok(txt(-Inf, 0.4) == none && txt(NaN, 0.4) == none, "level never crossed: no figure")

js <- paste(readLines("assets/fit_core.js", encoding = "UTF-8"), collapse = "\n")
v <- as.numeric(sub(".*const FIT_UNSETTLED_SWING\\s*=\\s*([0-9.]+);.*", "\\1", js))
ok(identical(v, FIT_UNSETTLED_SWING), "same limit as assets/fit_core.js")

if (fails > 0) quit(status = 1)
cat("transition text: all checks passed\n")
