# yt-dump

*[Leer en castellano](README.es.md)*

Bulk-download entire YouTube channels: metadata, videos, thumbnails, subtitles, and comments. Resumable and parallelized.

## Why this exists

La Filmoteca Maldita is a YouTube channel run by Fernando "El Feo", a film critic from Burgos, Spain, with years of analysis dedicated to genre and cult cinema. According to his own defense, his work has been used as teaching material at universities including UNAM, the University of Buenos Aires, and the University of Medellín.

On September 29, 2021, five riot police officers entered his home with an order to seize his hard drives; they ultimately did not take them after confirming he was cooperating with the investigation. The trigger was Zoowoman, his other platform: a non-profit repository -- no ads, no subscriptions, no business model -- of out-of-print films, now shut down.

The prosecution, led by EGEDA (an entity chaired by Enrique Cerezo since 1998), seeks two and a half years in prison, damages of between 850,000 and 870,000 euros, and the closure of all his channels and accounts. It relies on the 2015 reform of the Spanish Penal Code, which replaced "intent to profit" with "direct or indirect economic benefit": the theory is that, although Zoowoman generated no revenue, it drove audience to El Feo's YouTube channel, from which he obtained an indirect benefit that is criminally relevant. The investigation estimated this alleged profit at 12,000 euros -- an amount El Feo explained equals his total earnings as a creator during his first four years of activity. It is worth noting the business context: Enrique Cerezo owns Video Mercury Films, a distributor with over 7,000 titles that, according to the trade press, controls between 70% and 80% of Spanish cinema. He is also the driving force behind FlixOlé, a paid streaming platform operating since late 2017. As reported by Xataka, FlixOlé's catalog largely overlaps with what Zoowoman was sharing for free. The result is what it is: a cinephile who for years rescued and shared out-of-print films -- films that nobody was distributing commercially -- faces two and a half years in prison and financial ruin, while the heritage he preserved out of love for cinema is commercialized on a paid platform linked to the chairman of the entity prosecuting him.

The oral trial took place on April 9, 2026 in Burgos; as of today, the verdict is still pending. If the channel disappears -- by conviction, legal pressure, or simple exhaustion -- thousands of hours of cultural journalism would be lost forever. yt-dump exists so that does not happen: it downloads the videos and also archives the comments and live chats from streams and premieres, which on a channel like this form a collective record of debates, references, and personal experiences as valuable as the content itself.

## Output structure

Each video gets its own directory:

```
dump/<channel>/
  channel.json
  2024-01-15 - Video Title [abc123]/
    video.mkv
    metadata.json
    video.jpg
    video.comments.json   (optional, with --comments)
```

Subtitles are embedded into the MKV as tracks.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) installed system-wide
- [ffmpeg](https://ffmpeg.org/) (used by yt-dlp for merging/remuxing)

## Install

```sh
git clone <repo-url> && cd yt-dump
uv sync
```

## Usage

```sh
# Download an entire channel
uv run python main.py https://www.youtube.com/@ChannelName

# Only the 5 most recent videos
uv run python main.py https://www.youtube.com/@ChannelName --limit 5

# Metadata only (no video downloads)
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only

# Metadata + full comment threads
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only --comments

# Refresh metadata and comments (e.g. to pick up updated view/like counts)
uv run python main.py https://www.youtube.com/@ChannelName --metadata-only --comments --refresh

# Resume a previously interrupted run
uv run python main.py https://www.youtube.com/@ChannelName
```

## Options

Run `python main.py --help` for the full list. Summary:

**General**

| Flag | Description | Default |
|---|---|---|
| `--output-dir DIR` | Output directory | `dump/<channel>` |
| `--limit N` | Only process the N most recent videos | |
| `--workers N` | Parallel fetches for metadata and comments | `4` |

**Pipeline** -- which steps run (mutually exclusive):

| Flag | Description |
|---|---|
| `--metadata-only` | Run list + metadata (+ comments if `--comments`); skip video downloads |
| `--download-only` | Run list + video downloads; skip metadata and comments |

**Data** -- what to collect per video:

| Flag | Description | Default |
|---|---|---|
| `--comments` | Fetch full comment threads into `video.comments.json` (slow, opt-in) | off |
| `--auto-subs LANGS` | Also download auto-generated subs (e.g. `es,en` or `all`) | off |

**Cache** -- control re-fetching:

| Flag | Description |
|---|---|
| `--refresh` | Re-fetch mutable data (metadata + comments); leaves video files alone |
| `--redownload-videos` | Re-download MKVs even if present (use when files are corrupted) |

**Authentication** -- for age-gated or private videos:

| Flag | Description |
|---|---|
| `--cookies-from-browser BROWSER` | Extract cookies from browser (e.g. `firefox`, `chrome`) |
| `--cookies-file FILE` | Netscape cookie file |

## Verify downloads

After downloading, you can check for corrupted MKV files:

```sh
uv run python verify.py dump/<channel>
```

This fully decodes every MKV with ffmpeg and reports any errors.
