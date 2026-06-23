# BMC 취합관리

부서별 파일 제출 현황을 관리하는 웹 애플리케이션입니다.

## 주요 기능

- 카테고리별 부서 파일 제출 및 현황 조회
- 경영평가 지표(EMS/DB) 파일 관리
- PDF 취합 및 다운로드
- 관리자 라벨/사용자 설정

## 실행 방법

### 요구사항

- Python 3.11 이상
- 아래 패키지 설치 필요

```bash
pip install flask python-dotenv pypdf
```

### 시작

```bash
python app.py
```

기본 주소: `http://127.0.0.1:5000`

### 환경 변수 (`.env`)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `DB_PATH` | `bmc.db` | SQLite DB 파일 경로 |
| `STORAGE_ROOT` | `uploads/` | 업로드 파일 저장 경로 |
| `ADMIN_PIN` | `1234` | 관리자 인증 PIN |
| `HOST` | `127.0.0.1` | 서버 바인딩 주소 |
| `PORT` | `5000` | 서버 포트 |

### 초기 데이터 삽입

```bash
python seed.py
```

## 파일 구조

```
├── app.py        # Flask 애플리케이션 (API + 라우트)
├── seed.py       # 초기 데이터 삽입 스크립트
├── 실행.bat      # Windows 실행 배치 파일
├── bmc.db        # SQLite 데이터베이스 (자동 생성)
└── uploads/      # 업로드 파일 저장 디렉토리 (자동 생성)
```
