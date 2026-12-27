# Build the social-media post text for a country.
# Format ported byte-for-byte from the historical Germany R script:
#
#   <flag> <Country> - <Month YY> - BEV Trajectory
#   <X%> BEV
#   <X%> PHEV (of which <Y%>p were EREV)        # parens only if EREV > 0
#   <X%> ICE (of which <Y%>p were HEV)          # parens only if HEV present
#                                                # blank line
#   Trailing 12 months are:
#   <X%> BEV
#   <X%> PHEV (of which <Y%>p were EREV)
#   <X%> ICE (of which <Y%>p were HEV)
#
# No gallery link line: links make X API posts expensive (removed 2026-10).
#
# Edge cases:
#   - If a country has only one "Hybrid" total (no PHEV/HEV split), the
#     second line says "Hybrid" instead of "PHEV" and gets no parens.
#     In our schema this means: PHEV column absent/zero, HEV column present.
#   - If EREV column is absent or zero, no "(of which ...)" parens.
#   - If HEV column is absent or zero, no "(of which ...)" parens on ICE.
#   - Every literal "BEV" above is actually the `bev_label` parameter
#     (default "BEV"); ACEA Commercial Vehicle variants (Vans/HDV/Buses,
#     see docs/architecture/38-source-acea-cv.md) pass "EV" since their BEV
#     column is really a combined BEV+PHEV figure.

# Format helpers — match scales::percent(accuracy = 0.1) used in the original
# (which produces "12.3%" — yes, the inner-parens form ends up "12.3%p", that
# is the historical look).
.pt_pct <- function(x) {
  if (is.null(x) || is.na(x) || !is.finite(x)) return("0.0%")
  sprintf("%.1f%%", x * 100)
}

.pt_share <- function(num, denom) {
  if (is.null(num) || is.na(num) || is.null(denom) || is.na(denom) || denom == 0) return(NA_real_)
  num / denom
}

.pt_pp_if <- function(label, value, extra_label = NULL, extra_value = NA_real_) {
  if (!is.na(extra_value) && is.finite(extra_value) && extra_value > 0) {
    # "%p" reads as percentage points; intentional notation so readers can
    # tell at a glance these add up (HEV is a subset of ICE, EREV of PHEV).
    sprintf("%s %s (of which %sp were %s)", .pt_pct(value), label, .pt_pct(extra_value), extra_label)
  } else {
    sprintf("%s %s", .pt_pct(value), label)
  }
}

