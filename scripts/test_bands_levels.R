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

# Same numbers as an independent implementation (Python, scipy) on two fixed
# series: one close to quadratic, one with a low share where scaling the 95 %
# edges would be wrong.
check <- function(name, k1, k2, v1, v2, want50, want80, cross50, cross80) {
  i <- 1:60; yr <- 2020 + (i - 1) / 12; z <- yr - 2019
  s <- 1 - exp(-k1 * z^k2)
  y <- pmax(s + sqrt(s * (1 - s)) * (0.05 * sin(1.7 * i) + 0.04 * sin(0.31 * i)), 0)
  b <- compute_bands(data.frame(year = yr, overall = 1000, bev_share = y),
                     list(v1 = v1, v2 = v2, t0 = 2020))
  at <- vapply(c(2026, 2030, 2035, 2045), function(t) which.min(abs(b$t - t)), integer(1))
  got <- function(k) c(b$ci_inner[[k]][[1]][at], b$ci_inner[[k]][[2]][at])
  c5 <- Filter(function(c) c$share == 0.5, b$crossing)[[1]]
  stopifnot(max(abs(got("ci50") - want50)) < 2e-4, max(abs(got("ci80") - want80)) < 2e-4,
            max(abs(c5$ci50 - cross50)) < 0.09, max(abs(c5$ci80 - cross80)) < 0.09)
  cat("ok  matches the reference values:", name, "\n")
}
check("fast market", 0.004, 2.2, -0.004499980627305208, 2.114935634837725,
      c(0.1772, 0.42934, 0.72616, 0.97565, 0.18381, 0.45837, 0.77154, 0.98854),
      c(0.17426, 0.41682, 0.70552, 0.96747, 0.18682, 0.47199, 0.79153, 0.99229),
      c(2030.5833, 2031.0833), c(2030.4167, 2031.3333))
check("slow market", 0.002, 1.8, -0.0024119303139474657, 1.6604132975424553,
      c(0.04446, 0.09724, 0.17644, 0.35254, 0.04788, 0.11236, 0.21476, 0.44556),
      c(0.04296, 0.09122, 0.16175, 0.31678, 0.04946, 0.12006, 0.23496, 0.49369),
      c(2047.5, 2053.6667), c(2045.3333, 2057.25))
