# Changelog

All notable changes to the pipeline, newest first. Versions follow semantic versioning; dates are release dates.

## 5.5.1 (2022-09-14)

### Added

- `ingest --explain` prints the plan without running it.
- CRAM output for `report`, written next to the existing outputs.
- `resume` accepts `--dry-run`; the default is unchanged.

### Changed

- `validate` sorts its output by sample, then by position.

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- `merge` no longer drops the last record of a file without a trailing newline.

## 5.5.0 (2022-09-08)

### Added

- Parquet output for `ingest`, written next to the existing outputs.
- Remote backend: a health check that `validate` runs before writing.
- `index` accepts `--chunk-size`; the default is unchanged.

### Changed

- `--output-dir` defaults to 64 (previously 32).
- Archive backend: the default compression level is 128 (previously 64).

### Fixed

- Object-store backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.
- VCF headers keep the column order of the sample sheet.

## 5.4.2 (2022-09-02)

### Added

- A progress line for long `index` runs (every 64 records).
- Local backend: a health check that `validate` runs before writing.
- Sample sheets may carry a `run_date` column; it is copied to every output row.

### Changed

- `--output-dir` defaults to 8 (previously 4).
- `merge` sorts its output by sample, then by position.
- `prune` now writes JSON lines by default; pass `--format` to keep the previous format.

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `validate`.

## 5.4.1 (2022-08-28)

### Added

- `resume` accepts `--output-dir`; the default is unchanged.
- TSV output for `quantify`, written next to the existing outputs.
- A progress line for long `index` runs (every 32 records).

### Changed

- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- Log lines carry the run identifier and the step name.

### Fixed

- Local backend: a retry after a timeout no longer writes a partial file.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- CRAM headers keep the column order of the sample sheet.
- `index` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.

## 5.4.0 (2022-08-15)

### Added

- `prune` accepts `--output-dir`; the default is unchanged.
- `resume` accepts `--strict`; the default is unchanged.
- Sample sheets may carry a `library` column; it is copied to every output row.

### Changed

- `--chunk-size` defaults to 128 (previously 64).
- `prune` now writes VCF by default; pass `--format` to keep the previous format.
- `--max-memory` defaults to 8 (previously 4).

### Fixed

- `export` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.

## 5.3.1 (2022-08-07)

### Added

- HDF5 output for `merge`, written next to the existing outputs.
- A progress line for long `resume` runs (every 128 records).

### Changed

- `--sample-sheet` defaults to 32 (previously 16).
- Scratch backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- `report` no longer drops the last record of a file without a trailing newline.
- `resume` skips steps whose outputs are complete, also after a crash during `resume`.
- `resume` with `--strict` and an empty sample sheet exits with a clear message instead of a traceback.

## 5.3.0 (2022-07-28)

### Changed

- Log lines carry the run identifier and the step name.
- `--sample-sheet` defaults to 8 (previously 4).
- `validate` sorts its output by sample, then by position.

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- `ingest` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.
- Parquet headers keep the column order of the sample sheet.
- Memory use of `merge` stays below `--max-memory` on files with long lines.

## 5.2.3 (2022-07-17)

### Added

- A progress line for long `index` runs (every 8 records).

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `merge`.
- `resume` skips steps whose outputs are complete, also after a crash during `align`.
- `validate` with `--sample-sheet` and an empty sample sheet exits with a clear message instead of a traceback.
- Archive backend: checksums are compared after the upload, not before.

## 5.2.2 (2022-07-06)

### Added

- A progress line for long `report` runs (every 8 records).
- JSON lines output for `quantify`, written next to the existing outputs.
- Object-store backend: a health check that `validate` runs before writing.

### Changed

- Object-store backend: cached index files are now kept for 10 days by default (previously 5 days).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Archive backend: checksums are compared after the upload, not before.
- `resume` skips steps whose outputs are complete, also after a crash during `prune`.
- `index` with `--strict` and an empty sample sheet exits with a clear message instead of a traceback.

## 5.2.1 (2022-06-30)

### Added

- A progress line for long `merge` runs (every 64 records).
- VCF output for `ingest`, written next to the existing outputs.
- A progress line for long `export` runs (every 128 records).

### Changed

- `prune` now writes BAM by default; pass `--format` to keep the previous format.
- `--resume-from` defaults to 4 (previously 2).
- Log lines carry the run identifier and the step name.

### Fixed

- Archive backend: checksums are compared after the upload, not before.

## 5.2.0 (2022-06-26)

### Changed

- `resume` sorts its output by sample, then by position.
- `ingest` now writes CRAM by default; pass `--format` to keep the previous format.

### Fixed

- Object-store backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `align`.
- HDF5 headers keep the column order of the sample sheet.
- Scratch backend: a retry after a timeout no longer writes a partial file.

## 5.1.1 (2022-06-19)

### Added

- BAM output for `index`, written next to the existing outputs.
- `validate` accepts `--sample-sheet`; the default is unchanged.

### Changed

- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).
- `index` now writes FASTQ by default; pass `--format` to keep the previous format.

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.
- FASTQ headers keep the column order of the sample sheet.
- Memory use of `index` stays below `--max-memory` on files with long lines.
- Archive backend: checksums are compared after the upload, not before.

## 5.1.0 (2022-06-14)

### Added

- Sample sheets may carry a `library` column; it is copied to every output row.
- `quantify --explain` prints the plan without running it.
- A progress line for long `quantify` runs (every 4 records).

### Changed

- `index` sorts its output by sample, then by position.

### Fixed

- Memory use of `ingest` stays below `--max-memory` on files with long lines.
- `ingest` no longer drops the last record of a file without a trailing newline.

## 5.0.0 (2022-06-07)

### Added

- A progress line for long `merge` runs (every 64 records).
- A progress line for long `align` runs (every 128 records).

### Changed

- Archive backend: the default compression level is 4 (previously 2).

### Fixed

- `validate` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.
- Memory use of `resume` stays below `--max-memory` on files with long lines.
- Archive backend: checksums are compared after the upload, not before.
- TSV headers keep the column order of the sample sheet.

## 4.20.0 (2022-06-01)

### Added

- `validate` accepts `--threads`; the default is unchanged.

### Changed

- Log lines carry the run identifier and the step name.
- `index` now writes CRAM by default; pass `--format` to keep the previous format.
- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).

### Fixed

- TSV headers keep the column order of the sample sheet.
- `ingest` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.
- FASTQ headers keep the column order of the sample sheet.
- `index` no longer drops the last record of a file without a trailing newline.

