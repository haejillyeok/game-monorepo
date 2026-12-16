# 최초 인프라 설정 가이드

## 1. Cloudflare 준비

- Workers Paid 및 `workers.dev` 하위 도메인 활성화
- 비공개 R2 Standard 버킷 `haejillyeok-pulumi-state` 생성
- 버킷 전용 S3 키 발급 (Pulumi 상태 읽기 및 쓰기)

## 2. GitHub 설정

저장소 **Settings → Secrets and variables → Actions → Variables**에 `CLOUDFLARE_ACCOUNT_ID` 등록.

**Settings → Environments**에서 아래 환경을 만들고 각 환경에 `CLOUDFLARE_API_TOKEN`을 Secret으로 등록합니다.

| 환경 | 토큰 용도 | Required reviewers |
| --- | --- | --- |
| `infra-preview` | 인프라 조회 | 끔 |
| `prod-infra` | Worker, 컨테이너, D1, R2 관리 | 지정 |
| `prod-api` | 이미지 업로드 및 컨테이너 갱신 | 지정 |
| `prod-web` | Worker 배포 | 지정 |
| `prod-db` | D1 마이그레이션 | 지정 |

`infra-preview`와 `prod-infra`에는 아래 Secrets도 등록합니다.

| GitHub Secret | 로컬 셸 환경 변수 |
| --- | --- |
| `R2_ACCESS_KEY_ID` | `AWS_ACCESS_KEY_ID` |
| `R2_SECRET_ACCESS_KEY` | `AWS_SECRET_ACCESS_KEY` |
| `PULUMI_CONFIG_PASSPHRASE` | `PULUMI_CONFIG_PASSPHRASE` (동일한 암호) |

## 3. 초기 이미지와 Pulumi 스택

1. GitHub Actions → **API → Run workflow** → `main`, `publish_only` 선택
2. **Review deployments → prod-api → Approve and deploy**
3. 로컬 셸에 위 환경 변수와 `CLOUDFLARE_ACCOUNT_ID` 설정. `COMMIT_SHA`에는 업로드한 이미지의 40자리 커밋 SHA 지정
4. 저장소 루트에서 실행

```sh
cd infra/pulumi
export PULUMI_BACKEND_URL="s3://haejillyeok-pulumi-state?endpoint=https://${CLOUDFLARE_ACCOUNT_ID}.r2.cloudflarestorage.com&region=auto&s3ForcePathStyle=true"
export AWS_REQUEST_CHECKSUM_CALCULATION=when_supported
pulumi login "$PULUMI_BACKEND_URL"
pulumi stack init prod --secrets-provider passphrase
pulumi config set accountId "$CLOUDFLARE_ACCOUNT_ID" --stack prod
pulumi config set initialImage "registry.cloudflare.com/$CLOUDFLARE_ACCOUNT_ID/game-api:$COMMIT_SHA" --stack prod
```

기존 R2 스택은 초기화 단계에서 `pulumi stack select prod`로 선택합니다.

## 4. 첫 배포

1. [Pulumi.prod.yaml](../infra/pulumi/Pulumi.prod.yaml) 변경을 `main`에 병합
2. Actions → **운영 인프라 → Run workflow** → `main` 선택 → 변경 계획 확인 → `prod-infra` 승인
3. `infra/pulumi/`에서 출력값을 확인해 GitHub Variables에 등록

   | 명령 | 등록 위치 | 변수 |
   | --- | --- | --- |
   | `pulumi stack output databaseId` | 저장소 | `DATABASE_ID` |
   | `pulumi stack output containerId` | `prod-api` 환경 | `CONTAINER_ID` |

4. `prod-api` 환경 Secret에 D1 Edit 권한이 있는 `D1_API_TOKEN`과 `openssl rand -hex 32`로 생성한 별도 서명 키 `JWT_SECRET`을 등록합니다.
5. Actions → **DB 마이그레이션** → `main` 선택 → 로컬 D1 검증 후 `prod-db` 승인
6. Actions → **웹 → Run workflow** → `main` 선택 → `prod-web` 승인. Worker의 D1 바인딩과 컨테이너 내부 배치 경로를 먼저 배포합니다.
7. Actions → **API → Run workflow** → `publish_only` 해제 → `prod-api` 승인. 배포 시 컨테이너 환경 변수에 D1 접속 정보와 JWT 서명 키를 설정합니다. Cloudflare에서 컨테이너 구성을 조회할 수 있는 운영자는 토큰과 서명 키도 읽을 수 있습니다.
8. 운영 주소에서 로비 `/`와 API `/api/v1/health` 확인

## 기존 D1 점검

DB 워크플로는 마이그레이션 직후, API 워크플로는 컨테이너 교체 전에 [필수 테이블과 열](../infra/db/check.sql)을 확인합니다. 이미 적용한 초기 SQL은 다시 실행되지 않습니다. 점검에 실패하면 D1 접근 권한과 실제 스키마를 확인하고 데이터를 백업한 뒤 누락된 변경을 반영하세요. 운영 DB는 자동으로 초기화하지 않습니다.

## 관리 파일

| 역할 | 위치 |
| --- | --- |
| Pulumi 리소스 연결과 스택 출력 | [infra/pulumi/index.js](../infra/pulumi/index.js) |
| Worker 요청 라우팅과 Wrangler 배포 설정 | [infra/deploy/web/](../infra/deploy/web/) |
| API 컨테이너 이미지 배포 | [infra/deploy/api/](../infra/deploy/api/) |
| D1 데이터베이스 생성 | [infra/pulumi/resources/d1.js](../infra/pulumi/resources/d1.js) |
| Pulumi 상태용 R2 버킷 | [infra/pulumi/resources/state-bucket.js](../infra/pulumi/resources/state-bucket.js) |
| SQLite와 D1 마이그레이션 실행 | [infra/db/migrate.py](../infra/db/migrate.py) |
| D1 테이블 변경 SQL | [db/migrations/](../db/migrations/) |
