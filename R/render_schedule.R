# render_schedule.R — baute schedule.html + schedule.ics aus den fetch-*.yml crons
# und glich mit manifest.json ab (was wurde wann wirklich gefetcht).
#
# Seit Dezember 2026 läuft build_schedule() nirgends mehr: der Kalender steht im
# Quellen-Tab der Galerie (#sources), gebaut aus sources/schedule.json und
# sources/runs.json (scripts/build_schedule.py). Gelesen wird nur noch die
# FLAG/LABEL-Registry unten, von scripts/check_country_integration.py.
suppressPackageStartupMessages({
  library(yaml); library(jsonlite); library(stringr); library(lubridate); library(purrr)
})

FLAG <- c(
  albania="\U0001F1E6\U0001F1F1", argentina="\U0001F1E6\U0001F1F7", austria="\U0001F1E6\U0001F1F9", belgium="\U0001F1E7\U0001F1EA", brazil="\U0001F1E7\U0001F1F7", canada="\U0001F1E8\U0001F1E6",
  chile="\U0001F1E8\U0001F1F1", china="\U0001F1E8\U0001F1F3", colombia="\U0001F1E8\U0001F1F4", czechia="\U0001F1E8\U0001F1FF",
  denmark="\U0001F1E9\U0001F1F0", ecuador="\U0001F1EA\U0001F1E8", estonia="\U0001F1EA\U0001F1EA", germany="\U0001F1E9\U0001F1EA", finland="\U0001F1EB\U0001F1EE", france="\U0001F1EB\U0001F1F7",
  georgia="\U0001F1EC\U0001F1EA", greece="\U0001F1EC\U0001F1F7", ireland="\U0001F1EE\U0001F1EA", israel="\U0001F1EE\U0001F1F1",
  `hong-kong`="\U0001F1ED\U0001F1F0",
  italy="\U0001F1EE\U0001F1F9", italy_rental="\U0001F1EE\U0001F1F9", japan="\U0001F1EF\U0001F1F5",
  latvia="\U0001F1F1\U0001F1FB", lithuania="\U0001F1F1\U0001F1F9", luxembourg="\U0001F1F1\U0001F1FA", malaysia="\U0001F1F2\U0001F1FE",
  nepal="\U0001F1F3\U0001F1F5", indonesia="\U0001F1EE\U0001F1E9",
  thailand="\U0001F1F9\U0001F1ED",
  netherlands="\U0001F1F3\U0001F1F1", `new-zealand`="\U0001F1F3\U0001F1FF", norway="\U0001F1F3\U0001F1F4",
  paraguay="\U0001F1F5\U0001F1FE", peru="\U0001F1F5\U0001F1EA",
  poland="\U0001F1F5\U0001F1F1", portugal="\U0001F1F5\U0001F1F9", romania="\U0001F1F7\U0001F1F4", singapore="\U0001F1F8\U0001F1EC",
  `south-africa`="\U0001F1FF\U0001F1E6", `south-korea`="\U0001F1F0\U0001F1F7",
  spain="\U0001F1EA\U0001F1F8", sweden="\U0001F1F8\U0001F1EA", switzerland="\U0001F1E8\U0001F1ED", taiwan="\U0001F1F9\U0001F1FC", turkey="\U0001F1F9\U0001F1F7", uk="\U0001F1EC\U0001F1E7", ukraine="\U0001F1FA\U0001F1E6",
  uruguay="\U0001F1FA\U0001F1FE", usa="\U0001F1FA\U0001F1F8", vietnam="\U0001F1FB\U0001F1F3", acea="\U0001F1EA\U0001F1FA"
)

LABEL <- c(
  albania="Albania", argentina="Argentina", austria="Austria", belgium="Belgium", brazil="Brazil", canada="Canada", chile="Chile", china="China",
  colombia="Colombia", czechia="Czechia", denmark="Denmark", ecuador="Ecuador", estonia="Estonia", finland="Finland", france="France", georgia="Georgia", germany="Germany", greece="Greece", `hong-kong`="Hong Kong", ireland="Ireland", israel="Israel",
  italy="Italy", italy_rental="Italy (Rental)", japan="Japan",
  latvia="Latvia", lithuania="Lithuania", luxembourg="Luxembourg", malaysia="Malaysia", nepal="Nepal",
  netherlands="Netherlands", `new-zealand`="New Zealand", norway="Norway", paraguay="Paraguay", peru="Peru", poland="Poland",
  portugal="Portugal", romania="Romania", singapore="Singapore", `south-africa`="South Africa", `south-korea`="South Korea", spain="Spain", sweden="Sweden",
  switzerland="Switzerland", taiwan="Taiwan", turkey="T\u00fcrkiye", uk="UK", ukraine="Ukraine", uruguay="Uruguay", usa="USA", acea="ACEA (EU)",
  indonesia="Indonesia", thailand="Thailand", vietnam="Vietnam"
)