## 4.19.1 (2022-05-23)

### Added

- A progress line for long `align` runs (every 32 records).
- `align --explain` prints the plan without running it.
- `merge` accepts `--sample-sheet`; the default is unchanged.

### Changed

- `quantify` sorts its output by sample, then by position.
- `export` sorts its output by sample, then by position.

### Fixed

- `align` with `--resume-from` and an empty sample sheet exits with a clear message instead of a traceback.
- Memory use of `export` stays below `--max-memory` on files with long lines.

## 4.19.0 (2022-05-16)

### Added

- `report --explain` prints the plan without running it.
- `align` accepts `--resume-from`; the default is unchanged.

### Changed

- `merge` sorts its output by sample, then by position.
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).

### Fixed

- TSV headers keep the column order of the sample sheet.
- `prune` with `--chunk-size` and an empty sample sheet exits with a clear message instead of a traceback.
- Archive backend: checksums are compared after the upload, not before.

## 4.18.0 (2022-05-07)

### Added

- `index` accepts `--dry-run`; the default is unchanged.

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- `--resume-from` defaults to 16 (previously 8).

### Fixed

- Memory use of `prune` stays below `--max-memory` on files with long lines.
- `prune` with `--output-dir` and an empty sample sheet exits with a clear message instead of a traceback.

## 4.17.3 (2022-04-27)

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- `--output-dir` defaults to 16 (previously 8).

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.

## 4.17.2 (2022-04-17)

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: cached index files are now kept for 30 days by default (previously 14 days). `--retain-days` still overrides the default.
- `validate` sorts its output by sample, then by position.
- Object-store backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- BAM headers keep the column order of the sample sheet.

## 4.17.1 (2022-04-10)

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- `quantify` with `--output-dir` and an empty sample sheet exits with a clear message instead of a traceback.
- Object-store backend: a retry after a timeout no longer writes a partial file.

## 4.17.0 (2022-04-02)

### Added

- `export` accepts `--max-memory`; the default is unchanged.

### Changed

- `--strict` defaults to 128 (previously 64).
- Remote backend: cached index files are now kept for 14 days by default (previously 7 days).
- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).

### Fixed

- `prune` no longer drops the last record of a file without a trailing newline.
- Archive backend: checksums are compared after the upload, not before.

## 4.16.3 (2022-03-20)

### Changed

- Object-store backend: cached index files are now kept for 10 days by default (previously 5 days).
- Log lines carry the run identifier and the step name.
- Archive backend: the default compression level is 128 (previously 64).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `align`.
- Memory use of `align` stays below `--max-memory` on files with long lines.

## 4.16.2 (2022-03-13)

### Added

- TSV output for `report`, written next to the existing outputs.
- FASTQ output for `report`, written next to the existing outputs.

### Changed

- Archive backend: the default compression level is 64 (previously 32).

### Fixed

- Object-store backend: a retry after a timeout no longer writes a partial file.

## 4.16.1 (2022-03-01)

### Changed

- Archive backend: the default compression level is 128 (previously 64).

### Fixed

- JSON lines headers keep the column order of the sample sheet.

## 4.16.0 (2022-02-20)

### Added

- `report` accepts `--chunk-size`; the default is unchanged.
- Sample sheets may carry a `donor` column; it is copied to every output row.
- CRAM output for `resume`, written next to the existing outputs.

### Changed

- `--keep-temp` defaults to 16 (previously 8).
- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `report`.
- `resume` skips steps whose outputs are complete, also after a crash during `report`.

## 4.15.0 (2022-02-05)

### Changed

- `merge` now writes HDF5 by default; pass `--format` to keep the previous format.

### Fixed

- Parquet headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.
- Local backend: a retry after a timeout no longer writes a partial file.
- Archive backend: checksums are compared after the upload, not before.

## 4.14.0 (2022-01-22)

### Added

- `export` accepts `--sample-sheet`; the default is unchanged.
- A progress line for long `index` runs (every 4 records).
- A progress line for long `validate` runs (every 8 records).

### Changed

- `--output-dir` defaults to 4 (previously 2).
- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `report`.

## 4.13.0 (2022-01-15)

### Added

- A progress line for long `quantify` runs (every 64 records).

### Changed

- Local backend: cached index files are now kept for 14 days by default (previously 7 days).
- `--keep-temp` defaults to 8 (previously 4).

### Fixed

- `prune` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- `index` no longer drops the last record of a file without a trailing newline.

## 4.12.2 (2022-01-11)

### Added

- FASTQ output for `prune`, written next to the existing outputs.
- Scratch backend: a health check that `validate` runs before writing.

### Changed

- `ingest` now writes CRAM by default; pass `--format` to keep the previous format.
- Archive backend: the default compression level is 16 (previously 8).
- Local backend: cached index files are now kept for 42 days by default (previously 21 days).

### Fixed

- `merge` with `--keep-temp` and an empty sample sheet exits with a clear message instead of a traceback.

## 4.12.1 (2022-01-07)

### Changed

- `validate` sorts its output by sample, then by position.
- `--max-memory` defaults to 16 (previously 8).
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Archive backend: checksums are compared after the upload, not before.

## 4.12.0 (2021-12-25)

### Added

- A progress line for long `report` runs (every 32 records).
- A progress line for long `validate` runs (every 128 records).
- Scratch backend: a health check that `validate` runs before writing.

### Changed

- Archive backend: the default compression level is 32 (previously 16).
- `validate` now writes VCF by default; pass `--format` to keep the previous format.

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- HDF5 headers keep the column order of the sample sheet.
- `prune` no longer drops the last record of a file without a trailing newline.

## 4.11.2 (2021-12-17)

### Added

- `merge` accepts `--resume-from`; the default is unchanged.
- A progress line for long `validate` runs (every 32 records).
- Remote backend: a health check that `validate` runs before writing.

### Changed

- `--strict` defaults to 128 (previously 64).
- `validate` sorts its output by sample, then by position.
- Archive backend: the default compression level is 8 (previously 4).

### Fixed

- JSON lines headers keep the column order of the sample sheet.

## 4.11.1 (2021-12-13)

### Added

- `resume` accepts `--chunk-size`; the default is unchanged.
- FASTQ output for `export`, written next to the existing outputs.
- Local backend: a health check that `validate` runs before writing.

### Changed

- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- Log lines carry the run identifier and the step name.
- `merge` sorts its output by sample, then by position.

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `validate`.

## 4.11.0 (2021-12-08)

