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

Except for gallery photos, images live in `static/images/`. Their paths in Markdown front matter begin with `/images/`.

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

Fill in the title, year, authors, venue, and links. Publication search and year filters update automatically.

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

- Set `date` to the first day (YYYY-MM-DD). For a multi-day event, add `endDate = "2025-10-05"` directly below it. The newest mapped event determines the opening view.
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

The `Sync publications from ORCID` GitHub Actions workflow runs each Monday and
can also be started manually. It reads public works for ORCID iD
`0000-0002-9464-4696`, enriches DOI metadata through Crossref, and opens or
updates a review pull request when it finds new publications.

The workflow requires these GitHub Actions repository secrets:

- `ORCID_CLIENT_ID`
- `ORCID_CLIENT_SECRET`

The importer keeps an abstract whenever Crossref or the ORCID work record
provides one. Publications are matched by DOI, ORCID put-code, and normalized
title to reduce duplicates.

## Project structure

```text
.
├── archetypes/          # Templates for new Markdown entries
├── assets/              # CSS and JavaScript processed by Hugo
├── content/             # All editable site content
├── layouts/             # Page and section templates
├── static/images/       # Lab images and headshots
├── hugo.toml            # Site identity, navigation, and global settings
└── .github/workflows/   # Automatic GitHub Pages deployment
```
