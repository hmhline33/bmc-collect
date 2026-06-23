import os
import sys
import uuid
import json
import hashlib
import sqlite3
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, render_template, request, jsonify, send_file, abort
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

def safe_filename(name):
    """한글·영문 모두 허용, OS에서 금지된 문자만 제거"""
    name = re.sub(r'[/\\:*?"<>|\x00]', '_', name).strip('. ')
    return name or 'file'

# PyInstaller 번들 실행 시 경로 처리
if getattr(sys, 'frozen', False):
    BASE_DIR = sys._MEIPASS
    EXE_DIR  = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR  = BASE_DIR

load_dotenv(dotenv_path=os.path.join(EXE_DIR, '.env'))

app = Flask(__name__, template_folder=os.path.join(BASE_DIR, 'templates'))
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20 MB

_db_path     = os.environ.get('DB_PATH', 'bmc.db')
DB_PATH      = _db_path if os.path.isabs(_db_path) else os.path.join(EXE_DIR, _db_path)
STORAGE_ROOT = os.environ.get('STORAGE_ROOT', os.path.join(EXE_DIR, 'uploads'))
ADMIN_PIN    = os.environ.get('ADMIN_PIN', '1234')
KST          = ZoneInfo('Asia/Seoul')
ALLOWED_EXT  = {'.hwp', '.hwpx', '.hwt', '.hwtx', '.xlsx', '.xls', '.xlsm', '.xlsb', '.zip', '.pdf', '.jpg', '.jpeg', '.png'}

VALID_LABEL_KEYS = {
    'logoMain', 'logoSub', 'homeCatTitle', 'myTasksTitle',
    'catStatusTitle', 'catFormTitle', 'submitFormTitle', 'submitUploadTitle',
    'refStatusTitle', 'settingsCatTitle', 'settingsUserTitle', 'settingsAlertTitle',
}


# ─── DB ────────────────────────────────────────────────────────────────────

def get_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA foreign_keys=ON')
    return db


def init_db():
    db = get_db()
    db.executescript('''
    CREATE TABLE IF NOT EXISTS categories (
        id            TEXT PRIMARY KEY,
        name          TEXT NOT NULL,
        mode          TEXT,
        deadline_at   TEXT NOT NULL,
        meeting_at    TEXT,
        purpose_label TEXT,
        manager       TEXT NOT NULL DEFAULT '미지정',
        cycle         TEXT,
        op_status     TEXT NOT NULL DEFAULT '운영중',
        form_file     TEXT,
        banner_title  TEXT,
        banner_sub    TEXT,
        pdf_file_name TEXT,
        db_form_files TEXT,
        sort_order      INTEGER NOT NULL DEFAULT 0,
        visible_to_dept INTEGER NOT NULL DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS depts (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id  TEXT NOT NULL REFERENCES categories(id),
        dept_name    TEXT NOT NULL,
        file_name    TEXT,
        file_path    TEXT,
        submitted_at TEXT,
        UNIQUE(category_id, dept_name)
    );

    CREATE TABLE IF NOT EXISTS indicators (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id    TEXT NOT NULL REFERENCES categories(id),
        code           TEXT NOT NULL,
        name           TEXT NOT NULL,
        sub            TEXT NOT NULL,
        dept           TEXT NOT NULL,
        big_category   TEXT,
        mid_category   TEXT,
        need_hwp       INTEGER NOT NULL DEFAULT 0,
        need_xlsx      INTEGER NOT NULL DEFAULT 0,
        need_proof     INTEGER NOT NULL DEFAULT 0,
        has_hwp        INTEGER NOT NULL DEFAULT 0,
        has_xlsx       INTEGER NOT NULL DEFAULT 0,
        has_proof      INTEGER NOT NULL DEFAULT 0,
        hwp_file       TEXT,
        xlsx_file      TEXT,
        proof_file     TEXT,
        hwp_path       TEXT,
        xlsx_path      TEXT,
        proof_path     TEXT,
        form_hwp_file  TEXT,
        form_xlsx_file TEXT,
        change_type    TEXT,
        sort_order     INTEGER NOT NULL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS users (
        id   TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        dept TEXT NOT NULL DEFAULT '미지정',
        task TEXT,
        role TEXT NOT NULL DEFAULT '담당자'
    );

    CREATE TABLE IF NOT EXISTS labels (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    ''')
    db.commit()
    # 기존 DB 마이그레이션: visible_to_dept 컬럼 추가
    try:
        db.execute('ALTER TABLE categories ADD COLUMN visible_to_dept INTEGER NOT NULL DEFAULT 1')
        db.commit()
    except Exception:
        pass
    db.close()