### Added

- Scratch backend: a health check that `validate` runs before writing.
- Sample sheets may carry a `tissue` column; it is copied to every output row.

### Changed

- Remote backend: cached index files are now kept for 6 days by default (previously 3 days).
- `--output-dir` defaults to 128 (previously 64).
- `quantify` now writes CRAM by default; pass `--format` to keep the previous format.

### Fixed

- `report` no longer drops the last record of a file without a trailing newline.
- Remote backend: a retry after a timeout no longer writes a partial file.
- Memory use of `resume` stays below `--max-memory` on files with long lines.

## 4.10.0 (2021-12-01)

### Changed

- `prune` now writes FASTQ by default; pass `--format` to keep the previous format.
- `--threads` defaults to 8 (previously 4).

### Fixed

- Memory use of `index` stays below `--max-memory` on files with long lines.
- `resume` skips steps whose outputs are complete, also after a crash during `index`.

## 4.9.1 (2021-11-20)

### Changed

- `ingest` sorts its output by sample, then by position.
- `align` sorts its output by sample, then by position.
- `ingest` now writes BAM by default; pass `--format` to keep the previous format.

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- TSV headers keep the column order of the sample sheet.

## 4.9.0 (2021-11-08)

### Added

- Object-store backend: a health check that `validate` runs before writing.
- Scratch backend: a health check that `validate` runs before writing.

### Changed

- `align` sorts its output by sample, then by position.
- Archive backend: the default compression level is 128 (previously 64).

### Fixed

- FASTQ headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.
- `resume` skips steps whose outputs are complete, also after a crash during `merge`.

## 4.8.0 (2021-10-27)

### Added

- `report` accepts `--dry-run`; the default is unchanged.
- Sample sheets may carry a `lane` column; it is copied to every output row.
- A progress line for long `prune` runs (every 32 records).

### Changed

- `--sample-sheet` defaults to 8 (previously 4).

### Fixed

- HDF5 headers keep the column order of the sample sheet.
- `align` no longer drops the last record of a file without a trailing newline.
- FASTQ headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.

## 4.7.2 (2021-10-14)

### Added

- A progress line for long `prune` runs (every 64 records).
- Local backend: a health check that `validate` runs before writing.
- A progress line for long `report` runs (every 8 records).

### Changed

- `align` sorts its output by sample, then by position.
- `report` sorts its output by sample, then by position.

### Fixed

- Memory use of `index` stays below `--max-memory` on files with long lines.
- `merge` no longer drops the last record of a file without a trailing newline.

## 4.7.1 (2021-10-04)

### Added

- `index` accepts `--chunk-size`; the default is unchanged.
- A progress line for long `export` runs (every 8 records).
- `align --explain` prints the plan without running it.

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: the default compression level is 16 (previously 8).

### Fixed

- Memory use of `merge` stays below `--max-memory` on files with long lines.
- `merge` no longer drops the last record of a file without a trailing newline.
- `merge` with `--resume-from` and an empty sample sheet exits with a clear message instead of a traceback.
- `merge` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.

## 4.7.0 (2021-09-30)

### Added

- HDF5 output for `index`, written next to the existing outputs.
- Object-store backend: a health check that `validate` runs before writing.
- Remote backend: a health check that `validate` runs before writing.

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- HDF5 headers keep the column order of the sample sheet.
- Memory use of `index` stays below `--max-memory` on files with long lines.

## 4.6.2 (2021-09-15)

### Added

- `merge` accepts `--threads`; the default is unchanged.
- CRAM output for `validate`, written next to the existing outputs.

### Changed

- `--output-dir` defaults to 16 (previously 8).
- `report` sorts its output by sample, then by position.

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.

## 4.6.1 (2021-08-31)

### Added

- Sample sheets may carry a `lane` column; it is copied to every output row.
- Local backend: a health check that `validate` runs before writing.
- `align` accepts `--chunk-size`; the default is unchanged.

### Changed

- Archive backend: the default compression level is 16 (previously 8).

### Fixed

- Memory use of `align` stays below `--max-memory` on files with long lines.

## 4.6.0 (2021-08-27)

### Changed

- Local backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.

## 4.5.1 (2021-08-14)

### Added

- `report` accepts `--sample-sheet`; the default is unchanged.
- Sample sheets may carry a `donor` column; it is copied to every output row.
- Scratch backend: a health check that `validate` runs before writing.

### Changed

- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).
- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- Memory use of `quantify` stays below `--max-memory` on files with long lines.
- HDF5 headers keep the column order of the sample sheet.
- Scratch backend: a retry after a timeout no longer writes a partial file.
- `merge` no longer drops the last record of a file without a trailing newline.

## 4.5.0 (2021-08-01)

### Added

- `validate --explain` prints the plan without running it.
- A progress line for long `merge` runs (every 32 records).
- FASTQ output for `export`, written next to the existing outputs.

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `merge`.

## 4.4.0 (2021-07-25)

### Added

- Local backend: a health check that `validate` runs before writing.

### Changed

- `resume` sorts its output by sample, then by position.

### Fixed

- Memory use of `export` stays below `--max-memory` on files with long lines.
- `align` no longer drops the last record of a file without a trailing newline.

## 4.3.0 (2021-07-11)

### Added

- TSV output for `validate`, written next to the existing outputs.
- A progress line for long `quantify` runs (every 8 records).
- `prune` accepts `--resume-from`; the default is unchanged.

### Changed

- Log lines carry the run identifier and the step name.
- `ingest` now writes Parquet by default; pass `--format` to keep the previous format.
- Archive backend: the default compression level is 128 (previously 64).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `report`.
- Local backend: a retry after a timeout no longer writes a partial file.
- `align` with `--keep-temp` and an empty sample sheet exits with a clear message instead of a traceback.

## 4.2.0 (2021-07-07)

### Changed

- Archive backend: the default compression level is 32 (previously 16).
- `align` sorts its output by sample, then by position.
- Object-store backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- CRAM headers keep the column order of the sample sheet.
- `resume` no longer drops the last record of a file without a trailing newline.

## 4.1.3 (2021-06-29)

### Added

- A progress line for long `index` runs (every 32 records).

### Changed

- `--min-quality` defaults to 4 (previously 2).
- `prune` now writes BAM by default; pass `--format` to keep the previous format.

### Fixed

- CRAM headers keep the column order of the sample sheet.
- Object-store backend: a retry after a timeout no longer writes a partial file.

## 4.1.2 (2021-06-16)

### Added

