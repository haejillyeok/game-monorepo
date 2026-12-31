import { readFileSync } from "node:fs";

async function request(path, method = "GET", body) {
  const url = `https://api.cloudflare.com/client/v4/accounts/${account}/containers/applications${path}`;
  const response = await fetch(url, {
    method,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();

  if (!response.ok || !data.success) {
    throw new Error(`${method} ${path} (${response.status}): HTTP ${response.status}`);
  }

  return data.result;
}

const {
  CLOUDFLARE_ACCOUNT_ID: account,
  CLOUDFLARE_API_TOKEN: token,
  CONTAINER_ID: id,
  GITHUB_SHA: sha,
  DATABASE_ID,
  D1_API_TOKEN,
  JWT_SECRET,
} = process.env;

if (!account || !token || !id || !/^[a-f0-9]{40}$/.test(sha ?? "")) {
  throw new Error("운영 계정, API 토큰, 컨테이너 ID와 커밋 SHA가 필요합니다.");
}

if (!DATABASE_ID || !D1_API_TOKEN) {
  throw new Error("Rust API에 전달할 DATABASE_ID와 D1_API_TOKEN이 필요합니다.");
}

if (!JWT_SECRET || JWT_SECRET.length < 32) {
  throw new Error("JWT_SECRET은 32자 이상이어야 합니다.");
}

// 이미 초기 SQL을 적용한 D1은 같은 파일을 다시 실행하지 않는다.
const check = await fetch(
  `https://api.cloudflare.com/client/v4/accounts/${account}/d1/database/${DATABASE_ID}/query`,
  {
    method: "POST",
    headers: { Authorization: `Bearer ${D1_API_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ sql: readFileSync(new URL("../../db/check.sql", import.meta.url), "utf8") }),
  },
);
const schema = await check.json();
if (!check.ok || !schema.success || !schema.result?.[0]?.success) {
  throw new Error("D1 스키마 확인 실패. 테이블과 열, 토큰 권한을 확인하세요.");
}

const path = "/" + encodeURIComponent(id);
const application = await request(path);
const apiEnv = { DB_BACKEND: "d1", D1_ACCOUNT_ID: account, DATABASE_ID, D1_API_TOKEN, JWT_SECRET };
const environmentVariables = [
  ...(application.configuration.environment_variables ?? []).filter(item => !(item.name in apiEnv)),
  ...Object.entries(apiEnv).map(([name, value]) => ({ name, value })),
];
const configuration = {
  ...application.configuration,
  environment_variables: environmentVariables,
  image: `registry.cloudflare.com/${account}/game-api:${sha}`,
};

// 컨테이너의 크기와 개수는 Pulumi가 관리하고 배포 잡은 이미지와 서버 환경 변수를 갱신한다.
await request(path, "PATCH", { configuration: { image: configuration.image, environment_variables: environmentVariables } });
await request(path + "/rollouts", "POST", {
  description: sha, strategy: "rolling", kind: "full_auto",
  step_percentage: 100, target_configuration: configuration,
});