# Fallback-sicherer Lookup: LABEL/FLAG sind atomare benannte Vektoren, bei
# denen `x[["fehlt"]]` HART fehlschlägt ("subscript out of bounds") — ein
# `%||%` dahinter greift nie. Genau das hat nach dem Spain-Merge jeden
# build-manifest-Lauf gekillt, weil fetch-spain.yml einen neuen Slug in
# read_schedules() einführte, der hier fehlte. Ein unbekannter Slug darf den
# Schedule-Build nie wieder stoppen: er degradiert zu Slug-Text / "?".
lookup <- function(tbl, key, default) {
  v <- unname(tbl[key])
  if (length(v) == 0 || is.na(v)) default else v
}

# italy_rental erbt italy's cron-schedule, hat aber eigene Manifest-Einträge
SHARED_SCHEDULE <- list(italy_rental = "italy")

# ---- Cron-Parser -----------------------------------------------------------
parse_field <- function(field, lo, hi) {
  if (field == "*") return(lo:hi)
  parts <- strsplit(field, ",", fixed = TRUE)[[1]]
  out <- integer()
  for (p in parts) {
    if (grepl("-", p, fixed = TRUE)) {
      r <- as.integer(strsplit(p, "-", fixed = TRUE)[[1]])
      out <- c(out, r[1]:r[2])
    } else {
      out <- c(out, as.integer(p))
    }
  }
  sort(unique(out))
}

parse_cron <- function(expr) {
  f <- strsplit(trimws(expr), "\\s+")[[1]]
  if (length(f) != 5) return(NULL)
  list(
    minute = parse_field(f[1], 0, 59),
    hour   = parse_field(f[2], 0, 23),
    dom    = parse_field(f[3], 1, 31),
    month  = parse_field(f[4], 1, 12)
  )
}

# ---- Schedules aus Workflow-Dateien lesen ---------------------------------
read_schedules <- function(workflow_dir = ".github/workflows") {
  files <- list.files(workflow_dir, pattern = "^fetch-.+\\.yml$", full.names = TRUE)
  out <- list()
  for (f in files) {
    slug <- sub("^fetch-(.+)\\.yml$", "\\1", basename(f))
    y <- tryCatch(yaml::read_yaml(f), error = function(e) NULL)
    if (is.null(y)) next
    # `on:` wird von yaml manchmal als TRUE geparst (YAML-Bool)
    # yaml::read_yaml parst die `on:`-Key in GH-Workflows als Logical TRUE
    on_block <- y[["on"]]; if (is.null(on_block)) on_block <- y[["TRUE"]]
    sched <- on_block$schedule
    if (is.null(sched)) next
    crons <- map(sched, ~ parse_cron(.x$cron)) |> compact()
    if (length(crons) == 0) next
    out[[slug]] <- crons
  }
  # Sibling-Schedules anhängen (italy_rental erbt von italy)
  for (child in names(SHARED_SCHEDULE)) {
    parent <- SHARED_SCHEDULE[[child]]
    if (!is.null(out[[parent]])) out[[child]] <- out[[parent]]
  }
  out
}

# ---- Manifest: wann wurde tatsächlich gefetcht? ---------------------------
read_actual_fetches <- function(manifest_path = "manifest.json") {
  if (!file.exists(manifest_path)) return(list())
  m <- jsonlite::read_json(manifest_path, simplifyVector = TRUE)
  if (is.null(m$images) || nrow(m$images) == 0) return(list())
  df <- unique(m$images[, c("country_slug", "date")])
  df$date <- as.Date(df$date)
  split(df$date, df$country_slug)
}

