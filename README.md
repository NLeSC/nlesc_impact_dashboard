## Badges

(Customize these badges with your own links, and check https://shields.io/ or https://badgen.net/ to see which other badges are available.)

| fair-software.eu recommendations | |
| :-- | :--  |
| (1/5) code repository              | [![github repo badge](https://img.shields.io/badge/github-repo-000.svg?logo=github&labelColor=gray&color=blue)](https://github.com/NLeSC/nlesc_impact_dashboard) |
| (2/5) license                      | [![github license badge](https://img.shields.io/github/license/NLeSC/nlesc_impact_dashboard)](https://github.com/NLeSC/nlesc_impact_dashboard) |
| (3/5) community registry           | [![RSD](https://img.shields.io/badge/rsd-nlesc_impact_dashboard-00a3e3.svg)](https://www.research-software.nl/software/nlesc_impact_dashboard) [![workflow pypi badge](https://img.shields.io/pypi/v/nlesc_impact_dashboard.svg?colorB=blue)](https://pypi.python.org/project/nlesc_impact_dashboard/) |
| (4/5) citation                     | |
| (5/5) checklist                    | [![workflow cii badge](https://bestpractices.coreinfrastructure.org/projects/<replace-with-created-project-identifier>/badge)](https://bestpractices.coreinfrastructure.org/projects/<replace-with-created-project-identifier>) |
| howfairis                          | [![fair-software badge](https://img.shields.io/badge/fair--software.eu-%E2%97%8F%20%20%E2%97%8F%20%20%E2%97%8F%20%20%E2%97%8F%20%20%E2%97%8B-yellow)](https://fair-software.eu) |
| **Other best practices**           | &nbsp; |
| Documentation                      | [![Documentation Status](https://readthedocs.org/projects/nlesc_impact_dashboard/badge/?version=latest)](https://nlesc_impact_dashboard.readthedocs.io/en/latest/?badge=latest) || **GitHub Actions**                 | &nbsp; |
| Build                              | [![build](https://github.com/NLeSC/nlesc_impact_dashboard/actions/workflows/build.yml/badge.svg)](https://github.com/NLeSC/nlesc_impact_dashboard/actions/workflows/build.yml) |
| Citation data consistency          | [![cffconvert](https://github.com/NLeSC/nlesc_impact_dashboard/actions/workflows/cffconvert.yml/badge.svg)](https://github.com/NLeSC/nlesc_impact_dashboard/actions/workflows/cffconvert.yml) |## How to use nlesc_impact_dashboard

Displays impact key performance indicators for the Netherlands eScience Center, based on self-reported project output in the research software directory (RSD) and metadata retrieved from OpenAlex

The project setup is documented in [project_setup.md](project_setup.md). Feel free to remove this document (and/or the link to this document) if you don't need it.

## Installation

To install nlesc_impact_dashboard from GitHub repository, do:

```console
git clone git@github.com:NLeSC/nlesc_impact_dashboard.git
cd nlesc_impact_dashboard
python -m pip install .
```

## Data retrieval

```python
import os
from nlesc_impact_dashboard.retrieval import retrieve

outputs = retrieve(2024, openalex_api_key=os.getenv("OPENALEX_API_KEY"))
```

`retrieve` returns a single pandas DataFrame of outputs published in the given
year. The `source` column is `rsd` for outputs registered in the public RSD API
(mentions of approved organization projects and software, including software
linked through projects, with that RSD publication year) and `openalex` for
works published that year with an author affiliated with the Netherlands
eScience Center that match no RSD output by OpenAlex ID or DOI. RSD rows keep
all their RSD fields, except that `source` is renamed `metadata_source` and
`mention_type` is renamed `item_type`, and the RSD image URL and bookkeeping
timestamps (`image_url`, `citations_scraped_at`, `scraped_at`, `created_at`,
`updated_at`) are dropped. OpenAlex-only rows fill `doi`, `title`,
`authors`, `publication_year`, `openalex_id` and `item_type`.

Every output with an arXiv DOI or published by OpenRxiv gets the `item_type`
`preprint`. Conference abstracts (OpenAlex type `conference-abstract`, or a
Copernicus Meetings DOI such as EGU, EMS or EPSC) get `presentation`; RSD
outputs are only changed if their RSD type is `other`. For
OpenAlex-only works with a Zenodo DOI, the `item_type` is looked up in DataCite
(for example `computerProgram`, `presentation` or `report`), falling back to
the much slower Zenodo API if DataCite fails or has no usable type; other
works are mapped from the OpenAlex work type.
Outputs without an RSD publication year cannot be assigned to a year and are
excluded.

The optional OpenAlex key raises the available request budget; see the
[OpenAlex API documentation](https://help.openalex.org/api/authentication/).
Network, API and response errors raise `RetrievalError` instead of returning
partial results. Retrieval makes multiple live requests, so results reflect
the source data at request time rather than a transactional snapshot.

### Interactive item type review

The interactive retrieval script asks an LLM to suggest an `item_type` for each
row where it is missing, then lets you accept the suggestion, enter a different
value, or skip the row. OpenAI is the default provider:

```console
python -m pip install '.[openai]'
export OPENAI_API_KEY=...
python -m nlesc_impact_dashboard.retrieve_and_review 2026 \
  --output data/csv/2026/retrieved_outputs_reviewed.csv
```

Set `ITEM_TYPE_LLM_PROVIDER=copilot` to use the GitHub Copilot SDK instead
(install with `python -m pip install '.[copilot]'`; Python 3.11 or newer is
required). `ITEM_TYPE_LLM_MODEL` optionally selects a model. OpenAI uses
`gpt-4o-mini` by default and supports the SDK's `OPENAI_BASE_URL` setting.
The title, DOI, authors, publisher, publication year and source of each
incomplete row are sent to the selected provider. Without `--output`, the
script does not write a file.

To compare the 2024 CSV snapshot against the live services, run:

```console
RUN_LIVE_RETRIEVAL_TEST=1 python -m pytest -s tests/test_retrieval.py -k csv_snapshot
```

This opt-in test checks that valid CSV RSD UUIDs are present in the live 2024
results and reports additional live records and CSV rows without UUIDs. It can
fail when the snapshot and live data differ, including when publication years
have been corrected.

## Documentation

Include a link to your project's full documentation here.



## Credits

This package was created with [Copier](https://github.com/copier-org/copier) and the [NLeSC/python-template](https://github.com/NLeSC/python-template).
