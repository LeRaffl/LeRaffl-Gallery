# Plot constructors for the four country charts.
# `meta` is expected to be a list with: country, country_label, flag_img,
# qr_img (optional QR code), entire_caption, social_caption, and
# reg_word/reg_Word ("new" / "used-import" / "first" — the registration type the
# extrapolation plots label; defaults to "new" when absent; "first" for the
# FIRST_REG_SOURCES in render_country.R) and reg_noun/reg_Noun
# ("registrations" / "sales" / "imports"; defaults to "registrations").
# `fit` is the result of fit_history().
# `df` is the full loaded data.
#
# Flags and QR codes are NOT added inside these functions — they are composited
# into the chart HEADER (title/subtitle row) by save_one() in render_country.R
# via gtable manipulation, so they appear above the panel, not inside it.

suppressPackageStartupMessages({
  library(ggplot2); library(scales); library(grid); library(ggtext); library(viridis)
})

# Registration-type wording, defaulting to "new" so a meta list built by any
# other caller keeps the pre-Used-variant labels instead of rendering a blank.
reg_word <- function(meta) if (is.null(meta$reg_word)) "new" else meta$reg_word
reg_Word <- function(meta) if (is.null(meta$reg_Word)) "New" else meta$reg_Word
# Word in front of "ICE in" on the trajectory chart; defaults to reg_Word.
# First-registration sources (FIRST_REG_SOURCES in render_country.R) set
# "First-registration" because "First ICE in" would misread.
reg_ice_Word <- function(meta) if (is.null(meta$reg_ice_Word)) reg_Word(meta) else meta$reg_ice_Word
# Legend entry of the fitted curve on the BEV extrapolation chart. The fit's
# internal Type level is always "New Registrations"; it is shown as such
# unless meta$reg_legend overrides it (FIRST_REG_SOURCES: "First Registrations";
# SALES_SOURCES / IMPORT_SOURCES: "New Sales" / "New Imports").
# waiver() is ggplot's default, so every other chart is untouched.
extrap_legend_labels <- function(meta) {
  if (is.null(meta$reg_legend)) return(waiver())
  function(x) ifelse(x == "New Registrations", meta$reg_legend, x)
}
# What is counted: "registrations" (default), "sales" or "imports" (see
# SALES_SOURCES / IMPORT_SOURCES in render_country.R, #283).
reg_noun <- function(meta) if (is.null(meta$reg_noun)) "registrations" else meta$reg_noun
reg_Noun <- function(meta) if (is.null(meta$reg_Noun)) "Registration" else meta$reg_Noun

# Display label for the BEV column, defaulting to "BEV". Sources whose
# BEV column actually combines BEV+PHEV (ACEA's Commercial Vehicle release —
# see docs/architecture/38-source-acea-cv.md) set meta$bev_label = "EV" in
# render_country.R so the chart doesn't claim a pure-BEV split it doesn't
# have. The internal aes()/factor values driving the geoms stay "BEV"
# everywhere — only the *displayed* text changes.
bev_label <- function(meta) if (is.null(meta$bev_label)) "BEV" else meta$bev_label

# Which kind of vehicle a chart shows, spelled out IN THE TITLE ("Austria:
# New Cars", "Austria: New Vans") instead of leaving it to the footnote —
# requested by a reader; the headline (Whole) series used to carry no label.
# The wording is the same as in the gallery UI: VARIANT_DISPLAY in index.html
# ("New Cars", "New Heavy Trucks", "Used Cars (imports)", …). Keep the two in
# step, and the variant table in docs/architecture/09-glossary.md.
# This map holds the vehicle kind WITHOUT "New"; unknown variants (Custom,
# Wholesale, …) fall back to their own name and never get a prefix.
VEHICLE_LABELS <- c(
  Whole = "Cars", Private = "Private Cars", Industry = "Company Cars",
  Rental = "Rental Cars", NonRental = "Non-rental Cars",
  Vans = "Vans", HDV = "Heavy Trucks", Buses = "Buses", Pickups = "Pickups",
  `2-Wheelers` = "2-Wheelers", `3-Wheelers` = "3-Wheelers", `4-Wheelers` = "4-Wheelers"
)
USED_LABELS <- c(Used = "Used Cars (imports)", Resale = "Used Cars (all registrations)")

