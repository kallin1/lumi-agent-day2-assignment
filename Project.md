# Day 2 미션: Docker 컨테이너화 및 GCE VM 배포

> 이 문서는 Claude Code(VSCode 익스텐션)에게 그대로 전달하는 작업 지시서입니다.
> 아래 요구사항을 **하나도 빠뜨리지 않고** 구현해 주세요. 각 섹션 끝의 체크리스트를 모두 통과해야 완료입니다.

---

## 0. 프로젝트 개요

- **문제 상황**: 로컬에서는 잘 작동하는 애플리케이션이 서버에서는 동작하지 않음 ("내 컴퓨터에서는 되는데...")
- **해결 목적**:
  1. Docker로 실행 환경을 일관되게 보장
  2. Docker Compose로 컨테이너 환경 구성
  3. GitHub Actions CD 파이프라인으로 GCP Compute Engine(GCE VM)에 자동 배포
- **프로젝트명**: `lumi-agent` (Dockerfile 빌드 태그로 사용됨. 실제 프로젝트 이름이 다르면 이 값을 실제 이름으로 통일해줘)
- **기본 스택 가정**: Python + FastAPI, 패키지 매니저는 `uv` 사용, 서버는 uvicorn으로 8000번 포트에서 서빙

작업을 시작하기 전에 현재 리포지토리 구조(app 진입점, 의존성 파일이 `requirements.txt`인지 `pyproject.toml`+`uv.lock`인지, 기존 라우터 구조 등)를 먼저 스캔하고, 기존 컨벤션에 맞춰서 아래 요구사항을 이식해줘.

---

## Step 1. 환경 설정 (5분)

- 리포지토리 구조 파악
- `uv` 설치 여부 및 `pyproject.toml` / `uv.lock` 존재 여부 확인 (없다면 uv 기반으로 초기화)
- `.dockerignore` 생성 (`.git`, `__pycache__`, `.venv`, `*.pyc`, `.env`, `tests` 등 제외)

---

## Step 2. `health.py` 헬스체크 엔드포인트 작성 (10분)

**경로 예시**: `app/api/v1/health.py` (기존 라우터 구조에 맞춰 조정)

### 요구사항
- [ ] `APIRouter` 인스턴스 생성
- [ ] `GET /` 엔드포인트 구현 (라우터가 `/api/v1/health` prefix로 마운트되어 최종 경로가 `/api/v1/health/` 가 되도록)
- [ ] 응답 body에 아래 3개 필드 **필수 포함**:
  - `status` (예: `"ok"`)
  - `timestamp` (ISO 8601 형식, UTC 기준 현재 시각)
  - `version` (앱 버전 문자열, 환경변수나 `pyproject.toml`에서 가져오거나 하드코딩)

### 예시 응답
```json
{
  "status": "ok",
  "timestamp": "2026-07-07T09:00:00Z",
  "version": "0.1.0"
}
```

기존 `main.py` (또는 앱 엔트리포인트)에 이 라우터를 `/api/v1/health` prefix로 등록해줘.

---

## Step 3. `Dockerfile` 작성 (30분)

### 요구사항
- [ ] **멀티스테이지 빌드** 사용 (`builder` 스테이지 → `runtime` 스테이지 이름 명시적으로 사용)
- [ ] `builder` 스테이지에서 **`uv`를 사용하여 의존성 설치** (`uv sync` 또는 `uv pip install`, `uv.lock` 활용해서 재현 가능한 빌드)
- [ ] `runtime` 스테이지는 builder에서 만든 가상환경/설치 결과물만 복사 (빌드 도구, 캐시 등은 최종 이미지에 포함되지 않도록)
- [ ] **non-root 유저**로 애플리케이션 실행 (예: `appuser` 생성 후 `USER appuser`)
- [ ] **`HEALTHCHECK`** 지시어 설정 (`curl` 또는 Python으로 `/api/v1/health/` 호출, `interval`, `timeout`, `retries`, `start-period` 명시)
- [ ] `EXPOSE 8000`
- [ ] `CMD`로 uvicorn 실행 (예: `uvicorn app.main:app --host 0.0.0.0 --port 8000`)

