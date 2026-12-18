#!/usr/bin/env bash
# GitHub Actions의 각 작업은 새 체크아웃에서 같은 R2 스택을 사용한다.
set -euo pipefail
cd "$(dirname "$0")"

fail() {
  echo "::error::$1" >&2
  exit 1
}

account=${CLOUDFLARE_ACCOUNT_ID:?}
[[ "$account" =~ ^[0-9a-f]{32}$ ]] || fail "CLOUDFLARE_ACCOUNT_ID를 확인하세요."
: "${AWS_ACCESS_KEY_ID:?}" "${AWS_SECRET_ACCESS_KEY:?}" "${PULUMI_CONFIG_PASSPHRASE:?}"

export PULUMI_BACKEND_URL="s3://haejillyeok-pulumi-state?endpoint=https://${account}.r2.cloudflarestorage.com&region=auto&s3ForcePathStyle=true"
export AWS_REQUEST_CHECKSUM_CALCULATION=when_supported
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_supported
export PULUMI_EXPERIMENTAL=true

image_prefix="registry.cloudflare.com/$account/game-api:"

# 새 러너도 계획을 만든 스택과 같은 암호화 설정으로 실행해야 한다.
select_stack() {
  local salt
  pulumi stack select prod --non-interactive "$@"
  salt=$(pulumi stack export --stack prod | jq -er '
    .deployment.secrets_providers | select(.type == "passphrase")
    | .state.salt | select(type == "string" and test("^v1:[a-zA-Z0-9+/:=]+$"))
  ') || fail "prod 스택의 passphrase 설정을 확인하세요."

  if grep -q '^encryptionsalt:' Pulumi.prod.yaml; then
    grep -Fxq "encryptionsalt: $salt" Pulumi.prod.yaml ||
      fail "R2 스택과 Pulumi.prod.yaml의 암호화 설정이 다릅니다."
  else
    printf '\nencryptionsalt: %s\n' "$salt" >> Pulumi.prod.yaml
  fi
}

prepare_preview() {
  local config outputs configured_account image published_sha
  select_stack --create --secrets-provider passphrase
  config=$(pulumi config --stack prod --json)
  configured_account=$(jq -r '."game:accountId".value // empty' <<< "$config")
  [[ -z "$configured_account" || "$configured_account" == "$account" ]] ||
    fail "prod 스택과 GitHub의 Cloudflare 계정이 다릅니다."

  # 기존 수동 설정과 이전 배포에서 저장한 이미지 주소를 우선한다.
  image=$(jq -r '."game:initialImage".value // empty' <<< "$config")
  if [[ -z "$image" ]]; then
    outputs=$(pulumi stack output --stack prod --json)
    image=$(jq -r '.initialImage // empty' <<< "$outputs")
  fi
  if [[ -z "$image" ]]; then
    published_sha=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/api.yml/runs?branch=main&event=workflow_dispatch&status=success&per_page=1" \
      --jq '.workflow_runs[0].head_sha // empty')
    [[ "$published_sha" =~ ^[0-9a-f]{40}$ ]] ||
      fail "main에서 API 워크플로의 publish_only를 선택해 초기 이미지를 먼저 올리세요."
    image="$image_prefix$published_sha"
  fi

  configure_stack "$image"
  echo "initial_image=$image" >> "$GITHUB_OUTPUT"
}

configure_stack() {
  local image=$1
  [[ "$image" == "$image_prefix"* && "${image#"$image_prefix"}" =~ ^[0-9a-f]{40}$ ]] ||
    fail "초기 이미지의 계정, 저장소와 커밋 SHA를 확인하세요."
  pulumi config set-all --stack prod --plaintext "accountId=$account" --plaintext "initialImage=$image"
}

publish_ids() {
  local outputs ids
  outputs=$(pulumi stack output --stack prod --json)
  ids=$(jq -er '
    def id: type == "string" and test("^[a-zA-Z0-9_-]+$");
    select((.databaseId | id) and (.containerId | id))
    | "database_id=\(.databaseId)\ncontainer_id=\(.containerId)"
  ' <<< "$outputs") || fail "운영 인프라를 먼저 적용하고 D1과 컨테이너 ID를 확인하세요."
  printf '%s\n' "$ids" >> "$GITHUB_OUTPUT"
}

case "${1:-}" in
  preview)
    prepare_preview
    pulumi preview --stack prod --non-interactive --save-plan "$RUNNER_TEMP/prod.plan"
    ;;
  apply)
    select_stack
    configure_stack "${INITIAL_IMAGE:?}"
    pulumi up --stack prod --yes --skip-preview --non-interactive --plan "$RUNNER_TEMP/prod.plan"
    publish_ids
    ;;
  outputs)
    publish_ids
    ;;
  *) fail "preview, apply 또는 outputs를 지정하세요." ;;
esac
