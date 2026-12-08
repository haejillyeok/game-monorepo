import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const webDirectory = new URL("../../../apps/web/", import.meta.url);
const templateUrl = new URL("./wrangler.template.json", import.meta.url);
const configFilename = "wrangler.prod.json";

const config = JSON.parse(readFileSync(templateUrl, "utf8"));
config.services = [{ binding: "WORKER_SELF_REFERENCE", service: config.name }];

// 웹 패키지에서 빌드한 Next.js와 의존성을 함께 불러온다.
mkdirSync(new URL(".cloudflare/", webDirectory), { recursive: true });
copyFileSync(new URL("./worker.mjs", import.meta.url), new URL(config.main, webDirectory));
writeFileSync(new URL(configFilename, webDirectory), JSON.stringify(config, null, 2));