- A progress line for long `validate` runs (every 8 records).
- A progress line for long `resume` runs (every 4 records).

### Changed

- `index` sorts its output by sample, then by position.
- Local backend: cached index files are now kept for 6 days by default (previously 3 days).

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.
- Memory use of `align` stays below `--max-memory` on files with long lines.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- Scratch backend: a retry after a timeout no longer writes a partial file.

## 4.1.1 (2021-06-03)

### Changed

- Log lines carry the run identifier and the step name.
- `--sample-sheet` defaults to 8 (previously 4).
- `ingest` now writes TSV by default; pass `--format` to keep the previous format.

### Fixed

- Object-store backend: a retry after a timeout no longer writes a partial file.

## 4.1.0 (2021-05-21)

### Added

- TSV output for `merge`, written next to the existing outputs.
- `merge` accepts `--strict`; the default is unchanged.

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.

## 4.0.2 (2021-05-09)

### Added

- `export` accepts `--dry-run`; the default is unchanged.
- Sample sheets may carry a `donor` column; it is copied to every output row.

### Changed

- Object-store backend: cached index files are now kept for 6 days by default (previously 3 days).
- Archive backend: the default compression level is 8 (previously 4).

### Fixed

- Memory use of `report` stays below `--max-memory` on files with long lines.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- HDF5 headers keep the column order of the sample sheet.

## 4.0.1 (2021-04-30)

### Added

- `merge` accepts `--output-dir`; the default is unchanged.
- `align --explain` prints the plan without running it.
- `merge --explain` prints the plan without running it.

### Changed

- Log lines carry the run identifier and the step name.
- Remote backend: cached index files are now kept for 20 days by default (previously 10 days).
- `--strict` defaults to 16 (previously 8).

### Fixed

- `resume` no longer drops the last record of a file without a trailing newline.

## 4.0.0 (2021-04-22)

### Added

- Sample sheets may carry a `run_date` column; it is copied to every output row.

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- Memory use of `ingest` stays below `--max-memory` on files with long lines.
- `resume` skips steps whose outputs are complete, also after a crash during `prune`.
- `ingest` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.

## 3.15.0 (2021-04-12)

### Added

- `ingest` accepts `--sample-sheet`; the default is unchanged.
- Object-store backend: a health check that `validate` runs before writing.

### Changed

- Archive backend: the default compression level is 64 (previously 32).
- `--min-quality` defaults to 4 (previously 2).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `ingest`.
- `export` with `--strict` and an empty sample sheet exits with a clear message instead of a traceback.
- Memory use of `resume` stays below `--max-memory` on files with long lines.

## 3.14.1 (2021-04-07)

### Added

- Local backend: a health check that `validate` runs before writing.
- Local backend: a health check that `validate` runs before writing.

### Changed

- `--strict` defaults to 64 (previously 32).
- Remote backend: cached index files are now kept for 42 days by default (previously 21 days).

### Fixed

- CRAM headers keep the column order of the sample sheet.
- `resume` no longer drops the last record of a file without a trailing newline.
- Archive backend: checksums are compared after the upload, not before.
- `merge` with `--resume-from` and an empty sample sheet exits with a clear message instead of a traceback.

## 3.14.0 (2021-03-28)

### Changed

- `index` now writes Parquet by default; pass `--format` to keep the previous format.

### Fixed

- Memory use of `index` stays below `--max-memory` on files with long lines.
- VCF headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.
- Remote backend: a retry after a timeout no longer writes a partial file.

## 3.13.0 (2021-03-17)

### Added

- FASTQ output for `resume`, written next to the existing outputs.

### Changed

- Log lines carry the run identifier and the step name.
- `--max-memory` defaults to 32 (previously 16).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Memory use of `merge` stays below `--max-memory` on files with long lines.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.

## 3.12.1 (2021-03-02)

### Added

- `ingest --explain` prints the plan without running it.
- Sample sheets may carry a `run_date` column; it is copied to every output row.
- JSON lines output for `quantify`, written next to the existing outputs.

### Changed

- Archive backend: the default compression level is 16 (previously 8).
- `ingest` sorts its output by sample, then by position.

### Fixed

- Memory use of `quantify` stays below `--max-memory` on files with long lines.
- `validate` with `--keep-temp` and an empty sample sheet exits with a clear message instead of a traceback.

## 3.12.0 (2021-02-19)

### Added

- Sample sheets may carry a `tissue` column; it is copied to every output row.
- Sample sheets may carry a `lane` column; it is copied to every output row.

### Changed

- `align` now writes FASTQ by default; pass `--format` to keep the previous format.
- `resume` now writes VCF by default; pass `--format` to keep the previous format.
- Archive backend: the default compression level is 64 (previously 32).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Parquet headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.
- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.

## 3.11.1 (2021-02-15)

### Added

- A progress line for long `prune` runs (every 64 records).
- Sample sheets may carry a `batch` column; it is copied to every output row.

### Changed

- Log lines carry the run identifier and the step name.
- Local backend: cached index files are now kept for 28 days by default (previously 14 days).
- `resume` sorts its output by sample, then by position.

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.
- FASTQ headers keep the column order of the sample sheet.
- `quantify` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.
- FASTQ headers keep the column order of the sample sheet.

## 3.11.0 (2021-02-07)

### Added

- `align --explain` prints the plan without running it.

### Changed

- `--dry-run` defaults to 128 (previously 64).

### Fixed

- `align` with `--threads` and an empty sample sheet exits with a clear message instead of a traceback.
- Remote backend: a retry after a timeout no longer writes a partial file.

## 3.10.2 (2021-01-29)

### Added

- Sample sheets may carry a `library` column; it is copied to every output row.
- JSON lines output for `validate`, written next to the existing outputs.
- A progress line for long `merge` runs (every 4 records).

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Log lines carry the run identifier and the step name.
- `--threads` defaults to 16 (previously 8).

### Fixed

- TSV headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `report`.
- `validate` with `--threads` and an empty sample sheet exits with a clear message instead of a traceback.

## 3.10.1 (2021-01-15)

### Changed

- `--keep-temp` defaults to 128 (previously 64).
- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).
- Log lines carry the run identifier and the step name.

### Fixed

- Scratch backend: a retry after a timeout no longer writes a partial file.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.
- Memory use of `merge` stays below `--max-memory` on files with long lines.

## 3.10.0 (2021-01-05)

### Added

- HDF5 output for `index`, written next to the existing outputs.
- FASTQ output for `merge`, written next to the existing outputs.

