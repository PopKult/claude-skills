# /// script
# requires-python = ">=3.9"
# dependencies = ["openpyxl==3.1.5"]
# ///
"""Look up a YouTube video or checkpoint one step of its Juicer import."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook

LEGACY_HEADERS = ('Title', 'Shorts URL', 'Channel URL', 'Video ID', 'CEFR', 'Status',
           'Draft URL', 'Published URL', 'Note', 'Updated UTC')
OLD_THEMES = LEGACY_HEADERS + ('Themes',)
HEADERS = OLD_THEMES[:4] + ('Phrases',) + OLD_THEMES[5:]
STATES = ('processing', 'draft', 'imported', 'publishing', 'published', 'unsuitable', 'error')
ADMIN = 'https://juicer-admin.internal.lingogochi.com'
GENRES = {'standup', 'series', 'tvShow', 'movie', 'song', 'news',
          'youtubeBlogger', 'sports', 'makeUpVideos'}


def video_id(value):
    url = urlsplit(value)
    if url.hostname == 'youtu.be':
        key = url.path.strip('/')
    elif url.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        if url.path == '/watch':
            key = parse_qs(url.query).get('v', [''])[0]
        elif url.path.startswith('/shorts/'):
            key = url.path.rstrip('/')[8:]
        else:
            key = ''
    else:
        key = value
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', key):
        raise ValueError('Expected a YouTube video ID, Shorts, watch or youtu.be URL')
    return key


def read_book(path):
    if path.is_symlink() or (path.parent / ('~$' + path.name)).exists():
        raise ValueError('Refusing linked or open workbook')
    if not path.exists():
        book = Workbook()
        sheet = book.active
        sheet.title = 'Juicer'
        sheet.append(HEADERS)
        sheet.freeze_panes = 'A2'
        for col, width in zip('ABCDEFGHIJK', (42, 48, 42, 16, 9, 16, 60, 60, 46, 28, 46)):
            sheet.column_dimensions[col].width = width
        return book, {}
    book = load_workbook(path)
    sheet = book.active
    headers = tuple(c.value for c in sheet[1])
    if book.sheetnames != ['Juicer'] or headers not in (LEGACY_HEADERS, OLD_THEMES, HEADERS, HEADERS + ('Legacy CEFR',)):
        raise ValueError('Unrecognized history workbook, refusing to overwrite')
    if headers == LEGACY_HEADERS:
        # Persist the upgrade only on the next successful checkpoint.
        sheet['K1'] = 'Themes'
        sheet.column_dimensions['K'].width = 46
    if headers in (LEGACY_HEADERS, OLD_THEMES):
        sheet['L1'] = 'Legacy CEFR'
        sheet.column_dimensions['L'].hidden = True
        sheet['E1'] = 'Phrases'
        for row in sheet.iter_rows(min_row=2):
            row[11].value = row[4].value
            row[4].value = None
            if row[5].value == 'unsuitable':
                row[5].value = 'error'  # Reconsider former difficulty skips.
    index = {}
    for row in sheet.iter_rows(min_row=2):
        key = row[3].value
        if (not key or key in index or video_id(row[1].value or '') != key
                or row[5].value not in STATES):
            raise ValueError(f'Invalid or duplicate history row {row[0].row}')
        index[key] = row[0].row
    return book, index


def save(book, path):
    sheet = book.active
    sheet.auto_filter.ref = sheet.dimensions
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.xlsx', delete=False) as f:
        tmp = Path(f.name)
    try:
        book.save(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def run(args):
    key = video_id(args.video)
    root = args.root.expanduser()
    path = root / 'youtube-harvest-history.xlsx'
    book, index = read_book(path)
    for subdir in ('downloads', 'results'):
        (root / subdir).mkdir(parents=True, exist_ok=True)
    sheet = book.active
    number = index.get(key, sheet.max_row + 1)
    record = (dict(zip(HEADERS, (c.value for c in sheet[number])))
              if key in index else dict.fromkeys(HEADERS))
    if args.status:
        old = record['Status']
        if old == 'published':
            raise ValueError('Already published')
        if old == 'publishing' and args.status not in ('published', 'publishing') and not args.reconciled:
            raise ValueError('Check the library and draft first, then use --reconciled')
        if args.status == 'publishing' and old not in ('imported', 'publishing'):
            raise ValueError('Verify and record the import before publishing')
        if args.status == 'publishing' and old == 'imported':
            # Require a fresh read of the draft, including on resume.
            names = {name.strip() for name in (args.themes or '').split(',')}
            if len(names & GENRES) != 1:
                raise ValueError('Supply --themes from the live draft with exactly one genre: '
                                 + ', '.join(sorted(GENRES)))
        if args.published and args.status != 'published':
            raise ValueError('Only published rows may include a library URL')
        title = (args.title or record['Title'] or '').strip()
        channel = args.channel or record['Channel URL'] or ''
        draft = args.draft or record['Draft URL'] or ''
        count = args.phrase_count if args.phrase_count is not None else record['Phrases']
        if count is not None and count < 1:
            raise ValueError('Phrase count must be positive')
        if not title or not re.fullmatch(r'https://(?:www\.|m\.)?youtube\.com/[^\s]+', channel):
            raise ValueError('Supply --title and --channel (YouTube URL)')
        if draft and (draft.endswith('/new') or
                      not re.fullmatch(re.escape(ADMIN) + r'/harvesting/[\w-]+', draft)):
            raise ValueError('Expected a Juicer draft URL')
        if args.status in ('draft', 'imported', 'publishing') and not draft:
            raise ValueError('Missing saved draft URL')
        if args.status == 'published' and not re.fullmatch(re.escape(ADMIN) + r'/video/[\w-]+', args.published):
            raise ValueError('Supply --published with the verified Juicer video URL')
        values = (title, f'https://www.youtube.com/shorts/{key}', channel, key, count,
                  args.status, draft, args.published, args.note,
                  datetime.now(timezone.utc).isoformat(timespec='seconds'),
                  args.themes if args.themes is not None else record['Themes'] or '')
        record = dict(zip(HEADERS, values))
        for col, value in enumerate(values, 1):
            cell = sheet.cell(number, col, value)
            if col != 5:
                cell.data_type = 's'  # Never evaluate a YouTube title as a formula.
            if col in (2, 3, 7, 8) and value:
                cell.hyperlink = value
                cell.style = 'Hyperlink'
    if args.status or not path.exists():
        save(book, path)
    status = record['Status']
    skip = status in ('published', 'unsuitable')
    if skip:
        action = 'skip'
    elif status == 'publishing':
        action = 'reconcile'
    elif status:
        action = 'resume'
    else:
        action = 'start'
    return dict(id=key, watch=f'https://www.youtube.com/watch?v={key}',
                shorts=f'https://www.youtube.com/shorts/{key}', skip=skip, action=action,
                history=record if status else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video')
    parser.add_argument('--root', type=Path, default=Path.home() / 'Documents/PopKult/Juicer')
    parser.add_argument('--phrase-count', type=int)
    parser.add_argument('--status', choices=STATES, help='Omit to look up only')
    parser.add_argument('--title')
    parser.add_argument('--channel')
    parser.add_argument('--draft')
    parser.add_argument('--published', default='')
    parser.add_argument('--themes', help='Complete comma-separated list of saved Juicer themes')
    parser.add_argument('--note', default='')
    parser.add_argument('--reconciled', action='store_true')
    try:
        print(json.dumps(run(parser.parse_args()), ensure_ascii=False))
    except (OSError, ValueError, BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