### 참고 골격
```dockerfile
# ---------- builder ----------
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# ---------- runtime ----------
FROM python:3.12-slim AS runtime
RUN useradd --create-home --shell /bin/bash appuser
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY . .
ENV PATH="/app/.venv/bin:$PATH"
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/api/v1/health/ || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```
(실제 리포지토리 구조/의존성 파일명에 맞게 조정)

### 검증
- [ ] `docker build -t lumi-agent .` 가 에러 없이 성공하는가?

---

## Step 4. `docker-compose.yml` 작성 (30분)

### 요구사항
- [ ] `image`와 `build` 설정 둘 다 명시 (build context + image 태그)
- [ ] **포트 매핑 `8000:8000`** 정확히 설정
- [ ] 환경변수 전달 (`.env` 파일 사용 시 `env_file`, 개별 변수는 `environment`)
- [ ] `healthcheck` 설정 (Dockerfile의 HEALTHCHECK와 동일하거나 compose 레벨에서 재정의)
- [ ] `restart` 정책 설정 (예: `unless-stopped` 또는 `on-failure`)

### 참고 골격
```yaml
services:
  app:
    build:
      context: .
      dockerfile: Dockerfile
    image: lumi-agent:latest
    ports:
      - "8000:8000"
    env_file:
      - .env
    environment:
      - APP_ENV=production
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/v1/health/"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 10s
    restart: unless-stopped
```

### 검증
- [ ] `docker-compose up` 으로 서버가 정상 시작하는가?
- [ ] `curl http://localhost:8000/api/v1/health/` 가 200과 status/timestamp/version을 반환하는가?

---

## Step 5. `cd.yml` (GitHub Actions CD 파이프라인) 작성 (30분)

**경로**: `.github/workflows/cd.yml`

### 요구사항
- [ ] 트리거: `workflow_run` (CI 워크플로우 완료 후 실행) + `workflow_dispatch` (수동 실행) 둘 다 설정
- [ ] **CI(`Lumi Agent CI`)가 성공(`success`)했을 때만** 빌드·배포 진행 (job의 `if` 조건으로 `github.event.workflow_run.conclusion == 'success'` 및 workflow_run의 `workflows` 필터에 `"Lumi Agent CI"` 정확히 지정)
- [ ] **GHCR(GitHub Container Registry) 로그인** 설정 (`docker/login-action` 사용, `GITHUB_TOKEN` 또는 PAT)
- [ ] **이미지 빌드 & Push** 설정 (`docker/build-push-action` 또는 수동 `docker build && docker push`, 태그는 `ghcr.io/<owner>/lumi-agent:latest` + 커밋 SHA 태그 권장)
- [ ] GCE VM에 SSH로 접속하여 최신 이미지 pull 후 `docker-compose up -d` (또는 `docker run`)으로 재배포하는 스텝 추가
  - GCE VM 접속 정보(IP, SSH 키, 유저명)는 GitHub Secrets로 관리 (`GCE_HOST`, `GCE_SSH_KEY`, `GCE_USER` 등)
  - SSH 접속에는 `appleboy/ssh-action` 같은 액션 활용 가능

### 참고 골격
```yaml
name: CD

on:
  workflow_run:
    workflows: ["Lumi Agent CI"]
    types: [completed]
  workflow_dispatch:

jobs:
  build-and-deploy:
    if: ${{ github.event_name == 'workflow_dispatch' || github.event.workflow_run.conclusion == 'success' }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Log in to GHCR
        uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - name: Build and push image
        uses: docker/build-push-action@v6
        with:
          context: .
          push: true
          tags: |
            ghcr.io/${{ github.repository_owner }}/lumi-agent:latest
            ghcr.io/${{ github.repository_owner }}/lumi-agent:${{ github.sha }}

      - name: Deploy to GCE VM
        uses: appleboy/ssh-action@v1
        with:
          host: ${{ secrets.GCE_HOST }}
          username: ${{ secrets.GCE_USER }}
          key: ${{ secrets.GCE_SSH_KEY }}
          script: |
            docker login ghcr.io -u ${{ github.actor }} -p ${{ secrets.GITHUB_TOKEN }}
            docker pull ghcr.io/${{ github.repository_owner }}/lumi-agent:latest
            cd ~/app
            docker-compose down
            docker-compose up -d
```