### Changed

- `quantify` now writes HDF5 by default; pass `--format` to keep the previous format.

### Fixed

- `merge` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.
- `resume` skips steps whose outputs are complete, also after a crash during `resume`.

## 3.9.0 (2020-12-23)

### Added

- `resume --explain` prints the plan without running it.
- `merge` accepts `--max-memory`; the default is unchanged.

### Changed

- `report` sorts its output by sample, then by position.
- Log lines carry the run identifier and the step name.
- Local backend: cached index files are now kept for 14 days by default (previously 7 days).

### Fixed

- VCF headers keep the column order of the sample sheet.
- Memory use of `resume` stays below `--max-memory` on files with long lines.
- Memory use of `merge` stays below `--max-memory` on files with long lines.

## 3.8.0 (2020-12-12)

### Added

- `align --explain` prints the plan without running it.
- Object-store backend: a health check that `validate` runs before writing.
- `validate --explain` prints the plan without running it.

### Changed

- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- JSON lines headers keep the column order of the sample sheet.

## 3.7.1 (2020-11-30)

### Changed

- Archive backend: the default compression level is 128 (previously 64).
- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).
- `--sample-sheet` defaults to 32 (previously 16).

### Fixed

- `ingest` with `--min-quality` and an empty sample sheet exits with a clear message instead of a traceback.
- Memory use of `ingest` stays below `--max-memory` on files with long lines.
- Memory use of `merge` stays below `--max-memory` on files with long lines.
- Memory use of `report` stays below `--max-memory` on files with long lines.

## 3.7.0 (2020-11-20)

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- `ingest` with `--output-dir` and an empty sample sheet exits with a clear message instead of a traceback.
- `quantify` with `--resume-from` and an empty sample sheet exits with a clear message instead of a traceback.
- `resume` skips steps whose outputs are complete, also after a crash during `index`.

## 3.6.2 (2020-11-13)

### Added

- HDF5 output for `resume`, written next to the existing outputs.

### Changed

- Scratch backend: cached index files are now kept for 10 days by default (previously 5 days).
- Scratch backend: cached index files are now kept for 10 days by default (previously 5 days).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Memory use of `merge` stays below `--max-memory` on files with long lines.

## 3.6.1 (2020-10-31)

### Changed

- `--threads` defaults to 4 (previously 2).
- `--dry-run` defaults to 16 (previously 8).

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.

## 3.6.0 (2020-10-17)

### Added

- Sample sheets may carry a `run_date` column; it is copied to every output row.

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- `validate` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.
- BAM headers keep the column order of the sample sheet.

## 3.5.2 (2020-10-12)

### Added

- Sample sheets may carry a `run_date` column; it is copied to every output row.
- A progress line for long `report` runs (every 128 records).

### Changed

- `ingest` now writes Parquet by default; pass `--format` to keep the previous format.

### Fixed

- `report` no longer drops the last record of a file without a trailing newline.
- Memory use of `quantify` stays below `--max-memory` on files with long lines.
- `index` no longer drops the last record of a file without a trailing newline.

## 3.5.1 (2020-09-28)

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- Scratch backend: cached index files are now kept for 6 days by default (previously 3 days).

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.

## 3.5.0 (2020-09-13)

### Added

- `index` accepts `--output-dir`; the default is unchanged.
- Parquet output for `export`, written next to the existing outputs.

### Changed

- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- `--chunk-size` defaults to 64 (previously 32).

### Fixed

- Memory use of `merge` stays below `--max-memory` on files with long lines.
- Memory use of `validate` stays below `--max-memory` on files with long lines.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.
- Parquet headers keep the column order of the sample sheet.

## 3.4.1 (2020-08-29)

### Added

- Local backend: a health check that `validate` runs before writing.
- `export` accepts `--output-dir`; the default is unchanged.

### Changed

- Archive backend: the default compression level is 32 (previously 16).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `export`.
- JSON lines headers keep the column order of the sample sheet.

## 3.4.0 (2020-08-20)

### Added

- CRAM output for `prune`, written next to the existing outputs.
- A progress line for long `quantify` runs (every 128 records).
- HDF5 output for `align`, written next to the existing outputs.

### Changed

- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).
- Remote backend: cached index files are now kept for 28 days by default (previously 14 days).
- `--strict` defaults to 64 (previously 32).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `validate`.

## 3.3.0 (2020-08-07)

### Added

- Scratch backend: a health check that `validate` runs before writing.
- Parquet output for `validate`, written next to the existing outputs.

### Changed

- `--keep-temp` defaults to 64 (previously 32).
- `index` now writes VCF by default; pass `--format` to keep the previous format.

### Fixed

- Memory use of `export` stays below `--max-memory` on files with long lines.
- VCF headers keep the column order of the sample sheet.
- Memory use of `index` stays below `--max-memory` on files with long lines.

## 3.2.2 (2020-07-31)

### Added

- A progress line for long `report` runs (every 128 records).
- `prune` accepts `--sample-sheet`; the default is unchanged.

### Changed

- Archive backend: the default compression level is 4 (previously 2).
- `report` now writes VCF by default; pass `--format` to keep the previous format.
- Log lines carry the run identifier and the step name.

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `align`.
- Archive backend: checksums are compared after the upload, not before.
- Memory use of `merge` stays below `--max-memory` on files with long lines.

## 3.2.1 (2020-07-24)

### Changed

- Object-store backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- BAM headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `validate`.

## 3.2.0 (2020-07-09)

### Added

- A progress line for long `prune` runs (every 4 records).
- A progress line for long `index` runs (every 32 records).

### Changed

- `--dry-run` defaults to 32 (previously 16).

### Fixed

- TSV headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.
- Memory use of `export` stays below `--max-memory` on files with long lines.

## 3.1.1 (2020-06-27)

### Added

- CRAM output for `prune`, written next to the existing outputs.

### Changed

- Log lines carry the run identifier and the step name.
- `resume` sorts its output by sample, then by position.

### Fixed

- `report` with `--sample-sheet` and an empty sample sheet exits with a clear message instead of a traceback.
- Archive backend: checksums are compared after the upload, not before.

## 3.1.0 (2020-06-13)

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: the default compression level is 64 (previously 32).

### Fixed

- FASTQ headers keep the column order of the sample sheet.

## 3.0.3 (2020-06-02)

### Added

- Local backend: a health check that `validate` runs before writing.
- Object-store backend: a health check that `validate` runs before writing.

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- Local backend: a retry after a timeout no longer writes a partial file.
- JSON lines headers keep the column order of the sample sheet.
- `export` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.