# ---- Pro (slug, calendar_month): welche Tage hat cron + reale Fetches? ----
expand_for_month <- function(schedules, year, month) {
  days_in_month <- as.integer(format(
    as.Date(sprintf("%04d-%02d-01", year, month)) %m+% months(1) - days(1), "%d"
  ))
  out <- list()
  for (slug in names(schedules)) {
    rows <- list()
    for (cr in schedules[[slug]]) {
      if (!(month %in% cr$month)) next
      doms <- cr$dom[cr$dom <= days_in_month]
      for (d in doms) for (h in cr$hour) {
        rows[[length(rows) + 1]] <- list(day = d, hour = h, minute = min(cr$minute))
      }
    }
    if (length(rows) > 0) {
      df <- do.call(rbind, lapply(rows, as.data.frame))
      df <- df[!duplicated(df[, c("day", "hour", "minute")]), , drop = FALSE]
      df <- df[order(df$day, df$hour, df$minute), , drop = FALSE]
      out[[slug]] <- df
    }
  }
  out
}

# ---- Status pro Chip -------------------------------------------------------
# Status-Codes: "done", "today", "missed", "skip", "pending"
chip_status <- function(slug, day_date, hour, actual_fetches, today) {
  fetched_days <- actual_fetches[[slug]]
  # Schedule-Slugs kommen aus Workflow-Dateinamen (fetch-new-zealand.yml →
  # "new-zealand"), Manifest-Slugs aus dem Ländernamen ("new_zealand").
  if (is.null(fetched_days)) fetched_days <- actual_fetches[[gsub("-", "_", slug)]]
  fetched_this_month <- !is.null(fetched_days) &&
    any(format(fetched_days, "%Y-%m") == format(day_date, "%Y-%m"))
  on_this_day <- !is.null(fetched_days) && day_date %in% fetched_days

  if (on_this_day)              return("done")
  if (day_date == today)        return(if (fetched_this_month) "skip" else "today")
  if (day_date <  today) {
    return(if (fetched_this_month) "skip" else "missed")
  }
  # future
  if (fetched_this_month) "skip" else "pending"
}

