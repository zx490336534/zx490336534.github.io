#!/usr/bin/env python3
"""Validate a batch and optionally publish a verified GitHub release."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
from archive_guard import guard_archive, require_draft_target
from source_guard import validate_source

REPO = 'zx490336534/zx490336534.github.io'
BRANCH = 'refs/heads/video-media-stage'
ARCHIVE = 'c59f936f39ed466d479d773f42f3d9161afdfb1b'
EXPECTED = {'tag', 'assets', 'sources'}
TAG = re.compile(r'article-videos-remaster-[0-9]{8}-[0-9]{4}')
NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,119}-xiaoxiao\.mp4')
HEX64 = re.compile(r'[0-9a-f]{64}')
HEX40 = re.compile(r'[0-9a-f]{40}')


def require(test, error):
    if not test:
        raise ValueError(error)


def is_match(pattern, text):
    return isinstance(text, str) and pattern.fullmatch(text) is not None


def read_json(path):
    def unique_object(items):
        result = dict(items)
        require(len(result) == len(items), 'duplicate JSON key')
        return result
    return json.loads(path.read_text(), object_pairs_hook=unique_object)


def validate(stage):
    manifest = stage / 'manifest.json'
    media = stage / 'media'
    sources = stage / 'sources'
    require(not stage.is_symlink() and not manifest.is_symlink()
            and manifest.is_file() and not media.is_symlink() and media.is_dir(),
            'missing stage inputs or unexpected symlink')
    require(manifest.stat().st_size <= 16384, 'manifest too large')
    data = read_json(manifest)
    require(isinstance(data, dict) and set(data) == EXPECTED, 'invalid manifest keys')
    tag, items = data['tag'], data['assets']
    require(is_match(TAG, tag), 'invalid release tag')
    require(isinstance(items, list) and 1 <= len(items) <= 12, 'expected 1–12 assets')
    assets = {}
    for item in items:
        require(isinstance(item, dict) and set(item) == {'file','sha256','duration'},
                'invalid asset keys')
        name, sha, duration = item['file'], item['sha256'], item['duration']
        require(is_match(NAME, name) and name not in assets, 'invalid or duplicate file')
        require(is_match(HEX64, sha), f'{name}: invalid digest')
        require(type(duration) in (int, float) and 10 <= duration <= 900,
                f'{name}: duration must be 10–900 seconds')
        f = media / name
        require(not f.is_symlink() and f.is_file(), f'{name}: missing, unsafe, or non-regular')
        size = f.stat().st_size
        require(0 < size <= 50 * 1024**2, f'{name}: size outside policy')
        with f.open('rb') as fd:
            require(hashlib.file_digest(fd, 'sha256').hexdigest() == sha, f'{name}: hash mismatch')
        meta = json.loads(subprocess.check_output([
            'ffprobe', '-v', 'error', '-of', 'json', '-show_streams', '-show_format',
            '-protocol_whitelist', 'file', str(f.resolve())], timeout=30))
        streams, fmt = meta['streams'], meta['format']
        video = [s for s in streams if s['codec_type'] == 'video']
        audio = [s for s in streams if s['codec_type'] == 'audio']
        require(len(streams) == 2 and len(video) == len(audio) == 1,
                f'{name}: need exactly one video and one audio track')
        v, a = video[0], audio[0]
        # ffprobe reports full-range 8-bit 4:2:0 AVC as yuvj420p.
        pix = v.get('pix_fmt')
        valid_pix = pix == 'yuv420p' or (pix == 'yuvj420p' and v.get('color_range') == 'pc')
        require((v['codec_name'], v['width'], v['height']) == ('h264', 1920, 1080)
                and valid_pix and not v.get('disposition', {}).get('attached_pic')
                and not any(float(s.get("rotation", 0)) % 360 for s in v.get("side_data_list", [])),
                f"{name}: need unrotated 1920x1080 H.264 8-bit 4:2:0")
        require(a['codec_name'] == 'aac' and 'mp4' in fmt['format_name'].split(','),
                f'{name}: need an AAC MP4')
        for track in (fmt, v, a):
            seconds = float(track['duration'])
            require(math.isfinite(seconds) and abs(seconds-duration) <= 0.5,
                    f'{name}: duration mismatch')
        assets[name] = (size, 'sha256:' + sha, str(f.resolve()))
    require({p.name for p in media.iterdir()} == assets.keys(), 'unlisted media inputs')
    expected_sources = {n.removesuffix('-xiaoxiao.mp4') + '-source.tar.gz' for n in assets}
    require(not sources.is_symlink() and sources.is_dir(), 'missing source directory')
    require(isinstance(data['sources'], list) and len(data['sources']) == len(expected_sources),
            'one source archive required per video')
    seen = set()
    for item in data['sources']:
        require(isinstance(item, dict) and set(item) == {'file', 'sha256'}, 'invalid source item')
        name, sha = item['file'], item['sha256']
        require(isinstance(name, str) and name in expected_sources and name not in seen,
                'unmatched or duplicate editable source')
        require(is_match(HEX64, sha), 'invalid source digest')
        path = sources / name
        validate_source(path)
        with path.open('rb') as fd:
            require(hashlib.file_digest(fd, 'sha256').hexdigest() == sha, 'editable source digest mismatch')
        assets[name] = (path.stat().st_size, 'sha256:' + sha, str(path.resolve()))
        seen.add(name)
    require({p.name for p in sources.iterdir()} == expected_sources, 'unlisted source inputs')
    return tag, assets


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True, timeout=180)


def api(endpoint, *args):
    return json.loads(gh('api', f'repos/{REPO}/{endpoint}', *args))


def remote_assets(release, expected, complete):
    remote = {}
    for row in release['assets']:
        name = row['name']
        require(name in expected and name not in remote, 'unexpected remote asset')
        require((row['size'], row['digest']) == expected[name][:2]
                and row['state'] == 'uploaded', f'asset {name} failed remote verification')
        remote[name] = row
    require(not complete or remote.keys() == expected.keys(), 'upload incomplete')
    return remote


def require_tag_state(tag, present):
    ref = 'refs/tags/' + tag
    rows = [r for r in api('git/matching-refs/tags/' + tag) if r['ref'] == ref]
    if not present:
        require(not rows, 'tag already exists')
        return
    require(len(rows) == 1, 'published tag missing or ambiguous')
    obj = rows[0]['object']
    path = set()
    while obj.get('type') == 'tag':
        sha = obj.get('sha')
        require(is_match(HEX40, sha) and sha not in path and len(path) < 4, 'invalid annotated tag chain')
        path.add(sha)
        wrapped = api('git/tags/' + sha)
        require(wrapped.get('sha') == sha, 'tag object mismatch')
        obj = wrapped['object']
    require(obj.get('type') == 'commit' and obj.get('sha') == ARCHIVE,
            'public release tag does not reference the clean archive')


def publish(stage, tag, assets):
    sha = os.environ.get('GITHUB_SHA')
    require(os.environ.get('GITHUB_REPOSITORY') == REPO
            and os.environ.get('GITHUB_REF') == BRANCH
            and os.environ.get('GITHUB_EVENT_NAME') == 'push' and is_match(HEX40, sha),
            'unapproved execution context')
    guard_archive(api, ARCHIVE)
    marker = 'Verified article video batch. Stage commit: ' + sha
    result = [r for page in api('releases', '--paginate', '--slurp') for r in page
              if r['tag_name'] == tag]
    require(len(result) <= 1, 'ambiguous release tag')
    if not result:
        require_tag_state(tag, present=False)
        release = api('releases', '-X','POST', '-f', 'tag_name=' + tag,
                      '-f', 'name=' + tag, '-f', 'body=' + marker, '-f',
                      'target_commitish=' + ARCHIVE, '-F', 'draft=true', '-f', 'make_latest=false')
    else:
        release = result[0]
    require(release['tag_name'] == tag and release['name'] == tag
            and release['body'] == marker and not release['prerelease'],
            'release belongs to a different or modified batch')
    require_draft_target(release, ARCHIVE)
    ident = release['id']
    require(type(ident) is int and ident > 0, 'invalid release ID')
    uploaded = remote_assets(release, assets, complete=not release['draft'])
    if release['draft']:
        require_tag_state(tag, present=False)
        missing = [data[2] for name, data in assets.items() if name not in uploaded]
        if missing:
            gh('release', 'upload', tag, '--repo', REPO, '--', *missing)
        latest = api('releases/' + str(ident))
        require(latest['draft'] and latest['body'] == marker and latest['tag_name'] == tag,
                'draft changed mid-publish')
        require_draft_target(latest, ARCHIVE)
        remote_assets(latest, assets, complete=True)
        guard_archive(api, ARCHIVE)
        require_tag_state(tag, present=False)
        public = api('releases/' + str(ident), '-X','PATCH', '-F','draft=false',
                     '-f', 'make_latest=false')
        require(not public['draft'] and public['tag_name'] == tag, 'release did not publish')
        remote_assets(public, assets, complete=True)
    require_tag_state(tag, present=True)
    for name in assets:
        print(f'https://github.com/{REPO}/releases/download/{tag}/{name}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--stage', type=Path, default=Path(__file__).parent)
    p.add_argument('--publish', action='store_true')
    args = p.parse_args()
    tag, assets = validate(args.stage)
    print(f'Validated {tag}: {len(assets)} article video(s)')
    if args.publish:
        publish(args.stage, tag, assets)