# Country → emoji flag. Falls back to a globe if unknown.
.pt_flag <- function(country) {
  m <- list(
    Albania = "\U0001F1E6\U0001F1F1", Argentina = "\U0001F1E6\U0001F1F7",
    Australia = "\U0001F1E6\U0001F1FA", Austria = "\U0001F1E6\U0001F1F9",
    Belgium = "\U0001F1E7\U0001F1EA", Brazil = "\U0001F1E7\U0001F1F7", Bulgaria = "\U0001F1E7\U0001F1EC",
    Canada = "\U0001F1E8\U0001F1E6", Chile = "\U0001F1E8\U0001F1F1", China = "\U0001F1E8\U0001F1F3",
    Colombia = "\U0001F1E8\U0001F1F4",
    Croatia = "\U0001F1ED\U0001F1F7", Cyprus = "\U0001F1E8\U0001F1FE", Czechia = "\U0001F1E8\U0001F1FF",
    Denmark = "\U0001F1E9\U0001F1F0", Ecuador = "\U0001F1EA\U0001F1E8", Estonia = "\U0001F1EA\U0001F1EA", Finland = "\U0001F1EB\U0001F1EE",
    France = "\U0001F1EB\U0001F1F7", Georgia = "\U0001F1EC\U0001F1EA", Germany = "\U0001F1E9\U0001F1EA",
    Greece = "\U0001F1EC\U0001F1F7", `Hong Kong` = "\U0001F1ED\U0001F1F0", `South Africa` = "\U0001F1FF\U0001F1E6", Hungary = "\U0001F1ED\U0001F1FA", Iceland = "\U0001F1EE\U0001F1F8",
    India = "\U0001F1EE\U0001F1F3", Indonesia = "\U0001F1EE\U0001F1E9", Ireland = "\U0001F1EE\U0001F1EA",
    Israel = "\U0001F1EE\U0001F1F1",
    Italy = "\U0001F1EE\U0001F1F9", Japan = "\U0001F1EF\U0001F1F5", Latvia = "\U0001F1F1\U0001F1FB",
    Lithuania = "\U0001F1F1\U0001F1F9", Luxembourg = "\U0001F1F1\U0001F1FA", Malaysia = "\U0001F1F2\U0001F1FE",
    Malta = "\U0001F1F2\U0001F1F9", Mexico = "\U0001F1F2\U0001F1FD", Nepal = "\U0001F1F3\U0001F1F5",
    Netherlands = "\U0001F1F3\U0001F1F1",
    `New Zealand` = "\U0001F1F3\U0001F1FF", Norway = "\U0001F1F3\U0001F1F4", Paraguay = "\U0001F1F5\U0001F1FE", Peru = "\U0001F1F5\U0001F1EA", Poland = "\U0001F1F5\U0001F1F1",
    Portugal = "\U0001F1F5\U0001F1F9", Romania = "\U0001F1F7\U0001F1F4", Singapore = "\U0001F1F8\U0001F1EC",
    Slovakia = "\U0001F1F8\U0001F1F0", Slovenia = "\U0001F1F8\U0001F1EE", `South Korea` = "\U0001F1F0\U0001F1F7",
    Spain = "\U0001F1EA\U0001F1F8", Sweden = "\U0001F1F8\U0001F1EA", Switzerland = "\U0001F1E8\U0001F1ED",
    Taiwan = "\U0001F1F9\U0001F1FC", Thailand = "\U0001F1F9\U0001F1ED", Türkiye = "\U0001F1F9\U0001F1F7", UK = "\U0001F1EC\U0001F1E7",
    Ukraine = "\U0001F1FA\U0001F1E6",
    Uruguay = "\U0001F1FA\U0001F1FE", USA = "\U0001F1FA\U0001F1F8", Vietnam = "\U0001F1FB\U0001F1F3"
  )
  base <- sub("\\s*\\(.*\\)\\s*", "", country)
  flag <- m[[base]]
  if (is.null(flag)) "\U0001F310" else flag
}

# Quarter of any month: quarterly rows sit on the quarter's last month
# (ACEA-style "2026-03") or on its middle month (Canada, Georgia, South Africa
# and the ACEA CV rows: "2026-02") — both are Q1. Only accepting the last
# month printed "Q?" for every middle-month series.
.pt_quarter_of <- function(d) {
  sprintf("Q%d", (as.integer(format(d, "%m")) - 1L) %/% 3L + 1L)
}

.pt_month_label <- function(period, quarterly = FALSE) {
  # period like "2026-03" → "March 26", or "Q1 2026" when quarterly = TRUE.
  if (is.null(period) || !is.character(period) || !nzchar(period) ||
      !grepl("^\\d{4}-\\d{2}$", period)) return(as.character(period %||% ""))
  d <- as.Date(paste0(period, "-01"))
  if (is.na(d)) return(period)
  if (quarterly) {
    return(sprintf("%s %s", .pt_quarter_of(d), format(d, "%Y")))
  }
  old <- Sys.getlocale("LC_TIME")
  on.exit(Sys.setlocale("LC_TIME", old), add = TRUE)
  Sys.setlocale("LC_TIME", "C")
  paste(format(d, "%B"), format(d, "%y"))
}
`%||%` <- function(a, b) if (is.null(a)) b else a

# TRUE when a row's HEV figure is a placeholder estimate, not a count. A
# fetcher that can count BEV/PHEV/TOTAL but not the hybrid split says so in the
# row's notes until the official figure replaces the row: Czechia's register
# rows ("HEV/PETROL/DIESEL estimated from the YYYY-MM ACEA split",
# scripts/fetch_czechia.py), Finland's newest months ("HEV/PETROL estimated:
# ...", scripts/fetch_finland_register.py) and the back-estimates ("HEV
# estimated (with ...)", scripts/backfill_hev_history.py). Posts then leave
# HEV out instead of publishing the estimate as a fact; BEV, PHEV and ICE stay
# exact.
.pt_hev_estimated <- function(rows) {
  if (!("notes" %in% names(rows)) || nrow(rows) == 0) return(FALSE)
  grepl("HEV/PETROL(/DIESEL)? estimated|^HEV estimated", rows$notes[nrow(rows)])
}

