# English practice vocabulary

`data/english-frequency.txt.gz` contains the 10,000 most widely attested English
word forms across the project's 501 local Project Gutenberg TXT editions. Each
book contributes at most one vote per word. Ties sort alphabetically. The
builder removes the Gutenberg wrappers and stores individual words only.

To reproduce, run `python packages/reading-metrics/tools/build_frequency.py library/data/raw packages/reading-metrics/reader_lexicon/data/english-frequency.txt.gz` from the repository root.

The practice bands combine coverage of this collection, sentence length and
long-word share. The collection emphasizes classics. The CET and TEM labels
are approximate practice recommendations. Official exam vocabulary lists and
exam cut scores were not used.
