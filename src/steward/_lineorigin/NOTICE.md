# Borrowed from LineOrigin

[LineOrigin](https://github.com/MuizZer07/LineOrigin) has the same owner as Bio-STEWARD. These files are here until it is a library; then this folder goes, and `steward/identity.py` imports the library.

| File | From | Changed | sha256 |
|---|---|---|---|
| `studies.py` | LineOrigin 0.5.0, commit 62603d6 of its development repository, which is not public | no | `08e3a9f5` |
| `files.py` | the same | no | `8dd081c4` |
| `_data.py` | the same | no | `29858651` |
| `data/table.tsv` | the same; public, byte for byte, as `docs/table.tsv` of LineOrigin v0.5.0 | no | `5b289ab9` |
| `_count.py`, `__init__.py` | written here; the first stands in for a compiled part that is not taken | – | – |

A test compares the whole hashes.

## Licences
- Code: MIT ([text](licences/LineOrigin-MIT.txt)).
- `data/table.tsv` holds calls and notes of others. LineOrigin changed them as follows:

| Author | Source | Licence | What is from it | Changed |
|---|---|---|---|---|
| Gustavo Gilson Lacerda Costa (Costa 2026) | [mc38id](https://github.com/gustavolac/mc38id) | MIT ([text](licences/mc38id-MIT.txt)) | study calls and notes, some PubMed links | calls translated into letters; notes rewritten in short, plain words |
| Jared Wilder (Wilder 2026) | [doi:10.5281/zenodo.25548103](https://doi.org/10.5281/zenodo.25548103) | CC BY 4.0 ([text](licences/CC-BY-4.0.txt)) | study calls and notes, deposit dates, runs, paper titles and PubMed links | calls translated into letters; notes rewritten; one call not counted (PRJNA1129022) and two notes replaced, because the run is a control sample |
| Lucas Farias Rodrigues (Rodrigues 2026) | [doi:10.5281/zenodo.25575724](https://doi.org/10.5281/zenodo.25575724) | CC BY 4.0 | study calls, counts of marks and runs | calls translated into letters; several samples of a study joined; the notes are LineOrigin's |

- Study titles and series numbers: public records of ENA and NCBI GEO.