# TRUE if the newest row's plug-ins are only estimated out of a published hybrid
# total: Romania, whose ACEA figure counts them among the hybrids
# ("PHEV estimated: ...", scripts/fetch_acea.py). The posts then quote the
# published total as "Hybrid" and no PHEV figure of their own.
.pt_plugins_estimated <- function(rows) {
  if (!("notes" %in% names(rows)) || nrow(rows) == 0) return(FALSE)
  isTRUE(grepl("^PHEV estimated: ", rows$notes[nrow(rows)]))
}
.pt_fold_plugins <- function(rows) {
  if (!.pt_plugins_estimated(rows) || !all(c("PHEV", "HEV") %in% names(rows))) return(rows)
  n0 <- function(x) { x <- suppressWarnings(as.numeric(x)); x[is.na(x)] <- 0; x }
  rows$HEV <- n0(rows$HEV) + n0(rows$PHEV)
  rows$PHEV <- 0
  rows
}

# Build the share triplet (BEV / second / ICE) for either monthly row or TTM
# rolling 12 sums. `vals` is a named numeric vector with keys BEV, PHEV, EREV,
# HEV, TOTAL. Missing keys → NA.
#
# `has_phev_split` says whether the source measures plug-in hybrids at all. TRUE
# (default, old behaviour): an empty/zero PHEV is a measured zero and the PHEV
# line stays. FALSE (e.g. ACEA commercial vehicles, where PHEV is folded into the
# "EV" figure): there is no PHEV line at all, and a Hybrid line only appears
# when the HEV column carries a real share (>= HYBRID_MIN_SHARE from R/data.R, i.e.
# at least 0.05%, which is what one decimal can still show).

.pt_triplet_lines <- function(vals, bev_label = "BEV", has_phev_split = TRUE) {
  total <- vals[["TOTAL"]]
  bev   <- .pt_share(vals[["BEV"]],  total)
  phev  <- .pt_share(vals[["PHEV"]], total)
  erev  <- .pt_share(vals[["EREV"]], total)
  hev   <- .pt_share(vals[["HEV"]],  total)

  # Second-line: prefer PHEV if reported (column exists and value > 0).
  # If PHEV is missing/zero AND HEV is present, treat HEV as the country's
  # single "Hybrid" total and label accordingly (no parens).
  bev0  <- if (is.na(bev) || !is.finite(bev)) 0 else bev
  phev0 <- if (is.na(phev) || !is.finite(phev)) 0 else phev
  erev0 <- if (is.na(erev) || !is.finite(erev)) 0 else erev

  # EREV is a special case of PHEV (a range-extender is a plug-in hybrid), so
  # the reported PHEV is the BROAD figure = narrow PHEV column + EREV column,
  # annotated "(of which X%p were EREV)". This mirrors the (phev + erev) rollup
  # in R/data.R that drives the BEV/PHEV/ICE plot, and keeps EREV OUT of the ICE
  # remainder. Almost everywhere EREV is 0 (only China breaks it out), so
  # phev_broad == phev and nothing changes; for China it moves the EREV share
  # from the ICE band into PHEV where it belongs.
  phev_broad <- phev0 + erev0

  use_phev   <- phev_broad > 0
  use_hybrid <- !use_phev && !is.na(hev) && is.finite(hev) &&
    (if (has_phev_split) hev > 0 else hev >= HYBRID_MIN_SHARE)

  bev_line <- sprintf("%s %s", .pt_pct(bev0), bev_label)

  if (use_phev) {
    second_line <- .pt_pp_if("PHEV", phev_broad, "EREV", erev)
    # ICE = remainder after BEV + broad PHEV; HEV (if present) goes in parens.
    ice <- max(0, 1 - bev0 - phev_broad)
    ice_line <- .pt_pp_if("ICE", ice, "HEV", hev)
  } else if (use_hybrid) {
    second_line <- sprintf("%s Hybrid", .pt_pct(hev))
    ice <- max(0, 1 - (if (is.na(bev)) 0 else bev) - hev)
    ice_line <- sprintf("%s ICE", .pt_pct(ice))
  } else if (has_phev_split) {
    second_line <- sprintf("%s PHEV", .pt_pct(0))
    ice <- max(0, 1 - (if (is.na(bev)) 0 else bev))
    ice_line <- .pt_pp_if("ICE", ice, "HEV", hev)
  } else {
    # No PHEV split and no real hybrid share: two lines, nothing invented.
    ice <- max(0, 1 - (if (is.na(bev)) 0 else bev))
    return(c(bev_line, sprintf("%s ICE", .pt_pct(ice))))
  }
  c(bev_line, second_line, ice_line)
}