# Vehicle kind without new/used wording: "Cars", "Vans" (Used/Resale: "Cars").
vehicle_base <- function(variant) {
  if (variant %in% names(USED_LABELS)) return("Cars")
  if (variant %in% names(VEHICLE_LABELS)) unname(VEHICLE_LABELS[variant]) else variant
}
# Full label as in the UI: "New Cars", "Used Cars (imports)". new_prefix =
# FALSE drops the "New" for sources whose series are FIRST registrations
# including imported used vehicles (FIRST_REG_SOURCES in render_country.R),
# where "New Cars" would be wrong.
vehicle_label <- function(variant, new_prefix = TRUE) {
  if (variant %in% names(USED_LABELS)) return(unname(USED_LABELS[variant]))
  if (new_prefix && variant %in% names(VEHICLE_LABELS)) paste("New", vehicle_base(variant)) else vehicle_base(variant)
}

# "Austria: New Cars" — the scope at the END of a title, after a colon (TTM
# and timer charts). with_reg = TRUE gives the bare kind ("Austria: Cars")
# and is only the fallback of reg_scope() below.
# Without meta$vehicle_label (older callers) it is just the country label.
title_scope <- function(meta, with_reg = FALSE) {
  if (is.null(meta$vehicle_label)) return(meta$country_label)
  lab <- if (with_reg && !is.null(meta$vehicle_base)) meta$vehicle_base else meta$vehicle_label
  paste0(meta$country, ": ", lab)
}

# The extrapolation charts name what is counted, so the vehicle kind goes
# INTO that phrase instead of behind a colon: "new car registrations in
# Austria", "new heavy truck registrations in Germany", "used-import car
# registrations in Netherlands", "new vehicle sales in USA", "first vehicle
# registrations in Georgia". Singular forms, one per variant. Resale is ""
# because its reg_word already is "used-car". A variant without an entry
# (Custom, Wholesale, …) falls back to "new registrations in <Country>: <Variant>".
VEHICLE_SINGULAR <- c(
  Whole = "car", Private = "private car", Industry = "company car",
  Rental = "rental car", NonRental = "non-rental car",
  Vans = "van", HDV = "heavy truck", Buses = "bus", Pickups = "pickup",
  `2-Wheelers` = "2-wheeler", `3-Wheelers` = "3-wheeler", `4-Wheelers` = "4-wheeler",
  Used = "car", Resale = ""
)
vehicle_singular <- function(variant) {
  if (variant %in% names(VEHICLE_SINGULAR)) unname(VEHICLE_SINGULAR[variant]) else NULL
}
reg_scope <- function(meta) {
  kind <- meta$vehicle_singular
  if (is.null(kind))
    return(paste0(reg_word(meta), " ", reg_noun(meta), " in ", title_scope(meta, with_reg = TRUE)))
  paste0(reg_word(meta), if (nzchar(kind)) paste0(" ", kind) else "", " ", reg_noun(meta),
         " in ", meta$country)
}

