#!/usr/bin/env python3
"""Webdump: source map extraction for local development builds."""
import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from urllib.error import URLError


@dataclass(frozen=True)
class Source:
    path: str
    map_name: str
    content: str | None

    def metadata(self):
        raw = self.content.encode('utf-8') if self.content is not None else None
        return dict(path=self.path, map=self.map_name,
                    embedded=raw is not None,
                    bytes=len(raw) if raw is not None else None,
                    lines=len(self.content.splitlines()) if raw is not None else None,
                    sha256=hashlib.sha256(raw).hexdigest() if raw is not None else None)


def load_maps(directory, selected=None):
    paths = sorted(directory.rglob('*.map')) if selected is None else sorted(set(selected))
    if not paths:
        raise ValueError(f'No .map files in {directory}')
    entries, warnings = [], []
    for path in paths:
        name = path.relative_to(directory).as_posix()
        try:
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            if not isinstance(data, dict) or data.get('version') != 3:
                raise ValueError('not a Source Map v3 object')
            if 'sections' in data:
                raise ValueError('indexed source maps are not supported')
            sources = data.get('sources')
            contents = data.get('sourcesContent') or []
            if not isinstance(sources, list) or not isinstance(contents, list):
                raise ValueError('invalid sources/sourcesContent')
            for i, source in enumerate(sources):
                if not isinstance(source, str):
                    warnings.append(f'{name}: invalid source at {i}')
                    continue
                content = contents[i] if i < len(contents) else None
                if content is not None and not isinstance(content, str):
                    warnings.append(f'{name}: invalid content at {i}')
                    content = None
                entries.append(Source(source, name, content))
        except (ValueError, OSError, UnicodeError) as exc:
            warnings.append(f'{name}: {exc}')
    return entries, warnings


def safe_display(value):
    # Render terminal control characters visibly, not as escape sequences.
    return ''.join(c if c.isprintable() or c in '\t\n' else ascii(c)[1:-1] for c in value)


def paint(value, code, stream=None):
    stream = sys.stdout if stream is None else stream
    enabled = ('NO_COLOR' not in os.environ and
               os.environ.get('TERM') != 'dumb' and stream.isatty())
    return f'\033[{code}m{value}\033[0m' if enabled else value


def status(label, message, code='36', stream=None):
    stream = sys.stdout if stream is None else stream
    print(f'{paint(label, code, stream)}: {safe_display(str(message))}', file=stream)


def tree_lines(paths, colored=False):
    root = {}
    for path in sorted(set(paths)):
        node = root
        for part in path.replace('webpack://', 'webpack/', 1).split('/'):
            if part and part != '.':
                node = node.setdefault(part, {})
    def walk(node, prefix=''):
        items = sorted(node.items())
        for i, (part, child) in enumerate(items):
            last = i == len(items) - 1
            yield prefix + ('└── ' if last else '├── ') + (paint(safe_display(part), '1;34' if child else '32') if colored else safe_display(part))
            yield from walk(child, prefix + ('    ' if last else '│   '))
    yield from walk(root)


def select(entries, path, map_name):
    matches = [e for e in entries if e.path == path and (map_name is None or e.map_name == map_name)]
    if not matches:
        raise ValueError('source not found; use list to find exact path')
    if len({e.content for e in matches}) > 1:
        raise ValueError('different versions found; select --map explicitly')
    if matches[0].content is None:
        raise ValueError('sourcesContent missing; no remote lookup is performed')
    return matches[0]



class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_map(js_url, directory):
    """Fetch one conventional .map URL, without following links or redirects."""
    u = urlsplit(js_url)
    if not u.path.endswith(('.js', '.mjs', '.cjs')):
        raise ValueError('expected a JavaScript path ending in .js, .mjs or .cjs')
    map_url = urlunsplit((u.scheme, u.netloc, u.path + '.map', u.query, ''))
    limit = 32 * 1024 * 1024
    req = Request(map_url, headers={'User-Agent': 'Webdump-local/1.0', 'Accept-Encoding': 'identity'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=20) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('source map exceeds 32 MiB limit')
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data, dict) or data.get('version') != 3 or not isinstance(data.get('sources'), list):
        raise ValueError('response is not a supported Source Map v3')
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    name = re.sub(r'[^a-zA-Z0-9._-]', '_', u.path.rsplit('/', 1)[-1])[:120]
    target = directory / (name + '.' + digest[:12] + '.map')
    if target.exists():
        if target.is_symlink() or target.read_bytes() != raw:
            raise ValueError('archive filename collision')
    else:
        with target.open('xb') as f:
            f.write(raw)
    status('Saved', target, '32')
    status('SHA-256', digest, '90')
    return target

def review_path(source):
    """Map a logical source path to a static evidence path."""
    if source.startswith('webpack://'):
        value = source[len('webpack://'):]
    elif '://' not in source:
        value = source
    else:
        return None
    if value.startswith('/') or '\\' in value:
        return None
    parts = [part for part in value.split('/') if part not in ('', '.')]
    if not parts or any(part == '..' or not re.fullmatch(r'[A-Za-z0-9_@.+ -]{1,180}', part) for part in parts):
        return None
    name = parts[-1]
    return Path(*parts[:-1], name)