## 3.0.2 (2020-05-18)

### Added

- CRAM output for `index`, written next to the existing outputs.

### Changed

- `merge` sorts its output by sample, then by position.
- `ingest` sorts its output by sample, then by position.
- Archive backend: the default compression level is 64 (previously 32).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- JSON lines headers keep the column order of the sample sheet.

## 3.0.1 (2020-05-04)

### Added

- A progress line for long `export` runs (every 4 records).

### Changed

- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- Local backend: cached index files are now kept for 20 days by default (previously 10 days).
- Archive backend: the default compression level is 4 (previously 2).

### Fixed

- Memory use of `report` stays below `--max-memory` on files with long lines.
- `prune` no longer drops the last record of a file without a trailing newline.

## 3.0.0 (2020-04-29)

### Added

- `validate --explain` prints the plan without running it.
- Parquet output for `export`, written next to the existing outputs.
- A progress line for long `merge` runs (every 8 records).

### Changed

- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).

### Fixed

- `merge` no longer drops the last record of a file without a trailing newline.
- FASTQ headers keep the column order of the sample sheet.

## 2.13.0 (2020-04-14)

### Added

- Local backend: a health check that `validate` runs before writing.
- Parquet output for `resume`, written next to the existing outputs.
- `align` accepts `--output-dir`; the default is unchanged.

### Changed

- Log lines carry the run identifier and the step name.

### Fixed

- Memory use of `align` stays below `--max-memory` on files with long lines.
- Memory use of `quantify` stays below `--max-memory` on files with long lines.

## 2.12.1 (2020-04-03)

### Changed

- Remote backend: cached index files are now kept for 14 days by default (previously 7 days).
- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- `--strict` defaults to 8 (previously 4).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Archive backend: checksums are compared after the upload, not before.

## 2.12.0 (2020-03-20)

### Added

- `resume` accepts `--output-dir`; the default is unchanged.

### Changed

- `quantify` sorts its output by sample, then by position.
- `align` now writes FASTQ by default; pass `--format` to keep the previous format.

### Fixed

- Local backend: a retry after a timeout no longer writes a partial file.

## 2.11.2 (2020-03-10)

### Added

- Local backend: a health check that `validate` runs before writing.

### Changed

- `prune` sorts its output by sample, then by position.
- `--strict` defaults to 4 (previously 2).

### Fixed

- Memory use of `validate` stays below `--max-memory` on files with long lines.
- Archive backend: checksums are compared after the upload, not before.

## 2.11.1 (2020-03-02)

### Changed

- `validate` sorts its output by sample, then by position.
- `--threads` defaults to 64 (previously 32).

### Fixed

- Memory use of `resume` stays below `--max-memory` on files with long lines.
- Archive backend: checksums are compared after the upload, not before.
- `ingest` no longer drops the last record of a file without a trailing newline.

## 2.11.0 (2020-02-25)

### Changed

- Scratch backend: cached index files are now kept for 14 days by default (previously 7 days).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `export`.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- `report` no longer drops the last record of a file without a trailing newline.
- `report` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.

## 2.10.0 (2020-02-11)

### Added

- Sample sheets may carry a `tissue` column; it is copied to every output row.
- `align` accepts `--output-dir`; the default is unchanged.

### Changed

- `--sample-sheet` defaults to 64 (previously 32).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `index`.
- `resume` skips steps whose outputs are complete, also after a crash during `merge`.

## 2.9.3 (2020-02-02)

### Added

- `ingest` accepts `--sample-sheet`; the default is unchanged.
- CRAM output for `report`, written next to the existing outputs.
- `report --explain` prints the plan without running it.

### Changed

- Archive backend: the default compression level is 8 (previously 4).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- Archive backend: checksums are compared after the upload, not before.
- `resume` skips steps whose outputs are complete, also after a crash during `align`.

## 2.9.2 (2020-01-19)

### Added

- A progress line for long `prune` runs (every 32 records).
- `quantify --explain` prints the plan without running it.

### Changed

- `report` now writes VCF by default; pass `--format` to keep the previous format.

### Fixed

- `report` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.
- `resume` skips steps whose outputs are complete, also after a crash during `validate`.
- `resume` skips steps whose outputs are complete, also after a crash during `report`.
- Memory use of `index` stays below `--max-memory` on files with long lines.

## 2.9.1 (2020-01-13)

### Added

- JSON lines output for `export`, written next to the existing outputs.
- A progress line for long `ingest` runs (every 128 records).
- Sample sheets may carry a `library` column; it is copied to every output row.

### Changed

- `index` now writes FASTQ by default; pass `--format` to keep the previous format.

### Fixed

- Archive backend: checksums are compared after the upload, not before.

## 2.9.0 (2020-01-04)

### Changed

- Log lines carry the run identifier and the step name.
- Archive backend: the default compression level is 4 (previously 2).

### Fixed

- Memory use of `report` stays below `--max-memory` on files with long lines.
- Memory use of `export` stays below `--max-memory` on files with long lines.
- Memory use of `ingest` stays below `--max-memory` on files with long lines.
- FASTQ headers keep the column order of the sample sheet.

## 2.8.1 (2019-12-30)

### Changed

- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- CRAM headers keep the column order of the sample sheet.
- Memory use of `report` stays below `--max-memory` on files with long lines.

## 2.8.0 (2019-12-26)

### Changed

- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- `--chunk-size` defaults to 4 (previously 2).

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.

## 2.7.0 (2019-12-22)

### Added

- `merge --explain` prints the plan without running it.
- TSV output for `merge`, written next to the existing outputs.

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).

### Fixed

- TSV headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.
- Archive backend: checksums are compared after the upload, not before.
- CRAM headers keep the column order of the sample sheet.

## 2.6.1 (2019-12-18)

### Added

- A progress line for long `prune` runs (every 16 records).

### Changed

- Archive backend: the default compression level is 32 (previously 16).
- `report` now writes CRAM by default; pass `--format` to keep the previous format.

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- `prune` with `--sample-sheet` and an empty sample sheet exits with a clear message instead of a traceback.

## 2.6.0 (2019-12-06)

### Added

- Sample sheets may carry a `lane` column; it is copied to every output row.

### Changed

- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).

### Fixed

- `export` no longer drops the last record of a file without a trailing newline.

## 2.5.3 (2019-11-23)

### Added

- Sample sheets may carry a `donor` column; it is copied to every output row.
- Scratch backend: a health check that `validate` runs before writing.