# ─── 날짜 헬퍼 ─────────────────────────────────────────────────────────────

WEEKDAY_KR = ['일','월','화','수','목','금','토']

def parse_iso(iso_str):
    if not iso_str:
        return None
    try:
        if 'T' in iso_str:
            dt = datetime.fromisoformat(iso_str)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=KST)
        else:
            dt = datetime.fromisoformat(iso_str + 'T00:00:00').replace(tzinfo=KST)
        return dt
    except Exception:
        return None

def fmt_md(d):
    return f"{d.month}.{d.day}"

def fmt_hm(d):
    return f"{d.hour:02d}:{d.minute:02d}"

def js_day(d):
    """Python weekday (Mon=0) → JS getDay() (Sun=0)"""
    return (d.weekday() + 1) % 7

def fmt_deadline_short(iso):
    d = parse_iso(iso)
    if not d:
        return ''
    return f"마감 {fmt_md(d)} {fmt_hm(d)}"

def fmt_deadline_full(iso):
    d = parse_iso(iso)
    if not d:
        return ''
    return f"{fmt_md(d)}.({WEEKDAY_KR[js_day(d)]}) {fmt_hm(d)}"

def fmt_meeting_info(c):
    meeting_at    = c.get('meetingAt') or c.get('meeting_at')
    deadline_at   = c.get('deadlineAt') or c.get('deadline_at')
    purpose_label = c.get('purposeLabel') or c.get('purpose_label')
    if meeting_at:
        md = parse_iso(meeting_at)
        return (f"회의일: {md.year}.{fmt_md(md)}.({WEEKDAY_KR[js_day(md)]}) "
                f"· 마감: {fmt_deadline_full(deadline_at)}")
    if purpose_label:
        return f"{purpose_label} · 마감: {fmt_deadline_full(deadline_at)}"
    return f"마감: {fmt_deadline_full(deadline_at)}"

def fmt_banner_sub(c):
    meeting_at = c.get('meetingAt') or c.get('meeting_at')
    banner_sub  = c.get('bannerSub') or c.get('banner_sub')
    if meeting_at:
        d = parse_iso(meeting_at)
        return f"회의일: {d.year}. {d.month}. {d.day}.({WEEKDAY_KR[js_day(d)]})"
    return banner_sub or ''

def compute_deadline_state(dept_count, done_count, deadline_at):
    if not dept_count:
        return 'wait'
    if done_count >= dept_count:
        return 'done'
    now = datetime.now(KST)
    deadline = parse_iso(deadline_at)
    if deadline and now > deadline:
        return 'miss'
    return 'wait'


# ─── DB 조회 / 변환 ─────────────────────────────────────────────────────────

def indicator_complete(ind):
    for k in ('hwp', 'xlsx', 'proof'):
        if ind[f'need_{k}'] and not ind[f'has_{k}']:
            return False
    return True

def transform_indicator(ind):
    d = dict(ind)
    ffiles = None
    if d.get('form_hwp_file') or d.get('form_xlsx_file'):
        ffiles = {'hwp': d.get('form_hwp_file'), 'xlsx': d.get('form_xlsx_file')}
    return {
        'id':         d['id'],
        'code':       d['code'],
        'name':       d['name'],
        'sub':        d['sub'],
        'dept':       d['dept'],
        'big':        d['big_category'],
        'mid':        d['mid_category'],
        'need':       {'hwp': bool(d['need_hwp']), 'xlsx': bool(d['need_xlsx']), 'proof': bool(d['need_proof'])},
        'has':        {'hwp': bool(d['has_hwp']),  'xlsx': bool(d['has_xlsx']),  'proof': bool(d['has_proof'])},
        'formFiles':  ffiles,
        'changeType': d.get('change_type'),
        'sortOrder':  d['sort_order'],
    }

