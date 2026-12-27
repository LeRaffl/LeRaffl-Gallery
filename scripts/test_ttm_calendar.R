#!/usr/bin/env Rscript
# Regression test for compute_ttm_long(calendar = TRUE) in R/data.R (no network).
# Run:  Rscript scripts/test_ttm_calendar.R
# Pins the Vietnam layout: per-month spread of a yearly figure inside a monthly
# series, a month with no row, and a hybrid split that starts late (HEV empty →
# inside ICE). The coarse-row case uses `yearly` labels (generic calendar mode);
# the `monthly_est` case at the end checks load_country_csv() turns those rows
# into plain months with estimated = TRUE.
source("R/data.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }

# A row with TOTAL only is not a 0 % BEV point.
r <- data.frame(period = c("2022-07", "2023-02", "2023-05"), time_interval = c("yearly", "quarterly", "quarterly"),
                variant = "Vans", BEV = c(NA, 0, 10), PHEV = NA, DIESEL = c(NA, 100, 90), TOTAL = 100,
                stringsAsFactors = FALSE)
tmp <- tempfile(fileext = ".csv"); write.csv(r, tmp, row.names = FALSE, na = "")
l <- load_country_csv(tmp); unlink(tmp)
ok(identical(l$period, c("2023-02", "2023-05")) && identical(l$bev_share, c(0, 0.1)),
   "TOTAL-only rows are left out, a reported 0 stays")
ok(floor(min(l$year)) + 1 == 2023, "the curve starts with the first year that has a share")

p <- format(seq(as.Date("2021-01-01"), as.Date("2023-12-01"), by = "month"), "%Y-%m")
df <- data.frame(period = p, time_interval = "monthly", variant = "Whole",
                 BEV = 10, HEV = NA_real_, MHEV = NA_real_, ICE = 90, OTHERS = 0, TOTAL = 100,
                 stringsAsFactors = FALSE)
df$time_interval[p %in% c("2021-09", "2021-10")] <- "yearly"     # VinFast estimate months
df$HEV[p >= "2022-07"] <- 5; df$MHEV[p >= "2022-07"] <- 1; df$ICE[p >= "2022-07"] <- 84         # hybrid split starts 2022-07
df <- df[df$period != "2023-03", ]                                 # a month without a row
df$year <- period_to_year(df$period)

old <- compute_ttm_long(df)
new <- compute_ttm_long(df, calendar = TRUE)
w <- reshape(new[, c("month", "type", "value")], idvar = "month", timevar = "type", direction = "wide")
ok(!is.null(old) && min(old$month) == "2023-07", "calendar = FALSE keeps the old cut (HEV needs 12 own months)")
ok(min(w$month) == "2022-01", "coarse rows count: TTM from the second year")
ok(all(abs(w$value.BEV[w$month %in% c("2022-01", "2022-06")] - 0.10) < 1e-9), "BEV 10 % through the yearly months")
ok(!any(w$month >= "2023-03" & w$month <= "2024-02"), "windows across the missing month are dropped")
h <- w[w$month == "2022-12", ]
# A hybrid band held at 0 over the whole displayed range is omitted (no empty legend
# entry; see compute_ttm_long), so "0" may also read as "column absent" here.
zero_or_absent <- function(x) is.null(x) || all(x == 0)
ok(zero_or_absent(h$value.HEV) && zero_or_absent(h$value.MHEV) && abs(h$value.ICE - 0.90) < 1e-9, "partial HEV window folded into ICE")
ok(all(abs(rowSums(w[, -1]) - 1) < 1e-9), "shares add up to 100 %")
# monthly_est: a month partly estimated from a year or quarter counts as a month everywhere.
tmp <- tempfile(fileext = ".csv")
e <- data.frame(period = p[1:24], time_interval = "monthly", variant = "Whole",
                BEV = 10, ICE = 90, TOTAL = 100, notes = "", stringsAsFactors = FALSE)
e$time_interval[e$period %in% c("2021-09", "2021-10")] <- "monthly_est"
write.csv(e, tmp, row.names = FALSE)
l <- load_country_csv(tmp)
ok(all(l$time_interval == "monthly"), "monthly_est loads as monthly")
ok(identical(l$period[l$estimated], c("2021-09", "2021-10")), "monthly_est rows flagged estimated")
ok(!any(l$estimated[l$period != "2021-09" & l$period != "2021-10"]), "other rows not flagged")
m <- l; m$estimated <- NULL
plain <- e; plain$time_interval <- "monthly"; write.csv(plain, tmp, row.names = FALSE)
ref <- load_country_csv(tmp); ref$estimated <- NULL
ok(identical(compute_ttm_long(m), compute_ttm_long(ref)),
   "TTM (calendar = FALSE) of monthly_est rows = the same rows labelled monthly")
unlink(tmp)
# A quarter the source did not report has no row. The four rows around it span
# 15 months: no trailing-12-month value there, and the windows after it are fine.
qp <- sprintf("%d-%02d", rep(2022:2025, each = 4), rep(c(2, 5, 8, 11), 4))
q <- data.frame(period = qp, time_interval = "quarterly", BEV = 10, DIESEL = 90, TOTAL = 100,
                stringsAsFactors = FALSE)
q$year <- period_to_year(q$period)
ok(length(unique(compute_ttm_long(q)$month)) == 12, "quarterly series without a gap: every quarter from year two")
g <- unique(as.character(compute_ttm_long(q[q$period != "2024-02", ])$month))
ok(!any(g %in% c("2024-05", "2024-08", "2024-11")) && all(c("2023-11", "2025-02") %in% g),
   "quarterly windows across a missing quarter are dropped")
ok(is.null(compute_ttm_long(q[!q$period %in% c("2022-11", "2023-11", "2024-11", "2025-11"), ])),
   "no complete window at all: no TTM")
if (fails > 0) { cat(fails, "failure(s)\n"); quit(status = 1) }
cat("compute_ttm_long calendar: all checks passed\n")
