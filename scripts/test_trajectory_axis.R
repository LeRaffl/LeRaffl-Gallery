#!/usr/bin/env Rscript
# Test for the year axis of the trajectory charts in R/plots.R (no network).
# Run:  Rscript scripts/test_trajectory_axis.R
# Both charts label the round years (Jan 2015, 2020, ...) for every country and
# draw a thin line on each year. x is the calendar year minus one.
source("R/plots.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }

for (extrapol in c(2045, 2200)) {   # the short and the default fit horizon
  s <- trajectory_x_scale(list(extrapol = extrapol))
  ok(identical(s$labels(s$breaks), paste0("Jan ", seq(2015, 2045, 5))),
     paste("round years labelled, horizon", extrapol))
  ok(identical(as.numeric(s$limits), c(2010, 2045)), paste("limits unchanged, horizon", extrapol))
  ok(all(diff(s$minor_breaks) == 1) && all(s$breaks %in% s$minor_breaks),
     paste("one line per year, round years on the same grid, horizon", extrapol))
}
# A horizon before 2045 ends the axis there, without a break outside it.
s <- trajectory_x_scale(list(extrapol = 2036))
ok(max(s$breaks) == 2034 && max(s$limits) == 2036, "short horizon ends the axis")

src <- paste(deparse(plot_bev_trajectory), collapse = "")
src2 <- paste(deparse(plot_ice_bev_phev), collapse = "")
ok(grepl("trajectory_x_scale(fit)", src, fixed = TRUE) &&
   grepl("trajectory_x_scale(fit)", src2, fixed = TRUE), "both trajectory charts use the shared axis")

if (fails > 0) quit(status = 1)
cat("trajectory axis: all checks passed\n")
