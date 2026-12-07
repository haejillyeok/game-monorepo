const { CLOUDFLARE_ACCOUNT_ID: account, CLOUDFLARE_API_TOKEN: token,
  CONTAINER_ID: id, GITHUB_SHA: sha } = process.env;

if (!account || !token || !id || !/^[a-f0-9]{40}$/.test(sha ?? "")) {
  throw new Error("운영 계정, API 토큰, 컨테이너 ID와 커밋 SHA가 필요합니다.");
}

async function request(path, method = "GET", body) {
  const url = `https://api.cloudflare.com/client/v4/accounts/${account}/containers/applications${path}`;
  const response = await fetch(url, {
    method,
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok || !data.success) {
    throw new Error(`${method} ${path} (${response.status}): ${JSON.stringify(data.errors)}`);
  }
  return data.result;
}

const path = "/" + encodeURIComponent(id);
const application = await request(path);
const configuration = {
  ...application.configuration,
  image: `registry.cloudflare.com/${account}/game-api:${sha}`,
};

// 컨테이너의 크기와 개수는 Pulumi가 관리하고 배포 잡은 이미지만 갱신한다.
await request(path, "PATCH", { configuration: { image: configuration.image } });
await request(path + "/rollouts", "POST", {
  description: sha, strategy: "rolling", kind: "full_auto",
  step_percentage: 100, target_configuration: configuration,
});