# Does this country/variant's source actually split plug-in hybrids out?
#
# The same principle as bev_label() above, applied to the other end of the
# chart. Where a source publishes a single combined hybrid figure, the pipeline
# parks it in HEV and leaves PHEV/EREV empty (the Türkiye/Georgia/Colombia/
# Malaysia convention; ACEA's CV release instead folds PHEV into BEV). compute_shares()
# then reads that empty column as 0, so the trajectory plot drew a PHEV curve,
# ribbon, points and legend entry pinned at exactly zero — presenting *absent*
# data as a *measured* zero, which is the chart-level twin of the "no-split fuel
# column → leave empty, never 0.0" invariant in AGENTS.md.
#
# When this is FALSE the PHEV series is omitted from plot_ice_bev_phev()
# entirely and the title says "<BEV> / ICE" rather than "<BEV> / ICE / PHEV".
# Nothing about the fit changes — hybrids stay inside ICE exactly as before, so
# ICE/BEV parameters, thresholds and durations are untouched and countries stay
# comparable. The footnote already on these charts explains where hybrids went.
#
# Set from the data in render_country.R, never from a country list: which
# sources split PHEV changes over time (Malaysia's feed gained
# plug_in_hybrid_petrol around 2024), and a hardcoded list would rot.
has_phev_split <- function(meta) if (is.null(meta$has_phev_split)) TRUE else isTRUE(meta$has_phev_split)

TTM_FUEL_COLORS <- c(
  BEV      = "#00ff2c",
  EV       = "#00ff2c",   # same green as BEV — ACEA CV's combined BEV+PHEV bucket, see bev_label()
  PHEV     = "#00bdfe",
  EREV     = "#1976d2",
  HEV      = "#ffd300",
  Hybrid   = "#ffd300",   # combined PHEV+HEV+MHEV bucket (see compute_ttm_long)
  MHEV     = "#c4a000",
  ICE      = "#692500",
  Petrol   = "#502900",
  Diesel   = "#914700",
  Gas      = "#8a7253",
  CNG      = "#a89071",
  LPG      = "#bfa890",
  Flexfuel = "#6b4423",
  Ethanol  = "#7a5530",
  Other    = "#3c2f2f"
)
TRAJ_COLORS <- c(BEV = "#00ff2c", PHEV = "#00bdfe", ICE = "#692500")

# ── Flag / QR constants (used by save_one in render_country.R) ───────────────
# Height is fixed so every flag fits the header row; width is computed per-flag
# from the image's actual aspect ratio (so 2:3, 1:2, 1:1 flags all look right).
FLAG_H_IN  <- 0.90   # flag height — sized to sit in the title+subtitle area
FLAG_MAX_W <- 2.00   # cap for very wide flags
FLAG_M_IN  <- 0.10   # margin from right edge of header
QR_GAP_IN  <- 0.10   # gap between flag left edge and QR right edge
# QR side = FLAG_H_IN (square, same height as flag) — computed in save_one

# 1) TTM stacked bar plot
plot_ttm_shares <- function(ttm_long, meta) {
  if (is.null(ttm_long) || nrow(ttm_long) == 0) return(NULL)
  # Year-boundary ticks: prefer real January periods (avoids "Dec 2018" and
  # "Jan 2019" appearing side-by-side when the TTM series starts in December).
  # Quarterly data never has a January, so fall back to first-of-year there.
  if (any(substr(ttm_long$month, 6, 7) == "01")) {
    is_year_start <- substr(ttm_long$month, 6, 7) == "01"
  } else {
    yr <- substr(ttm_long$month, 1, 4)
    is_year_start <- ttm_long$month %in% unname(tapply(ttm_long$month, yr, min))
  }
  ggplot(ttm_long, aes(x = month, y = value, fill = type)) +
    geom_bar(stat = "identity", position = "stack", width = 1) +
    geom_vline(
      data = unique(ttm_long[is_year_start, ]),
      aes(xintercept = numeric_month - 0.5), color = "gray40", linetype = "dashed"
    ) +
    geom_hline(yintercept = c(0.25, 0.5, 0.75), color = "gray40", linetype = "dashed") +
    scale_x_discrete(
      breaks = unique(ttm_long$month[is_year_start]),
      labels = function(x) format(as.Date(paste0(substr(x, 1, 4), "-01-01")), "%b %Y")
    ) +
    scale_y_continuous(labels = scales::percent_format(scale = 100), expand = c(0, 0),
                       sec.axis = sec_axis(~ ., name = "Trailing 12 Months Market Share",
                                           labels = scales::percent_format(scale = 100))) +
    scale_fill_manual(name = "Fuel Type", values = TTM_FUEL_COLORS, drop = FALSE) +
    labs(title = paste0("12-Month Trailing Market Shares by Fuel Type in ", title_scope(meta)),
         y = "Trailing 12 Months Market Share", x = "Jahre",
         caption = meta$entire_caption) +
    theme_minimal() +
    theme(axis.text.x = element_text(angle = 45, hjust = 1), axis.title.x = element_blank(),
          plot.title = element_text(size = 14, face = "bold"),
          legend.position = c(0.05, 0.95), legend.justification = c(0, 1),
          legend.background = element_rect(fill = "white", color = "gray90", size = 0.5),
          legend.key = element_rect(fill = NA, color = NA), legend.key.height = unit(0.2, "cm"),
          plot.caption = element_markdown(hjust = 0))
}

