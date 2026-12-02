# Offline dictionary data

The reader redistributes compressed lexical indexes and English definitions derived from Princeton WordNet 3.0, Chinese Open Wordnet and Japanese Wordnet (Open Multilingual Wordnet 1.4). The original notices, licenses and citations accompany this file. Definitions are English unless the interface labels a separate Chinese gloss.

The generator preserves lemma-to-synset links and ranks English senses using the published sense index. It converts the original files to gzipped TSV. The installed wheel includes the resulting files. Normal use needs no corpus download or NLTK installation.

To reproduce the bundle, download the two archives, verify their SHA-256 values against `data/manifest.json`, then run `python packages/reading-metrics/tools/build_lexicon.py path/to/wordnet.zip path/to/omw-1.4.zip` from the repository root. The manifest records the distinct headword counts and archive hashes.

- [WordNet 3.0 archive](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip)
- [Open Multilingual Wordnet 1.4 archive](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/omw-1.4.zip)
- [Princeton WordNet](https://wordnet.princeton.edu/)
- [Japanese Wordnet](https://bond-lab.github.io/wnja/)
- [Chinese Open Wordnet](https://bond-lab.github.io/cow/)

