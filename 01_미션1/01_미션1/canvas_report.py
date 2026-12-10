#!/usr/bin/env python3
"""Collect Canvas announcements and assignment due dates locally."""
import argparse
import csv
import datetime as dt
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid

KST = dt.timezone(dt.timedelta(hours=9))
UTC = dt.timezone.utc
FIELDS = ('id', 'title', 'message', 'posted_at', 'html_url', 'context_code')
ENV_SETTINGS = {
    'base_url': 'CANVAS_BASE_URL',
    'token': 'CANVAS_TOKEN',
    'course_id': 'CANVAS_COURSE_ID',
    'start_date': 'CANVAS_START_DATE',
    'end_date': 'CANVAS_END_DATE',
}
CONFIG_KEYS = {*ENV_SETTINGS, 'output'}

class CanvasError(Exception):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        if not self.hidden:
            if tag in ('br', 'p', 'div', 'tr', 'h1', 'h2', 'h3', 'h4', 'li', 'ul', 'ol', 'table'):
                self.parts.append('\n')
            if tag == 'li':
                self.parts.append('- ')
            if tag in ('td', 'th'):
                self.parts.append('\t')
    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        elif not self.hidden and tag in ('p', 'div', 'tr', 'li', 'h1', 'h2', 'h3', 'h4'):
            self.parts.append('\n')
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)
    def text(self):
        return re.sub(r'\n{3,}', '\n\n', ''.join(self.parts)).strip()

def html_text(value):
    parser = TextHTML()
    parser.feed(value or '')
    return parser.text()