def export_review(entries, output):
    # Merge into a stable review tree without replacing existing evidence.
    root = output / 'webpack'
    if root.is_symlink():
        raise ValueError('review root must not be a symlink')
    root.mkdir(mode=0o700, exist_ok=True)
    records, written = [], set()

    def checked_target(relative):
        target = root / relative
        parent = root
        for part in relative.parts[:-1]:
            parent = parent / part
            if parent.is_symlink():
                raise ValueError('symlink in review path')
            parent.mkdir(exist_ok=True)
        if target.is_symlink():
            raise ValueError('symlink at review target')
        return target

    for entry in entries:
        record = entry.metadata()
        relative = review_path(entry.path)
        if entry.content is None or relative is None:
            record['review_status'] = 'missing content' if entry.content is None else 'unsupported path'
        else:
            raw = entry.content.encode('utf-8')
            try:
                target = checked_target(relative)
                if target.exists() and target.read_bytes() != raw:
                    relative = Path('_variants', record['sha256'], relative)
                    target = checked_target(relative)
                if target.exists():
                    if target.read_bytes() != raw:
                        raise ValueError('variant filename collision')
                else:
                    with target.open('xb') as f:
                        f.write(raw)
                written.add(target)
                record['review_status'] = 'saved'
                record['review_path'] = relative.as_posix()
            except (OSError, ValueError) as exc:
                record['review_status'] = f'path collision or write error: {exc}'
        records.append(record)
    return root, records, len(written)


def hostname(value):
    url = urlsplit(value)
    host = url.hostname
    if url.scheme not in ('http', 'https') or not host or url.username or url.password:
        raise ValueError('expected HTTP(S) URL without credentials')
    host = host.encode('idna').decode('ascii').lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,252}', host) or '..' in host or host.endswith('.'):
        raise ValueError('unsupported hostname')
    return host


def write_reports(output, export_local=False, preview=False, selected=None):
    entries, warnings = load_maps(output / 'maps', selected)
    if not entries:
        raise ValueError('no readable sources')
    tree = '\n'.join(tree_lines(e.path for e in entries)) + '\n'
    if preview:
        print('\n'.join(tree_lines((e.path for e in entries), colored=True)))
        print(json.dumps(dict(maps=len({e.map_name for e in entries}),
              entries=len(entries), unique_paths=len({e.path for e in entries}),
              embedded=sum(e.content is not None for e in entries), warnings=warnings), indent=2))
        return
    reports = output / 'analysis'
    reports.mkdir(parents=True, exist_ok=True)
    (reports / 'source_tree.txt').write_text(tree, encoding='utf-8')
    records = [e.metadata() for e in entries]
    count = 0
    if export_local:
        review_root, records, count = export_review(entries, output)
        status('Exported', f'{review_root} ({count} files)', '32')
        warnings.extend(f"{r['path']}: {r['review_status']}" for r in records if r['review_status'] != 'saved')
    (reports / 'manifest.json').write_text(
        json.dumps(records, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    stats = dict(maps=len({e.map_name for e in entries}), entries=len(entries),
                 unique_paths=len({e.path for e in entries}),
                 embedded=sum(e.content is not None for e in entries), exported_files=count, warnings=warnings)
    (reports / 'summary.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
    print('\n'.join(tree_lines((e.path for e in entries), colored=True)))
    print(json.dumps(stats, indent=2))
    status('Reports', reports, '32')
    return not warnings


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--url', help='JavaScript URL')
    group.add_argument('--file', type=Path, help='UTF-8 file of local JavaScript URLs, one per line')
    p.add_argument('--download', action='store_true', help='download maps and write the source tree')
    p.add_argument('--output', type=Path, help='destination; default dumps/<hostname>/')
    args = p.parse_args(argv)
    try:
        urls = [args.url] if args.url else list(dict.fromkeys(
            line.strip() for line in args.file.read_text(encoding='utf-8-sig').splitlines()
            if line.strip() and not line.lstrip().startswith('#')))
        if not urls:
            raise ValueError('empty URL list')
        groups = {}
        for value in urls:
            groups.setdefault(hostname(value), []).append(value)
        if args.output is not None and len(groups) != 1:
            raise ValueError('custom --output requires a single hostname')
        failed = False
        for host, values in groups.items():
            output = args.output if args.output is not None else Path('dumps') / host
            maps = output / 'maps'
            preview = not args.download
            selected = []
            if args.download:
                for value in values:
                    try:
                        selected.append(fetch_map(value, maps))
                    except (ValueError, OSError, URLError) as exc:
                        status('ERROR', f'{value}: {exc}', '31', sys.stderr)
                        failed = True
            else:
                status('Preview', 'no network or file writes; showing cached maps', '33')
            try:
                result = write_reports(output, export_local=args.download, preview=preview, selected=selected if args.download else None)
                if result is False:
                    failed = True
            except (ValueError, OSError) as exc:
                status('ERROR', exc, '31', sys.stderr)
                failed = True
        return int(failed)
    except (ValueError, OSError, URLError) as exc:
        status('ERROR', exc, '31', sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
