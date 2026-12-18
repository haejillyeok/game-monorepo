#!/usr/bin/env bash
# Cloudflare 대신 임시 파일 저장소와 리소스가 없는 Pulumi 프로그램을 사용한다.
set -euo pipefail
cd "$(dirname "$0")"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT

export CLI
CLI=$(command -v pulumi)
export TEST_STORE="$root/state" RUNNER_TEMP="$root"
export PULUMI_SKIP_UPDATE_CHECK=true PULUMI_CONFIG_PASSPHRASE=test
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test
export CLOUDFLARE_ACCOUNT_ID=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa GITHUB_REPOSITORY=example/game
export PATH="$root/bin:$PATH"
mkdir "$root/bin" "$TEST_STORE"
cat > "$root/bin/pulumi" <<'EOF'
#!/bin/bash
export PULUMI_BACKEND_URL="file://$TEST_STORE"
exec "$CLI" "$@"
EOF
cat > "$root/bin/gh" <<'EOF'
#!/bin/bash
[[ "$2" == *'api.yml/runs?branch=main&event=workflow_dispatch&status=success'* ]] || exit 1
echo "$TEST_SHA"
EOF
chmod +x "$root/bin/"*

run_job() {
  local job="$1" work
  work=$(mktemp -d "$root/job.XXXXXX")
  cp ci.sh Pulumi.yaml Pulumi.prod.yaml "$work"
  mkdir -p "$work/node_modules/@pulumi"
  ln -s "$PWD/node_modules/@pulumi/pulumi" "$work/node_modules/@pulumi/pulumi"
  echo '{"name":"test-game"}' > "$work/package.json"
  cat > "$work/index.js" <<'EOF'
const pulumi = require("@pulumi/pulumi");
const config = new pulumi.Config();
exports.initialImage = config.require("initialImage");
exports.databaseId = "test-database";
exports.containerId = "test-container";
exports.privateValue = pulumi.secret("test-private-value");
EOF
  PULUMI_HOME="$work/home" GITHUB_OUTPUT="$root/$job.out" bash "$work/ci.sh" "$job"
}

export TEST_SHA=''
if run_job preview > "$root/preview.log" 2>&1; then exit 1; fi
grep -q 'publish_only' "$root/preview.log"
if run_job outputs > "$root/outputs.log" 2>&1; then exit 1; fi
grep -q '운영 인프라를 먼저 적용' "$root/outputs.log"
[[ ! -s "$root/outputs.out" ]]

export TEST_SHA=1111111111111111111111111111111111111111
export INITIAL_IMAGE="registry.cloudflare.com/$CLOUDFLARE_ACCOUNT_ID/game-api:$TEST_SHA"
run_job preview
[[ $(cat "$root/preview.out") == "initial_image=$INITIAL_IMAGE" ]]
[[ -s "$root/prod.plan" ]]
if grep -q 'test-private-value' "$root/prod.plan"; then exit 1; fi

# 승인 대기 중 새 API 이미지가 올라와도 첫 이미지로 적용하고 이후에도 유지한다.
export TEST_SHA=2222222222222222222222222222222222222222
if INITIAL_IMAGE="registry.cloudflare.com/other/game-api:$TEST_SHA" run_job apply > "$root/apply.log" 2>&1; then exit 1; fi
grep -q '초기 이미지의 계정' "$root/apply.log"
run_job apply
run_job outputs
[[ $(cat "$root/outputs.out") == $'database_id=test-database\ncontainer_id=test-container' ]]
cmp "$root/apply.out" "$root/outputs.out"

: > "$root/preview.out"
run_job preview
[[ $(cat "$root/preview.out") == "initial_image=$INITIAL_IMAGE" ]]
echo 'Pulumi 초기화와 배포 ID 조회 검증 완료'
