#!/usr/bin/env Rscript
# Tests for the 12-month BEV share (#421), no network:
#   ttm_bev_latest()   the figure in params.csv, from BEV and TOTAL alone
#   compute_ttm_long() the stacked chart: OTHERS cannot hide a month, and
#                      Uruguay's plug-ins stay in HEV while they have no figure
# Run:  Rscript scripts/test_ttm_headline.R
source("R/data.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }

p <- format(seq(as.Date("2024-01-01"), as.Date("2026-12-01"), by = "month"), "%Y-%m")
base <- data.frame(period = p, time_interval = "monthly", variant = "Whole", BEV = 20, PHEV = 5, HEV = 15,
                   PETROL = 50, DIESEL = 8, OTHERS = 2, TOTAL = 100, stringsAsFactors = FALSE)
base$BEV[p >= "2026-01"] <- 30; base$PETROL[p >= "2026-01"] <- 40
base$year <- period_to_year(base$period)
hole <- function(col, when) { d <- base; d[[col]][d$period %in% when] <- NA; d }
end_of <- function(t) if (is.null(t)) "none" else max(as.character(t$month))

# The headline
ok(isTRUE(all.equal(ttm_bev_latest(base), 0.3)), "full window: BEV / TOTAL of the last 12 months")
ok(isTRUE(all.equal(ttm_bev_latest(hole("OTHERS", p[p >= "2026-01"])), 0.3)), "gap in OTHERS (Brazil): still current")
ok(isTRUE(all.equal(ttm_bev_latest(hole("DIESEL", p[p >= "2026-01"])), 0.3)), "gap in DIESEL (Singapore): still current")
ok(isTRUE(all.equal(ttm_bev_latest(hole("BEV", p[p < "2025-06"])), 0.3)), "early BEV gap (Malaysia), full recent window")
ok(is.na(ttm_bev_latest(hole("BEV", "2026-05"))), "BEV unknown in one month: empty, not the older window")
ok(is.na(ttm_bev_latest(hole("TOTAL", "2026-05"))), "TOTAL unknown in one month: empty")
ok(is.na(ttm_bev_latest(base[base$period != "2026-07", ])), "month without a row (Malta): empty, not 12 rows over 13 months")
ok(is.na(ttm_bev_latest(base[1:11, ])) && is.na(ttm_bev_latest(base[0, ])), "less than 12 months: empty")
q <- base[substr(p, 6, 7) %in% c("02", "05", "08", "11"), ]; q$time_interval <- "quarterly"
ok(isTRUE(all.equal(ttm_bev_latest(q), 0.3)), "quarterly: four quarters")
ok(is.na(ttm_bev_latest(q[q$period != "2026-05", ])), "quarterly with a missing quarter: empty")
y <- base[1:3, ]; y$period <- c("2021-07", "2022-07", "2023-07"); y$year <- period_to_year(y$period); y$time_interval <- "yearly"
ok(isTRUE(all.equal(ttm_bev_latest(rbind(y, base)), 0.3)), "yearly history before the months is not mixed in")
ok(is.na(ttm_bev_latest(y)), "yearly only: empty")

# The stacked chart
full <- compute_ttm_long(base)
gap <- compute_ttm_long(hole("OTHERS", p[p >= "2025-03"]))
ok(isTRUE(all.equal(gap, full)), "a gap in OTHERS changes nothing: it is the residual anyway")
ok(end_of(compute_ttm_long(hole("PETROL", "2026-05"))) == "2026-04", "a gap in PETROL still hides the month")

# Uruguay: no plug-in figure in the first 12 months, those cars are in HEV
u <- base; u$HEV[1:12] <- 20; u$PHEV[1:12] <- NA
ok(end_of(compute_ttm_long(u)) == "2026-12" && min(as.character(compute_ttm_long(u)$month)) == "2025-12",
   "default: an empty PHEV cell hides the windows that touch it")
t <- compute_ttm_long(u, phev_in_hev = TRUE)
v <- function(m, ty) t$value[t$month == m & as.character(t$type) == ty]
ok(isTRUE(all.equal(v("2025-06", "HEV"), 0.2)) && v("2025-06", "PHEV") == 0, "window with empty months: plug-ins stay in HEV")
ok(isTRUE(all.equal(v("2025-12", "HEV"), 0.15)) && isTRUE(all.equal(v("2025-12", "PHEV"), 0.05)), "first full window: the split appears")
ok(all(abs(tapply(t$value, t$month, sum) - 1) < 1e-9), "every bar adds up to 100 %")
ok(isTRUE(all.equal(compute_ttm_long(base, phev_in_hev = TRUE), full)), "no empty PHEV cell: the option changes nothing")

if (fails > 0) { cat(fails, "failure(s)\n"); quit(status = 1) }
cat("12-month share: all checks passed\n")
