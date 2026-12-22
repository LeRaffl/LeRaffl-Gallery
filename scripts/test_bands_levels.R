#!/usr/bin/env Rscript
# CI levels in bands/<slug>.json (R/bands.R): ci50 and ci80 are nested inside
# the 95 % band, contain the fit, and reach the file. Made-up series, base R.
source("R/data.R"); source("R/bands.R")

set.seed(1)
n <- 96
yr <- 2016 + (seq_len(n) - 1) / 12
v1 <- -0.0009; v2 <- 2.9; t0 <- 2016
S <- 1 - exp(v1 * (yr - (t0 - 1))^v2)
df <- data.frame(year = yr, overall = 1000,
                 bev_share = pmin(pmax(S + sqrt(S * (1 - S)) * rnorm(n, 0, 0.03), 0), 1))
rss <- function(p) sum((df$bev_share - (1 - exp(p[1] * (yr - (t0 - 1))^p[2])))^2)
o <- optim(c(v1, v2), rss, control = list(maxit = 1e5, reltol = 1e-14, parscale = c(1e-3, 1)))
fit <- list(v1 = o$par[1], v2 = o$par[2], t0 = t0)
b <- compute_bands(df, fit)

stopifnot(!is.null(b), identical(names(b$ci_inner), c("ci50", "ci80")))
lo <- list(b$ci[[1]], b$ci_inner$ci80[[1]], b$ci_inner$ci50[[1]], b$fit)
hi <- list(b$ci[[2]], b$ci_inner$ci80[[2]], b$ci_inner$ci50[[2]], b$fit)
for (i in 1:3) stopifnot(all(lo[[i]] <= lo[[i + 1]] + 1e-9), all(hi[[i]] >= hi[[i + 1]] - 1e-9))
mid <- which.min(abs(b$fit - 0.5))
stopifnot(lo[[1]][mid] < lo[[2]][mid], lo[[2]][mid] < lo[[3]][mid], lo[[3]][mid] < b$fit[mid])
cat("ok  50 % inside 80 % inside 95 %, all around the fit\n")

# On a clean series the profile is close to quadratic: the widths follow the
# normal quantiles (0.674 / 1.282 / 1.960).
w <- function(k) hi[[k]][mid] - lo[[k]][mid]
stopifnot(abs(w(3) / w(1) - 0.344) < 0.03, abs(w(2) / w(1) - 0.654) < 0.03)
cat("ok  widths follow the levels on a well-behaved series\n")

for (c in b$crossing) {
  r <- c(c$ci[1], c$ci80[1], c$ci50[1], c$fit, c$ci50[2], c$ci80[2], c$ci[2])
  r <- r[is.finite(r)]
  stopifnot(!is.unsorted(r))
}
cat("ok  crossing years are nested\n")

path <- tempfile(fileext = ".json")
write_bands_json(path, b, "Testland", "Whole", "2023-12")
txt <- paste(readLines(path, warn = FALSE), collapse = "")
stopifnot(grepl('"schema":2,', txt, fixed = TRUE),
          grepl('"inner_levels":[0.5,0.8]', txt, fixed = TRUE),
          grepl('"ci50":[[', txt, fixed = TRUE), grepl('"ci80":[[', txt, fixed = TRUE),
          grepl('\\{"share":0\\.5,"fit":[0-9.]+,"ci":\\[[0-9.]+,([0-9.]+|null)\\],"ci50":\\[', txt))
cat("ok  levels are written to the file\n")