---

## Step 6. Docker 빌드 및 GCE VM 배포 테스트 (30분)

- [ ] `docker build -t lumi-agent .` 성공
- [ ] `docker-compose up` 으로 로컬에서 정상 기동 확인
- [ ] `curl http://localhost:8000/api/v1/health/` → 200 응답 확인
- [ ] GitHub Actions CD 파이프라인 실행 → 성공 확인 (스크린샷 대상)
- [ ] GCE VM에 실제 배포 후 `http://<GCE_외부IP>:8000/api/v1/health/` 접속하여 정상 응답 확인 (스크린샷 대상)

---

## 최종 자기 점검 체크리스트 (요약)

**health.py**
- [ ] APIRouter 생성
- [ ] GET `/` 엔드포인트 구현
- [ ] 응답에 status, timestamp, version 포함

**Dockerfile**
- [ ] 멀티스테이지 빌드 (builder → runtime)
- [ ] uv로 의존성 설치
- [ ] non-root 유저 실행
- [ ] HEALTHCHECK 설정

**docker-compose.yml**
- [ ] image + build 설정
- [ ] 포트 매핑 8000:8000
- [ ] 환경변수 전달
- [ ] 헬스체크 + 재시작 정책

**cd.yml**
- [ ] workflow_run, workflow_dispatch 트리거
- [ ] CI(Lumi Agent CI) 성공 시에만 빌드·배포
- [ ] GHCR 로그인
- [ ] 이미지 빌드 & Push

**실행 확인**
- [ ] `docker build -t lumi-agent .` 성공
- [ ] `docker-compose up` 정상 시작
- [ ] `curl http://localhost:8000/api/v1/health/` → 200

---

## 심화 과제 (선택)

### 7.1 멀티 환경 배포 (staging / production)
- [ ] `docker-compose.staging.yml`, `docker-compose.prod.yml` 로 환경별 파일 분리
  - 공통 설정은 `docker-compose.yml`(base)에 두고 `docker-compose -f docker-compose.yml -f docker-compose.staging.yml up` 형태로 오버라이드하는 구조 권장
  - 환경별로 다른 값: 포트, 환경변수(`APP_ENV`), 리소스 제한, 재시작 정책 등
- [ ] CD 파이프라인(`cd.yml`)에서도 브랜치나 입력값에 따라 staging/production을 구분해 배포하도록 확장 (`workflow_dispatch`의 `inputs`로 environment 선택 가능하게 하면 가점 요소)

---

## 참고 자료
- Docker Compose 공식 문서: https://docs.docker.com/compose/

---

## 작업 지시 (Claude Code에게)

1. 위 6단계를 순서대로 구현해줘. 각 단계가 끝나면 해당 섹션의 체크리스트를 스스로 검증해줘.
2. 기존 코드 컨벤션(디렉토리 구조, 네이밍, 프레임워크)이 있다면 그것을 우선하고, 없는 부분만 위 골격을 참고해서 새로 만들어줘.
3. 모든 파일을 만든 후 `docker build`, `docker-compose up`, `curl` 검증까지 직접 실행해서 결과를 보여줘.
4. GCE VM 배포/CD 파이프라인 트리거 관련 Secrets(`GCE_HOST`, `GCE_USER`, `GCE_SSH_KEY` 등)는 실제 값 없이 이름만 정확히 세팅하고, 어떤 값을 GitHub Secrets에 등록해야 하는지 안내해줘.
5. 마지막에 위 "최종 자기 점검 체크리스트"를 항목별로 통과/미통과 표시해서 요약해줘.