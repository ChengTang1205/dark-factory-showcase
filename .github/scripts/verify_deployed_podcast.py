"""Verify the podcast listeners receive after a Pages deployment."""
import hashlib
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def fetch(url, *options):
    return subprocess.check_output([
        'curl', '--fail', '--silent', '--show-error', '--location', '--max-time', '30',
        '--proto', '=https', '--proto-redir', '=https', *options, url,
    ])


def verify_audio(url, length, digest):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'audio'
        info = fetch(url, '--range', '0-31', '--output', str(path), '--write-out',
                     '%{http_code}\n%{content_type}\n%header{content-range}').decode().split('\n')
        status, media_type, content_range = info
        audio = path.read_bytes()
    if not media_type.startswith('audio/') or len(audio) < 2:
        raise ValueError(f'Invalid media response at {url}')
    if not (audio.startswith(b'ID3') or (audio[0] == 0xff and audio[1] & 0xe0 == 0xe0)):
        raise ValueError(f'Missing MP3 signature at {url}')
    if status == '206' and content_range == f'bytes 0-31/{length}' and len(audio) == 32:
        return
    if status == '200' and len(audio) == length and hashlib.sha256(audio).hexdigest() == digest:
        return
    raise ValueError(f'Unexpected MP3 length, SHA-256 or byte range at {url}')


def verify(origin, expected):
    body = fetch(f'{origin}/podcast.xml')
    if hashlib.sha256(body).hexdigest() != expected:
        raise ValueError('The public endpoint has not served the feed from this deployment yet')
    episodes = []
    for item in ET.fromstring(body).findall('./channel/item'):
        guid = item.findtext('guid', '')
        match = re.fullmatch(r'signal-brief-daily-(\d{4}-\d{2}-\d{2})', guid)
        enclosure = item.find('enclosure')
        if not match or enclosure is None:
            raise ValueError(f'Malformed podcast item {guid!r}')
        date = match[1]
        url = enclosure.attrib['url']
        name = re.fullmatch(re.escape(f'{origin}/data/archive/podcast/{date}-') + r'([0-9a-f]{64})\.mp3', url)
        length = int(enclosure.attrib['length'])
        if not name or length < 32:
            raise ValueError(f'Invalid enclosure for {date}')
        episodes.append((date, url, length, name[1]))
    dates = [date for date, *_ in episodes]
    if len(dates) < 2 or dates != sorted(set(dates), reverse=True):
        raise ValueError('Expected at least two distinct dated episodes ordered newest first')
    for date, url, length, digest in episodes[:2]:
        verify_audio(url, length, digest)
        print(f'Verified episode {date} ({length} bytes)')
    now = datetime.now(ZoneInfo('Asia/Hong_Kong'))
    due = now.date() if now.hour >= 8 else now.date() - timedelta(days=1)
    if dates[0] > now.date().isoformat():
        raise ValueError(f'The feed contains a future edition: {dates[0]}')
    if dates[0] < due.isoformat():
        print(f'::warning::Expected the {due} edition by now; the latest playable episode is {dates[0]}')


if __name__ == '__main__':
    for attempt in range(9):
        try:
            verify(sys.argv[1].rstrip('/'), sys.argv[2])
            break
        except (ValueError, ET.ParseError, subprocess.CalledProcessError) as exc:
            if attempt == 8:
                raise
            print(f'Waiting for the public deployment: {exc}', flush=True)
            time.sleep(20)