# Public entry. Returns the post text as a single string with \n separators.
# `last_period` is optional — if NULL/empty, it is derived from the data.
build_post_text <- function(df, country_label, last_period = NULL, bev_label = "BEV",
                            has_phev_split = TRUE) {
  df_ord <- df[order(df$year), , drop = FALSE]
  is_quarterly <- df_ord$time_interval[nrow(df_ord)] == "quarterly"

  if (is_quarterly) {
    periodic <- df[df$time_interval == "quarterly", , drop = FALSE]
  } else {
    periodic <- df[df$time_interval == "monthly", , drop = FALSE]
  }
  if (nrow(periodic) == 0) {
    # Some countries are yearly only — fall back to last available row.
    periodic <- df[order(df$year), , drop = FALSE]
  } else {
    periodic <- periodic[order(periodic$year), , drop = FALSE]
  }
  if (nrow(periodic) == 0) return("")
  periodic <- .pt_fold_plugins(periodic)
  last <- periodic[nrow(periodic), , drop = FALSE]
  if (is.null(last_period) || !nzchar(last_period)) {
    last_period <- last$period[1]
  }

  pick <- function(name) {
    if (name %in% names(last)) suppressWarnings(as.numeric(last[[name]][1])) else NA_real_
  }
  hev_estimated <- .pt_hev_estimated(periodic)
  period_vals <- c(BEV = pick("BEV"), PHEV = pick("PHEV"), EREV = pick("EREV"),
                   HEV = if (hev_estimated) NA_real_ else pick("HEV"),
                   TOTAL = pick("TOTAL"))
  period_lines <- .pt_triplet_lines(period_vals, bev_label = bev_label,
                                    has_phev_split = has_phev_split)

  # TTM: 4-quarter rolling window for quarterly countries, 12-month for monthly.
  ttm_lines  <- NULL
  ttm_window <- if (is_quarterly) 4L else 12L
  ttm_label  <- if (is_quarterly) "Trailing 4 quarters are:" else "Trailing 12 months are:"

  if (nrow(periodic) >= ttm_window) {
    last_n <- periodic[(nrow(periodic) - ttm_window + 1L):nrow(periodic), , drop = FALSE]
    sum_col <- function(name) {
      if (!(name %in% names(last_n))) return(NA_real_)
      v <- suppressWarnings(as.numeric(last_n[[name]]))
      v[is.na(v)] <- 0
      sum(v)
    }
    ttm_vals <- c(BEV = sum_col("BEV"), PHEV = sum_col("PHEV"), EREV = sum_col("EREV"),
                  HEV = if (hev_estimated) NA_real_ else sum_col("HEV"),
                  TOTAL = sum_col("TOTAL"))
    if (is.finite(ttm_vals[["TOTAL"]]) && ttm_vals[["TOTAL"]] > 0) {
      ttm_lines <- .pt_triplet_lines(ttm_vals, bev_label = bev_label,
                                    has_phev_split = has_phev_split)
    }
  }

  flag <- .pt_flag(country_label)
  header <- sprintf("%s %s - %s - %s Trajectory", flag, country_label,
                    .pt_month_label(last_period, quarterly = is_quarterly), bev_label)

  parts <- c(header, period_lines, "")
  if (!is.null(ttm_lines)) {
    parts <- c(parts, ttm_label, ttm_lines, "")
  }
  # Drop trailing blank line(s); no gallery link (X API charges for links).
  while (length(parts) > 0L && !nzchar(parts[[length(parts)]])) parts <- parts[-length(parts)]
  paste(parts, collapse = "\n")
}