def transform_dept(d):
    submitted = d['submitted_at']
    time_str = submitted[:16].replace('T', ' ') if submitted else '—'
    return {
        'id':   d['id'],
        'name': d['dept_name'],
        'file': d['file_name'] or '—',
        'time': time_str,
        'done': bool(submitted),
    }

def get_categories(db):
    rows = db.execute('SELECT * FROM categories ORDER BY sort_order, rowid').fetchall()
    result = []
    for row in rows:
        c = dict(row)
        cat = {
            'id':           c['id'],
            'name':         c['name'],
            'mode':         c['mode'],
            'deadlineAt':   c['deadline_at'],
            'meetingAt':    c['meeting_at'],
            'purposeLabel': c['purpose_label'],
            'manager':      c['manager'],
            'cycle':        c['cycle'] or '',
            'opStatus':     c['op_status'],
            'formFile':     c['form_file'] or '',
            'bannerTitle':  c['banner_title'] or '',
            'bannerSub':    c['banner_sub'] or '',
            'pdfFileName':  c['pdf_file_name'] or '',
            'dbFormFiles':    json.loads(c['db_form_files']) if c['db_form_files'] else None,
            'visibleToDept':  bool(c['visible_to_dept']),
        }
        if c['mode'] == 'indicator':
            inds = db.execute(
                'SELECT * FROM indicators WHERE category_id=? ORDER BY sort_order',
                (c['id'],)
            ).fetchall()
            inds_list  = [transform_indicator(i) for i in inds]
            done_count = sum(1 for i in inds if indicator_complete(i))
            cat['indicators'] = inds_list
            cat['deptCount']  = len(inds_list)
            cat['doneCount']  = done_count
            cat['fillClass']  = 'fill-blue'
        else:
            depts = db.execute(
                'SELECT * FROM depts WHERE category_id=? ORDER BY id',
                (c['id'],)
            ).fetchall()
            depts_list = [transform_dept(d) for d in depts]
            done_count = sum(1 for d in depts if d['submitted_at'])
            cat['depts']     = depts_list
            cat['deptCount'] = len(depts_list)
            cat['doneCount'] = done_count
            cat['fillClass'] = 'fill-green'

        cat['deadlineState'] = compute_deadline_state(
            cat['deptCount'], cat['doneCount'], c['deadline_at'])
        cat['deadlineShort'] = fmt_deadline_short(c['deadline_at'])
        cat['meetingInfo']   = fmt_meeting_info(cat)
        cat['bannerSub']     = fmt_banner_sub(cat)
        result.append(cat)
    return result

def get_users(db):
    rows = db.execute('SELECT id, name, dept, task, role FROM users ORDER BY rowid').fetchall()
    return [dict(r) for r in rows]

def get_labels(db):
    rows = db.execute('SELECT key, value FROM labels').fetchall()
    return {r['key']: r['value'] for r in rows}


# ─── 라우트: 메인 ──────────────────────────────────────────────────────────

@app.route('/')
def index():
    db   = get_db()
    data = {
        'categories':  get_categories(db),
        'users':       get_users(db),
        'labels':      get_labels(db),
        'storageRoot': STORAGE_ROOT,
    }
    db.close()
    return render_template('index.html', init_data=data)

@app.route('/api/init')
def api_init():
    db   = get_db()
    data = {
        'categories': get_categories(db),
        'users':      get_users(db),
        'labels':     get_labels(db),
    }
    db.close()
    return jsonify(data)


# ─── API: 관리자 인증 ─────────────────────────────────────────────────────
@app.route('/api/admin-auth', methods=['POST'])
def api_admin_auth():
    data = request.get_json() or {}
    pin  = str(data.get('pin', '')).strip()
    if pin == ADMIN_PIN:
        return jsonify({'ok': True})
    return jsonify({'ok': False, 'error': 'PIN이 올바르지 않습니다'}), 401


# ─── API: 카테고리 ─────────────────────────────────────────────────────────

@app.route('/api/categories', methods=['GET'])
def api_get_categories():
    db   = get_db()
    cats = get_categories(db)
    db.close()
    return jsonify(cats)