# ---- HTML-Rendering --------------------------------------------------------
render_html <- function(year, month, schedules, actual_fetches, today = Sys.Date(),
                        window = NULL) {
  month_start <- as.Date(sprintf("%04d-%02d-01", year, month))
  days_n <- as.integer(format(month_start %m+% months(1) - days(1), "%d"))
  # Monday-first; ISO wday: Mon=1..Sun=7
  first_wday <- as.integer(format(month_start, "%u"))
  lead_blanks <- first_wday - 1L

  per_slug <- expand_for_month(schedules, year, month)

  # Für jeden Tag: chips sammeln
  chips_for_day <- function(d) {
    day_date <- month_start + (d - 1)
    rows <- list()
    for (slug in names(per_slug)) {
      sub <- per_slug[[slug]][per_slug[[slug]]$day == d, , drop = FALSE]
      if (nrow(sub) == 0) next
      # innerhalb eines Slugs: nur erster Slot pro Tag als Chip
      r <- sub[1, ]
      st <- chip_status(slug, day_date, r$hour, actual_fetches, today)
      rows[[length(rows) + 1]] <- list(
        slug = slug, hour = r$hour, minute = r$minute, status = st
      )
    }
    # Sortieren nach Uhrzeit (top=früh, bottom=spät)
    if (length(rows) > 0) {
      rows <- rows[order(sapply(rows, function(x) x$hour * 60 + x$minute))]
    }
    rows
  }

  # Tile-HTML
  tile_html <- function(d) {
    day_date <- month_start + (d - 1)
    chips <- chips_for_day(d)
    is_today <- day_date == today
    cls <- c("day", if (day_date < today) "past", if (is_today) "today",
             if (day_date > today) "future")
    show_time <- length(chips) <= 4
    chip_html <- if (length(chips) == 0) "" else paste(map_chr(chips, function(c) {
      label <- lookup(LABEL, c$slug, c$slug); flag <- lookup(FLAG, c$slug, "?")
      time_label <- sprintf("%02d:%02d", c$hour, c$minute)
      badge <- if (c$slug == "italy_rental") '<span class="rb">R</span>' else ""
      time_span <- if (show_time) sprintf('<span class="t">%s</span>', time_label) else ""
      sprintf(
        '<span class="chip s-%s" title="%s &middot; %s UTC">%s%s%s</span>',
        c$status, label, time_label, flag, badge, time_span
      )
    }), collapse = "")
    sprintf(
      '<div class="%s"><div class="dn">%d</div><div class="chips">%s</div></div>',
      paste(cls, collapse = " "), d, chip_html
    )
  }

  blanks <- paste(rep('<div class="day blank"></div>', lead_blanks), collapse = "")
  cells  <- paste(map_chr(1:days_n, tile_html), collapse = "")

  month_name <- format(month_start, "%B %Y")

  # Only link to a month this build actually writes. build_schedule() emits a
  # three-month window (prev/curr/next), so an unconditional link walks the
  # reader either into a 404 or into a stranded archive from an older run --
  # both of which look like the site is broken. `window` is the list of months
  # that exist; NULL keeps the old unconditional behaviour for other callers.
  nav_link <- function(d, label, arrow_before) {
    fn <- sprintf("schedule-%04d-%02d.html",
                  as.integer(format(d, "%Y")), as.integer(format(d, "%m")))
    text <- if (arrow_before) paste0("&larr; ", label) else paste0(label, " &rarr;")
    in_window <- is.null(window) || format(d, "%Y-%m") %in% window
    if (in_window) sprintf('<a href="%s">%s</a>', fn, text)
    else sprintf('<span class="off">%s</span>', text)
  }
  nav_prev <- nav_link(month_start %m-% months(1), "prev", TRUE)
  nav_next <- nav_link(month_start %m+% months(1), "next", FALSE)

  sprintf('<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>Schedule &middot; %s</title>
<link rel="stylesheet" href="assets/theme.css">
<style>
  /* Palette and type come from assets/theme.css, generated out of
     index.html by scripts/build_theme.py (#221). This page used to carry its
     own dark theme — a third copy of the design, one click from the redesigned
     gallery. Everything below is calendar layout only; add colours as tokens,
     never as hex, or this drifts again. */
  body { padding:16px; }
  header { display:flex; align-items:center; justify-content:space-between;
           margin-bottom:12px; gap:12px; flex-wrap:wrap; }
  h1 { font-size:22px; margin:0; }
  .nav a { color:var(--muted); padding:4px 10px; border:1px solid var(--line);
           border-radius:var(--radius); margin-left:4px; font-size:13px; }
  .nav a:hover { color:var(--accent); border-color:var(--accent);
                 text-decoration:none; }
  /* Edge of the rendered window: shown so the control stays in place,
     but not a link, because the target month is not built. */
  .nav .off { color:var(--muted-2); padding:4px 10px;
              border:1px solid var(--line); border-radius:var(--radius);
              margin-left:4px; font-size:13px; opacity:0.45; }
  .grid { display:grid; grid-template-columns:repeat(7,1fr); gap:4px; }
  .dow { font-size:11px; text-transform:uppercase; color:var(--muted-2);
         text-align:left; padding:4px 6px; letter-spacing:0.5px; }
  .day { background:var(--surface); border:1px solid var(--line);
         border-radius:var(--radius);
         min-height:96px; padding:6px; display:flex; flex-direction:column; gap:4px; }
  .day.blank { background:transparent; border:none; }
  .day.past { opacity:0.85; }
  .day.today { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent); }
  .dn { font-size:12px; color:var(--muted-2); font-weight:500; }
  .day.today .dn { color:var(--accent); font-weight:700; }
  .chips { display:flex; flex-wrap:wrap; gap:3px; align-content:flex-start; }
  .chip { display:inline-flex; align-items:center; gap:3px;
          padding:1px 5px; border-radius:var(--radius); font-size:13px; line-height:1.4;
          border:1px solid transparent; }
  .chip .t { font-size:10px; color:var(--muted-2); font-variant-numeric:tabular-nums; }
  .chip .rb { font-size:8px; background:var(--surface-3); color:var(--muted);
              padding:0 3px; border-radius:var(--radius); margin-left:-2px; }
  /* Status colours: washes carry dark text on the light ground, the same way
     the threshold cells in the gallery do. (No apostrophes in here — this
     whole template is a single-quoted R string.) */
  .s-done    { background:var(--ok-wash);     border-color:var(--ok);     color:var(--ok); }
  .s-today   { background:transparent;        border-color:var(--accent); border-style:dashed; }
  .s-missed  { background:var(--danger-wash); border-color:var(--danger); color:var(--danger); }
  .s-skip    { background:transparent; opacity:0.45; }
  .s-pending { background:transparent;        border-color:var(--line-2); border-style:dashed; }
  .legend { font-size:11px; color:var(--muted); margin-top:14px; display:flex; gap:14px;
            flex-wrap:wrap; }
  .legend .chip { font-size:11px; }
  @media (max-width:640px) {
    body { padding:8px; }
    .day { min-height:64px; padding:4px; }
    .chip { font-size:11px; padding:1px 3px; }
    .chip .t { display:none; }
    .dn { font-size:10px; }
  }
</style>
</head><body>
<header>
  <h1>%s</h1>
  <div class="nav">
    %s
    <a href="schedule.html">today</a>
    %s
    <a href="schedule.ics">.ics</a>
  </div>
</header>
<div class="grid">
  <div class="dow">Mo</div><div class="dow">Tu</div><div class="dow">We</div>
  <div class="dow">Th</div><div class="dow">Fr</div><div class="dow">Sa</div><div class="dow">Su</div>
  %s%s
</div>
<div class="legend">
  <span><span class="chip s-done">done</span> fetched</span>
  <span><span class="chip s-today">today</span> scheduled today</span>
  <span><span class="chip s-pending">pending</span> upcoming</span>
  <span><span class="chip s-skip">skip</span> already fetched, slot would re-run</span>
  <span><span class="chip s-missed">missed</span> slot passed, no fetch</span>
  <span style="margin-left:auto">generated %s UTC</span>
</div>
</body></html>',
    month_name, month_name, nav_prev, nav_next, blanks, cells,
    format(Sys.time(), tz = "UTC", "%Y-%m-%d %H:%M")
  )
}