def origin(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme.lower() != 'https' or not p.hostname or p.username or p.password:
        raise CanvasError('HTTPS 주소만 사용할 수 있습니다.')
    try:
        return (p.scheme.lower(), p.hostname.lower(), p.port or 443)
    except ValueError:
        raise CanvasError('주소의 포트가 올바르지 않습니다.')

def parse_time(value):
    if not value:
        return None
    try:
        result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None:
            return None
        return result.astimezone(KST)
    except (ValueError, TypeError, AttributeError):
        return None

def date_arg(value):
    if type(value) is dt.date:
        return value
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError('날짜는 YYYY-MM-DD 형식이어야 합니다.')

def load_settings(path, required):
    settings = {key: os.getenv(name) or None for key, name in ENV_SETTINGS.items()}
    settings['output'] = 'output/canvas.md'
    try:
        content = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        if required:
            raise CanvasError('지정한 YAML 설정 파일을 찾을 수 없습니다.') from None
        return settings
    except (OSError, UnicodeError):
        raise CanvasError('YAML 설정 파일을 UTF-8 텍스트로 읽을 수 없습니다.') from None

    try:
        import yaml
    except ImportError:
        raise CanvasError('YAML 설정을 읽으려면 python3 -m pip install -r requirements.txt를 실행하세요.') from None

    try:
        config = yaml.safe_load(content)
    except (yaml.YAMLError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        mark = getattr(exc, 'problem_mark', None)
        location = f' ({mark.line + 1}행)' if mark is not None else ''
        raise CanvasError(f'YAML 설정 형식을 확인하세요{location}.') from None
    if config is None:
        return settings
    if not isinstance(config, dict) or config.keys() - CONFIG_KEYS:
        raise CanvasError('YAML 설정에는 base_url, token, course_id, start_date, end_date, output 항목을 사용할 수 있습니다.')
    settings.update({key: value for key, value in config.items() if value not in (None, '')})
    return settings

def safe_link(url):
    try:
        p = urllib.parse.urlsplit(url or '')
        if p.scheme.lower() not in ('https', 'http') or not p.hostname:
            return ''
        return urllib.parse.quote(url, safe=':/?#[]@!$&\'*+,;=%-._~')
    except ValueError:
        return ''

def md(value):
    return str(value or '').replace('\\', '\\\\').replace('|', '\\|').replace('\n', ' ').replace('\r', ' ').replace('<', '&lt;').replace('>', '&gt;').replace('[', '\\[').replace(']', '\\]')

def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='', dir=str(path.parent), delete=False) as f:
        name = f.name
        try:
            f.write(data)
        except BaseException:
            os.unlink(name)
            raise
    os.replace(name, path)

class Client:
    def __init__(self, base, token):
        self.base = base.rstrip('/')
        self.origin = origin(base)
        self.token = token
        self.opener = urllib.request.build_opener(NoRedirect)
    def fetch(self, url):
        if origin(url) != self.origin:
            raise CanvasError('다음 페이지가 다른 HTTPS 출처를 가리켜 중단했습니다.')
        req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'application/json'})
        try:
            with self.opener.open(req, timeout=30) as response:
                body = response.read()
                status = response.status
                links = response.headers.get_all('Link', [])
        except urllib.error.HTTPError as e:
            raise CanvasError('Canvas HTTP %s: 인증, 강의 권한 또는 API 주소를 확인하세요.' % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise CanvasError('Canvas 연결에 실패했습니다: %s' % type(e).__name__)
        if status != 200:
            raise CanvasError('Canvas가 예상하지 못한 HTTP 상태 %s를 반환했습니다.' % status)
        try:
            obj = json.loads(body.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise CanvasError('응답이 UTF-8 JSON이 아닙니다. API 주소 또는 로그인을 확인하세요.')
        return obj, body, status, links
    def pages(self, path, params, on_page=None):
        url = self.base + path + '?' + urllib.parse.urlencode(params, doseq=True)
        seen = set()
        while url:
            if url in seen:
                raise CanvasError('페이지 연결이 반복되어 중단했습니다.')
            seen.add(url)
            obj, body, status, links = self.fetch(url)
            if on_page:
                on_page(body, status, isinstance(obj, list))
            if not isinstance(obj, list):
                raise CanvasError('API 응답이 JSON 배열이 아닙니다.')
            yield obj
            next_url = None
            for header in links:
                for part in re.split(r',\s*(?=<)', header):
                    m = re.match(r'\s*<([^>]+)>\s*;(.*)', part)
                    if m and re.search(r'\brel\s*=\s*["\']?next(?:["\'\s;]|$)', m.group(2)):
                        next_url = urllib.parse.urljoin(url, m.group(1))
                        if origin(next_url) != self.origin:
                            raise CanvasError('다음 페이지가 다른 HTTPS 출처를 가리켜 중단했습니다.')
            url = next_url
    def one(self, path, params):
        url = self.base + path + '?' + urllib.parse.urlencode(params, doseq=True)
        obj, _, _, _ = self.fetch(url)
        if not isinstance(obj, dict):
            raise CanvasError('강의 응답이 JSON 객체가 아닙니다.')
        return obj

def course_window(course):
    term = course.get('term') or {}
    start = parse_time(term.get('start_at'))
    end = parse_time(term.get('end_at'))
    source = '학기'
    if not start or not end:
        course_start = parse_time(course.get('start_at'))
        course_end = parse_time(course.get('end_at'))
        if not start and not end:
            source = '강의'
        else:
            source = '학기/강의 보완'
        start = start or course_start
        end = end or course_end
    return start, end, source

def date_bounds(start, end):
    a = dt.datetime.combine(start, dt.time.min, KST).astimezone(UTC)
    b = dt.datetime.combine(end, dt.time.max.replace(microsecond=0), KST).astimezone(UTC)
    return a.isoformat().replace('+00:00', 'Z'), b.isoformat().replace('+00:00', 'Z')

def link_label(label, url):
    safe = safe_link(url)
    return '[%s](%s)' % (md(label), safe) if safe else md(label)

def main():
    parser = argparse.ArgumentParser(description='Canvas 공지와 과제 마감일을 Markdown으로 수집합니다.')
    parser.add_argument('--config', type=Path, help='YAML 설정 파일 (기본: canvas.yaml)')
    parser.add_argument('--course-id')
    parser.add_argument('--start-date', type=date_arg)
    parser.add_argument('--end-date', type=date_arg)
    parser.add_argument('--output')
    parser.add_argument('--probe', action='store_true', help='공지 한 건의 제목과 본문을 확인')
    args = parser.parse_args()

    settings = load_settings(args.config or Path('canvas.yaml'), required=args.config is not None)
    for key in ('course_id', 'start_date', 'end_date', 'output'):
        if getattr(args, key) is None:
            setattr(args, key, settings[key])
    for key in ('start_date', 'end_date'):
        value = getattr(args, key)
        if value is not None:
            try:
                setattr(args, key, date_arg(value))
            except argparse.ArgumentTypeError as exc:
                parser.error(f'{key}: {exc}')
    if not isinstance(args.output, str) or not args.output.strip():
        parser.error('output에는 Markdown 파일 경로를 입력하세요.')
    output_path = Path(args.output).resolve()
    protected = [Path('data').resolve()]
    if output_path.suffix.lower() != '.md' or any(output_path == p or p in output_path.parents for p in protected):
        parser.error('출력은 data 밖의 .md 파일이어야 합니다.')
    token = settings['token']
    base = settings['base_url']
    if not isinstance(base, str) or not base.strip():
        parser.error('canvas.yaml의 base_url에 학교 Canvas HTTPS 주소를 입력하세요.')
    if not isinstance(token, str) or not token.strip():
        parser.error('canvas.yaml의 token에 개인 토큰을 따옴표로 감싸 입력하세요.')
    token = token.strip()
    if not re.fullmatch(r'[!-~]+', token):
        parser.error('token에는 공백이나 줄바꿈이 없는 개인 토큰을 입력하세요.')
    if args.course_id is not None and not re.fullmatch(r'[0-9]+', str(args.course_id)):
        parser.error('강의 ID는 숫자여야 합니다.')
    if args.start_date and args.end_date and args.start_date > args.end_date:
        parser.error('시작일은 종료일보다 늦을 수 없습니다.')
    client = Client(base.strip(), token)
    today = dt.datetime.now(KST).date()
    if args.course_id:
        courses = [client.one('/api/v1/courses/' + str(args.course_id), [('include[]', 'term')])]
    else:
        courses = [c for page in client.pages('/api/v1/courses', [('enrollment_state', 'active'), ('include[]', 'term'), ('per_page', '100')]) for c in page]
        selected, ambiguous = [], []
        for c in courses:
            start, end, source = course_window(c)
            if not start or not end:
                ambiguous.append(str(c.get('id')) + ' ' + str(c.get('name', '')))
            elif start.date() <= today <= end.date():
                selected.append(c)
        if ambiguous:
            print('학기/강의 기간이 불완전하여 자동 선택에서 제외: ' + ', '.join(ambiguous), file=sys.stderr)
        courses = selected
    if not courses:
        raise CanvasError('현재 학기로 확인된 강의가 없습니다. --course-id와 날짜를 직접 지정하세요.')
    windows = []
    for course in courses:
        start, end, source = course_window(course)
        first = args.start_date or (start.date() if start else None)
        last = args.end_date or today
        if not first:
            raise CanvasError('강의 %s의 학기 시작일이 없습니다. --start-date를 지정하세요.' % course.get('id'))
        if first > last:
            raise CanvasError('강의 %s의 조회 시작일이 종료일보다 늦습니다.' % course.get('id'))
        windows.append((course, first, last, source))
    if args.probe:
        course, first, last, _ = windows[0]
        a, b = date_bounds(first, last)
        pages = client.pages('/api/v1/announcements', [('context_codes[]', 'course_' + str(course['id'])), ('start_date', a), ('end_date', b), ('active_only', 'true'), ('per_page', '1')])
        page = next(pages)
        if not page:
            print('조회 기간에 공지가 없습니다. 기간과 화면 게시일을 확인하세요.')
        else:
            item = page[0]
            print('강의: %s (%s)\n공지 ID: %s\n제목: %s\n본문:\n%s\n원문: %s\nCanvas 화면과 제목 및 본문을 직접 대조하세요.' % (course.get('name', ''), course['id'], item.get('id', ''), item.get('title', ''), html_text(item.get('message')), item.get('html_url', '')))
        return
    run_id = dt.datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    run = Path('data/raw') / run_id
    run.mkdir(parents=True)
    manifest = {'run_id': run_id, 'collected_at': dt.datetime.now(UTC).isoformat(), 'status': 'incomplete', 'status_scope': 'raw announcement and assignment collection', 'courses': [], 'pages': [], 'announcement_count': 0, 'duplicate_id_count': 0, 'missing_fields': []}
    announcements, assignments = [], []
    def write_manifest():
        atomic(run / 'manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    write_manifest()
    try:
        for course, first, last, source in windows:
            cid = str(course['id'])
            manifest['courses'].append({'course_id': cid, 'name': course.get('name'), 'start_date': str(first), 'end_date': str(last), 'date_source': source})
            a, b = date_bounds(first, last)
            def save_page(body, status, is_array):
                name = 'page-%03d.json' % (len(manifest['pages']) + 1)
                (run / name).write_bytes(body)
                manifest['pages'].append({'file': name, 'course_id': cid, 'status_code': status, 'json_array': is_array})
                write_manifest()
            for page in client.pages('/api/v1/announcements', [('context_codes[]', 'course_' + cid), ('start_date', a), ('end_date', b), ('active_only', 'true'), ('per_page', '100')], save_page):
                for item in page:
                    if not isinstance(item, dict):
                        raise CanvasError('공지 배열에 객체가 아닌 항목이 있습니다.')
                    missing = [field for field in FIELDS if field not in item]
                    if missing:
                        manifest['missing_fields'].append({'course_id': cid, 'id': item.get('id'), 'fields': missing})
                    manifest['announcement_count'] += 1
                    if missing:
                        raise CanvasError('공지 필수 필드가 누락되었습니다. manifest.json을 확인하세요.')
                    if item['context_code'] != 'course_' + cid:
                        raise CanvasError('공지의 강의 코드가 요청한 강의와 다릅니다.')
                    announcements.append((course, item))
            for page in client.pages('/api/v1/courses/' + cid + '/assignments', [('override_assignment_dates', 'true'), ('per_page', '100')]):
                for item in page:
                    if not isinstance(item, dict):
                        raise CanvasError('과제 배열에 객체가 아닌 항목이 있습니다.')
                    if item.get('published', True):
                        assignments.append((course, item))
        ids = [(str(c['id']), str(a.get('id'))) for c, a in announcements if a.get('id') is not None]
        manifest['duplicate_id_count'] = len(ids) - len(set(ids))
        seen_ids = set()
        unique_announcements = []
        for course, item in announcements:
            key = (str(course['id']), str(item['id']))
            if key not in seen_ids:
                seen_ids.add(key)
                unique_announcements.append((course, item))
        announcements = unique_announcements
        manifest['unique_announcement_count'] = len(announcements)
        manifest['page_count'] = len(manifest['pages'])
        manifest['assignment_count'] = len(assignments)
        manifest['status'] = 'complete'
        write_manifest()
    except Exception as exc:
        manifest['error'] = str(exc) if isinstance(exc, CanvasError) else type(exc).__name__
        manifest['page_count'] = len(manifest['pages'])
        write_manifest()
        raise
    prepared = []
    for course, item in announcements:
        prepared.append(json.dumps({'id': item.get('id'), 'course_id': course['id'], 'title': item.get('title'), 'message_text': html_text(item.get('message')), 'posted_at': item.get('posted_at'), 'html_url': item.get('html_url')}, ensure_ascii=False))
    atomic('data/prepared/announcements.jsonl', '\n'.join(prepared) + ('\n' if prepared else ''))
    gold = Path('data/eval/gold.csv')
    gold.parent.mkdir(parents=True, exist_ok=True)
    try:
        with gold.open('x', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow(['course_id', 'assignment_name', 'due_date', 'due_time', 'deadline_status', 'submission_method', 'source_ids', 'evidence'])
    except FileExistsError:
        pass
    def assignment_key(row):
        t = parse_time(row[1].get('due_at'))
        return (t is None, t or dt.datetime.max.replace(tzinfo=KST), str(row[1].get('name', '')))
    lines = ['# Canvas 공지와 과제 마감일', '', '수집 시각: %s' % dt.datetime.now(KST).strftime('%Y-%m-%d %H:%M KST'), '', '공지 %d건, 과제 %d건. 마감일은 Canvas 과제의 due_at 필드이며 공지에서 추출하거나 정정 여부를 판단한 결과가 아닙니다.' % (len(announcements), len(assignments)), '', '## 수집 범위', '']
    for course, first, last, source in windows:
        lines.append('- %s (ID %s): 공지 %s ~ %s, 기간 기준: %s. 과제는 조회 기간으로 제한하지 않음.' % (md(course.get('name')), md(course.get('id')), first, last, source))
    lines += ['', '## 과제 마감일 (한국시간)', '', '| 마감일 | 강의 | 과제 | 제출 방법 |', '| --- | --- | --- | --- |']
    for course, item in sorted(assignments, key=assignment_key):
        t = parse_time(item.get('due_at'))
        due = t.strftime('%Y-%m-%d %H:%M:%S') if t else '마감일 확인 필요'
        methods = ', '.join(item.get('submission_types') or [])
        lines.append('| %s | %s (%s) | %s | %s |' % (due, md(course.get('name')), md(course.get('id')), link_label(item.get('name'), item.get('html_url')), md(methods)))
    if not assignments:
        lines.append('| 과제 없음 | | | |')
    for course, first, last, source in windows:
        lines += ['', '## 공지: %s (ID %s)' % (md(course.get('name')), md(course.get('id'))), '']
        for c, item in announcements:
            if c['id'] != course['id']:
                continue
            lines += ['### %s' % md(item.get('title')), '', 'ID: %s · 게시: %s · %s' % (md(item.get('id')), md(item.get('posted_at')), link_label('원문', item.get('html_url'))), '', '```text']
            # Avoid allowing announcement text to terminate the fenced block.
            lines += [html_text(item.get('message')).replace('```', '`\u200b``'), '```', '']
    atomic(args.output, '\n'.join(lines) + '\n')
    print('완료: %s (공지 %d건, 과제 %d건); 원본: %s' % (args.output, len(announcements), len(assignments), run))
    print('공지 한 건의 제목과 본문을 Canvas 화면과 직접 대조하세요.')

if __name__ == '__main__':
    try:
        main()
    except (CanvasError, OSError, ValueError) as exc:
        print('오류: %s' % exc, file=sys.stderr)
        sys.exit(1)
