#!/usr/bin/env Rscript
# Which notes mark the latest month's HEV as an estimate (R/post_text.R,
# .pt_hev_estimated): the posts then leave HEV out. No network.
# Run: Rscript scripts/test_post_text_hev_estimated.R
source("R/data.R")
source("R/post_text.R")
fails <- 0
ok <- function(cond, msg) if (!isTRUE(cond)) { fails <<- fails + 1; cat("FAIL:", msg, "\n") }
last <- function(note) data.frame(period = c("2026-09", "2026-10"), notes = c("", note),
                                  stringsAsFactors = FALSE)
ok(.pt_hev_estimated(last("register count (BEV/PHEV/OTHERS/TOTAL); HEV/PETROL/DIESEL estimated from the 2026-08 ACEA split")),
   "Czechia's register row")
ok(.pt_hev_estimated(last("TOTAL/BEV/PHEV/DIESEL/OTHERS StatFin 121d; HEV/PETROL estimated: StatFin petrol split by 2026-09's HEV share, until ACEA ...")),
   "Finland's previous-month estimate")
ok(.pt_hev_estimated(last("TOTAL/BEV/PHEV/DIESEL/OTHERS StatFin 121d; HEV/PETROL estimated: StatFin petrol split by ACEA's HEV share ...")),
   "Finland's ACEA-share estimate")
ok(.pt_hev_estimated(last("HEV estimated (with PETROL): Swing petrol split by the RDW register ...")),
   "a back-estimate")
ok(!.pt_hev_estimated(last("TOTAL/BEV/PHEV/DIESEL/OTHERS StatFin 121d; HEV/PETROL = StatFin petrol split by the Traficom register's counted HEV share ...")),
   "the register's counted share is quoted")
ok(!.pt_hev_estimated(last("")), "no note")
ok(!.pt_hev_estimated(data.frame(period = "2026-10", notes = "HEV estimated ...")[0, , drop = FALSE]), "no rows")

# Romania: ACEA counts plug-ins among the hybrids and the CSV splits them by an
# estimated share ("PHEV estimated: ..."). Posts quote the published total.
p <- format(seq(as.Date("2024-01-01"), as.Date("2025-12-01"), by = "month"), "%Y-%m")
ro <- data.frame(period = p, time_interval = "monthly", BEV = 10, PHEV = 15, HEV = 45,
                 PETROL = 20, DIESEL = 10, TOTAL = 100, notes = "PHEV estimated: x", stringsAsFactors = FALSE)
ro$year <- period_to_year(ro$period)
post <- build_post_text(ro, "Romania")
ok(grepl("60.0% Hybrid", post, fixed = TRUE) && !grepl("PHEV", post), "one hybrid line with the published sum")
ttm <- build_ttm_post_text(ro, "Romania")
ok(grepl("Hybrid", ttm) && !grepl("PHEV", ttm), "same in the market-split post")
counted <- ro; counted$notes <- ""
ok(grepl("15.0% PHEV", build_post_text(counted, "Romania"), fixed = TRUE), "a counted split is quoted")

# A row whose source counted BEV together with the hybrids (BEV empty, HEV
# filled) says nothing about the BEV share and must not become a 0 % point.
tmp <- tempfile(fileext = ".csv")
write.csv(data.frame(period = c("2012-06", "2013-06"), time_interval = "yearly", variant = "Whole",
                     BEV = c(NA, 37), PHEV = NA, HEV = c(168, 210), PETROL = 100, TOTAL = c(66789, 57700)),
          tmp, row.names = FALSE, na = "")
ok(identical(load_country_csv(tmp)$period, "2013-06"), "BEV inside the hybrids: row not used")
unlink(tmp)

if (fails > 0) { cat(fails, "failure(s)\n"); quit(status = 1) }
cat("post text HEV estimate detection: all checks passed\n")