### Changed

- Scratch backend: cached index files are now kept for 28 days by default (previously 14 days).

### Fixed

- `quantify` no longer drops the last record of a file without a trailing newline.
- Archive backend: checksums are compared after the upload, not before.
- `prune` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.
- FASTQ headers keep the column order of the sample sheet.

## 2.5.2 (2019-11-16)

### Added

- `resume --explain` prints the plan without running it.

### Changed

- `prune` sorts its output by sample, then by position.
- Archive backend: the default compression level is 128 (previously 64).
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- `prune` no longer drops the last record of a file without a trailing newline.
- `quantify` with `--threads` and an empty sample sheet exits with a clear message instead of a traceback.
- Memory use of `resume` stays below `--max-memory` on files with long lines.

## 2.5.1 (2019-11-05)

### Added

- Sample sheets may carry a `library` column; it is copied to every output row.
- Sample sheets may carry a `run_date` column; it is copied to every output row.
- Object-store backend: a health check that `validate` runs before writing.

### Changed

- Log lines carry the run identifier and the step name.
- `--chunk-size` defaults to 32 (previously 16).

### Fixed

- Memory use of `quantify` stays below `--max-memory` on files with long lines.
- TSV headers keep the column order of the sample sheet.
- Scratch backend: a retry after a timeout no longer writes a partial file.

## 2.5.0 (2019-10-27)

### Added

- `export` accepts `--min-quality`; the default is unchanged.

### Changed

- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).

### Fixed

- `prune` no longer drops the last record of a file without a trailing newline.
- Memory use of `align` stays below `--max-memory` on files with long lines.
- `validate` no longer drops the last record of a file without a trailing newline.

## 2.4.2 (2019-10-17)

### Changed

- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- Archive backend: uploads are split into chunks of 8 MiB (previously 4 MiB).
- Log lines carry the run identifier and the step name.

### Fixed

- BAM headers keep the column order of the sample sheet.
- `validate` with `--chunk-size` and an empty sample sheet exits with a clear message instead of a traceback.

## 2.4.1 (2019-10-03)

### Added

- `export` accepts `--sample-sheet`; the default is unchanged.

### Changed

- Object-store backend: cached index files are now kept for 42 days by default (previously 21 days).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `align`.
- `resume` no longer drops the last record of a file without a trailing newline.

## 2.4.0 (2019-09-26)

### Added

- Parquet output for `quantify`, written next to the existing outputs.
- `prune` accepts `--strict`; the default is unchanged.
- `export --explain` prints the plan without running it.

### Changed

- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- Log lines carry the run identifier and the step name.

### Fixed

- `quantify` with `--output-dir` and an empty sample sheet exits with a clear message instead of a traceback.
- `export` no longer drops the last record of a file without a trailing newline.
- `resume` skips steps whose outputs are complete, also after a crash during `ingest`.
- HDF5 headers keep the column order of the sample sheet.

## 2.3.0 (2019-09-12)

### Added

- Parquet output for `prune`, written next to the existing outputs.

### Changed

- `resume` now writes BAM by default; pass `--format` to keep the previous format.
- Log lines carry the run identifier and the step name.

### Fixed

- `prune` no longer drops the last record of a file without a trailing newline.
- Memory use of `index` stays below `--max-memory` on files with long lines.
- Memory use of `prune` stays below `--max-memory` on files with long lines.

## 2.2.1 (2019-09-03)

### Added

- HDF5 output for `report`, written next to the existing outputs.

### Changed

- `resume` sorts its output by sample, then by position.
- Archive backend: the default compression level is 32 (previously 16).

### Fixed

- Memory use of `report` stays below `--max-memory` on files with long lines.
- Local backend: a retry after a timeout no longer writes a partial file.
- Memory use of `quantify` stays below `--max-memory` on files with long lines.

## 2.2.0 (2019-08-24)

### Added

- `prune` accepts `--strict`; the default is unchanged.

### Changed

- Local backend: cached index files are now kept for 42 days by default (previously 21 days).
- Log lines carry the run identifier and the step name.
- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).

### Fixed

- Memory use of `validate` stays below `--max-memory` on files with long lines.

## 2.1.0 (2019-08-17)

### Added

- `index` accepts `--strict`; the default is unchanged.

### Changed

- `index` now writes JSON lines by default; pass `--format` to keep the previous format.
- Archive backend: the default compression level is 16 (previously 8).
- `--output-dir` defaults to 4 (previously 2).

### Fixed

- Archive backend: checksums are compared after the upload, not before.

## 2.0.2 (2019-08-11)

### Added

- `quantify --explain` prints the plan without running it.

### Changed

- Archive backend: uploads are split into chunks of 32 MiB (previously 16 MiB).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `validate`.
- Archive backend: checksums are compared after the upload, not before.
- Memory use of `export` stays below `--max-memory` on files with long lines.
- `ingest` no longer drops the last record of a file without a trailing newline.

## 2.0.1 (2019-07-31)

### Added

- Sample sheets may carry a `library` column; it is copied to every output row.

### Changed

- Archive backend: the default compression level is 8 (previously 4).
- Local backend: cached index files are now kept for 6 days by default (previously 3 days).
- `report` now writes HDF5 by default; pass `--format` to keep the previous format.

### Fixed

- Remote backend: a retry after a timeout no longer writes a partial file.
- BAM headers keep the column order of the sample sheet.
- `resume` skips steps whose outputs are complete, also after a crash during `ingest`.

## 2.0.0 (2019-07-22)

### Added

- Sample sheets may carry a `tissue` column; it is copied to every output row.

### Changed

- Remote backend: cached index files are now kept for 28 days by default (previously 14 days).
- Log lines carry the run identifier and the step name.
- Scratch backend: cached index files are now kept for 10 days by default (previously 5 days).

### Fixed

- TSV headers keep the column order of the sample sheet.

## 1.8.2 (2019-07-15)

### Added

- A progress line for long `report` runs (every 64 records).

### Changed

- Archive backend: the default compression level is 32 (previously 16).

### Fixed

- `quantify` with `--keep-temp` and an empty sample sheet exits with a clear message instead of a traceback.
- `report` no longer drops the last record of a file without a trailing newline.
- Scratch backend: a retry after a timeout no longer writes a partial file.
- Memory use of `report` stays below `--max-memory` on files with long lines.

## 1.8.1 (2019-07-07)

### Added

- Remote backend: a health check that `validate` runs before writing.
- Sample sheets may carry a `tissue` column; it is copied to every output row.
- `export --explain` prints the plan without running it.