# ── "expected time …" line of the two trajectory charts ─────────────────────
# The rankings and the World Map leave out a curve whose projected 80 % year
# moved more than 25 years across the last re-fits (FIT_UNSETTLED_SWING in
# assets/fit_core.js; the gallery tags it "Volatile curve"). The chart must not
# print a figure for it either: short series gave "141 years", and a curve that
# never crosses the level gave "-Inf years NaN months". The same goes for a
# curve the gallery calls collapsed ("Unreliable fit"): it falls, or it jumps
# from 10 % to 80 % in under 3 years without the data being anywhere near 80 %.
FIT_UNSETTLED_SWING <- 25   # these three mirror assets/fit_core.js
FIT_COLLAPSE_SPAN <- 3
FIT_COLLAPSE_OBS <- 0.80
fit_collapsed <- function(fit) {
  v1 <- fit$v1; v2 <- fit$v2
  if (!isTRUE(is.finite(v1) && v1 < 0 && is.finite(v2) && v2 > 0)) return(TRUE)
  z <- function(p) (log(1 - p) / v1)^(1 / v2)
  isTRUE(z(0.80) - z(0.10) < FIT_COLLAPSE_SPAN) && !isTRUE(fit$ttm_bev_share >= FIT_COLLAPSE_OBS)
}
transition_text <- function(fit, years, what) {
  swing <- if (is.null(fit$refit_swing) || is.na(fit$refit_swing)) Inf else fit$refit_swing
  if (!is.finite(years) || swing > FIT_UNSETTLED_SWING || fit_collapsed(fit))
    return(paste0("time for ", what, ": can't be estimated reliably yet"))
  months <- round(12 * years)   # in months first, or 1.97 years reads "1 years 12 months"
  paste0("expected time for ", what, ": ", months %/% 12, " years ", months %% 12, " months")
}

# 2) Time-to-transition curve
plot_timer <- function(fit, meta) {
  ts <- fit$timer_short
  if (is.null(ts) || nrow(ts) == 0) return(NULL)
  ymax_top <- ts$BEV_time[length(ts$BEV_time)] * 2
  ggplot(ts, aes(x = year)) +
    geom_line(aes(y = BEV_time, col = paste0(bev_label(meta), " share to rise from 20% to 80% market share")), lwd = 1) +
    geom_line(aes(y = ICE_time, col = "ICE share to fall from 80% to 20% market share"), lwd = 1) +
    scale_x_continuous(
      breaks = seq(fit$verschiebung, fit$extrapol, 1),
      labels = function(x) paste0("Jan ", x + 1)
    ) +
    scale_y_continuous(name = "Number of years expected", limits = c(0, ymax_top)) +
    labs(title = paste0("Expected transition time in ", title_scope(meta)),
         subtitle = "Each point in time marks what the expectation was at the time",
         caption = meta$social_caption, x = " ") +
    theme_minimal() +
    scale_color_manual(values = c("#33FF3B", "darkblue", "lightblue", "#FF5733"),
                       name = "expected time for") +
    theme(plot.title = element_text(face = "bold", size = rel(1.5)),
          plot.subtitle = element_text(size = rel(1.2), color = "black", lineheight = 0.3),
          axis.text = element_text(size = rel(0.9)),
          axis.title = element_text(size = rel(1.1)),
          legend.position = "bottom", legend.direction = "horizontal",
          legend.title = element_text(size = rel(1.1)), legend.text = element_text(size = rel(1)),
          legend.key.width = unit(0.6, "cm"), legend.key.height = unit(0.6, "cm"),
          plot.caption = element_markdown(hjust = 0, size = rel(0.9)))
}

