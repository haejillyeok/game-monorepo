import { writeFileSync } from "node:fs";

const databaseId = process.env.DATABASE_ID;
if (!databaseId) throw new Error("DATABASE_ID가 필요합니다.");

// 마이그레이션 경로는 이 설정 파일을 기준으로 해석한다.
const config = {
  name: "game-db-migrations",
  d1_databases: [{
    binding: "DB",
    database_id: databaseId,
    migrations_dir: "../../db/migrations",
  }],
};

writeFileSync(new URL("./wrangler.db.json", import.meta.url), JSON.stringify(config, null, 2));
