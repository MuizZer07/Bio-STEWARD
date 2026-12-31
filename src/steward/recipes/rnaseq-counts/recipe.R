# Counts for each gene: DESeq2 in R, as the second check beside the Python recipe. Needs only DESeq2.
# Rscript --vanilla recipe.R JOB_FOLDER   (job files written by Steward; answers are written beside them)
suppressPackageStartupMessages(library(DESeq2))
here <- commandArgs(TRUE)[1]
read <- function(name) read.delim(file.path(here, name), check.names = FALSE, colClasses = "character", na.strings = character(), quote = "", encoding = "UTF-8")
path <- readLines(file.path(here, "table.txt"), encoding = "UTF-8")[1]
first <- sub("^\ufeff", "", readLines(path, 1, encoding = "UTF-8")); sep <- ""; for (s in c(";", ",", "\t")) if (grepl(s, first, fixed = TRUE)) sep <- s   # the same choice as recipe.py
head_ <- enc2utf8(scan(text = first, what = "", sep = sep, quote = "\"", quiet = TRUE, encoding = "UTF-8", na.strings = character()))
raw <- read.table(path, header = FALSE, skip = 1, sep = sep, quote = "\"", comment.char = "", row.names = NULL, na.strings = character(), encoding = "UTF-8", stringsAsFactors = FALSE,
  colClasses = c("character", rep(NA, length(strsplit(readLines(path, 2)[2], if (sep == "") "[ \t]+" else sep, fixed = sep != "")[[1]]) - 1)))
if (length(head_) == ncol(raw) - 1) head_ <- c("", head_)   # as R writes it: no name above the column of genes
if (length(head_) != ncol(raw)) stop("the first line of the table has ", length(head_), " names for ", ncol(raw), " columns")
colnames(raw) <- head_
samples <- read("samples.tsv"); comparisons <- read("comparisons.tsv"); runs <- read("runs.tsv"); most <- as.integer(readLines(file.path(here, "control.txt"))[1])
gone <- setdiff(samples$sample, colnames(raw)); if (length(gone)) stop("not a column of the table: ", paste(head(gone, 5), collapse = ", "))
m <- as.matrix(raw[, samples$sample]); genes <- as.character(raw[[1]]); n <- ave(seq_along(genes), genes, FUN = seq_along) - 1
rownames(m) <- ifelse(n > 0, paste0(genes, ".", n), genes)
if (!is.numeric(m) || anyNA(m) || any(m < 0) || any(m != round(m))) stop("the table does not hold whole counts; this recipe cannot use normalised values")
storage.mode(m) <- "integer"
fit <- function(x, group, few, donor = NULL) { if (few) x <- x[rowSums(x) >= 10, ]
  if (is.null(donor)) return(DESeq(DESeqDataSetFromMatrix(x, data.frame(group = factor(group)), ~group), quiet = TRUE))
  DESeq(DESeqDataSetFromMatrix(x, data.frame(donor = factor(donor), group = factor(group)), ~donor + group), quiet = TRUE) }   # each donor compared with themselves
compare <- function(d, case, control, alpha, shrink) { ct <- c("group", case, control); r <- results(d, contrast = ct, alpha = alpha)
  if (shrink) r$log2FoldChange <- suppressMessages(lfcShrink(d, contrast = ct, res = r, type = "normal", quiet = TRUE))$log2FoldChange
  r }
