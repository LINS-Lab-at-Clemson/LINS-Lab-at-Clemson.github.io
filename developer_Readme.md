# LINS Lab website

The website for the **Lin Lab for Intelligent Nexus Systems of Water and Society** at Clemson University. It is built with [Hugo](https://gohugo.io/) and automatically deployed with GitHub Pages.

## Edit the site

Most updates require only a Markdown file:

| Content | Folder | One file per… |
| --- | --- | --- |
| Research | `content/research/` | project |
| Team | `content/team/` | person |
| Publications | `content/publications/` | publication |
| Gallery | `content/gallery/` | event folder with photos and `index.md` |
| Opportunities | `content/opportunities/_index.md` | page |
| Home page text | `content/_index.md` | page |

Except for gallery photos and publication figures, images live in `static/images/`. Their paths in Markdown front matter begin with `/images/`.

### Add a research project

```bash
hugo new research/project-name.md
```

Edit the generated file, add an image to `static/images/research/`, and set `draft = false` when it is ready.

### Add a team member

```bash
hugo new team/person-name.md
```

Add the headshot to `static/images/team/` and update the generated Markdown file.

### Add a publication

```bash
hugo new publications/short-citation.md
```

Only **peer-reviewed journal articles** belong in Publications. Use the published journal DOI, not the DOI for a preprint, dissertation, conference presentation or archived dataset. Fill in the title, year, authors, venue, abstract and links. After confirming peer review, set `peer_reviewed_journal = true` and `draft = false`. The List, Map, search results and year filters share that collection.

#### Add or correct a study on the map

1. Edit the paper in `content/publications/`. Use the actual study area, not the author's affiliation. For a recurring site, use one or more keys from [study_areas.toml](data/study_areas.toml), e.g. `studies = ["alamosa", "denver"]`. Add a new key with a descriptive name, representative coordinates, region and specific aliases if it should be recognized in future papers. For a one-off site, use `locations = [{ name = "Clemson, South Carolina", latitude = 34.68, longitude = -82.84 }]`.
2. Put an authorized figure in `assets/publications/`. Reference its filename, describe the graphic and link to the source. Use `figure_license` only for a verified CC BY 4.0 figure. For example:

   ```toml
   studies = ["sheridan"]
   figure = "lin-variability.jpg"
   figure_caption = "Experimental design for the Sheridan-6 LEMA study."
   figure_credit = "Figure 2 · Lin et al. (2026)"
   figure_source = "https://doi.org/10.1088/2515-7620/ae85de"
   figure_license = "https://creativecommons.org/licenses/by/4.0/"
   ```

3. Check both `/publications/` and `/publications/#map`. Include the Markdown, any new figures and any area updates in the same pull request.

Use `studies = ["us"]` for a nationwide U.S. paper. A paper without a verified location appears under **Other studies** in the map index without a pin. A missing figure uses a year card. Omitting the fields is better than guessing.

### Add a gallery event

On a new branch, create a folder under `content/gallery/`. Its name becomes the event name. Put the photos and one file called `index.md` directly inside it. Leave `content/gallery/_index.md` alone; it controls the whole page.

```text
content/gallery/Autumn Lab Picnic/
├── index.md
├── group.jpg
└── lakeshore.jpg
```

You can create the folder and starter file with `hugo new content "gallery/Autumn Lab Picnic"` or copy this example into `index.md`:

```toml
+++
date = "2025-10-04"
location = "Clemson, South Carolina"
latitude = 34.68
longitude = -82.84
cover = "group.jpg"
draft = false

[alt]
group = "Lab members at the picnic tables"
lakeshore = "Lake Hartwell seen from the picnic area"
+++

We gathered at Lake Hartwell to welcome new students to the lab.
```

- Set `date` to the first day (YYYY-MM-DD). For a multi-day event, add `endDate = "2025-10-05"` directly below it. The map opens centered on the newest mapped event, zoomed to show all events. **Latest event** restores this view; **Fit all events** centers the group.
- Use the place name for `location` and decimal coordinates for the map. West longitudes and south latitudes are negative. Events without coordinates still appear in **Date**.
- Use JPG, JPEG, PNG or WebP photos you have permission to share. Match the cover filename exactly. The other photos follow in filename order. Without a cover, the first file is used. Folders without photos are skipped.
- The paragraph below the second `+++` is the description. Optional `[alt]` and `[credits]` tables use filenames without extensions as keys. Credits can include Markdown links.
- Change `draft` to `false` when ready. Preview `/gallery/`, commit the whole folder and open a pull request. The site rebuilds automatically after merge. No album list or map key is needed.

The five `sample = true` folders illustrate the design only in the local preview, and only until the first real album is available. Leave that setting out of new events. The public build excludes the samples. Map boundaries are from [Natural Earth](https://www.naturalearthdata.com/).

## Preview locally

1. [Install Hugo](https://gohugo.io/installation/) (extended edition recommended).
2. From this repository, run:

   ```bash
   hugo server --disableFastRender
   ```

3. Open the local address Hugo prints, usually `http://localhost:1313/`.

## Publish

Push to `master` or `main`. The workflow in `.github/workflows/hugo-pages.yml` builds and publishes the site. In the repository's **Settings → Pages**, the source should be set to **GitHub Actions**.

## ORCID publication synchronization

The `Sync publications from ORCID` GitHub Actions workflow runs on every push
to any branch or tag, each Monday at 09:17 UTC, and on manual request.
Runs queue so only one updates the publication branch at a time. The workflow's
own pushes use `GITHUB_TOKEN` and do not start another sync.

The workflow reads public works for ORCID iD `0000-0002-9464-4696`, enriches
DOI metadata through Crossref, and opens or updates a review pull request against
the default branch when it finds new publications. A push to a different branch
triggers the check without including that branch's edits in the publication PR.

The workflow requires these GitHub Actions repository secrets:

- `ORCID_CLIENT_ID`
- `ORCID_CLIENT_SECRET`

No additional secrets or paid map service are needed.

1. The importer requires the journal article's own DOI, a matching Crossref journal article, an ISSN and a venue. It rejects non-journal works, preprint versions, correction notices and other excluded types identified by ORCID, Crossref or publisher metadata. A journal article can still have an earlier preprint. Failed DOI checks can retry on a later run. Existing papers are matched by DOI, ORCID put-code or normalized title. Excluded drafts cannot suppress a later journal version with a different DOI.
2. The [journal list](data/reviewed_journals.toml) contains the ISSNs of known peer-reviewed journals. A new journal arrives as a **draft**. Verify its peer-review policy and the individual article type, then set `peer_reviewed_journal = true` and `draft = false` on that paper. Add the verified journal's ISSNs to the list to recognize it on subsequent imports. Metadata alone does not certify individual peer review.
3. The importer retains the Crossref or ORCID abstract. When available, it reads PubMed Central or supported publisher pages (IOP, AGU, Nature) for missing abstracts, study descriptions and figures. It matches known study areas, or checks specific city/region pairs with [Open-Meteo](https://open-meteo.com/en/docs/geocoding-api) and GeoNames. It also checks study-area captions if the article text gives no location. It ranks eligible CC BY 4.0 figures by caption, favoring study maps and explanatory diagrams.
4. Use the pull request checklist to verify each article, study location, figure, attribution and reuse rights. Correct the files on that branch before merging. Merging updates both views on the next Pages deployment. Later imports do not overwrite reviewed papers.

The workflow tests a simulated import against the actual Publications template, including the map data and excluded records. To run that check locally, put Hugo on the executable path (or set `HUGO_BIN` to its path). Only the live dry run requires ORCID credentials. Use Python 3.12:

```bash
python3 -m pip install beautifulsoup4==4.14.3
python3 scripts/sync_orcid_publications.py --dry-run
python3 -m unittest discover -s tests -v
```

## Project structure

```text
.
├── archetypes/          # Templates for new Markdown entries
├── assets/              # CSS, JavaScript, map boundaries and publication figures
├── content/             # All editable site content
├── data/                # Study areas and peer-reviewed journal identifiers
├── layouts/             # Page and section templates
├── static/images/       # Lab images and headshots
├── hugo.toml            # Site identity, navigation, and global settings
└── .github/workflows/   # Automatic GitHub Pages deployment
```
