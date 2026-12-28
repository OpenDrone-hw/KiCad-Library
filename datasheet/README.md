# Datasheets

This directory pins the exact component documents linked from the shared KiCad
symbols. A board repository gets the same files by pinning this repository as a
submodule; it must not keep duplicate component PDFs in its own tree.

`manifest.json` maps every physical shared symbol to one committed PDF and
records the source URL. A document may cover several symbols, so family
datasheets are stored only once.

PDFs retain their publishers' copyrights and notices; the repository hardware
license does not replace the terms embedded in those documents.