# ── Estimated monthly points (time_interval "monthly_est") ──────────────────
# A monthly row whose values are partly spread from an annual figure keeps its
# normal colour but is drawn HOLLOW — the same "hollow = provisional" reading
# the gallery already uses for provisional tags (docs/architecture/61). The
# legend gets one extra entry, and only when such points exist. Without any
# estimated row this returns exactly the single geom_point it replaces, so
# every other chart is unchanged.
ESTIMATED_POINT_LABEL <- "Monthly (estimated from annual data)"

estimated_point_layers <- function(data, mapping, size, hollow_shape = 21) {
  est <- if ("estimated" %in% names(data)) data$estimated %in% TRUE else rep(FALSE, nrow(data))
  if (!any(est)) return(geom_point(data = data, mapping, size = size))
  hollow_map <- mapping
  hollow_map$fill <- ESTIMATED_POINT_LABEL
  hollow_map$shape <- NULL
  list(
    geom_point(data = data[!est, , drop = FALSE], mapping, size = size[!est]),
    geom_point(data = data[est, , drop = FALSE], hollow_map, size = size[est],
               shape = hollow_shape, stroke = 1,
               show.legend = c(colour = FALSE, shape = FALSE, fill = TRUE)),
    scale_fill_manual(name = NULL, values = setNames("white", ESTIMATED_POINT_LABEL),
                      guide = guide_legend(order = 99, override.aes = list(
                        shape = 21, colour = "grey25", size = 3, stroke = 1)))
  )
}

# ── Year axis of the two trajectory charts ──────────────────────────────────
# Labelled lines on the round years (Jan 2015, 2020, 2025, …), thin unlabelled
# ones on every year between them, so a crossing can be read off to the year
# (reader request, 2026-09). The data's x is the calendar year minus one
# ("Jan 2020" sits at x = 2019), hence the breaks at 2014, 2019, … The breaks
# are fixed instead of counted from the fit, so every country has the same lines.
TRAJ_X_LIMITS <- c(2010, 2045)
TRAJ_YEAR_LINE <- element_line(colour = "grey85")   # the round years stand out
trajectory_x_scale <- function(fit) {
  x_max <- min(fit$extrapol, TRAJ_X_LIMITS[2])
  scale_x_continuous(breaks = seq(2014, x_max, 5),
                     minor_breaks = seq(TRAJ_X_LIMITS[1], x_max, 1),
                     labels = function(x) paste0("Jan ", x + 1),
                     limits = c(TRAJ_X_LIMITS[1], x_max))
}