@app.route('/api/categories', methods=['POST'])
def api_create_category():
    data = request.get_json() or {}
    name        = (data.get('name') or '').strip()
    deadline_at = (data.get('deadlineAt') or '').strip()
    if not name or not deadline_at:
        return jsonify({'error': '카테고리명과 마감 일시는 필수입니다'}), 400

    base   = ''.join(c for c in name if c.isascii() and c.isalnum()).lower() or 'cat'
    db     = get_db()
    cat_id = base
    n = 1
    while db.execute('SELECT 1 FROM categories WHERE id=?', (cat_id,)).fetchone():
        n += 1
        cat_id = f'{base}-{n}'

    max_ord = db.execute('SELECT COALESCE(MAX(sort_order),0) FROM categories').fetchone()[0]
    db.execute(
        '''INSERT INTO categories
           (id,name,deadline_at,manager,cycle,op_status,form_file,banner_title,pdf_file_name,sort_order)
           VALUES (?,?,?,?,?,?,?,?,?,?)''',
        (cat_id, name, deadline_at,
         data.get('manager', '미지정'),
         data.get('cycle', '-'),
         data.get('opStatus', '준비중'),
         data.get('formFile', ''),
         data.get('bannerTitle', name),
         data.get('pdfFileName', f'{name}_취합.pdf'),
         max_ord + 10))
    db.commit()
    db.close()
    return jsonify({'id': cat_id}), 201

@app.route('/api/categories/<cat_id>', methods=['PUT'])
def api_update_category(cat_id):
    data = request.get_json() or {}
    db   = get_db()
    cat  = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    if not cat:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404

    db.execute(
        'UPDATE categories SET name=?, deadline_at=?, manager=?, cycle=?, op_status=? WHERE id=?',
        (data.get('name', cat['name']),
         data.get('deadlineAt', cat['deadline_at']),
         data.get('manager', cat['manager']),
         data.get('cycle', cat['cycle']),
         data.get('opStatus', cat['op_status']),
         cat_id))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/categories/<cat_id>', methods=['DELETE'])
def api_delete_category(cat_id):
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    if not cat:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404

    db.execute('DELETE FROM depts WHERE category_id=?', (cat_id,))
    db.execute('DELETE FROM indicators WHERE category_id=?', (cat_id,))
    db.execute('DELETE FROM categories WHERE id=?', (cat_id,))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/categories/<cat_id>/move', methods=['POST'])
def api_move_category(cat_id):
    data      = request.get_json() or {}
    direction = int(data.get('direction', 0))

    db   = get_db()
    cats = db.execute('SELECT id, sort_order FROM categories ORDER BY sort_order, rowid').fetchall()
    ids  = [r['id'] for r in cats]

    idx = next((i for i, r in enumerate(cats) if r['id'] == cat_id), None)
    if idx is None:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404

    target = idx + direction
    if not (0 <= target < len(ids)):
        db.close()
        return jsonify({'error': '이동할 수 없습니다'}), 400

    for i, cid in enumerate(ids):
        db.execute('UPDATE categories SET sort_order=? WHERE id=?', (i * 10, cid))
    db.execute('UPDATE categories SET sort_order=? WHERE id=?', (target * 10, ids[idx]))
    db.execute('UPDATE categories SET sort_order=? WHERE id=?', (idx * 10,    ids[target]))
    db.commit()
    db.close()
    return jsonify({'ok': True})


@app.route('/api/categories/<cat_id>/visibility', methods=['PATCH'])
def api_set_visibility(cat_id):
    data    = request.get_json() or {}
    visible = 1 if data.get('visibleToDept') else 0
    db      = get_db()
    cat     = db.execute('SELECT id FROM categories WHERE id=?', (cat_id,)).fetchone()
    if not cat:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404
    db.execute('UPDATE categories SET visible_to_dept=? WHERE id=?', (visible, cat_id))
    db.commit()
    db.close()
    return jsonify({'ok': True})


# ─── API: 부서 제출 ────────────────────────────────────────────────────────

@app.route('/api/categories/<cat_id>/depts', methods=['GET'])
def api_get_depts(cat_id):
    db    = get_db()
    depts = db.execute('SELECT * FROM depts WHERE category_id=? ORDER BY id', (cat_id,)).fetchall()
    db.close()
    return jsonify([transform_dept(d) for d in depts])

