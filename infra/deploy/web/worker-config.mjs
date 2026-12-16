import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const webDirectory = new URL("../../../apps/web/", import.meta.url);
const templateUrl = new URL("./wrangler.template.json", import.meta.url);
const configFilename = "wrangler.prod.json";

const config = JSON.parse(readFileSync(templateUrl, "utf8"));
const databaseId = process.env.DATABASE_ID;
if (!databaseId) throw new Error("Worker에 연결할 DATABASE_ID가 필요합니다.");
config.d1_databases = [{ binding: "DB", database_id: databaseId }];
config.vars = { ...config.vars, DATABASE_ID: databaseId };
config.services = [{ binding: "WORKER_SELF_REFERENCE", service: config.name }];

// 웹 패키지에서 빌드한 Next.js와 의존성을 함께 불러온다.
mkdirSync(new URL(".cloudflare/", webDirectory), { recursive: true });
copyFileSync(new URL("./worker.mjs", import.meta.url), new URL(config.main, webDirectory));
copyFileSync(new URL("./d1-batch.mjs", import.meta.url), new URL(".cloudflare/d1-batch.mjs", webDirectory));
writeFileSync(new URL(configFilename, webDirectory), JSON.stringify(config, null, 2));
