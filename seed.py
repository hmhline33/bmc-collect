# -*- coding: utf-8 -*-
"""
초기 데이터 씨드 스크립트  —  python seed.py
프로토타입(bmc_collect_prototype_latest.html) 데이터 그대로 반영
"""
import json, os, sqlite3
from dotenv import load_dotenv

load_dotenv()
DB_PATH = os.environ.get('DB_PATH', 'bmc.db')
print(f'DB: {os.path.abspath(DB_PATH)}')


def seed():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA foreign_keys=OFF')   # FK 끄고 삭제 후 재삽입

    # ── 테이블 생성 ──────────────────────────────────────────────────────────
    db.executescript("""
    CREATE TABLE IF NOT EXISTS categories (
        id              TEXT PRIMARY KEY,
        name            TEXT NOT NULL,
        mode            TEXT,
        deadline_at     TEXT,
        meeting_at      TEXT,
        purpose_label   TEXT,
        manager         TEXT,
        cycle           TEXT,
        op_status       TEXT DEFAULT '운영중',
        form_file       TEXT,
        banner_title    TEXT,
        banner_sub      TEXT,
        pdf_file_name   TEXT,
        db_form_files   TEXT,
        sort_order      INTEGER DEFAULT 0,
        visible_to_dept INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS depts (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id  TEXT NOT NULL,
        dept_name    TEXT NOT NULL,
        file_name    TEXT,
        file_path    TEXT,
        submitted_at TEXT,
        FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS indicators (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id    TEXT NOT NULL,
        code           TEXT,
        name           TEXT,
        sub            TEXT,
        dept           TEXT,
        big_category   TEXT,
        mid_category   TEXT,
        need_hwp       INTEGER DEFAULT 1,
        need_xlsx      INTEGER DEFAULT 0,
        need_proof     INTEGER DEFAULT 0,
        has_hwp        INTEGER DEFAULT 0,
        has_xlsx       INTEGER DEFAULT 0,
        has_proof      INTEGER DEFAULT 0,
        hwp_file TEXT, xlsx_file TEXT, proof_file TEXT,
        hwp_path TEXT, xlsx_path TEXT, proof_path TEXT,
        form_hwp_file  TEXT,
        form_xlsx_file TEXT,
        change_type    TEXT,
        sort_order     INTEGER DEFAULT 0,
        FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS users (
        id   TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        dept TEXT,
        task TEXT,
        role TEXT DEFAULT '담당자'
    );
    CREATE TABLE IF NOT EXISTS labels (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    # 기존 데이터 전체 삭제 후 재삽입
    db.execute('DELETE FROM indicators')
    db.execute('DELETE FROM depts')
    db.execute('DELETE FROM categories')
    db.execute('DELETE FROM users')
    print('  [clear] 기존 데이터 삭제 완료')

    # ── 카테고리 ─────────────────────────────────────────────────────────────
    CATEGORIES = [
        {
            'id': 'weekly', 'name': '주간업무보고',
            'mode': None,
            'deadline_at': '2026-06-17T18:00', 'meeting_at': '2026-06-18',
            'purpose_label': None,
            'manager': '홍길동', 'cycle': '매주 수요일 18:00', 'op_status': '운영중',
            'form_file': '주간업무보고_양식_260618.hwp',
            'banner_title': '6월 셋째주 회의자료',
            'banner_sub': None,
            'pdf_file_name': '본부회의자료_260618_최종.pdf',
            'db_form_files': None,
            'sort_order': 0,
            'visible_to_dept': 0,  # 부서직원 화면 기본 비공개
        },
        {
            'id': 'eval', 'name': '경영평가자료',
            'mode': 'indicator',
            'deadline_at': '2026-02-20T18:00', 'meeting_at': None,
            'purpose_label': '2026년(2025년 실적) 경영평가 추가 제출자료',
            'manager': '박담당', 'cycle': '연1회', 'op_status': '운영중',
            'form_file': '경영평가_추가제출자료_양식.hwp',
            'banner_title': '경영평가 추가 제출자료',
            'banner_sub': '지표별 한글·엑셀·증빙 제출',
            'pdf_file_name': '경영평가자료_취합.pdf',
            'db_form_files': json.dumps({'hwp': '경영실적DB관리_제출양식.hwp'}),
            'sort_order': 10,
            'visible_to_dept': 1,
        },
    ]
    for c in CATEGORIES:
        db.execute("""
            INSERT INTO categories
                (id,name,mode,deadline_at,meeting_at,purpose_label,manager,cycle,
                 op_status,form_file,banner_title,banner_sub,pdf_file_name,db_form_files,
                 sort_order,visible_to_dept)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (c['id'], c['name'], c['mode'], c['deadline_at'], c['meeting_at'],
              c['purpose_label'], c['manager'], c['cycle'], c['op_status'],
              c['form_file'], c['banner_title'], c['banner_sub'],
              c['pdf_file_name'], c['db_form_files'], c['sort_order'], c['visible_to_dept']))
        print(f'  [insert] categories: {c["id"]}')

    # ── 부서(weekly) — 프로토타입 16개 그대로 ────────────────────────────────
    WEEKLY_SUBMITTED = {
        '기획관리실':    ('기획관리실_260618.pdf',    '2026-06-16T14:22:00+09:00'),
        '경영지원실':    ('경영지원실_260618.pdf',    '2026-06-16T16:05:00+09:00'),
        '자산관리처':    ('자산관리처_260618.pdf',    '2026-06-17T09:11:00+09:00'),
        '재무관리처':    ('재무관리처_260618.pdf',    '2026-06-17T10:44:00+09:00'),
        '미래전략실':    ('미래전략실_260618.pdf',    '2026-06-17T11:30:00+09:00'),
        '단지사업처':    ('단지사업처_260618.pdf',    '2026-06-17T13:02:00+09:00'),
        '센텀2사업단':   ('센텀2사업단_260618.pdf',   '2026-06-17T13:30:00+09:00'),
        '공항도시사업단': ('공항도시사업단_260618.pdf','2026-06-17T14:10:00+09:00'),
        '주택사업처':    ('주택사업처_260618.pdf',    '2026-06-17T14:58:00+09:00'),
        '스마트기술처':  ('스마트기술처_260618.pdf',  '2026-06-17T15:20:00+09:00'),
    }
    WEEKLY_DEPTS = [
        '기획관리실', '경영지원실', '자산관리처', '재무관리처', '미래전략실',
        '단지사업처', '센텀2사업단', '공항도시사업단', '주택사업처', '공공사업처',
        '스마트기술처', '주거복지처', '임대사업처', '아르피나사업단', '청렴감사실', '안전관리실',
    ]
    for d in WEEKLY_DEPTS:
        fn, ts = WEEKLY_SUBMITTED.get(d, (None, None))
        fp = f'D:/bmc_uploads/weekly/2026/{d}/{fn}' if fn else None
        db.execute(
            'INSERT INTO depts (category_id,dept_name,file_name,file_path,submitted_at) VALUES (?,?,?,?,?)',
            ('weekly', d, fn, fp, ts))
    print(f'  [insert] depts(weekly): {len(WEEKLY_DEPTS)}개, 제출완료: {len(WEEKLY_SUBMITTED)}개')

    # ── 부서(eval) — 프로토타입 12개 그대로 ─────────────────────────────────
    EVAL_DEPTS = [
        '기획관리실', '경영지원실', '자산관리처', '재무관리처', '미래전략실',
        '단지사업처', '주택사업처', '스마트기술처', '복지사업처', '맞춤임대처',
        '청렴감사실', '안전관리실',
    ]
    for d in EVAL_DEPTS:
        db.execute(
            'INSERT INTO depts (category_id,dept_name,file_name,file_path,submitted_at) VALUES (?,?,?,?,?)',
            ('eval', d, None, None, None))
    print(f'  [insert] depts(eval): {len(EVAL_DEPTS)}개')

    # ── 경영실적 DB 지표 23개 (code='DB', hwp만 필요) ────────────────────────
    # sub = 지표명, dept = 담당부서
    DB_SUBS = [
        ('CEO 임기',                                        '인사노무부'),
        ('CEO 경영성과계약 현황',                           '인사노무부, ESG경영관리부'),
        ('CEO 경영성과계약 이행여부',                       'ESG경영관리부'),
        ('임원(CEO포함) 교육실적 현황',                     '인사노무부'),
        ('중장기 경영계획 수립 현황',                       '기획혁신부'),
        ('인사조직 운영기준 준수 여부',                     '기획혁신부'),
        ('여성관리자 확대 계획(목표)',                       '인사노무부'),
        ('여성관리자 확대 실적',                            '인사노무부'),
        ('출산휴가 및 육아휴직 운영 현황',                  '인사노무부'),
        ('유연근무제 운영 현황',                            '인사노무부'),
        ('내부만족도 조사결과',                             '고객소통부'),
        ('교육훈련 예산 현황',                              '인사노무부'),
        ('직무중심 인사관리 도입 현황',                     '인사노무부'),
        ('기관 청렴도 점수 현황',                           '청렴감사실'),
        ('인권경영위원회 현황',                             'ESG경영관리부'),
        ('인권 및 공정사회 구현 관련 분쟁 발생·해결 현황',  'ESG경영관리부, 인사노무부'),
        ('관내기업제품 및 창업기업제품 우선구매 현황',       '계약부'),
        ('유료시설 무료·감면 수혜자수',                     '아르피나사업부'),
        ('사회적 약자 고용 실적',                           '인사노무부'),
        ('안전훈련(소방방재/재난 등) 현황',                 '안전관리실'),
        ('재난·재해 및 안전관련 활동 현황',                 '안전관리실'),
        ('노동조합 현황',                                   '인사노무부'),
        ('노동쟁의 발생여부',                               '인사노무부'),
    ]
    for i, (sub, dept) in enumerate(DB_SUBS):
        db.execute("""
            INSERT INTO indicators
                (category_id,code,name,sub,dept,need_hwp,need_xlsx,need_proof,sort_order)
            VALUES (?,?,?,?,?,1,0,0,?)
        """, ('eval', 'DB', '경영실적 DB관련 자료', sub, dept, i))
    print(f'  [insert] DB 지표: {len(DB_SUBS)}개')

    # ── 경영평가 EMS 지표 51개 (hwp+xlsx+proof 모두 필요) ────────────────────
    # (big, mid, code, name, sub, dept, change_type, form_hwp, form_xlsx)
    EMS_INDICATORS = [
        ('경영관리', '리더십·전략 > 경영층의 리더십', '1', '경영층의 리더십',
         '보고서 분량 준수여부 (-0.4점)', 'ESG경영관리부', None,
         '경영평가_1_경영층의리더십_양식.hwp', '경영평가_1_경영층의리더십_양식.xlsx'),

        ('경영관리', '리더십·전략 > 전략 및 혁신', '2', '전략 및 혁신',
         '혁신우수사례 실적의 노력과 성과', '기획혁신부', None,
         '경영평가_2_전략및혁신_양식.hwp', '경영평가_2_전략및혁신_양식.xlsx'),

        ('경영관리', '경영시스템 > 조직·인사관리', '3', '조직·인사관리',
         '❻ 인사조직 운영기준 준수 여부 (-1점)', '기획혁신부', None,
         '경영평가_3_조직인사관리_양식.hwp', '경영평가_3_조직인사관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 재무관리', '4', '재무관리',
         '❺-1 총인건비 예산 편성·운영의 적정성 여부 (1점)', '인사노무부', None,
         '경영평가_4_재무관리_양식.hwp', '경영평가_4_재무관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 재무관리', '5', '재무관리',
         '❺-2 평가급 제도운영의 적정성 여부 (1점)', '인사노무부', None,
         '경영평가_5_재무관리_양식.hwp', '경영평가_5_재무관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 재무관리', '6', '재무관리',
         '❻ 재정 신속·적극 집행 (1.1점)', '재정예산부', None,
         '경영평가_6_재무관리_양식.hwp', '경영평가_6_재무관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 재무관리', '7', '재무관리',
         '❼ 타법인 출자의 적정성 및 절차적 타당성 여부 (-1점)', '재정예산부', None,
         '경영평가_7_재무관리_양식.hwp', '경영평가_7_재무관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 재무관리', '8', '재무관리',
         '❽ 공사채 발행 절차 및 승인 목적 사용 여부 적정성 (-2.5점)', '재정예산부', None,
         '경영평가_8_재무관리_양식.hwp', '경영평가_8_재무관리_양식.xlsx'),

        ('경영관리', '경영시스템 > 윤리경영', '9', '윤리경영',
         '❹-1 채용비리 발생 여부 (-1점)', '인사노무부', None,
         '경영평가_9_윤리경영_양식.hwp', '경영평가_9_윤리경영_양식.xlsx'),

        ('경영관리', '경영시스템 > 윤리경영', '10', '윤리경영',
         '❹-2 채용비리 전수조사 지적사항 이행 여부 (-1점)', '인사노무부', None,
         '경영평가_10_윤리경영_양식.hwp', '경영평가_10_윤리경영_양식.xlsx'),

        ('경영관리', '경영시스템 > 윤리경영', '11', '윤리경영',
         '❹-3 임·직원 징계 등 자체 인사규정 정비 이행 여부 (-1점)', '인사노무부', None,
         '경영평가_11_윤리경영_양식.hwp', '경영평가_11_윤리경영_양식.xlsx'),

        ('경영관리', '사회적책임 > 지역상생·협력', '12', '지역상생·협력',
         '❶-1 지역사랑상품권 구매 노력과 실적 (0.4점)', 'ESG경영관리부', '신설',
         '경영평가_12_지역상생협력_양식.hwp', '경영평가_12_지역상생협력_양식.xlsx'),

        ('경영관리', '사회적책임 > 지역상생·협력', '13', '지역상생·협력',
         '❶-2 상생결제를 활용한 지급실적 (0.3점)', '계약부', '신설',
         '경영평가_13_지역상생협력_양식.hwp', '경영평가_13_지역상생협력_양식.xlsx'),

        ('경영관리', '사회적책임 > 지역상생·협력', '14', '지역상생·협력',
         '❶-3 창업기업제품 우선구매 (0.3점)', '계약부', '신설',
         '경영평가_14_지역상생협력_양식.hwp', '경영평가_14_지역상생협력_양식.xlsx'),

        ('경영관리', '사회적책임 > 재난·안전관리', '15', '재난·안전관리',
         '❸ 안전보건관리 가이드라인 준수 여부 (-1점)', '안전관리실', None,
         '경영평가_15_재난안전관리_양식.hwp', '경영평가_15_재난안전관리_양식.xlsx'),

        ('경영관리', '사회적책임 > 재난·안전관리', '16', '재난·안전관리',
         '❹-2 산업재해율 (4점)', '안전관리실', '산식변경',
         '경영평가_16_재난안전관리_양식.hwp', '경영평가_16_재난안전관리_양식.xlsx'),

        ('경영관리', '사회적책임 > 친환경 경영', '17', '친환경 경영',
         '❷-1 녹색제품 우선구매 실적 (0.4점)', '계약부', None,
         '경영평가_17_친환경경영_양식.hwp', '경영평가_17_친환경경영_양식.xlsx'),

        ('경영관리', '사회적책임 > 친환경 경영', '18', '친환경 경영',
         '❷-2 온실가스 감축 목표달성률 (0.4점)', '청사관리부', None,
         '경영평가_18_친환경경영_양식.hwp', '경영평가_18_친환경경영_양식.xlsx'),

        ('경영관리', '사회적책임 > 친환경 경영', '19', '친환경 경영',
         '❷-3 친환경차량 구매·임차 실적 (0.2점)', '청사관리부', None,
         '경영평가_19_친환경경영_양식.hwp', '경영평가_19_친환경경영_양식.xlsx'),

        ('경영성과', '주요사업성과 > 주거 안정화 노력', '20', '주거 안정화 노력',
         '❶ 매각(공급) 실적 (3점)', '주택사업2부, 단지사업부, 아르피나사업부, 보상관리부', None,
         '경영평가_20_주거안정화노력_양식.hwp', '경영평가_20_주거안정화노력_양식.xlsx'),

        ('경영성과', '주요사업성과 > 주거 안정화 노력', '21', '주거 안정화 노력',
         '❷ 서민주거비 부담 완화 실적 (2점)', '주거복지부, 공공임대부, 맞춤임대부', '산식변경',
         '경영평가_21_주거안정화노력_양식.hwp', '경영평가_21_주거안정화노력_양식.xlsx'),

        ('경영성과', '주요사업성과 > 주거 안정화 노력', '22', '주거 안정화 노력',
         '❸-1 공공주택 임대실적 (1점)', '주거복지부, 공공임대부, 맞춤임대부', '신설',
         '경영평가_22_주거안정화노력_양식.hwp', '경영평가_22_주거안정화노력_양식.xlsx'),

        ('경영성과', '주요사업성과 > 주거 안정화 노력', '23', '주거 안정화 노력',
         '❸-2 기존주택 매입 실적 (0.5점)', '맞춤임대부', None,
         '경영평가_23_주거안정화노력_양식.hwp', '경영평가_23_주거안정화노력_양식.xlsx'),

        ('경영성과', '주요사업성과 > 주거 안정화 노력', '24', '주거 안정화 노력',
         '❸-3 기존주택 전세 공급 실적 (0.5점)', '맞춤임대부', None,
         '경영평가_24_주거안정화노력_양식.hwp', '경영평가_24_주거안정화노력_양식.xlsx'),

        ('경영성과', '주요사업성과 > 지역 맞춤형 지표', '25', '지역 맞춤형 지표',
         '❸ 취약계층 친환경 주거환경 개선 실적 (1점)', '주거시설부', None,
         '경영평가_25_지역맞춤형지표_양식.hwp', '경영평가_25_지역맞춤형지표_양식.xlsx'),

        ('경영성과', '경영효율성과 > 영업수지비율', '26', '영업수지비율',
         '영업수지비율 (8점)', '회계부', None,
         '경영평가_26_영업수지비율_양식.hwp', '경영평가_26_영업수지비율_양식.xlsx'),

        ('경영성과', '경영효율성과 > 부채관리', '27', '부채관리',
         '❶ 부채비율 (3점)', '회계부', None,
         '경영평가_27_부채관리_양식.hwp', '경영평가_27_부채관리_양식.xlsx'),

        ('경영성과', '경영효율성과 > 부채관리', '28', '부채관리',
         '❷ 당좌비율 (1점)', '회계부', None,
         '경영평가_28_부채관리_양식.hwp', '경영평가_28_부채관리_양식.xlsx'),

        ('경영성과', '경영효율성과 > 부채관리', '29', '부채관리',
         '❸ 이자보상배율 (1점)', '회계부', None,
         '경영평가_29_부채관리_양식.hwp', '경영평가_29_부채관리_양식.xlsx'),

        ('경영성과', '경영효율성과 > 노동생산성', '30', '노동생산성',
         '노동생산성 (1점)', '회계부', None,
         '경영평가_30_노동생산성_양식.hwp', '경영평가_30_노동생산성_양식.xlsx'),

        ('경영성과', '경영효율성과 > 자본생산성', '31', '자본생산성',
         '자본생산성 (1점)', '회계부', None,
         '경영평가_31_자본생산성_양식.hwp', '경영평가_31_자본생산성_양식.xlsx'),

        ('경영성과', '경영효율성과 > 1인당 영업수익', '32', '1인당 영업수익',
         '1인당 영업수익 (4점)', '회계부', None,
         '경영평가_32_1인당영업수익_양식.hwp', '경영평가_32_1인당영업수익_양식.xlsx'),

        ('경영성과', '고객만족성과 > 고객만족도', '33', '고객만족도',
         '고객만족도조사 점수 (6점)', '고객소통부', None,
         '경영평가_33_고객만족도_양식.hwp', '경영평가_33_고객만족도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '34', '권장정책목표달성도',
         '❶-1 공시항목 및 자료입력기간 준수 여부 및 충실성 (0.3점)', '고객소통부', None,
         '경영평가_34_권장정책목표달성도_양식.hwp', '경영평가_34_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '35', '권장정책목표달성도',
         '❶-2 공공데이터 제공 운영 노력 및 성과 (0.5점)', '전산정보부', None,
         '경영평가_35_권장정책목표달성도_양식.hwp', '경영평가_35_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '36', '권장정책목표달성도',
         '❶-3 사전정보공표 항목 및 내용의 충실성 (0.2점)', '고객소통부', None,
         '경영평가_36_권장정책목표달성도_양식.hwp', '경영평가_36_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '37', '권장정책목표달성도',
         '❶-4 개인정보보호 수준 체계 및 대응대책 수립 실행 (1점)', '전산정보부', None,
         '경영평가_37_권장정책목표달성도_양식.hwp', '경영평가_37_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '38', '권장정책목표달성도',
         '❷-1 혁신지향 공공조달 추진성과 (0.2점)', '계약부', None,
         '경영평가_38_권장정책목표달성도_양식.hwp', '경영평가_38_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '39', '권장정책목표달성도',
         '❷-2 혁신구매목표제 달성 실적 (0.3점)', '계약부', None,
         '경영평가_39_권장정책목표달성도_양식.hwp', '경영평가_39_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '40', '권장정책목표달성도',
         '❸-1 사회적기업 등 생산품 구매 실적 (1점)', '계약부', None,
         '경영평가_40_권장정책목표달성도_양식.hwp', '경영평가_40_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '41', '권장정책목표달성도',
         '❸-2 중소기업제품 우선구매 성과 (0.3점)', '계약부', None,
         '경영평가_41_권장정책목표달성도_양식.hwp', '경영평가_41_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '42', '권장정책목표달성도',
         '❸-3 중소기업 기술개발제품 우선구매 성과 (0.3점)', '계약부', None,
         '경영평가_42_권장정책목표달성도_양식.hwp', '경영평가_42_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '43', '권장정책목표달성도',
         '❸-4 중증 장애인 생산품 우선구매 (0.5점)', '계약부', None,
         '경영평가_43_권장정책목표달성도_양식.hwp', '경영평가_43_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '44', '권장정책목표달성도',
         '❸-5 성과공유제 과제 등록 및 확인 실적 (0.4점)', 'ESG경영관리부', None,
         '경영평가_44_권장정책목표달성도_양식.hwp', '경영평가_44_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '45', '권장정책목표달성도',
         '❹-1 장애인 의무고용 및 고용노력 (정량+가점) (1점)', '인사노무부', None,
         '경영평가_45_권장정책목표달성도_양식.hwp', '경영평가_45_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '46', '권장정책목표달성도',
         '❹-2 청년의무고용비율 달성도 (0.5점)', '인사노무부', None,
         '경영평가_46_권장정책목표달성도_양식.hwp', '경영평가_46_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '47', '권장정책목표달성도',
         '❹-3 체험형 인턴제 채용실적 (목표달성률) (0.3점)', '인사노무부', None,
         '경영평가_47_권장정책목표달성도_양식.hwp', '경영평가_47_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '48', '권장정책목표달성도',
         '❹-3 체험형 인턴제 채용실적 (정원대비 비율) (0.2점)', '인사노무부', None,
         '경영평가_48_권장정책목표달성도_양식.hwp', '경영평가_48_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '49', '권장정책목표달성도',
         '❺-1 전기평가 지적사항 이행실적 (-1점)', 'ESG경영관리부', None,
         '경영평가_49_권장정책목표달성도_양식.hwp', '경영평가_49_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '50', '권장정책목표달성도',
         '❺-3 감사원 지적사항 이행여부 (미이행 건수) (-0.5점)', '청렴감사실', None,
         '경영평가_50_권장정책목표달성도_양식.hwp', '경영평가_50_권장정책목표달성도_양식.xlsx'),

        ('경영성과', '권장정책성과 > 권장정책목표달성도', '51', '권장정책목표달성도',
         '❺-3 감사원 지적사항 이행여부 (적정성) (-0.5점)', '청렴감사실', None,
         '경영평가_51_권장정책목표달성도_양식.hwp', '경영평가_51_권장정책목표달성도_양식.xlsx'),
    ]
    for i, (big, mid, code, name, sub, dept, change, form_hwp, form_xlsx) in enumerate(EMS_INDICATORS):
        db.execute("""
            INSERT INTO indicators
                (category_id,code,name,sub,dept,big_category,mid_category,
                 need_hwp,need_xlsx,need_proof,sort_order,change_type,
                 form_hwp_file,form_xlsx_file)
            VALUES (?,?,?,?,?,?,?,1,1,1,?,?,?,?)
        """, ('eval', code, name, sub, dept, big, mid, 100 + i, change, form_hwp, form_xlsx))
    print(f'  [insert] EMS 지표: {len(EMS_INDICATORS)}개')

    total = db.execute("SELECT COUNT(*) FROM indicators WHERE category_id='eval'").fetchone()[0]
    assert total == 74, f'지표 수 오류: {total} (예상: 74)'
    print(f'  [verify] 지표 총 {total}개 OK')

    # ── 사용자 ───────────────────────────────────────────────────────────────
    USERS = [
        ('u1', '홍길동', '기획관리실', '주간업무보고 담당', '관리자'),
        ('u2', '김담당', '기획관리실', '월간업무보고 담당', '담당자'),
        ('u3', '이담당', 'ESG경영관리부', 'ESG 실행과제 담당', '담당자'),
    ]
    for uid, name, dept, task, role in USERS:
        db.execute(
            'INSERT OR REPLACE INTO users (id,name,dept,task,role) VALUES (?,?,?,?,?)',
            (uid, name, dept, task, role))
    print(f'  [insert] users: {len(USERS)}명')

    # ── 라벨 ─────────────────────────────────────────────────────────────────
    LABELS = [
        ('logoMain',          'BMC'),
        ('logoSub',           '취합관리'),
        ('homeCatTitle',      '취합 카테고리'),
        ('myTasksTitle',      '내 할 일'),
        ('catStatusTitle',    '부서별 제출현황'),
        ('catFormTitle',      '이번 회차 양식'),
        ('submitFormTitle',   '양식 다운로드'),
        ('submitUploadTitle', '작성완료 파일 제출'),
        ('refStatusTitle',    '다른 부서 제출현황'),
        ('settingsCatTitle',  '카테고리 관리'),
        ('settingsUserTitle', '사용자 계정 관리'),
        ('settingsAlertTitle','알림 설정'),
    ]
    for key, val in LABELS:
        db.execute('INSERT OR IGNORE INTO labels (key,value) VALUES (?,?)', (key, val))
    print(f'  [insert] labels: {len(LABELS)}개')

    db.execute('PRAGMA foreign_keys=ON')
    db.commit()
    db.close()
    print('Seed complete.')


if __name__ == '__main__':
    seed()