@app.route('/api/categories/<cat_id>/depts/<dept_name>/upload', methods=['POST'])
def api_upload_dept(cat_id, dept_name):
    if 'file' not in request.files:
        return jsonify({'error': '파일이 없습니다'}), 400
    f   = request.files['file']
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return jsonify({'error': '허용되지 않는 파일 형식입니다 (hwp/xlsx/zip/pdf)'}), 400

    now    = datetime.now(KST)
    folder = os.path.join(STORAGE_ROOT, cat_id, str(now.year), dept_name)
    os.makedirs(folder, exist_ok=True)

    safe_name = safe_filename(f.filename) or f'file{ext}'
    file_path = os.path.join(folder, safe_name)
    f.save(file_path)

    submitted_at = now.isoformat()

    db = get_db()
    existing = db.execute(
        'SELECT id FROM depts WHERE category_id=? AND dept_name=?', (cat_id, dept_name)
    ).fetchone()
    if existing:
        db.execute(
            'UPDATE depts SET file_name=?, file_path=?, submitted_at=? WHERE category_id=? AND dept_name=?',
            (safe_name, file_path, submitted_at, cat_id, dept_name))
    else:
        db.execute(
            'INSERT INTO depts (category_id, dept_name, file_name, file_path, submitted_at) VALUES (?,?,?,?,?)',
            (cat_id, dept_name, safe_name, file_path, submitted_at))
    db.commit()
    db.close()
    return jsonify({'ok': True, 'fileName': safe_name})

@app.route('/api/categories/<cat_id>/depts/<dept_name>/download', methods=['GET'])
def api_download_dept(cat_id, dept_name):
    db   = get_db()
    dept = db.execute(
        'SELECT * FROM depts WHERE category_id=? AND dept_name=?', (cat_id, dept_name)
    ).fetchone()
    db.close()
    if not dept or not dept['file_path'] or not os.path.exists(dept['file_path']):
        abort(404)
    return send_file(dept['file_path'], as_attachment=True,
                     download_name=dept['file_name'])

@app.route('/api/categories/<cat_id>/form/download', methods=['GET'])
def api_download_cat_form(cat_id):
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    db.close()
    if not cat or not cat['form_file']:
        abort(404)
    form_path = os.path.join('forms', cat['form_file'])
    if not os.path.exists(form_path):
        return jsonify({'error': f'양식 파일이 없습니다: {cat["form_file"]}'}), 404
    return send_file(form_path, as_attachment=True, download_name=cat['form_file'])


# ─── API: 지표 ─────────────────────────────────────────────────────────────

@app.route('/api/indicators/<int:ind_id>/toggle', methods=['PATCH'])
def api_toggle_indicator(ind_id):
    data  = request.get_json() or {}
    field = data.get('field')
    if field not in ('hwp', 'xlsx', 'proof'):
        return jsonify({'error': '잘못된 필드'}), 400

    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404
    if ind['code'].startswith('DB'):
        db.close()
        return jsonify({'error': 'DB행은 수정할 수 없습니다'}), 400

    n = bool(ind[f'need_{field}'])
    h = bool(ind[f'has_{field}'])

    if not n:
        new_need, new_has = True, False
    elif n and not h:
        new_need, new_has = True, True
    else:
        new_need, new_has = False, False

    db.execute(f'UPDATE indicators SET need_{field}=?, has_{field}=? WHERE id=?',
               (new_need, new_has, ind_id))
    db.commit()

    updated = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    db.close()
    return jsonify(transform_indicator(updated))

@app.route('/api/indicators/<int:ind_id>/upload', methods=['POST'])
def api_upload_indicator(ind_id):
    field = request.form.get('field')
    if field not in ('hwp', 'xlsx', 'proof'):
        return jsonify({'error': '잘못된 필드'}), 400

    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404

    if 'file' not in request.files:
        db.close()
        return jsonify({'error': '파일이 없습니다'}), 400

    f   = request.files['file']
    ext = os.path.splitext(f.filename)[1].lower()
    # hwp/xlsx는 형식 제한, 증빙(proof)은 모든 형식 허용
    if field != 'proof' and ext not in ALLOWED_EXT:
        db.close()
        return jsonify({'error': '허용되지 않는 파일 형식'}), 400

    cat_id = ind['category_id']
    folder = os.path.join(STORAGE_ROOT, cat_id, 'indicators', str(ind_id))
    os.makedirs(folder, exist_ok=True)

    fname = safe_filename(f.filename) or f'{field}{ext}'
    file_path = os.path.join(folder, fname)
    f.save(file_path)

    db.execute(
        f'UPDATE indicators SET has_{field}=1, {field}_file=?, {field}_path=? WHERE id=?',
        (fname, file_path, ind_id))
    db.commit()

    updated = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    db.close()
    return jsonify(transform_indicator(updated))

