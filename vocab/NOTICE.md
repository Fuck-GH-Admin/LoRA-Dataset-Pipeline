# Danbooru vocabulary sources

The public SQLite is an independent compilation of factual tag metadata from these sources.

- [hlibr/danbooru-tag-metadata-snapshot](https://huggingface.co/datasets/hlibr/danbooru-tag-metadata-snapshot) labels its core data release MIT. The build uses the names, categories, counts, deprecation flags and relations from the pinned snapshot.
- [HDiffusion/historical-danbooru-tag-counts](https://huggingface.co/datasets/HDiffusion/historical-danbooru-tag-counts) labels its daily snapshots Apache-2.0. The build uses tag names, categories, counts and aliases from the pinned daily file. [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
- [Danbooru's public metadata API](https://safebooru.donmai.us/wiki_pages/help:api) supplies the versioned delta and relation refresh when listed in the manifest. [Danbooru Terms of Service](https://safebooru.donmai.us/terms_of_service).

The build retains the source for each merged record. Sources keep their upstream terms. Public releases contain factual tag and relation fields. Any locally collected Wiki bodies are kept in a separate private build.