# Companion post for the TTM market-split chart. Different shape from the
# main BEV-trajectory post:
#   <flag> <Country> - TTM Market Split
#                                                # blank line
#   <prior window>  vs  <current window>
#   <±X.Xpp>  <BAND>  (<prior%> → <current%>)    # one per band, padded
#   ...
#                                                # blank line (only if extras)
#   <PHEV/HEV peaked at X% in YYYY-MM (declining for N months).>
#   <If the changes from the last 6 months continued linearly, BEV would overtake X in YYYY-MM.>
#   <If the changes from the last 6 months continued linearly, BEV would become the largest powertrain in YYYY-MM.>
#
# No gallery link line (X API charges for links).
#
# Bands sum to 100%: BEV + PHEV + HEV + ICE (pure ICE, i.e. ICE minus HEV).
# PHEV is the broad figure (EREV included), as in the main post.
# Hybrid-only countries (no PHEV/HEV split) collapse to BEV / Hybrid / ICE.
# Quarterly countries (e.g. Canada) use a 4-quarter rolling window.

.pt_short_month <- function(period) {
  if (is.null(period) || !is.character(period) || !nzchar(period) ||
      !grepl("^\\d{4}-\\d{2}$", period)) return(as.character(period %||% ""))
  d <- as.Date(paste0(period, "-01"))
  if (is.na(d)) return(period)
  old <- Sys.getlocale("LC_TIME")
  on.exit(Sys.setlocale("LC_TIME", old), add = TRUE)
  Sys.setlocale("LC_TIME", "C")
  paste0(format(d, "%b"), format(d, "%y"))
}

.pt_short_quarter <- function(period) {
  # "2026-03" → "Q1'26"
  if (is.null(period) || !is.character(period) || !nzchar(period) ||
      !grepl("^\\d{4}-\\d{2}$", period)) return(as.character(period %||% ""))
  d <- as.Date(paste0(period, "-01"))
  if (is.na(d)) return(period)
  sprintf("%s'%s", .pt_quarter_of(d), format(d, "%y"))
}

.pt_add_months <- function(period, n) {
  d <- as.Date(paste0(period, "-01"))
  y <- as.integer(format(d, "%Y"))
  m <- as.integer(format(d, "%m"))
  total <- (y * 12L) + (m - 1L) + as.integer(n)
  ny <- total %/% 12L
  nm <- (total %% 12L) + 1L
  sprintf("%04d-%02d", ny, nm)
}

