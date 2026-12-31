# 최초 인프라 설정 가이드

## 1. Cloudflare 준비

- Workers Paid 및 `workers.dev` 하위 도메인 활성화
- `game-prod`와 같은 계정에서 `haejillyeok.com` 영역(Zone)이 활성 상태인지 확인
- 비공개 R2 Standard 버킷 `haejillyeok-pulumi-state` 생성
- 버킷 전용 S3 키 발급 (Pulumi 상태 읽기 및 쓰기)

## 2. GitHub 설정

저장소 **Settings → Secrets and variables → Actions → Variables**에 `CLOUDFLARE_ACCOUNT_ID` 등록.

**Settings → Environments**에서 아래 환경을 만들고 각 환경에 `CLOUDFLARE_API_TOKEN`을 Secret으로 등록합니다.

| 환경 | 토큰 용도 | Required reviewers |
| --- | --- | --- |
| `infra-preview` | 인프라 조회 | 끔 |
| `prod-infra` | Worker와 커스텀 도메인(`Workers Scripts Write`), 컨테이너, D1, R2 관리 | 지정 |
| `prod-api` | 이미지 업로드 및 컨테이너 갱신 | 지정 |
| `prod-web` | Worker 배포 | 지정 |
| `prod-db` | D1 마이그레이션 | 지정 |

`infra-preview`와 `prod-infra`에 아래 세 가지 Secret을 같은 값으로 등록합니다.

| Secret | 값 |
| --- | --- |
| `R2_ACCESS_KEY_ID` | 상태 버킷 전용 액세스 키 ID |
| `R2_SECRET_ACCESS_KEY` | 상태 버킷 전용 비밀 액세스 키 |
| `PULUMI_CONFIG_PASSPHRASE` | Pulumi 스택 암호화에 사용할 암호 |

`prod-api`에는 `D1_API_TOKEN`과 `JWT_SECRET`도 등록합니다. Rust API가 사용하는 `D1_API_TOKEN`에는 D1 편집 권한이 필요합니다. `JWT_SECRET`은 암호 관리자에서 별도로 생성한 32자 이상의 무작위 값으로 설정합니다. 컨테이너 구성을 조회할 수 있는 운영자는 두 값도 읽을 수 있습니다.

## 3. 첫 배포

GitHub Actions에서 각 워크플로의 **Run workflow**를 누르고 `main`을 선택합니다. 준비 작업이 끝나면 **Review deployments**에서 변경 범위를 확인하고 **Approve and deploy**를 누릅니다.

| 순서 | 워크플로 | 설정과 결과 |
| --- | --- | --- |
| 1 | API | `publish_only`를 선택합니다. 운영 스택 조회 없이 이미지만 업로드합니다. 이미 업로드에 성공했다면 이 단계는 건너뜁니다. |
| 2 | 운영 인프라 | R2에 `prod` 스택이 없으면 생성하고 변경 계획을 표시합니다. 승인하면 해당 계획을 적용하고 D1과 컨테이너 ID를 확인합니다. |
| 3 | DB 마이그레이션 | 로컬 D1 검증 후 운영 D1에 미적용 SQL을 반영합니다. |
| 4 | 웹 | Worker에 D1 바인딩과 컨테이너 내부 배치 경로를 배포합니다. |
| 5 | API | `publish_only`를 해제합니다. D1 스키마를 확인하고 API 컨테이너에 이미지와 환경 변수를 적용합니다. |

### 운영 도메인 연결

기존 서비스에 도메인만 추가할 때는 **운영 인프라** 워크플로만 실행합니다. 변경 계획에서 `web-domain` 생성과 기존 Worker 유지 여부를 확인한 뒤 승인합니다.

Pulumi는 [운영 설정](../infra/pulumi/Pulumi.prod.yaml)의 `game:apexDomain`을 사용해 `haejillyeok.com`을 `game-prod`에 연결합니다. Cloudflare가 루트 도메인의 DNS 레코드와 인증서를 자동으로 생성합니다. 대시보드나 Wrangler에 같은 도메인을 중복 등록하지 마세요. 기존 Azure API 서브도메인의 CNAME은 그대로 둡니다.

인증서 발급 후 [로비](https://haejillyeok.com/)와 [API 상태](https://haejillyeok.com/api/v1/health)를 확인하고 게임방에 입장해 WebSocket 연결을 확인합니다.

## 4. 스택과 배포 ID 관리

- 초기 이미지는 `main`에서 성공한 가장 최근 API 수동 실행의 커밋으로 정합니다. 기존 `game:initialImage` 설정이나 스택에 저장된 초기 이미지가 있으면 해당 값을 유지합니다.
- 스택 생성과 설정은 [운영 인프라 워크플로](../.github/workflows/infra.yml)가 처리합니다. 로컬 Pulumi 설치나 계정 ID와 이미지 주소를 담은 설정 파일의 커밋은 필요 없습니다.
- 각 워크플로의 [운영 리소스 ID 조회](../.github/actions/infra-outputs/action.yml) 작업은 `infra-preview` 환경에서 R2의 `prod` 스택을 읽습니다. Pulumi의 S3 호환 설정에 사용하는 `AWS_ACCESS_KEY_ID`와 `AWS_SECRET_ACCESS_KEY`에는 기존 R2 키가 전달됩니다. 별도 AWS 계정은 필요 없습니다.
- 웹과 DB 배포에는 `DATABASE_ID`를, API 배포에는 `DATABASE_ID`와 `CONTAINER_ID`를 전달합니다. GitHub Variables에는 `CLOUDFLARE_ACCOUNT_ID`만 등록합니다.
- 스택이나 ID가 없으면 배포가 중단됩니다. **운영 인프라** 적용 결과와 R2 접근 권한을 확인한 뒤 해당 워크플로를 다시 실행합니다.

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
