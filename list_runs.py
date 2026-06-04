from __future__ import annotations

import argparse

from pipeline_paths import list_run_directories


def main() -> None:
    parser = argparse.ArgumentParser(description="List campaign runs grouped by campaign and cycle.")
    parser.add_argument("--output-root", default="outputs", help="Base output directory for campaign runs.")
    args = parser.parse_args()

    runs = list_run_directories(args.output_root)
    if not runs:
        print("No campaign runs found.")
        return

    print("Campaign Runs")
    print("-" * 96)
    for run in runs:
        reports = ", ".join(run["report_files"]) if run["report_files"] else "No PDFs"
        print(f"Campaign: {run['campaign_slug']}")
        print(f"Title:    {run['campaign_title']}")
        print(f"Cycle:    {run['cycle']}")
        print(f"Created:  {run['generated_at'] or 'Unknown'}")
        print(f"Files:    {reports}")
        print(f"Path:     {run['path']}")
        print("-" * 96)


if __name__ == "__main__":
    main()