### Changed

- Archive backend: the default compression level is 16 (previously 8).
- Remote backend: cached index files are now kept for 42 days by default (previously 21 days).

### Fixed

- `resume` no longer drops the last record of a file without a trailing newline.
- `resume` skips steps whose outputs are complete, also after a crash during `resume`.
- Memory use of `align` stays below `--max-memory` on files with long lines.
- `resume` skips steps whose outputs are complete, also after a crash during `export`.

## 1.8.0 (2019-07-01)

### Added

- Remote backend: a health check that `validate` runs before writing.

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).

### Fixed

- `merge` with `--chunk-size` and an empty sample sheet exits with a clear message instead of a traceback.

## 1.7.0 (2019-06-22)

### Added

- `index` accepts `--max-memory`; the default is unchanged.
- CRAM output for `merge`, written next to the existing outputs.

### Changed

- `--max-memory` defaults to 8 (previously 4).
- Local backend: cached index files are now kept for 42 days by default (previously 21 days).

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `prune`.
- `align` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.
- `resume` skips steps whose outputs are complete, also after a crash during `quantify`.

## 1.6.0 (2019-06-07)

### Added

- JSON lines output for `align`, written next to the existing outputs.
- A progress line for long `ingest` runs (every 4 records).
- Sample sheets may carry a `donor` column; it is copied to every output row.

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: the default compression level is 4 (previously 2).
- Log lines carry the run identifier and the step name.

### Fixed

- `resume` skips steps whose outputs are complete, also after a crash during `resume`.

## 1.5.0 (2019-05-23)

### Added

- Sample sheets may carry a `library` column; it is copied to every output row.
- `resume` accepts `--sample-sheet`; the default is unchanged.

### Changed

- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).
- `quantify` sorts its output by sample, then by position.
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- Memory use of `export` stays below `--max-memory` on files with long lines.

## 1.4.0 (2019-05-19)

### Changed

- `align` sorts its output by sample, then by position.
- `validate` sorts its output by sample, then by position.
- Object-store backend: cached index files are now kept for 6 days by default (previously 3 days).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- `ingest` with `--dry-run` and an empty sample sheet exits with a clear message instead of a traceback.
- `quantify` with `--keep-temp` and an empty sample sheet exits with a clear message instead of a traceback.

## 1.3.1 (2019-05-07)

### Changed

- Remote backend: cached index files are now kept for 10 days by default (previously 5 days).
- Archive backend: uploads are split into chunks of 64 MiB (previously 32 MiB).
- `--strict` defaults to 128 (previously 64).

### Fixed

- Archive backend: checksums are compared after the upload, not before.
- `prune` no longer drops the last record of a file without a trailing newline.

## 1.3.0 (2019-04-22)

### Added

- Scratch backend: a health check that `validate` runs before writing.
- A progress line for long `validate` runs (every 32 records).
- `ingest` accepts `--max-memory`; the default is unchanged.

### Changed

- Archive backend: the default compression level is 16 (previously 8).
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).

### Fixed

- `merge` no longer drops the last record of a file without a trailing newline.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- Object-store backend: a retry after a timeout no longer writes a partial file.
- Memory use of `index` stays below `--max-memory` on files with long lines.

## 1.2.0 (2019-04-17)

### Changed

- `--min-quality` defaults to 4 (previously 2).
- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: the default compression level is 4 (previously 2).

### Fixed

- `quantify` no longer drops the last record of a file without a trailing newline.
- TSV headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.

## 1.1.1 (2019-04-06)

### Changed

- `--dry-run` defaults to 16 (previously 8).
- Object-store backend: cached index files are now kept for 20 days by default (previously 10 days).
- `--sample-sheet` defaults to 4 (previously 2).

### Fixed

- Parquet headers keep the column order of the sample sheet.
- Archive backend: checksums are compared after the upload, not before.

## 1.1.0 (2019-03-28)

### Added

- `validate --explain` prints the plan without running it.
- A progress line for long `validate` runs (every 16 records).

### Changed

- Scratch backend: cached index files are now kept for 6 days by default (previously 3 days).
- `--dry-run` defaults to 64 (previously 32).
- `resume` now writes HDF5 by default; pass `--format` to keep the previous format.

### Fixed

- HDF5 headers keep the column order of the sample sheet.
- Memory use of `report` stays below `--max-memory` on files with long lines.
- `quantify` with `--chunk-size` and an empty sample sheet exits with a clear message instead of a traceback.
- `report` with `--max-memory` and an empty sample sheet exits with a clear message instead of a traceback.

## 1.0.3 (2019-03-14)

### Added

- A progress line for long `merge` runs (every 32 records).
- `export` accepts `--chunk-size`; the default is unchanged.
- VCF output for `prune`, written next to the existing outputs.

### Changed

- `validate` sorts its output by sample, then by position.
- `validate` sorts its output by sample, then by position.
- Archive backend: the default compression level is 16 (previously 8).

### Fixed

- Memory use of `resume` stays below `--max-memory` on files with long lines.
- CRAM headers keep the column order of the sample sheet.
- `align` no longer drops the last record of a file without a trailing newline.
- Archive backend: checksums are compared after the upload, not before.

## 1.0.2 (2019-03-04)

### Changed

- Archive backend: uploads are split into chunks of 16 MiB (previously 8 MiB).
- Archive backend: uploads are split into chunks of 128 MiB (previously 64 MiB).
- Archive backend: the default compression level is 4 (previously 2).

### Fixed

- `quantify` with `--sample-sheet` and an empty sample sheet exits with a clear message instead of a traceback.

## 1.0.1 (2019-02-20)

### Added

- `align --explain` prints the plan without running it.
- Sample sheets may carry a `run_date` column; it is copied to every output row.

### Changed

- `--max-memory` defaults to 64 (previously 32).
- `merge` now writes HDF5 by default; pass `--format` to keep the previous format.

### Fixed

- `validate` no longer drops the last record of a file without a trailing newline.
- Memory use of `prune` stays below `--max-memory` on files with long lines.
- `validate` no longer drops the last record of a file without a trailing newline.

## 1.0.0 (2019-02-10)

### Changed

- Log lines carry the run identifier and the step name.
- Log lines carry the run identifier and the step name.
- Archive backend: uploads are split into chunks of 4 MiB (previously 2 MiB).

### Fixed

- BAM headers keep the column order of the sample sheet.
- Parquet headers keep the column order of the sample sheet.
