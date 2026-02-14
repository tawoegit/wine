# WineSnap Web

FastAPI 기반 와인 기록 웹앱입니다.

입력한 와인 기록을 다음에 저장합니다.
- OneDrive: `/Wine/Images/` 이미지 업로드
- OneDrive: `/Wine/WineLog.md`에 기록 append (Obsidian wiki-link)
- 서버 SQLite: 최근 기록 조회용 로컬 저장

## 1) Microsoft Entra 앱 등록

1. Azure Portal > **Microsoft Entra ID** > **App registrations** > **New registration**
2. Name: `WineSnap Web` (임의)
3. Supported account types: 단일/다중 테넌트 중 원하는 방식 선택
4. Redirect URI (Web):
   - 로컬 실행 시 `http://localhost:8000/auth/microsoft/callback`
   - 배포 URL이 있으면 `https://your-domain/auth/microsoft/callback`도 추가
5. 등록 후 `Application (client) ID` 복사 -> `MS_CLIENT_ID`
6. `Directory (tenant) ID` 복사 -> `MS_TENANT_ID` (멀티 테넌트면 `common` 사용 가능)
7. **Certificates & secrets** > **New client secret** 생성 -> 값 복사 -> `MS_CLIENT_SECRET`
8. **API permissions** > **Microsoft Graph** > **Delegated permissions** 추가
   - `Files.ReadWrite`
   - `offline_access`
   - (권장) `User.Read`
9. 필요 시 **Grant admin consent** 수행

## 2) 환경변수

```bash
cp .env.example .env
```

`.env` 값을 채우세요.

- `ADMIN_PASSWORD`: 웹앱 관리자 로그인 비밀번호
- `APP_BASE_URL`: 실제 접속 URL과 일치해야 OAuth callback이 정상 동작
- `MS_*`: Entra 앱 등록값

## 3) 가장 쉬운 실행 (권장)

```bash
./quickstart.sh
```

- 처음 실행 시 `.env`를 대화형으로 자동 생성합니다.
- Docker가 있으면 Docker Compose로 빌드/실행합니다.
- Docker가 없으면 자동으로 로컬 Python(`.venv`) 실행으로 전환합니다.
- 접속: `http://localhost:8000/login`

## 4) 로컬 실행 (Python)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

브라우저에서 `http://localhost:8000` 접속

## 5) Docker 실행

```bash
docker compose up --build
```

## 6) Render 배포 (모바일 외부 접속 권장)

1. 이 프로젝트를 GitHub 저장소에 push
2. Render 대시보드에서 **New +** > **Blueprint** 선택 후 저장소 연결
3. 루트의 `render.yaml`로 서비스 생성
4. Render 환경변수에서 다음 값 입력
   - `APP_BASE_URL`: Render 실제 도메인 (예: `https://winesnap-web.onrender.com`)
   - `ADMIN_PASSWORD`
   - `MS_CLIENT_ID`
   - `MS_CLIENT_SECRET`
   - (`MS_TENANT_ID`는 기본 `common` 유지 가능)
5. Microsoft Entra > App registrations > Authentication > Redirect URI 추가
   - `https://<your-render-domain>/auth/microsoft/callback`
6. 배포 완료 후 `https://<your-render-domain>/login` 접속

주의:
- Redirect URI와 `APP_BASE_URL`은 완전히 동일한 도메인을 사용해야 합니다.
- token cache/SQLite는 Render 디스크(`/data`)에 영속 저장됩니다.

## 7) 사용 흐름

1. `/login`에서 `ADMIN_PASSWORD`로 로그인
2. `Microsoft 연결` 버튼 클릭 -> OAuth 동의
3. 폼 입력 후 저장
4. OneDrive 저장 결과
   - 이미지: `/Wine/Images/YYYY-MM-DD_HHMMSS_slug.jpg`
   - 로그: `/Wine/WineLog.md`에 아래 형태 append

```md
## YYYY-MM-DD | 와인이름
![[Wine/Images/파일명.jpg]]

⭐ 4.5

**Situation**: 집
**Taste**: 산도 중간, 바디 묵직, 탄닌 중간, 당도 드라이
**Aroma**: 과일, 오크

**Notes**: 메모
```

## 8) API 요약

- `GET /` : 메인 폼
- `GET /login`, `POST /login`, `POST /logout`
- `GET /auth/microsoft/login`
- `GET /auth/microsoft/callback`
- `POST /api/entries` : 와인 기록 저장
- `GET /api/entries` : 최근 SQLite 기록 조회

## 9) 참고

- 서버가 Obsidian 로컬 경로를 직접 쓰지 않고 OneDrive(Graph API)로 저장합니다.
- 토큰은 `SerializableTokenCache` 기반 파일(`TOKEN_CACHE_FILE`)에 저장됩니다.