called <- function(r, fdr, fold) list(up = rownames(r)[which(r$padj < fdr & r$log2FoldChange > log2(fold))], down = rownames(r)[which(r$padj < fdr & r$log2FoldChange < -log2(fold))])
lev <- sort(unique(samples$group), method = "radix"); as_g <- function(x) sprintf("g%03d", match(x, lev)); group <- as_g(samples$group)   # the order R itself would take, with any group name allowed
donor <- if (is.null(samples$donor)) NULL else sprintf("d%03d", match(samples$donor, sort(unique(samples$donor), method = "radix")))
fits <- list(); out <- list()
for (k in seq_len(nrow(runs))) { run <- runs[k, ]; few <- run$filter == "yes"; found <- list()
  for (i in seq_len(nrow(comparisons))) { a <- as_g(comparisons$case[i]); b <- as_g(comparisons$control[i])
    part <- if (run$model == "one") rep(TRUE, length(group)) else group %in% c(a, b); key <- paste(run$filter, paste(which(part), collapse = " "))
    if (is.null(fits[[key]])) fits[[key]] <- fit(m[, part], group[part], few, donor[part])
    r <- compare(fits[[key]], a, b, as.numeric(run$alpha), run$shrink == "yes"); id <- comparisons$id[i]; found[[id]] <- called(r, as.numeric(run$fdr), as.numeric(run$fold))
    for (w in c("up", "down")) out[[length(out) + 1]] <- data.frame(run = k, measure = paste0(id, ".", w), value = length(found[[id]][[w]]))
    if (k == 1) write.csv(data.frame(gene = rownames(r), log2_fold_change = r$log2FoldChange, statistic = r$stat, p = r$pvalue, adjusted_p = r$padj), file.path(here, paste0(id, ".csv")), row.names = FALSE, na = "") }
  ids <- names(found); if (length(ids) > 1) for (p in combn(length(ids), 2, simplify = FALSE)) for (w in c("up", "down"))
    out[[length(out) + 1]] <- data.frame(run = k, measure = paste0(ids[p[1]], "+", ids[p[2]], ".", w), value = length(intersect(found[[p[1]]][[w]], found[[p[2]]][[w]])))
  cat(k, "of", nrow(runs), "settings done\n") }
a <- which(group == as_g(comparisons$case[1])); b <- which(group == as_g(comparisons$control[1])); run <- runs[1, ]; set.seed(1)
pick <- function(x, n) combn(length(x), n, function(i) x[i], simplify = FALSE); na <- length(a) %/% 2; nb <- (length(b) + 1) %/% 2
if (!is.null(donor)) { who <- sort(donor[a]); nd <- length(who) %/% 2   # exchange treated and untreated within half of the donors
  halves <- if (choose(length(who), nd) <= 5000) pick(who, nd) else lapply(seq_len(most), function(k) sample(who, nd))
  if (2 * nd == length(who) && choose(length(who), nd) <= 5000) halves <- Filter(function(h) who[1] %in% h, halves)   # of two halves of the same size, one
  halves <- halves[sample(length(halves), min(most, length(halves)))]
  sides <- lapply(halves, function(h) c(a[!(donor[a] %in% h)], b[donor[b] %in% h]))
} else if (choose(length(a), na) * choose(length(b), nb) <= 5000) { sides <- unlist(lapply(pick(a, na), function(p) lapply(pick(b, nb), function(q) c(p, q))), recursive = FALSE)
  same <- vapply(sides, function(s) { x <- sort(c(a, b)); if (!(x[1] %in% s)) s <- setdiff(x, s); paste(sort(s), collapse = " ") }, "")   # exchanged sides are the same split
  sides <- sides[!duplicated(same)]; sides <- sides[sample(length(sides), min(most, length(sides)))]
} else sides <- lapply(seq_len(most), function(k) c(a[sample(length(a), na)], b[sample(length(b), nb)]))
control <- vapply(sides, function(s) { x <- sort(c(a, b)); h <- ifelse(x %in% s, "z", "a"); r <- compare(fit(m[, x], h, run$filter == "yes", donor[x]), "z", "a", as.numeric(run$alpha), run$shrink == "yes")
  cat("control run done\n"); length(unlist(called(r, as.numeric(run$fdr), as.numeric(run$fold)))) }, 1)
write.table(do.call(rbind, out), file.path(here, "values.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
writeLines(as.character(control), file.path(here, "control_found.txt"))
writeLines(c(as.character(packageVersion("DESeq2")), paste0(R.version$major, ".", R.version$minor), paste(nrow(m), "genes,", ncol(m), "samples"), paste("control:", length(control), if (is.null(donor)) "different regroupings" else "different exchanges"),
  if (!is.null(donor)) paste(length(unique(donor)), "donors, each compared with themselves"),
  if (any(runs$shrink == "yes")) "shrinking in R is DESeq2's type normal, in Python apeGLM"), file.path(here, "done.txt"))
