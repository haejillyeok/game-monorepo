import { readFileSync, writeFileSync } from "node:fs";

const { DATABASE_ID: databaseId } = process.env;
if (!databaseId) {
  throw new Error("DATABASE_ID가 필요합니다.");
}

const webDirectory = new URL("../apps/web/", import.meta.url);
const templateUrl = new URL("wrangler.template.json", webDirectory);
const configFilename = "wrangler.prod.json";

// 운영 D1의 ID를 배포 설정에 연결한다.
const config = JSON.parse(readFileSync(templateUrl, "utf8"));
config.services = [{ binding: "WORKER_SELF_REFERENCE", service: config.name }];
config.d1_databases = [{ binding: "DB", database_id: databaseId, migrations_dir: "../../db/migrations" }];

writeFileSync(new URL(configFilename, webDirectory), JSON.stringify(config, null, 2));