`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a

# ---- iCal ------------------------------------------------------------------
render_ics <- function(year, month, schedules, n_months = 3) {
  lines <- c(
    "BEGIN:VCALENDAR", "VERSION:2.0",
    "PRODID:-//LeRaffl-Gallery//Schedule//EN",
    "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
    "X-WR-CALNAME:LeRaffl Fetch Schedule"
  )
  start <- as.Date(sprintf("%04d-%02d-01", year, month))
  end   <- start %m+% months(n_months)
  d <- start
  while (d < end) {
    y <- as.integer(format(d, "%Y")); m <- as.integer(format(d, "%m"))
    dd <- as.integer(format(d, "%d"))
    for (slug in names(schedules)) {
      for (cr in schedules[[slug]]) {
        if (!(m %in% cr$month)) next
        if (!(dd %in% cr$dom)) next
        for (h in cr$hour) {
          mn <- min(cr$minute)
          dt <- sprintf("%04d%02d%02dT%02d%02d00Z", y, m, dd, h, mn)
          uid <- sprintf("%s-%s@leraffl-gallery", slug, dt)
          lines <- c(lines,
            "BEGIN:VEVENT",
            paste0("UID:", uid),
            paste0("DTSTAMP:", format(Sys.time(), tz="UTC", "%Y%m%dT%H%M%SZ")),
            paste0("DTSTART:", dt),
            paste0("DURATION:PT15M"),
            paste0("SUMMARY:", lookup(LABEL, slug, slug), " fetch"),
            "END:VEVENT"
          )
        }
      }
    }
    d <- d + 1
  }
  lines <- c(lines, "END:VCALENDAR")
  paste(lines, collapse = "\r\n")
}

# ---- Main ------------------------------------------------------------------
build_schedule <- function(out_html = "schedule.html", out_ics = "schedule.ics",
                           year = NULL, month = NULL) {
  today <- Sys.Date()
  if (is.null(year))  year  <- as.integer(format(today, "%Y"))
  if (is.null(month)) month <- as.integer(format(today, "%m"))

  schedules <- read_schedules()
  actual    <- read_actual_fetches()

  # Aktuellen Monat als schedule.html, plus prev/curr/next als datierte Aliase.
  # Das Fenster wird vorab berechnet, damit jede Seite weiss, welche Nachbarn
  # es wirklich gibt, und nicht ins Leere verlinkt.
  base_d  <- as.Date(sprintf("%04d-%02d-01", year, month))
  offsets <- -1:1
  window  <- vapply(offsets,
                    function(off) format(base_d %m+% months(off), "%Y-%m"),
                    character(1))

  write(render_html(year, month, schedules, actual, today, window), out_html)

  for (off in offsets) {
    d <- base_d %m+% months(off)
    y2 <- as.integer(format(d, "%Y")); m2 <- as.integer(format(d, "%m"))
    fn <- sprintf("schedule-%04d-%02d.html", y2, m2)
    write(render_html(y2, m2, schedules, actual, today, window), fn)
  }

  write(render_ics(year, month, schedules, n_months = 3), out_ics)
  invisible(TRUE)
}

if (sys.nframe() == 0 && !interactive()) {
  build_schedule()
}