@app.route('/api/indicators/<int:ind_id>/upload/<field>', methods=['DELETE'])
def api_delete_indicator_submission(ind_id, field):
    if field not in ('hwp', 'xlsx', 'proof'):
        abort(400)
    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404
    path = ind[f'{field}_path']
    if path and os.path.exists(path):
        try: os.remove(path)
        except Exception: pass
    db.execute(f'UPDATE indicators SET has_{field}=0, {field}_file=NULL, {field}_path=NULL WHERE id=?', (ind_id,))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/indicators/<int:ind_id>/upload/<field>', methods=['GET'])
def api_download_indicator_submission(ind_id, field):
    if field not in ('hwp', 'xlsx', 'proof'):
        abort(400)
    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    db.close()
    if not ind or not ind[f'has_{field}']:
        abort(404)
    path  = ind[f'{field}_path']
    fname = ind[f'{field}_file']
    if not path or not os.path.exists(path):
        abort(404)
    return send_file(path, as_attachment=True, download_name=fname)

@app.route('/api/indicators/<int:ind_id>/form/<filetype>', methods=['GET'])
def api_download_indicator_form(ind_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    db.close()
    if not ind:
        abort(404)
    fname = ind[f'form_{filetype}_file']
    if not fname:
        abort(404)
    form_path = os.path.join(STORAGE_ROOT, 'forms', fname)
    if not os.path.exists(form_path):
        return jsonify({'error': f'양식 파일이 없습니다: {fname}'}), 404
    return send_file(form_path, as_attachment=True, download_name=fname)

@app.route('/api/indicators/<int:ind_id>/form/<filetype>', methods=['DELETE'])
def api_delete_indicator_form(ind_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404
    fname = ind[f'form_{filetype}_file']
    if fname:
        path = os.path.join(STORAGE_ROOT, 'forms', fname)
        if os.path.exists(path):
            try: os.remove(path)
            except Exception: pass
    db.execute(f'UPDATE indicators SET form_{filetype}_file=NULL WHERE id=?', (ind_id,))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/indicators/<int:ind_id>/form/<filetype>', methods=['POST'])
def api_upload_indicator_form(ind_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    ind = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404
    if 'file' not in request.files:
        db.close()
        return jsonify({'error': '파일이 없습니다'}), 400

    f   = request.files['file']
    ext = os.path.splitext(f.filename)[1].lower()
    allowed = {'.hwp','.hwpx','.hwt','.hwtx'} if filetype == 'hwp' else {'.xlsx','.xls','.xlsm','.xlsb','.xltx','.xltm'}
    if ext not in allowed:
        db.close()
        return jsonify({'error': f'허용되지 않는 파일 형식입니다'}), 400

    folder = os.path.join(STORAGE_ROOT, 'forms')
    os.makedirs(folder, exist_ok=True)

    fname = safe_filename(f.filename) or f'form_{ind_id}_{filetype}{ext}'
    file_path = os.path.join(folder, fname)
    f.save(file_path)

    db.execute(f'UPDATE indicators SET form_{filetype}_file=? WHERE id=?', (fname, ind_id))
    db.commit()
    db.close()
    return jsonify({'ok': True, 'fileName': fname})

@app.route('/api/indicators/<int:ind_id>/edit', methods=['PATCH'])
def api_edit_indicator(ind_id):
    data = request.get_json() or {}
    db   = get_db()
    ind  = db.execute('SELECT * FROM indicators WHERE id=?', (ind_id,)).fetchone()
    if not ind:
        db.close()
        return jsonify({'error': '지표를 찾을 수 없습니다'}), 404

    db.execute(
        'UPDATE indicators SET code=?, sub=?, dept=? WHERE id=?',
        (data.get('code', ind['code']),
         data.get('sub',  ind['sub']),
         data.get('dept', ind['dept']),
         ind_id))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/categories/<cat_id>/indicators/db-form/<filetype>', methods=['GET'])
def api_download_db_form(cat_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    db.close()
    if not cat or not cat['db_form_files']:
        abort(404)
    files = json.loads(cat['db_form_files'])
    fname = files.get(filetype)
    if not fname:
        abort(404)
    form_path = os.path.join(STORAGE_ROOT, 'forms', fname)
    if not os.path.exists(form_path):
        return jsonify({'error': f'양식 파일이 없습니다: {fname}'}), 404
    return send_file(form_path, as_attachment=True, download_name=fname)

@app.route('/api/categories/<cat_id>/indicators/db-form/<filetype>', methods=['DELETE'])
def api_delete_db_form(cat_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    if not cat:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404
    existing = json.loads(cat['db_form_files']) if cat['db_form_files'] else {}
    fname = existing.get(filetype)
    if fname:
        path = os.path.join(STORAGE_ROOT, 'forms', fname)
        if os.path.exists(path):
            try: os.remove(path)
            except Exception: pass
    existing.pop(filetype, None)
    db.execute('UPDATE categories SET db_form_files=? WHERE id=?',
               (json.dumps(existing, ensure_ascii=False), cat_id))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/categories/<cat_id>/indicators/db-form/<filetype>', methods=['POST'])
def api_upload_db_form(cat_id, filetype):
    if filetype not in ('hwp', 'xlsx'):
        abort(400)
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    if not cat:
        db.close()
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404
    if 'file' not in request.files:
        db.close()
        return jsonify({'error': '파일이 없습니다'}), 400

    f   = request.files['file']
    ext = os.path.splitext(f.filename)[1].lower()
    allowed = {'.hwp','.hwpx','.hwt','.hwtx'} if filetype == 'hwp' else {'.xlsx','.xls','.xlsm','.xlsb','.xltx','.xltm'}
    if ext not in allowed:
        db.close()
        return jsonify({'error': '허용되지 않는 파일 형식입니다'}), 400

    folder = os.path.join(STORAGE_ROOT, 'forms')
    os.makedirs(folder, exist_ok=True)

    fname = safe_filename(f.filename) or f'db_form_{filetype}{ext}'
    f.save(os.path.join(folder, fname))

    existing = json.loads(cat['db_form_files']) if cat['db_form_files'] else {}
    existing[filetype] = fname
    db.execute('UPDATE categories SET db_form_files=? WHERE id=?',
               (json.dumps(existing, ensure_ascii=False), cat_id))
    db.commit()
    db.close()
    return jsonify({'ok': True, 'fileName': fname})


# ─── API: 사용자 ───────────────────────────────────────────────────────────

@app.route('/api/users', methods=['GET'])
def api_get_users():
    db    = get_db()
    users = get_users(db)
    db.close()
    return jsonify(users)

@app.route('/api/users', methods=['POST'])
def api_create_user():
    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': '이름은 필수입니다'}), 400

    db  = get_db()
    cnt = db.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    uid = f'u{cnt + 1}'
    while db.execute('SELECT 1 FROM users WHERE id=?', (uid,)).fetchone():
        cnt += 1
        uid  = f'u{cnt + 1}'

    db.execute(
        'INSERT INTO users (id,name,dept,task,role) VALUES (?,?,?,?,?)',
        (uid, name,
         data.get('dept', '미지정'),
         data.get('task', '-'),
         data.get('role', '담당자')))
    db.commit()
    db.close()
    return jsonify({'id': uid}), 201

@app.route('/api/users/<user_id>', methods=['PUT'])
def api_update_user(user_id):
    data = request.get_json() or {}
    db   = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
    if not user:
        db.close()
        return jsonify({'error': '사용자를 찾을 수 없습니다'}), 404

    db.execute(
        'UPDATE users SET name=?, dept=?, task=?, role=? WHERE id=?',
        (data.get('name', user['name']),
         data.get('dept', user['dept']),
         data.get('task', user['task']),
         data.get('role', user['role']),
         user_id))
    db.commit()
    db.close()
    return jsonify({'ok': True})

@app.route('/api/users/<user_id>', methods=['DELETE'])
def api_delete_user(user_id):
    db = get_db()
    db.execute('DELETE FROM users WHERE id=?', (user_id,))
    db.commit()
    db.close()
    return jsonify({'ok': True})


# ─── API: 화면 문구 ────────────────────────────────────────────────────────

@app.route('/api/labels', methods=['GET'])
def api_get_labels():
    db = get_db()
    lb = get_labels(db)
    db.close()
    return jsonify(lb)

@app.route('/api/labels/<key>', methods=['PUT'])
def api_update_label(key):
    if key not in VALID_LABEL_KEYS:
        return jsonify({'error': '잘못된 키'}), 400
    data  = request.get_json() or {}
    value = (data.get('value') or '').strip()
    if not value:
        return jsonify({'error': '값이 필요합니다'}), 400
    db = get_db()
    db.execute('INSERT OR REPLACE INTO labels (key, value) VALUES (?,?)', (key, value))
    db.commit()
    db.close()
    return jsonify({'ok': True})


# ─── API: PDF 취합 ─────────────────────────────────────────────────────────

@app.route('/api/categories/<cat_id>/merge-pdf', methods=['POST'])
def api_merge_pdf(cat_id):
    try:
        from pypdf import PdfWriter, PdfReader
    except ImportError:
        return jsonify({'error': 'pypdf 미설치: pip install pypdf'}), 500

    db    = get_db()
    cat   = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    depts = db.execute(
        'SELECT * FROM depts WHERE category_id=? AND submitted_at IS NOT NULL ORDER BY id',
        (cat_id,)
    ).fetchall()
    db.close()

    if not cat:
        return jsonify({'error': '카테고리를 찾을 수 없습니다'}), 404

    writer = PdfWriter()
    merged = 0
    errors = []

    for d in depts:
        if d['file_path'] and os.path.exists(d['file_path']):
            try:
                reader = PdfReader(d['file_path'])
                for page in reader.pages:
                    writer.add_page(page)
                merged += 1
            except Exception as e:
                errors.append(f"{d['dept_name']}: {e}")

    now      = datetime.now(KST)
    out_name = cat['pdf_file_name'] or f"{cat['name']}_취합_{now.strftime('%Y%m%d')}.pdf"
    out_dir  = os.path.join(STORAGE_ROOT, cat_id, 'merged')
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, out_name)

    with open(out_path, 'wb') as fp:
        writer.write(fp)

    return jsonify({'ok': True, 'fileName': out_name,
                    'mergedCount': merged, 'errors': errors})

@app.route('/api/categories/<cat_id>/merged-pdf/download', methods=['GET'])
def api_download_merged_pdf(cat_id):
    db  = get_db()
    cat = db.execute('SELECT * FROM categories WHERE id=?', (cat_id,)).fetchone()
    db.close()
    if not cat:
        abort(404)
    out_name = cat['pdf_file_name'] or f"{cat['name']}_취합.pdf"
    out_path = os.path.join(STORAGE_ROOT, cat_id, 'merged', out_name)
    if not os.path.exists(out_path):
        abort(404)
    return send_file(out_path, as_attachment=True, download_name=out_name)


# ─── 진입점 ────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    # DB가 비어있으면 seed 데이터 자동 삽입
    db = get_db()
    count = db.execute('SELECT COUNT(*) FROM categories').fetchone()[0]
    db.close()
    if count == 0:
        import importlib.util, pathlib
        seed_path = pathlib.Path(BASE_DIR) / 'seed.py'
        if seed_path.exists():
            spec = importlib.util.spec_from_file_location('seed', seed_path)
            seed_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(seed_mod)
        else:
            # seed.py 없으면 실행파일 옆 경로 시도
            seed_path2 = pathlib.Path(sys.executable).parent / 'seed.py'
            if seed_path2.exists():
                spec = importlib.util.spec_from_file_location('seed', seed_path2)
                seed_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(seed_mod)
    host  = os.environ.get('HOST', '127.0.0.1')
    port  = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('DEBUG', 'true').lower() == 'true'
    app.run(host=host, port=port, debug=debug)
