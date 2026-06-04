# BBC Campaign Reporting Pipeline

Config-driven Python pipeline for aggregating BBC StoryWorks campaign exports and generating Tableau-styled PDF reports.

## Quick Start

```bash
pip install -r requirements.txt
cp campaigns/template.json campaigns/my_campaign.json
# edit campaigns/my_campaign.json to match your inputs and reporting window
./run.sh campaigns/my_campaign.json
```

If you omit the first argument, the pipeline resolves `campaign_config.json`. That file can contain either a full config or a lightweight pointer like:

```json
{
  "config_ref": "campaigns/my_campaign.json"
}
```

## Common Commands

```bash
python3 set_current_campaign.py campaigns/my_campaign.json
python3 new_cycle.py campaigns/my_campaign.json --advance --set-current
python3 new_cycle.py campaigns/my_campaign.json --weekly --set-current
./run.sh
python3 list_runs.py
```

## Scalable Output Structure

Every run writes to a campaign-and-cycle folder:

```text
outputs/<CampaignSlug>/<YYYY-MM-DD_to_YYYY-MM-DD>/
```

Example:

```text
outputs/Lenovo/2026-03-11_to_2026-03-31/
outputs/MarriottLuxuryCollection/2026-03-31_to_2026-04-13/
```

Each run folder contains:

- `campaign_data.json`
- `config_snapshot.json`
- generated PDFs
- cleaned Piano workbooks when applicable

## Management Helpers

- `python3 set_current_campaign.py campaigns/my_campaign.json`
  Updates `campaign_config.json` to point at that campaign config.
- `python3 new_cycle.py campaigns/my_campaign.json --advance --set-current`
  Advances that campaign to the next cycle using the current cycle length, updates the config dates, and points `campaign_config.json` at it.
- `python3 new_cycle.py campaigns/my_campaign.json --weekly --set-current`
  Advances that campaign to the next weekly reporting window only.
- `python3 new_cycle.py campaigns/my_campaign.json --start 2026-04-01 --end 2026-04-07 --set-current`
  Sets an explicit reporting window when you do not want an automatic advance.
- `python3 list_runs.py`
  Prints every saved run with its campaign, cycle, files, and folder path.

## Regression Tests

```bash
python3 -m unittest discover -s tests
```

## Inputs

Drop raw exports into `inputs/`. Keep one config per campaign inside `campaigns/` and run the one you want for that cycle.

## Template Config

Use `campaigns/template.json` as the starting point for a new campaign config. Update the metadata, date range, platform flags, and input file paths before running the pipeline.

## Piano + GA campaigns

Some campaigns combine Piano Analytics (dynamic/storybuilder pages) with Google Analytics (bespoke pages or UK mirror sites). Set `platforms.ga_mode` in the campaign config to control how the data is combined:

- `events_only` (default when omitted): GA events file drives scroll/clicks/tile-expansion counts only. Page view and video playback numbers come from Piano alone.
- `combined`: Piano AND GA both contribute page views and video playbacks. The pipeline SUMS them because the two sources measure different pages. The raw constituent numbers are preserved under `content.source_breakdown` in `campaign_data.json`.
- `standalone`: Only GA is used (bespoke pages, no Piano). GA supplies all content KPIs.

When `ga_mode` is `combined` or `standalone`, provide `inputs.ga_pageviews` pointing at the GA pageviews CSV export.

### Dwell time

Piano dwell time has no equivalent in GA. When GA is the only content source (`standalone`), dwell time is reported as `0s` in the PDF. The underlying `average_session_duration_seconds` from GA is preserved in `campaign_data.json` under `content.source_breakdown` but is NOT aliased as dwell time because the measurement methodologies differ.