# 3) BEV trajectory (single curve)
plot_bev_trajectory <- function(fit, meta) {
  germany <- fit$extrap; new_A <- fit$new_A; default_size <- 2

  p <- ggplot(germany, aes(x = x, y = BEV, color = Type)) +
    geom_ribbon(aes(ymin = BEV_lower, ymax = BEV_upper), fill = "grey", alpha = 0.5, color = NA) +
    geom_line(lwd = 1) + ylim(0, 1.1) +
    estimated_point_layers(new_A, aes(x = x, y = y, color = Quarter),
                           default_size + (new_A$overall - mean(new_A$overall)) / sd(new_A$overall),
                           hollow_shape = 21) +
    trajectory_x_scale(fit) +
    scale_y_continuous(breaks = seq(0, 1, 0.1), labels = unit_format(unit = "%", scale = 1e2)) +
    labs(title = paste0(bev_label(meta), " share of ", reg_scope(meta), " - an Extrapolation"),
         subtitle = transition_text(fit, fit$time_20_to_80,
                                    paste0(bev_label(meta), " to rise from 20% to 80%")),
         caption = meta$entire_caption, x = " ", y = paste0(bev_label(meta), " share")) +
    theme_minimal() +
    theme(
      panel.grid.major.x = TRAJ_YEAR_LINE,
      legend.position = c(0.97, 0.05), legend.justification = c("right", "bottom"),
      legend.background = element_rect(fill = "gray99"),
      plot.title = element_text(face = "bold", size = rel(1.5)),
      plot.subtitle = element_text(size = rel(1.2)),
      legend.text = element_text(size = rel(1)),
      axis.text = element_text(size = rel(0.9)),
      plot.caption = element_markdown(hjust = 0)
    ) +
    scale_color_manual(values = c("#FF5733","#FFC300","#33FF3B","#33A1FF","#B633FF","#FF33E9"), name = "Color",
                       labels = extrap_legend_labels(meta))

  p <- p + annotate("text", x = 2010, y = 1, label = paste0(reg_Word(meta), " ", reg_Noun(meta), " estimates in"),
                    size = rel(6), hjust = 0, vjust = 1, col = "red")
  counter <- 0
  repeat {
    row <- subset(germany, germany$x == 2024 + counter & germany$Type == "New Registrations")
    if (nrow(row) == 0) break
    if (!(round(row$BEV * 100, 1) < 100 & 1 - 0.05 * (counter + 1) > 0.1)) break
    p <- p + annotate("text", x = 2010 + 0.5, y = 1 - 0.05 * (counter + 1),
                      label = paste0("Jan ", 2025 + counter, ": ", round(row$BEV * 100, 1), "%"),
                      size = rel(5), hjust = 0, vjust = 1, col = "red")
    counter <- counter + 1
  }
  p
}