build_ttm_post_text <- function(df, country_label, as_of_period = NULL, bev_label = "BEV",
                                has_phev_split = TRUE) {
  df_ord <- df[order(df$year), , drop = FALSE]
  is_quarterly <- df_ord$time_interval[nrow(df_ord)] == "quarterly"
  window <- if (is_quarterly) 4L else 12L

  if (is_quarterly) {
    periodic <- df[df$time_interval == "quarterly", , drop = FALSE]
  } else {
    periodic <- df[df$time_interval == "monthly", , drop = FALSE]
  }
  # Need at least 2 full windows to compute prior vs current.
  if (nrow(periodic) < 2L * window) return("")
  periodic <- .pt_fold_plugins(periodic[order(periodic$year), , drop = FALSE])

  num <- function(name) {
    if (!(name %in% names(periodic))) return(rep(0, nrow(periodic)))
    v <- suppressWarnings(as.numeric(periodic[[name]]))
    v[is.na(v)] <- 0
    v
  }
  # EREV folds into PHEV (broad PHEV), exactly as in .pt_triplet_lines() and the
  # R/data.R rollup; otherwise it would fall into the ICE remainder below.
  bev_m  <- num("BEV"); phev_m <- num("PHEV") + num("EREV")
  hev_m  <- num("HEV"); tot_m <- num("TOTAL")
  periods <- periodic$period
  N <- nrow(periodic)

  # Rolling window sums, indexed by the LAST period included. Defined for i >= window.
  roll <- function(v) {
    out <- rep(NA_real_, N)
    cs <- cumsum(v)
    for (i in window:N) out[i] <- cs[i] - (if (i == window) 0 else cs[i - window])
    out
  }
  bev_r <- roll(bev_m); phev_r <- roll(phev_m); hev_r <- roll(hev_m); tot_r <- roll(tot_m)
  safe_div <- function(a, b) ifelse(is.finite(b) & b > 0, a / b, NA_real_)
  bev_s  <- safe_div(bev_r,  tot_r)
  phev_s <- safe_div(phev_r, tot_r)
  hev_s  <- safe_div(hev_r,  tot_r)
  ice_s  <- pmax(0, 1 - bev_s - phev_s - hev_s)

  cur <- N; pri <- N - window
  if (!isTRUE(is.finite(bev_s[cur])) || !isTRUE(is.finite(bev_s[pri]))) return("")

  use_phev <- has_phev_split && any(phev_m > 0)

  # Newest row's HEV only estimated (see .pt_hev_estimated): no HEV band, no
  # HEV peak or crossing — ICE absorbs HEV in both windows alike, so the
  # comparison stays like for like.
  hev_ok <- !.pt_hev_estimated(periodic)
  # Same for a hybrid series that is absent in both windows (shares below one
  # printable decimal): no "+0.0pp Hybrid (0.0% -> 0.0%)" band, no peak, no
  # crossing. ICE absorbs the sliver, as in the main post.
  if (hev_ok && !any(c(hev_s[cur], hev_s[pri]) >= HYBRID_MIN_SHARE, na.rm = TRUE)) hev_ok <- FALSE
  if (!hev_ok) {
    hev_s <- rep(0, N)
    ice_s <- pmax(0, 1 - bev_s - phev_s)
  }

  fmt_pct <- function(s) sprintf("%.1f%%", s * 100)
  fmt_pp  <- function(d) {
    s <- if (is.na(d) || d >= 0) "+" else "−"  # Unicode minus
    sprintf("%s%.1fpp", s, abs(d * 100))
  }

  # --- Bands ---
  if (use_phev) {
    bands <- list(
      list(label = bev_label, cur = bev_s[cur],  pri = bev_s[pri]),
      list(label = "PHEV", cur = phev_s[cur], pri = phev_s[pri]),
      list(label = "HEV",  cur = hev_s[cur],  pri = hev_s[pri]),
      list(label = "ICE",  cur = ice_s[cur],  pri = ice_s[pri])
    )
  } else {
    # Hybrid-only: redefine ICE = 1 - BEV - HEV (no PHEV band).
    hyb_cur_ice <- pmax(0, 1 - bev_s - hev_s)
    bands <- list(
      list(label = bev_label, cur = bev_s[cur],       pri = bev_s[pri]),
      list(label = "Hybrid", cur = hev_s[cur],       pri = hev_s[pri]),
      list(label = "ICE",    cur = hyb_cur_ice[cur], pri = hyb_cur_ice[pri])
    )
  }

  if (!hev_ok) bands <- Filter(function(b) !(b$label %in% c("HEV", "Hybrid")), bands)

  label_w <- max(nchar(vapply(bands, function(b) b$label, character(1))))
  delta_lines <- vapply(bands, function(b) {
    padded <- sprintf(paste0("%-", label_w + 1L, "s"), b$label)
    sprintf("%s  %s (%s → %s)", fmt_pp(b$cur - b$pri), padded,
            fmt_pct(b$pri), fmt_pct(b$cur))
  }, character(1))

  # --- Peak detection (PHEV/HEV only; ≥ peak_min_lag periods since peak, within 2 windows) ---
  peak_min_lag  <- if (is_quarterly) 2L else 6L
  peak_lookback <- 2L * window  # 8 quarters or 24 months

  peak_lines <- character(0)
  peak_for <- function(series, label) {
    win_start <- max(window + 1L, cur - (peak_lookback - 1L))
    idx <- win_start:cur
    vals <- series[idx]
    if (!any(is.finite(vals))) return(NULL)
    pk_local <- which.max(vals)
    pk_i <- idx[pk_local]
    since <- cur - pk_i
    if (since < peak_min_lag) return(NULL)
    if (!isTRUE(series[cur] < series[pk_i])) return(NULL)
    if (!isTRUE(series[pk_i] >= HYBRID_MIN_SHARE)) return(NULL)  # would print "peaked at 0.0%"
    pk_label  <- if (is_quarterly) .pt_short_quarter(periods[pk_i]) else periods[pk_i]
    lag_label <- if (is_quarterly) sprintf("%d quarters", since) else sprintf("%d months", since)
    sprintf("%s peaked at %s in %s (declining for %s).", label, fmt_pct(series[pk_i]), pk_label, lag_label)
  }
  peak_targets <- if (use_phev) {
    list(list(s = phev_s, l = "PHEV"), list(s = hev_s, l = "HEV"))
  } else {
    list(list(s = hev_s, l = "Hybrid"))
  }
  if (!hev_ok) peak_targets <- Filter(function(p) !(p$l %in% c("HEV", "Hybrid")), peak_targets)
  for (p in peak_targets) {
    line <- peak_for(p$s, p$l)
    if (!is.null(line)) peak_lines <- c(peak_lines, line)
  }

  # --- Crossover predictions (6-period linear TTM trend) ---
  cross_horizon     <- if (is_quarterly) 40L else 120L  # 10 years in either unit
  trend_period_word <- if (is_quarterly) "quarters" else "months"

  cross_lines <- character(0)
  trend <- function(series) {
    if (cur < 6L) return(NULL)
    idx <- (cur - 5L):cur
    x <- 0:5
    y <- series[idx]
    if (any(!is.finite(y))) return(NULL)
    m <- sum((x - mean(x)) * (y - mean(y))) / sum((x - mean(x))^2)
    list(slope = m, level = y[length(y)])
  }
  bev_t <- trend(bev_s)
  if (!is.null(bev_t) && isTRUE(bev_t$slope > 0)) {
    if (use_phev) {
      others <- list(list(l = "PHEV", s = phev_s), list(l = "HEV", s = hev_s),
                     list(l = "ICE",  s = ice_s))
    } else {
      hyb_ice <- pmax(0, 1 - bev_s - hev_s)
      others <- list(list(l = "Hybrid", s = hev_s), list(l = "ICE", s = hyb_ice))
    }
    if (!hev_ok) others <- Filter(function(o) !(o$l %in% c("HEV", "Hybrid")), others)
    crossings <- list()
    unreachable <- FALSE
    for (o in others) {
      ot <- trend(o$s)
      if (is.null(ot)) { unreachable <- TRUE; next }
      if (bev_t$level >= ot$level) next
      ds <- bev_t$slope - ot$slope
      if (!isTRUE(ds > 0)) { unreachable <- TRUE; next }
      p_ahead <- ceiling((ot$level - bev_t$level) / ds)
      if (p_ahead > cross_horizon) { unreachable <- TRUE; next }
      crossings[[length(crossings) + 1L]] <- list(label = o$l, periods = max(1L, p_ahead))
    }
    # Format a future period label from periods[cur] + n steps forward.
    fmt_future <- function(n) {
      raw <- .pt_add_months(periods[cur], if (is_quarterly) n * 3L else n)
      if (is_quarterly) .pt_month_label(raw, quarterly = TRUE) else raw
    }
    if (length(crossings) > 0L) {
      crossings <- crossings[order(vapply(crossings, function(x) x$periods, numeric(1)))]
      if (!unreachable) {
        n_cross <- length(crossings)
        largest_p <- crossings[[n_cross]]$periods
        for (j in seq_along(crossings)) {
          c1 <- crossings[[j]]
          ymd <- fmt_future(c1$periods)
          if (j == n_cross) {
            cross_lines <- c(cross_lines,
                             sprintf("If the changes from the last 6 %s continued linearly, %s would become the largest powertrain in %s.",
                                     trend_period_word, bev_label, ymd))
          } else if (largest_p - c1$periods > 2L) {
            cross_lines <- c(cross_lines,
                             sprintf("If the changes from the last 6 %s continued linearly, %s would overtake %s in %s.",
                                     trend_period_word, bev_label, c1$label, ymd))
          }
        }
      } else {
        for (c1 in crossings) {
          ymd <- fmt_future(c1$periods)
          cross_lines <- c(cross_lines,
                           sprintf("If the changes from the last 6 %s continued linearly, %s would overtake %s in %s.",
                                   trend_period_word, bev_label, c1$label, ymd))
        }
      }
    }
  }

  # --- Compose ---
  fmt_period <- if (is_quarterly) .pt_short_quarter else .pt_short_month
  flag   <- .pt_flag(country_label)
  header <- sprintf("%s %s - TTM Market Split", flag, country_label)
  window_line <- sprintf("%s–%s  vs  %s–%s",
                         fmt_period(periods[pri - window + 1L]), fmt_period(periods[pri]),
                         fmt_period(periods[cur - window + 1L]), fmt_period(periods[cur]))

  parts <- c(header, "", window_line, delta_lines)
  extras <- c(peak_lines, cross_lines)
  if (length(extras) > 0L) parts <- c(parts, "", extras)
  paste(parts, collapse = "\n")
}