# 4) ICE / BEV / PHEV combined trajectory
plot_ice_bev_phev <- function(fit, df, meta) {
  germany <- fit$extrap; default_size <- 2

  # See has_phev_split() above: sources with no PHEV split get a two-curve
  # chart instead of a third curve flat at a zero they never measured.
  show_phev <- has_phev_split(meta)
  traj_keys <- if (show_phev) c("ICE","BEV","PHEV") else c("ICE","BEV")
  traj_labels <- c(ICE = "ICE", BEV = bev_label(meta), PHEV = "PHEV")
  traj_shapes <- c("ICE" = 15, "BEV" = 16, "PHEV" = 23)

  p <- ggplot(germany, aes(x = x, y = BEV, color = Type)) +
    geom_ribbon(aes(ymin = BEV_lower, ymax = BEV_upper), fill = TRAJ_COLORS[["BEV"]], alpha = 0.35, color = NA) +
    geom_line(aes(y = BEV, color = "BEV", shape = "BEV"), lwd = 1) +
    estimated_point_layers(fit$BEV, aes(x = x, y = y, color = "BEV", shape = "BEV"),
                           default_size + (fit$BEV$overall - mean(fit$BEV$overall)) / sd(fit$BEV$overall),
                           hollow_shape = 21) +
    geom_ribbon(aes(ymin = ICE_lower, ymax = ICE_upper), fill = TRAJ_COLORS[["ICE"]], alpha = 0.35, color = NA) +
    geom_line(aes(y = ICE, color = "ICE", shape = "ICE"), lwd = 1) +
    estimated_point_layers(fit$ICE, aes(x = x, y = y, color = "ICE", shape = "ICE"),
                           default_size + (fit$ICE$overall - mean(fit$ICE$overall)) / sd(fit$ICE$overall),
                           hollow_shape = 22)

  if (show_phev) {
    p <- p +
      geom_ribbon(aes(ymin = Hybrid_lower, ymax = Hybrid_upper), fill = TRAJ_COLORS[["PHEV"]], alpha = 0.35, color = NA) +
      geom_line(aes(y = Hybrid, color = "PHEV", shape = "PHEV"), lwd = 1) +
      # data MUST be fit$Hybrid (like the BEV/ICE point layers use fit$BEV /
      # fit$ICE): the size vector below is computed from fit$Hybrid, and
      # fit_history() drops rows the raw df keeps (historically: year == NA on
      # Austria's annual Vans/HDV rows) — mixing frames made ggplot abort with
      # "Aesthetics must be either length 1 or the same as the data".
      # fit$Hybrid$y == 1 − BEV − ICE == the same phev+erev share df carries.
      estimated_point_layers(fit$Hybrid, aes(x = x, y = y, color = "PHEV", shape = "PHEV"),
                             default_size + (fit$Hybrid$overall - mean(fit$Hybrid$overall)) / sd(fit$Hybrid$overall),
                             hollow_shape = 23)
  }

  p <- p +
    ylim(0, 1.1) +
    trajectory_x_scale(fit) +
    scale_y_continuous(breaks = seq(0, 1, 0.1), labels = unit_format(unit = "%", scale = 1e2)) +
    labs(title = paste0(bev_label(meta), if (show_phev) " / ICE / PHEV" else " / ICE",
                        " share of ", reg_scope(meta), " - an Extrapolation"),
         subtitle = transition_text(fit, fit$time_80_to_20, "ICE to drop from 80% to 20%"),
         caption = meta$entire_caption, x = " ", y = paste0(reg_Word(meta), " ", reg_Noun(meta), " Share")) +
    theme_minimal() +
    theme(panel.grid.major.x = TRAJ_YEAR_LINE,
          axis.title = element_text(size = rel(1.2)), axis.text = element_text(size = rel(0.9)),
          plot.title = element_text(face = "bold", size = rel(1.5)),
          plot.subtitle = element_text(size = rel(1.2)),
          legend.position = c(0.97, 0.05), legend.justification = c("right", "bottom"),
          legend.background = element_rect(fill = "gray99"),
          legend.title = element_text(size = rel(1)), legend.text = element_text(size = rel(0.9)),
          plot.caption = element_markdown(hjust = 0, size = rel(0.9))) +
    scale_color_manual(name = "Legend", breaks = traj_keys,
                       labels = traj_labels[traj_keys],
                       values = TRAJ_COLORS) +
    scale_shape_manual(name = "Legend", breaks = traj_keys,
                       labels = traj_labels[traj_keys],
                       values = traj_shapes)

  p <- p + annotate("text", x = 2010, y = 0.9, label = paste0(reg_ice_Word(meta), " ICE in"),
                    size = rel(6), hjust = 0, vjust = 1, col = TRAJ_COLORS[["ICE"]])
  counter <- 0
  repeat {
    cond_row  <- subset(germany, germany$x == 2024 + counter - 1 & germany$Type == "New Registrations")
    label_row <- subset(germany, germany$x == 2024 + counter     & germany$Type == "New Registrations")
    if (nrow(cond_row) == 0 || nrow(label_row) == 0) break
    if (!(5 < round(cond_row$ICE * 100, 1) & 1 - 0.05 * (counter + 1) > 0.1)) break
    p <- p + annotate("text", x = 2010 + 0.5, y = 0.85 - counter * 0.05,
                      label = paste0("Jan ", 2024 + counter + 1, ": ", round(label_row$ICE * 100, 1), "%"),
                      size = rel(5), hjust = 0, vjust = 1, col = TRAJ_COLORS[["ICE"]])
    counter <- counter + 1
  }
  p
}
